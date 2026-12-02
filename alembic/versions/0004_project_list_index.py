"""Index projects by creation time for cursor pagination."""

from alembic import op

revision = "0004_project_list_index"
down_revision = "0003_project_task_index"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_projects_created", "projects", ["created_at", "id"])


def downgrade():
    op.drop_index("ix_projects_created", table_name="projects")
