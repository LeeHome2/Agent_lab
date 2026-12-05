import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sklearn.model_selection import train_test_split

from data_lab.student_performance import FEATURES, SEED, TEST_FRACTION, evaluate, read_math_csv, track


def fixture_csv(changed_grades=()):
    rows = ["traveltime;studytime;failures;schoolsup;G1;G2;G3"]
    for index in range(25):
        grade = 0 if index in changed_grades else 6 + index % 14
        support = "yes" if index % 3 else "no"
        rows.append(f"{1 + index % 4};{1 + index % 3};{index % 2};{support};19;20;{grade}")
    return ("\n".join(rows) + "\n").encode()


def test_only_allowlisted_features_reach_training():
    features, grades = read_math_csv(fixture_csv())
    assert set(features[0]) == set(FEATURES)
    assert grades[0] == 6
    with pytest.raises(ValueError, match="CSV line"):
        read_math_csv(fixture_csv().replace(b";19;20;6\n", b";19;20;21\n", 1))


@pytest.mark.parametrize(("mutation", "message"), (
    (lambda data: data.replace(b";yes;", b";maybe;", 1), "CSV line"),
    (lambda data: data.replace(b"schoolsup;", b"missing;", 1), "unique headers"),
    (lambda data: data.replace(b";G1;", b";schoolsup;", 1), "unique headers"),
    (lambda data: b"\n".join(data.splitlines()[:5]), "At least five rows"),
))
def test_rejects_invalid_csv(mutation, message):
    with pytest.raises(ValueError, match=message):
        read_math_csv(mutation(fixture_csv()))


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
    assert {"schoolsup=yes", "schoolsup=no"} <= set(vectorizer.get_feature_names_out())
    assert model.named_steps["standardscaler"].mean_ == pytest.approx(
        vectorizer.transform([features[index] for index in train]).mean(axis=0),
    )

    changed, retrained = evaluate(fixture_csv(changed_grades=test))
    assert changed["split_sha256"] == evidence["split_sha256"]
    assert changed["dataset_sha256"] != evidence["dataset_sha256"]
    assert retrained.predict(features) == pytest.approx(model.predict(features))
    assert changed["metrics"] != evidence["metrics"]


def test_mlflow_persists_aggregate_evidence_and_model(tmp_path):
    evidence, model = evaluate(fixture_csv())
    output = tmp_path / "local tracking"
    run_id = track(output, evidence, model)

    from mlflow import MlflowClient
    from sqlalchemy.engine import URL
    client = MlflowClient(tracking_uri=URL.create("sqlite", database=(output / "mlflow.db").as_posix()).render_as_string())
    run = client.get_run(run_id)
    assert run.info.status == "FINISHED"
    assert run.data.params["dataset_sha256"] == evidence["dataset_sha256"]
    lock_sha = hashlib.sha256(Path(__file__).with_name("requirements.lock").read_bytes()).hexdigest()
    assert run.data.params["dependency_lock_sha256"] == lock_sha
    assert run.data.metrics == evidence["metrics"]
    assert {item.path for item in client.list_artifacts(run_id)} == {"evaluation.json", "ridge.joblib"}
    with open(client.download_artifacts(run_id, "evaluation.json"), encoding="utf-8") as report:
        assert json.load(report) == evidence


def test_standalone_cli_disables_mlflow_telemetry(tmp_path):
    source = tmp_path / "student-mat.csv"
    source.write_bytes(fixture_csv())
    env = {
        key: value for key, value in os.environ.items()
        if key.upper() not in {
            "CI", "PYTEST_CURRENT_TEST", "GITHUB_ACTIONS", "TF_BUILD", "CIRCLECI",
            "GITLAB_CI", "JENKINS_URL", "TRAVIS", "BITBUCKET_BUILD_NUMBER", "CODEBUILD_BUILD_ARN",
            "BUILDKITE", "TEAMCITY_VERSION", "CLOUD_RUN_EXECUTION",
            "RUNBOT_HOST_URL", "RUNBOT_BUILD_NAME", "RUNBOT_WORKER_ID",
            "DATABRICKS_RUNTIME_VERSION", "DO_NOT_TRACK", "MLFLOW_DISABLE_TELEMETRY",
        }
    }
    script = '''
import os
import runpy
import sys
from importlib.abc import MetaPathFinder
from unittest.mock import patch


class VerifyTelemetryBeforeImport(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'mlflow' and (
            os.environ.get('MLFLOW_DISABLE_TELEMETRY') != 'true'
            or os.environ.get('DO_NOT_TRACK') != 'true'
        ):
            raise RuntimeError('MLflow telemetry opt-out is missing at import')


sys.meta_path.insert(0, VerifyTelemetryBeforeImport())
sys.argv = ['student_performance', '--csv', sys.argv[1], '--output', sys.argv[2]]
with (patch('socket.socket.connect', side_effect=OSError('offline fixture')),
      patch('socket.socket.connect_ex', side_effect=OSError('offline fixture')),
      patch('socket.getaddrinfo', side_effect=OSError('offline fixture'))):
    runpy.run_module('data_lab.student_performance', run_name='__main__')
    from mlflow.telemetry import get_telemetry_client
    if get_telemetry_client() is not None:
        raise RuntimeError('MLflow telemetry client was initialized')
'''
    result = subprocess.run(
        [sys.executable, '-c', script, str(source), str(tmp_path / 'tracking')],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['run_id']
