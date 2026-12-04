"""Add the distributed Worker node registry and credential lifecycle."""

import sqlalchemy as sa
from alembic import op

revision = "0009_worker_node_credentials"
down_revision = "0008_scene_event_order"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "worker_nodes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("disabled_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "worker_credentials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("node_id", sa.Uuid(), sa.ForeignKey("worker_nodes.id"), nullable=False),
        sa.Column("secret_digest", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("rotated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("octet_length(secret_digest) = 32", name="worker_credential_digest"),
    )
    op.create_index("ix_worker_credentials_node_id", "worker_credentials", ["node_id"])


def downgrade():
    op.drop_table("worker_credentials")
    op.drop_table("worker_nodes")
