from collections.abc import Iterator
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, true, tuple_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_sessions
from app.development_api import router as development_router
from app.development_contract import DEVELOPMENT
from app.distributed_queue import operational_status, routing_status
from app.exports import stream_task_csv
from app.models import DevelopmentReview, Event, Project, Run, SceneEventClock, Status, Task
from app.operations import read_operations
from app.queue import MAX_ATTEMPTS, transition
from app.scene import SceneProject, SceneState, configured_scene_projects, read_scene, scene_scope
from app.scene_events import SceneReplay, SnapshotRequired, read_replay
from app.schemas import (
    EventOut, ProjectIn, ProjectOut, ProjectPage, RetryIn, RunOut, TaskIn, TaskOut,
    TaskPage, TaskSummary,
)
from app.worker_api import router as worker_router
from app.tekken_api import router as tekken_router

app = FastAPI(title="Agent Living Lab")
app.include_router(worker_router)
app.include_router(tekken_router)
app.include_router(development_router)
app.mount("/console", StaticFiles(directory=Path(__file__).with_name("console"), html=True), name="console")
wallpaper_dist = Path(__file__).resolve().parents[1] / "wallpaper_dist"
if wallpaper_dist.is_dir():
    app.mount("/wallpaper", StaticFiles(directory=wallpaper_dist, html=True), name="wallpaper")


def get_db() -> Iterator[Session]:
    with get_sessions()() as session:
        yield session


Database = Annotated[Session, Depends(get_db)]
PageLimit = Annotated[int, Query(ge=1, le=100)]
TaskSearch = Annotated[str | None, Query(max_length=200)]


def require_project(db: Session, project_id: UUID) -> None:
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")


def require_task(db: Session, task_id: UUID) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get("/health")
def health(db: Database):
    try:
        db.execute(select(1))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}


def get_scene_projects(request: Request, response: Response) -> tuple[SceneProject, ...]:
    if request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(status_code=403, detail="Scene API requires a loopback host")
    try:
        configured = configured_scene_projects()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Scene configuration unavailable") from exc
    response.headers["Cache-Control"] = "no-store"
    return configured


SceneProjects = Annotated[tuple[SceneProject, ...], Depends(get_scene_projects)]


@app.get("/operations/workers")
def get_worker_operations(db: Database, request: Request, response: Response):
    if request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(status_code=403, detail="Operations API requires a loopback host")
    response.headers["Cache-Control"] = "no-store"
    return read_operations(db)


@app.get("/scene/operations")
def get_scene_operations(db: Database, projects: SceneProjects):
    return read_operations(db, scene_projects={project.project_id: project.label for project in projects})


@app.get("/scene/snapshot", response_model=SceneState, response_model_exclude_none=True)
def get_scene_snapshot(db: Database, projects: SceneProjects):
    try:
        return read_scene(db, projects)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@app.get("/scene/events", response_model=SceneReplay, response_model_exclude_none=True)
def get_scene_events(
    db: Database, projects: SceneProjects, after: Annotated[str, Query(max_length=65)], limit: PageLimit = 50,
):
    try:
        epoch = db.scalar(select(SceneEventClock.cursor_epoch))
        return read_replay(db, scene_scope(projects, epoch), [item.project_id for item in projects], after, limit)
    except SnapshotRequired as exc:
        raise HTTPException(status_code=409, detail="scene_snapshot_required") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@app.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, db: Database):
    with db.begin():
        project = Project(name=body.name)
        db.add(project)
    return project


@app.get("/projects", response_model=ProjectPage)
def list_projects(db: Database, limit: PageLimit = 20, cursor: UUID | None = None):
    query = select(Project)
    if cursor is not None:
        anchor = db.get(Project, cursor)
        if anchor is None:
            raise HTTPException(status_code=422, detail="Invalid project cursor")
        query = query.where(tuple_(Project.created_at, Project.id) < (anchor.created_at, anchor.id))

    items = db.scalars(query.order_by(Project.created_at.desc(), Project.id.desc()).limit(limit + 1)).all()
    return {"items": items[:limit], "next_cursor": items[limit - 1].id if len(items) > limit else None}


@app.get("/projects/{project_id}/tasks/summary", response_model=TaskSummary)
def summarize_tasks(project_id: UUID, db: Database):
    require_project(db, project_id)
    counts = select(
        func.count().label("total"),
        *(func.count().filter(Task.status == status).label(status.value) for status in Status),
    ).where(Task.project_id == project_id)
    return db.execute(counts).mappings().one()


@app.post("/projects/{project_id}/tasks", response_model=TaskOut, status_code=201)
def create_task(project_id: UUID, body: TaskIn, db: Database):
    with db.begin():
        require_project(db, project_id)
        task = Task(
            project_id=project_id,
            title=body.title,
            payload=body.payload.model_dump(exclude_unset=True),
            required_capability=body.required_capability,
        )
        db.add(task)
        db.flush()
        db.add(transition(task, Status.QUEUED))
    return task


@app.get("/tasks/{task_id}/routing")
def task_routing(task_id: UUID, db: Database):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return routing_status(db, task)


