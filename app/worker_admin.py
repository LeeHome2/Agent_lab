import argparse
import json
import os
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from app.db import get_sessions
from app.worker_registry import disable, enroll, issue, revoke


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Worker node credentials in the local database.")
    sub = parser.add_subparsers(dest="action", required=True)
    register = sub.add_parser("enroll")
    register.add_argument("label")
    for action in ("issue", "rotate"):
        credential = sub.add_parser(action)
        credential.add_argument("node", type=UUID)
        credential.add_argument("--out", required=True, type=Path, help="New file in a private directory.")
        credential.add_argument("--lifetime-hours", type=int, default=24)
        if action == "rotate":
            credential.add_argument("replaces", type=UUID)
            credential.add_argument("--overlap-hours", type=int, default=0)
    sub.add_parser("revoke").add_argument("credential", type=UUID)
    sub.add_parser("disable").add_argument("node", type=UUID)
    args = parser.parse_args()
    created_file: Path | None = None
    try:
        with get_sessions().begin() as session:
            if args.action == "enroll":
                node = enroll(session, args.label)
                result = {"node_id": str(node.id)}
            elif args.action in ("issue", "rotate"):
                credential_id, token = issue(
                    session, args.node, timedelta(hours=args.lifetime_hours),
                    replaces=getattr(args, "replaces", None),
                    overlap=timedelta(hours=getattr(args, "overlap_hours", 0)),
                )
                fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                created_file = args.out
                with os.fdopen(fd, "w", encoding="ascii") as file:
                    file.write(token + "\n")
                result = {"credential_id": str(credential_id)}
            elif args.action == "revoke":
                revoke(session, args.credential)
                result = {"credential_id": str(args.credential), "revoked": True}
            else:
                disable(session, args.node)
                result = {"node_id": str(args.node), "disabled": True}
    except (OSError, ValueError, OverflowError) as exc:
        if created_file is not None:
            created_file.unlink(missing_ok=True)
        parser.exit(1, f"{exc}\n")
    except Exception:
        if created_file is not None:
            created_file.unlink(missing_ok=True)
        raise
    print(json.dumps(result))


if __name__ == "__main__":
    main()
