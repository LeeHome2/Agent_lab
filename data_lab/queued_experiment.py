"""Execute the fixed public benchmark and return only verifiable run metadata."""

import argparse
import hashlib
import json
from pathlib import Path
from uuid import UUID

from data_lab.queue_worker import FIXTURE_SHA256, HASH_FIELDS
from data_lab.student_performance import evaluate, local_tracking_client, track

MAX_CSV_BYTES = 128 * 1024


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--core-run-id", type=UUID, required=True)
    args = parser.parse_args()
    with args.csv.open("rb") as source:
        data = source.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES or hashlib.sha256(data).hexdigest() != FIXTURE_SHA256:
        return 2

    evidence, model = evaluate(data)
    run_id = track(args.output, evidence, model, tags={"agent_lab.core_run_id": str(args.core_run_id)})
    client = local_tracking_client(args.output)
    run = client.get_run(run_id)
    artifact = Path(client.download_artifacts(run_id, "ridge.joblib"))
    if run.info.status != "FINISHED" or run.data.metrics != evidence["metrics"]:
        return 1
    with artifact.open("rb") as model_file:
        evidence["artifact_sha256"] = hashlib.file_digest(model_file, "sha256").hexdigest()
    print(json.dumps({"mlflow_run_id": run_id, "metrics": evidence["metrics"], **{
        key: evidence[key] for key in HASH_FIELDS
    }}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
