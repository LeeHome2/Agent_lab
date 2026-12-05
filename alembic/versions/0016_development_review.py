"""Add development tasks and user review records."""

import sqlalchemy as sa
from alembic import op

revision = "0016_development_review"
down_revision = "0015_tekken_replay"
branch_labels = None
depends_on = None

BASE = "'mock', 'provider_probe', 'data_lab', 'tedoori_ohouse', 'tekken_replay'"


def set_capabilities(values):
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint("task_worker_capability", "tasks", f"required_capability IN ({values})")


def upgrade():
    set_capabilities(BASE + ", 'development'")
    op.create_table(
        "development_reviews",
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("runs.id"), primary_key=True),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("development_reviews")
    set_capabilities(BASE)
