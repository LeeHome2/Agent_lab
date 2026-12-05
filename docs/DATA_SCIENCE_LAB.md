# Phase 8 · Student Performance baseline

This benchmark establishes the local Data Science Lab experiment workflow.
It uses the Mathematics dataset from Paulo Cortez, *Student Performance*
(UCI Machine Learning Repository, DOI 10.24432/C5TG7T, CC BY 4.0). The
source describes two Portuguese schools. The benchmark metrics describe
this split and dataset only. [UCI dataset and attribution](https://archive.ics.uci.edu/dataset/320/student%2Bperformance)

## Run locally

Download the archive from UCI and extract student-mat.csv from the inner
student.zip. From the repository root on Windows, run the commands below.

```powershell
py -3.12 -m venv data_lab/.venv
data_lab/.venv/Scripts/python.exe -m pip install --require-hashes --only-binary=:all: -r data_lab/requirements.lock
data_lab/.venv/Scripts/python.exe -m data_lab.student_performance --csv data_lab/student-mat.csv
```

The output includes the MLflow Run ID, data, split and dependency lock
SHA-256 fingerprints, package versions and metrics. SQLite and artifacts live in data_lab/local/
by default. Add --output with a local path to choose a different directory.
The Run contains evaluation.json and a fitted ridge.joblib pipeline. Treat
the model as a local research artifact and load only artifacts you trust.
The runner opts out of MLflow telemetry before import. See the
[local storage decision](decisions/017-data-lab-local-storage.md).

## Dependency lock

Regenerate the checked-in lock in a Python 3.12 environment when direct
requirements change. Verify a clean install on Windows and Linux.

```powershell
uv pip compile --universal --python-version 3.12 --generate-hashes data_lab/requirements.txt -o data_lab/requirements.lock
```

## Verified baseline

The source CSV SHA-256 was
`e47f9ee225e1ee6e69b7564e6dac7123e80b8486677fe111f351964cef5dec80`.
The split had 316 training rows and 79 test rows. The two runs produced
the same split SHA-256
`f279256f876d8ed632a83fae01955d6ab2836c433757f37fd226c18600be78d2`
and byte-identical model artifacts on the verified Windows environment.

| Model | Test MAE | Test RMSE |
| --- | ---: | ---: |
| Training median | 3.620 | 4.534 |
| Ridge | 3.463 | 4.363 |

Both local MLflow runs were FINISHED and included matching evaluation
reports and model artifacts. The run IDs were
`d950058dc71e45df8a1480612a3ac781` and `6a700f8b446e4bd09b62093d71060608`.
Three tests passed with `python -m pytest data_lab -q` in an environment
that includes the experiment requirements and pytest.

### Review follow-up reproduction

Two additional runs from a clean hash-locked Windows environment matched
the original split, scores and model SHA-256. Their local Run IDs are
`6b9681ca454f43b08d4d615be0bd7516` and `fa7f20171b2842bdb712d8d074036dee`.
Both record dependency lock SHA-256
`9a6dbbe2ab1bf91ec95ef818ba2d8fa4f38b1ce530e2d35b319b77df38e9ecf7`.
The reruns denied socket calls and confirmed no MLflow telemetry client.
Earlier baseline runs used an ineffective opt-out. Any actual outbound
telemetry from those earlier runs is unverified.

## Run one queued benchmark from the console

1. Start the Core stack from the repository root with
   `docker compose up -d --build --wait`. Open `http://127.0.0.1:8000/console/`,
   select a project, and create a task of type **Data Science · Student Performance**.
2. Put the original `student-mat.csv` at `data_lab/student-mat.csv`, or
   set `AGENT_LAB_DATA_LAB_CSV` to its host path. Keep the source CSV byte
   for byte as UCI distributes it. The Worker verifies its reference hash.
3. Copy the project UUID shown in the console header and run the Worker.

```powershell
docker compose run --rm --build data-lab-worker --project <project-uuid>
```

Each invocation handles at most one queued Data Lab task in the selected
project. The task can wait in the queue while the Worker is stopped.
Only the operator supplies input and output locations. A task payload
cannot choose a file, command or external tracking URI.

The console displays the four holdout scores, MLflow Run ID, and
`ridge.joblib` SHA-256. The writable `data_lab_store` Compose volume
retains local SQLite and model artifacts after the Worker exits. Use the
MLflow Run ID or the MLflow tag `agent_lab.core_run_id` to correlate the two
stores and investigate an incomplete cross-store attempt. A cancelled or
expired Core run can leave an MLflow artifact for diagnosis. The Worker
publishes its result only while it owns the Core lease.

## Evaluation protocol

- Predict final grade G3 on a scale of 0–20. Use only travel time, study
  time, prior class failures and reported extra school support as inputs.
  G1 and G2 are deliberately excluded. The early-input interpretation
  assumes school support was already known at the prediction date.
- Use an 80/20 holdout with seed 42 on the original CSV row order. Fit
  feature encoding, scaling and both regressors on the training split.
  Compare a train-median predictor and ridge regression with fixed alpha 1
  on the same held-out rows. MAE and RMSE are measured in grade points.
- The SQLite tracking store records aggregate metrics and reproducibility
  metadata locally. The experiment stores no row-level evaluation artifact.
- The standalone CLI can still run on its own. The queued mode runs the
  fixed benchmark through Core. Cross-dataset and cross-school validation
  remain open.
