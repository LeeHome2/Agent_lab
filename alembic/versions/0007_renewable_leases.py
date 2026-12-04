"""Add renewable run leases while preserving fixed-lease claims."""

import sqlalchemy as sa
from alembic import op

revision = "0007_renewable_leases"
down_revision = "0006_running_cancellation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("runs", sa.Column("lease_token", sa.Uuid(), nullable=True))
    op.add_column("runs", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("runs", "lease_expires_at")
    op.drop_column("runs", "lease_token")
