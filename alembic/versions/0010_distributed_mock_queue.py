"""Add distributed Mock routing, process ownership and recovery epochs."""

import sqlalchemy as sa
from alembic import op

revision = "0010_distributed_mock_queue"
down_revision = "0009_worker_node_credentials"
branch_labels = None
depends_on = None

OWNER_CHECK = (
    "(node_id IS NULL AND instance_id IS NULL AND claim_request_id IS NULL) OR "
    "(node_id IS NOT NULL AND instance_id IS NOT NULL AND claim_request_id IS NOT NULL AND lease_token IS NOT NULL)"
)


def upgrade():
    op.add_column("worker_nodes", sa.Column("last_seen_at", sa.DateTime(timezone=True)))
    op.create_table(
        "worker_projects",
        sa.Column("node_id", sa.Uuid(), sa.ForeignKey("worker_nodes.id"), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), primary_key=True),
    )
    op.create_index("ix_worker_projects_project_id", "worker_projects", ["project_id"])
    op.add_column("tasks", sa.Column("required_capability", sa.String(16)))
    op.create_check_constraint("task_worker_capability", "tasks", "required_capability IN ('mock')")
    op.add_column("runs", sa.Column("node_id", sa.Uuid()))
    op.add_column("runs", sa.Column("instance_id", sa.Uuid()))
    op.add_column("runs", sa.Column("claim_request_id", sa.Uuid()))
    op.create_foreign_key("run_worker_node", "runs", "worker_nodes", ["node_id"], ["id"])
    op.create_unique_constraint("run_worker_request", "runs", ["node_id", "claim_request_id"])
    op.create_check_constraint("run_worker_owner", "runs", OWNER_CHECK)
    op.create_index(
        "ix_runs_worker_active", "runs", ["node_id"], unique=True,
        postgresql_where=sa.text("node_id IS NOT NULL AND status = 'running'"),
    )
    op.add_column("scene_event_clock", sa.Column(
        "cursor_epoch", sa.Uuid(), nullable=False, server_default=sa.func.gen_random_uuid(),
    ))


def downgrade():
    op.drop_column("scene_event_clock", "cursor_epoch")
    op.drop_index("ix_runs_worker_active", table_name="runs")
    op.drop_constraint("run_worker_owner", "runs", type_="check")
    op.drop_constraint("run_worker_request", "runs", type_="unique")
    op.drop_constraint("run_worker_node", "runs", type_="foreignkey")
    for name in ("claim_request_id", "instance_id", "node_id"):
        op.drop_column("runs", name)
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.drop_column("tasks", "required_capability")
    op.drop_index("ix_worker_projects_project_id", table_name="worker_projects")
    op.drop_table("worker_projects")
    op.drop_column("worker_nodes", "last_seen_at")
