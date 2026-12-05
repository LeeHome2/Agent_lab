"""Claim one local synthetic task without launching a provider CLI."""

import argparse
from uuid import UUID

from app.db import get_sessions
from app.probe_lease import ProbeLease
from app.provider_contract import ProbeEvidence, Provider
from app.provider_probe import run_claimed_fixture
from app.queue import LEASE_DURATION, PostgresQueue


def run_once(queue: PostgresQueue, project_id: UUID, provider: Provider = "codex") -> ProbeEvidence | None:
    claim = queue.claim_probe(project_id)
    if claim is None:
        return None
    lease = ProbeLease(queue, claim, duration=LEASE_DURATION.total_seconds())
    return run_claimed_fixture(lease, provider)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=UUID, required=True, help="The local project UUID.")
    parser.add_argument("--provider", choices=("codex", "claude"), default="codex", help="Synthetic output format.")
    args = parser.parse_args()
    evidence = run_once(PostgresQueue(get_sessions()), args.project, args.provider)
    if evidence is None:
        print("No synthetic provider probe queued for this project.")
        return 0
    if evidence.failure:
        print(f"Synthetic provider probe: {evidence.failure}")
        return 1
    print("Synthetic provider probe completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
