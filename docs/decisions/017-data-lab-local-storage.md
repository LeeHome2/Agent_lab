# ADR 017 — Local storage and dependency boundary for Data Lab

## Context

Phase 8 needs reproducible experiment evidence while the Agent Core
PostgreSQL queue remains the source of Task, Run and Event state. Phase 8.1
uses public UCI Student Performance data in a standalone CLI.

## Decision

- Use a local MLflow SQLite database and filesystem artifact store.
  The runner always constructs a local tracking URI. It sets
  `MLFLOW_DISABLE_TELEMETRY=true` and `DO_NOT_TRACK=true` before loading
  MLflow. The clean-process test removes CI and pytest opt-out variables
  and denies socket calls while the CLI runs.
- Keep the Data Lab in its own Python 3.12 environment. Install from
  the version-and-hash lock on both Windows and Linux. Record the lock
  SHA-256 alongside dataset and split fingerprints in the experiment.
- Keep datasets, local MLflow databases and binary model files out of
  Git and the Core Docker build context. Store aggregate scores and
  experiment metadata in MLflow. Treat joblib files as executable input
  when loading them, and only load artifacts from a trusted producer.
- PostgreSQL owns Task, Run and Event state. Core stores a verified MLflow
  run identifier, artifact reference, scores and checksum. A local worker
  uses a renewable lease and provides a correlation tag to MLflow. The
  optional Compose profile keeps the SQLite store and model in a separate
  volume. The stores commit independently, so diagnostics may retain a local
  MLflow run after a cancelled or expired Core run.

## Consequences

Core tests keep their own dependencies and database. The Data Lab checks
its lock, validation, leakage controls and local artifact persistence in a
separate CI job. The local queue routes the fixed benchmark and the console
shows result metadata. The standalone store has no shared server. Serving
model artifacts and remote Data Lab routing remain outside this scope.
