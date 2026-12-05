"""Process one project-scoped Tedoori summer-house brief review."""

import argparse
import stat
from pathlib import Path
from uuid import UUID

from app.db import get_sessions
from app.ohouse_spec import MAX_SPEC_BYTES, verify_brief
from app.probe_lease import ProbeLease
from app.queue import PostgresQueue
from app.worker_queue import LeaseExpired, RunCancelled


def run_once(queue: PostgresQueue, project_id: UUID, source: Path) -> str:
    claim = queue.claim_ohouse(project_id)
    if claim is None:
        return "idle"
    lease = ProbeLease(queue, claim)
    with lease.supervised() as ready:
        if not ready:
            return "stopped"
        try:
            if not stat.S_ISREG(source.stat().st_mode):
                raise OSError("Not a regular file.")
            with source.open("rb") as stream:
                result, error = verify_brief(stream.read(MAX_SPEC_BYTES + 1))
        except OSError:
            result, error = None, "운영자가 설정한 여름집 사양 파일을 읽을 수 없습니다."
        if not lease.active():
            return "stopped"
        try:
            queue.finish(claim, result=result, error=error)
        except (LeaseExpired, RunCancelled):
            return "stopped"
    return "failed" if error else "completed"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=UUID, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    args = parser.parse_args()
    state = run_once(PostgresQueue(get_sessions()), args.project, args.spec)
    print(f"Ohouse worker: {state}")
    return int(state in {"failed", "stopped"})


if __name__ == "__main__":
    raise SystemExit(main())
