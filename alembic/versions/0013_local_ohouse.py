"""Allow the project-scoped Tedoori summer-house review task."""

from alembic import op

revision = "0013_local_ohouse"
down_revision = "0012_local_data_lab"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint(
        "task_worker_capability", "tasks",
        "required_capability IN ('mock', 'provider_probe', 'data_lab', 'tedoori_ohouse')",
    )


def downgrade():
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint(
        "task_worker_capability", "tasks", "required_capability IN ('mock', 'provider_probe', 'data_lab')"
    )
