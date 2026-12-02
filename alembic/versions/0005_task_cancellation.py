"""Permit cancelled tasks and their state events."""

from alembic import op

revision = "0005_task_cancellation"
down_revision = "0004_project_list_index"
branch_labels = None
depends_on = None

RUN_EVENT = "(status IN ('running', 'completed', 'failed') AND run_id IS NOT NULL)"


def replace_constraints(task_status, task_event):
    op.drop_constraint("task_status", "tasks", type_="check")
    op.create_check_constraint("task_status", "tasks", task_status)
    op.drop_constraint("event_status_run", "events", type_="check")
    op.create_check_constraint("event_status_run", "events", f"{task_event} OR {RUN_EVENT}")


def upgrade():
    replace_constraints(
        "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
        "(status IN ('queued', 'cancelled') AND run_id IS NULL)",
    )


def downgrade():
    replace_constraints(
        "status IN ('queued', 'running', 'completed', 'failed')",
        "(status = 'queued' AND run_id IS NULL)",
    )