@app.get("/workers/overview")
def worker_overview(db: Database):
    return operational_status(db)


def task_list_query(project_id: UUID, status: Status | None, q: str | None):
    latest = (
        select(Run.id, Run.status, Run.attempt)
        .where(Run.task_id == Task.id)
        .order_by(Run.attempt.desc())
        .limit(1)
        .lateral()
    )
    query = (
        select(
            Task.id, Task.project_id, Task.title, Task.status, Task.created_at, Task.updated_at,
            latest.c.id.label("last_run_id"),
            latest.c.status.label("last_run_status"),
            func.coalesce(latest.c.attempt, 0).label("attempt_count"),
        )
        .select_from(Task)
        .outerjoin(latest, true())
        .where(Task.project_id == project_id)
    )
    if status is not None:
        query = query.where(Task.status == status)
    title_query = q.strip() if q else ""
    if title_query:
        query = query.where(Task.title.icontains(title_query, autoescape=True))
    return query.order_by(Task.created_at.desc(), Task.id.desc())


@app.get("/projects/{project_id}/tasks", response_model=TaskPage)
def list_tasks(
    project_id: UUID,
    db: Database,
    status: Status | None = None,
    q: TaskSearch = None,
    limit: PageLimit = 20,
    cursor: UUID | None = None,
):
    require_project(db, project_id)
    query = task_list_query(project_id, status, q)
    if cursor is not None:
        anchor = db.get(Task, cursor)
        if anchor is None or anchor.project_id != project_id:
            raise HTTPException(status_code=422, detail="Invalid task cursor for this project")
        query = query.where(tuple_(Task.created_at, Task.id) < (anchor.created_at, anchor.id))

    rows = db.execute(query.limit(limit + 1))
    items = rows.mappings().all()
    return {"items": items[:limit], "next_cursor": items[limit - 1]["id"] if len(items) > limit else None}


@app.get(
    "/projects/{project_id}/tasks/export",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}},
)
def export_tasks(
    project_id: UUID,
    db: Database,
    status: Status | None = None,
    q: TaskSearch = None,
):
    require_project(db, project_id)
    query = task_list_query(project_id, status, q)
    return StreamingResponse(
        stream_task_csv(db.get_bind(), query),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="tasks-{project_id}.csv"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/tasks/{task_id}/cancel", response_model=TaskOut)
def cancel_task(task_id: UUID, db: Database):
    with db.begin():
        task = db.get(Task, task_id, with_for_update=True)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task.status == Status.CANCELLED:
            return task
        if task.status == Status.QUEUED:
            db.add(transition(task, Status.CANCELLED))
        elif task.status == Status.RUNNING:
            run = db.scalar(select(Run).where(Run.task_id == task.id, Run.status == Status.RUNNING))
            if run is None:
                raise HTTPException(status_code=409, detail="Task has no active run")
            now = db.scalar(select(func.clock_timestamp()))
            run.status = Status.CANCELLED
            run.finished_at = now
            db.add(transition(task, Status.CANCELLED, run_id=run.id, at=now))
        else:
            raise HTTPException(status_code=409, detail="Task must be queued or running to cancel")
    return task


@app.post("/tasks/{task_id}/retry", response_model=TaskOut, status_code=202)
def retry_task(task_id: UUID, body: RetryIn, db: Database):
    with db.begin():
        task = db.get(Task, task_id, with_for_update=True)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task.status != Status.FAILED:
            raise HTTPException(status_code=409, detail="Task must be failed to retry")

        last_run = db.scalar(
            select(Run).where(Run.task_id == task.id).order_by(Run.attempt.desc()).limit(1)
        )
        if last_run is None or last_run.id != body.run_id or last_run.status != Status.FAILED:
            raise HTTPException(status_code=409, detail="Run must be the latest failed run")
        if last_run.attempt >= MAX_ATTEMPTS:
            raise HTTPException(status_code=409, detail="Task has reached its attempt limit")

        db.add(transition(task, Status.QUEUED))
    return task


@app.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: UUID, db: Database):
    return require_task(db, task_id)


@app.get("/tasks/{task_id}/runs", response_model=list[RunOut])
def list_runs(task_id: UUID, db: Database):
    task = require_task(db, task_id)
    runs = db.scalars(select(Run).where(Run.task_id == task_id).order_by(Run.attempt)).all()
    if task.required_capability != DEVELOPMENT or not runs:
        return runs
    reviews = {review.run_id: review for review in db.scalars(
        select(DevelopmentReview).where(DevelopmentReview.run_id.in_([run.id for run in runs]))
    )}
    rows = []
    for run in runs:
        item = RunOut.model_validate(run)
        review = reviews.get(run.id)
        if review and item.result:
            item.result = {**item.result, "review": {
                "decision": review.decision, "note": review.note, "reviewed_at": review.reviewed_at.isoformat(),
            }}
        rows.append(item)
    return rows


@app.get("/tasks/{task_id}/events", response_model=list[EventOut])
def list_events(task_id: UUID, db: Database):
    require_task(db, task_id)
    return db.scalars(select(Event).where(Event.task_id == task_id).order_by(Event.id)).all()
