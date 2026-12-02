"""Index tasks for project-scoped pagination."""

from alembic import op

revision = "0003_project_task_index"
down_revision = "0002_expiring_runs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_tasks_project_created", "tasks", ["project_id", "created_at", "id"])


def downgrade():
    op.drop_index("ix_tasks_project_created", table_name="tasks")
