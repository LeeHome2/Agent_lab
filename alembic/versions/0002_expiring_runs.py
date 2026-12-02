"""Index active runs by start time for lease recovery."""

import sqlalchemy as sa
from alembic import op

revision = "0002_expiring_runs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_runs_active_started_at", "runs", ["started_at", "id"],
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade():
    op.drop_index("ix_runs_active_started_at", table_name="runs")
