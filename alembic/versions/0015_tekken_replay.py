"""Add a capability for the local Windows Tekken replay Worker."""

from alembic import op

revision = "0015_tekken_replay"
down_revision = "0014_worker_samples"
branch_labels = None
depends_on = None


def set_capabilities(capabilities):
    op.drop_constraint("task_worker_capability", "tasks", type_="check")
    op.create_check_constraint("task_worker_capability", "tasks", f"required_capability IN ({capabilities})")


def upgrade():
    set_capabilities("'mock', 'provider_probe', 'data_lab', 'tedoori_ohouse', 'tekken_replay'")


def downgrade():
    set_capabilities("'mock', 'provider_probe', 'data_lab', 'tedoori_ohouse'")
