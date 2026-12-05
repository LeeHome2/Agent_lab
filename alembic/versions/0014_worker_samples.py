"""Store the latest local worker process observation."""

import sqlalchemy as sa
from alembic import op

revision = "0014_worker_samples"
down_revision = "0013_local_ohouse"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "worker_samples",
        sa.Column("worker_id", sa.String(160), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("runs.id")),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cpu_percent", sa.Float()),
        sa.Column("rss_bytes", sa.BigInteger()),
    )


def downgrade():
    op.drop_table("worker_samples")
