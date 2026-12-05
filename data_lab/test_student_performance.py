import json

import pytest
from sklearn.model_selection import train_test_split

from data_lab.student_performance import FEATURES, SEED, TEST_FRACTION, evaluate, read_math_csv, track


def fixture_csv(changed_grades=()):
    rows = ["traveltime;studytime;failures;schoolsup;G1;G2;G3"]
    for index in range(25):
        grade = 0 if index in changed_grades else 6 + index % 14
        rows.append(f"{1 + index % 4};{1 + index % 3};{index % 2};yes;19;20;{grade}")
    return ("\n".join(rows) + "\n").encode()


def test_only_allowlisted_features_reach_training():
    features, grades = read_math_csv(fixture_csv())
    assert set(features[0]) == set(FEATURES)
    assert grades[0] == 6
    with pytest.raises(ValueError, match="CSV line"):
        read_math_csv(fixture_csv().replace(b";19;20;6\n", b";19;20;21\n", 1))


def test_fixed_holdout_and_train_only_preprocessing():
    original = fixture_csv()
    evidence, model = evaluate(original)
    repeated, _ = evaluate(original)
    assert evidence == repeated
    assert set(evidence["metrics"]) == {"median_mae", "median_rmse", "ridge_mae", "ridge_rmse"}

    train, test = train_test_split(list(range(25)), test_size=TEST_FRACTION, random_state=SEED)
    assert not set(train).intersection(test)
    assert evidence["test_rows"] == len(test) == 5
    features, _ = read_math_csv(original)
    vectorizer = model.named_steps["dictvectorizer"]
    assert model.named_steps["standardscaler"].mean_ == pytest.approx(
        vectorizer.transform([features[index] for index in train]).mean(axis=0),
    )

    changed, retrained = evaluate(fixture_csv(changed_grades=test))
    assert changed["split_sha256"] == evidence["split_sha256"]
    assert changed["dataset_sha256"] != evidence["dataset_sha256"]
    assert retrained.predict(features) == pytest.approx(model.predict(features))
    assert changed["metrics"] != evidence["metrics"]


def test_mlflow_persists_aggregate_evidence_and_model(tmp_path):
    from mlflow import MlflowClient
    from sqlalchemy.engine import URL

    evidence, model = evaluate(fixture_csv())
    output = tmp_path / "local tracking"
    run_id = track(output, evidence, model)
    client = MlflowClient(tracking_uri=URL.create("sqlite", database=(output / "mlflow.db").as_posix()).render_as_string())
    run = client.get_run(run_id)
    assert run.info.status == "FINISHED"
    assert run.data.params["dataset_sha256"] == evidence["dataset_sha256"]
    assert run.data.metrics == evidence["metrics"]
    assert {item.path for item in client.list_artifacts(run_id)} == {"evaluation.json", "ridge.joblib"}
    with open(client.download_artifacts(run_id, "evaluation.json"), encoding="utf-8") as report:
        assert json.load(report) == evidence
