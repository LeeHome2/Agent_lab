"""Run a local, reproducible baseline on the UCI Student Performance math CSV."""

import argparse
import csv
import hashlib
import io
import json
import os
import platform
from contextlib import suppress
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
from sklearn.dummy import DummyRegressor
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DATASET_DOI = "10.24432/C5TG7T"
TARGET = "G3"
FEATURES = ("traveltime", "studytime", "failures", "schoolsup")
SEED = 42
TEST_FRACTION = 0.2


def read_math_csv(source: bytes) -> tuple[list[dict], list[int]]:
    reader = csv.DictReader(io.StringIO(source.decode("utf-8-sig")), delimiter=";")
    fields = reader.fieldnames or []
    if len(set(fields)) != len(fields) or not {*FEATURES, TARGET}.issubset(fields):
        raise ValueError("CSV must contain unique headers for the expected features and final grade.")

    features, grades = [], []
    for row in reader:
        try:
            travel, study, failures = (int(row[name]) for name in FEATURES[:3])
            support = row["schoolsup"]
            grade = int(row[TARGET])
            if not (1 <= travel <= 4 and 1 <= study <= 4 and 0 <= failures <= 4
                    and support in {"yes", "no"} and 0 <= grade <= 20):
                raise ValueError
        except (TypeError, ValueError) as error:
            raise ValueError(f"Invalid UCI feature or grade on CSV line {reader.line_num}.") from error
        features.append({"traveltime": travel, "studytime": study, "failures": failures, "schoolsup": support})
        grades.append(grade)
    if len(grades) < 5:
        raise ValueError("At least five rows are required for the fixed holdout.")
    return features, grades


def evaluate(source: bytes) -> tuple[dict, object]:
    features, grades = read_math_csv(source)
    train, test = train_test_split(list(range(len(grades))), test_size=TEST_FRACTION, random_state=SEED)
    train_features, test_features = ([features[index] for index in indices] for indices in (train, test))
    train_grades, test_grades = ([grades[index] for index in indices] for indices in (train, test))

    baseline = DummyRegressor(strategy="median").fit(train_features, train_grades)
    model = make_pipeline(DictVectorizer(sparse=False), StandardScaler(), Ridge(alpha=1.0, solver="svd"))
    model.fit(train_features, train_grades)

    metrics = {}
    for name, estimator in (("median", baseline), ("ridge", model)):
        predictions = estimator.predict(test_features)
        metrics[f"{name}_mae"] = float(mean_absolute_error(test_grades, predictions))
        metrics[f"{name}_rmse"] = float(root_mean_squared_error(test_grades, predictions))

    evidence = {
        "dataset_doi": DATASET_DOI,
        "dataset_sha256": hashlib.sha256(source).hexdigest(),
        "dependency_lock_sha256": hashlib.sha256(Path(__file__).with_name("requirements.lock").read_bytes()).hexdigest(),
        "target": TARGET,
        "features": list(FEATURES),
        "train_rows": len(train),
        "test_rows": len(test),
        "seed": SEED,
        "test_fraction": TEST_FRACTION,
        "split_sha256": hashlib.sha256(json.dumps([train, test], separators=(",", ":")).encode()).hexdigest(),
        "metrics": metrics,
        "versions": {
            "python": platform.python_version(),
            **{name: version(name) for name in ("scikit-learn", "numpy", "scipy", "joblib", "mlflow-skinny")},
        },
    }
    return evidence, model


def local_tracking_client(output: Path):
    # MLflow initializes its telemetry client on import.
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    os.environ["DO_NOT_TRACK"] = "true"
    from mlflow import MlflowClient
    from sqlalchemy.engine import URL

    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    tracking_uri = URL.create("sqlite", database=(output / "mlflow.db").as_posix()).render_as_string()
    return MlflowClient(tracking_uri=tracking_uri)


def track(output: Path, evidence: dict, model: object, *, tags: dict[str, str] | None = None) -> str:
    client = local_tracking_client(output)
    from mlflow.exceptions import MlflowException

    output = output.resolve()
    name = "student-performance-math"
    experiment = client.get_experiment_by_name(name)
    if experiment is None:
        try:
            experiment_id = client.create_experiment(name, artifact_location=(output / "artifacts").as_uri())
        except MlflowException as error:
            if error.error_code != "RESOURCE_ALREADY_EXISTS":
                raise
            experiment_id = client.get_experiment_by_name(name).experiment_id
    else:
        experiment_id = experiment.experiment_id

    run_id = client.create_run(experiment_id, run_name="median-vs-ridge", tags=tags).info.run_id
    try:
        for key in (
            "dataset_doi", "dataset_sha256", "dependency_lock_sha256", "split_sha256",
            "seed", "test_fraction", "train_rows", "test_rows",
        ):
            client.log_param(run_id, key, evidence[key])
        for name, value in evidence["metrics"].items():
            client.log_metric(run_id, name, value)
        with TemporaryDirectory() as workspace:
            directory = Path(workspace)
            report = directory / "evaluation.json"
            report.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
            model_file = directory / "ridge.joblib"
            joblib.dump(model, model_file)
            client.log_artifacts(run_id, workspace)
        client.set_terminated(run_id, status="FINISHED")
    except Exception:
        with suppress(Exception):
            client.set_terminated(run_id, status="FAILED")
        raise
    return run_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True, help="Path to the extracted UCI student-mat.csv.")
    parser.add_argument("--output", type=Path, default=Path("data_lab/local"), help="Local MLflow store.")
    args = parser.parse_args()
    evidence, model = evaluate(args.csv.read_bytes())
    run_id = track(args.output, evidence, model)
    print(json.dumps({"run_id": run_id, **evidence}))


if __name__ == "__main__":
    main()
