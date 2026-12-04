import argparse
import json
import os
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select

from app.db import get_sessions
from app.models import Project, WorkerNode, WorkerProject
from app.recover_workers import prepare_restored_database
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
    allow = sub.add_parser("allow-project")
    allow.add_argument("node", type=UUID)
    allow.add_argument("project", type=UUID)
    restore = sub.add_parser("prepare-restored-db", help="Revoke credentials and fence runs on a paused restore target.")
    restore.add_argument("--confirm-database", required=True)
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
            elif args.action == "prepare-restored-db":
                if session.scalar(select(func.current_database())) != args.confirm_database:
                    raise ValueError("Restore target name does not match the database connection.")
                result = prepare_restored_database(session)
            elif args.action == "allow-project":
                if session.get(WorkerNode, args.node, with_for_update=True) is None or session.get(Project, args.project) is None:
                    raise ValueError("Unknown node or project.")
                if session.get(WorkerProject, (args.node, args.project)) is None:
                    session.add(WorkerProject(node_id=args.node, project_id=args.project))
                result = {"node_id": str(args.node), "project_id": str(args.project)}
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
