"""Read-only worker activity and verified provider usage."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.development_contract import DEVELOPMENT
from app.distributed_queue import OFFLINE_AFTER, database_time
from app.models import Project, Run, Status, Task, WorkerNode, WorkerSample
from app.provider_contract import verified_usage
from app.queue import PROVIDER_PROBE, lease_deadline

SAMPLE_MAX_AGE = timedelta(seconds=20)
WORKER_LIMIT = 100
ACTIVITY = {
    "mock": "Mock execution",
    "data_lab": "Data Lab experiment",
    "tedoori_ohouse": "Summer-house brief validation",
    "provider_probe": "Provider canary",
    "tekken_replay": "Tekken 8 replay recording",
    "development": "Implement and test development plan",
}


def read_operations(db: Session, *, scene_projects: dict[UUID, str] | None = None) -> dict:
    now = database_time(db)
    scene = scene_projects is not None
    active_query = (
        select(Run, Task, Project.name)
        .join(Task, Task.id == Run.task_id).join(Project, Project.id == Task.project_id)
        .where(Run.status == Status.RUNNING, Task.status == Status.RUNNING)
    )
    if scene:
        active_query = active_query.where(Task.project_id.in_(scene_projects))
    active = db.execute(active_query.order_by(Run.started_at.desc()).limit(WORKER_LIMIT)).all()
    samples_query = select(WorkerSample).where(WorkerSample.sampled_at >= now - timedelta(hours=1))
    if scene:
        samples_query = samples_query.where(WorkerSample.worker_id.in_({run.worker_id for run, _, _ in active}))
    samples = {
        sample.worker_id: sample for sample in db.scalars(
            samples_query.order_by(WorkerSample.sampled_at.desc()).limit(WORKER_LIMIT)
        )
    }
    nodes = {node.id: node for node in db.scalars(select(WorkerNode).limit(WORKER_LIMIT))}

    def resources(sample):
        if sample is None or sample.sampled_at < now - SAMPLE_MAX_AGE:
            return {}
        return {
            "sampled_at": sample.sampled_at,
            "cpu_percent": sample.cpu_percent,
            "rss_bytes": sample.rss_bytes,
        }

    rows = []
    for run, task, project in active:
        capability = task.required_capability or "mock"
        node = nodes.get(run.node_id)
        sample = samples.get(run.worker_id)
        if sample is not None and sample.run_id not in (None, run.id):
            sample = None
        state = "running" if lease_deadline(run) > now else "lease_expired"
        row = {
            "id": str(run.id), "worker": (node.label if node else run.worker_id) if not scene else ACTIVITY[capability],
            "operation": ACTIVITY[capability], "state": state,
            "token_state": ("awaiting_receipt" if state == "running" else "unreported")
            if capability in (PROVIDER_PROBE, DEVELOPMENT) else "not_applicable",
            **(resources(sample) if state == "running" else {}),
        }
        if not scene:
            row.update(task_id=task.id, run_id=run.id, task=task.title, project=project,
                       started_at=run.started_at, lease_expires_at=lease_deadline(run))
        else:
            row["project"] = scene_projects[task.project_id]
        rows.append(row)
    if scene:
        recent = db.execute(
            select(Run.result).join(Task, Task.id == Run.task_id)
            .where(Task.project_id.in_(scene_projects), Task.required_capability.in_((PROVIDER_PROBE, DEVELOPMENT)),
                   Run.result["token_usage"].astext.is_not(None))
            .order_by(Run.finished_at.desc()).limit(1)
        ).scalar_one_or_none()
        usage = verified_usage((recent or {}).get("token_usage"))
        return {"observed_at": now, "workers": rows, "last_token_usage": usage}

    active_workers = {run.worker_id for run, _, _ in active}
    for sample in samples.values():
        if sample.run_id is None and sample.worker_id not in active_workers:
            rows.append({
                "id": sample.worker_id, "worker": sample.worker_id,
                "operation": ACTIVITY[DEVELOPMENT if sample.worker_id.startswith("dev:") else "mock"],
                "state": "idle" if sample.sampled_at >= now - SAMPLE_MAX_AGE else "offline",
                "token_state": "not_applicable", **resources(sample),
            })
    for node in nodes.values():
        identity = f"node:{node.id}"
        if identity not in active_workers:
            state = "offline"
            if node.disabled_at is not None:
                state = "disabled"
            elif node.last_seen_at is not None and node.last_seen_at >= now - OFFLINE_AFTER:
                state = "idle"
            rows.append({
                "id": identity, "worker": node.label, "operation": ACTIVITY["mock"],
                "state": state, "token_state": "not_applicable", "last_seen_at": node.last_seen_at,
            })

    provider_runs = db.execute(
        select(Run, Task.title).join(Task, Task.id == Run.task_id)
        .where(Task.required_capability.in_((PROVIDER_PROBE, DEVELOPMENT)), Run.finished_at.is_not(None))
        .order_by(Run.finished_at.desc(), Run.id).limit(10)
    )
    usage = []
    for run, title in provider_runs:
        result = run.result or {}
        counts = verified_usage(result.get("token_usage"))
        provider = "codex" if result.get("executor") == "codex_subscription" else result.get("provider")
        usage.append({
            "run_id": run.id, "task": title, "status": run.status, "finished_at": run.finished_at,
            "provider": provider if provider in ("codex", "claude") else None,
            "token_usage": counts,
        })
    waiting = db.scalar(select(func.count()).select_from(Task).where(Task.status == Status.QUEUED))
    return {"observed_at": now, "workers": rows, "queued_tasks": waiting, "recent_provider_runs": usage}
