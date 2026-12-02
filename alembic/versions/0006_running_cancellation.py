"""Record cancellation of active runs."""

from alembic import op

revision = "0006_running_cancellation"
down_revision = "0005_task_cancellation"
branch_labels = None
depends_on = None

RUN_EVENT = "(status IN ('running', 'completed', 'failed') AND run_id IS NOT NULL)"


def replace_constraints(run_status, task_event):
    op.drop_constraint("run_status", "runs", type_="check")
    op.create_check_constraint("run_status", "runs", run_status)
    op.drop_constraint("event_status_run", "events", type_="check")
    op.create_check_constraint("event_status_run", "events", f"{task_event} OR {RUN_EVENT}")


def upgrade():
    replace_constraints(
        "status IN ('running', 'completed', 'failed', 'cancelled')",
        "(status = 'queued' AND run_id IS NULL) OR status = 'cancelled'",
    )


def downgrade():
    replace_constraints(
        "status IN ('running', 'completed', 'failed')",
        "(status IN ('queued', 'cancelled') AND run_id IS NULL)",
    )
