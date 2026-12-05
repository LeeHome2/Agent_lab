"""Allow an explicit local synthetic provider probe capability."""

from alembic import op

revision = "0011_local_provider_probe"
down_revision = "0010_distributed_mock_queue"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint(
        "task_worker_capability", "tasks", "required_capability IN ('mock', 'provider_probe')"
    )


def downgrade():
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint("task_worker_capability", "tasks", "required_capability IN ('mock')")
