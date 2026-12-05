"""Allow the local Data Lab worker capability."""

from alembic import op

revision = "0012_local_data_lab"
down_revision = "0011_local_provider_probe"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint(
        "task_worker_capability", "tasks", "required_capability IN ('mock', 'provider_probe', 'data_lab')"
    )


def downgrade():
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint(
        "task_worker_capability", "tasks", "required_capability IN ('mock', 'provider_probe')"
    )
