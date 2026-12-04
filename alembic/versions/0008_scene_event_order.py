"""Assign a commit-safe position and opaque ID to lifecycle events."""

import sqlalchemy as sa
from alembic import op

revision = "0008_scene_event_order"
down_revision = "0007_renewable_leases"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("events", sa.Column("stream_position", sa.BigInteger(), nullable=True))
    op.add_column("events", sa.Column(
        "stream_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False,
    ))
    op.execute("UPDATE events SET stream_position = id")
    op.alter_column("events", "stream_position", nullable=False)
    op.create_index("ix_events_stream_position", "events", ["stream_position"], unique=True)
    op.create_index("ix_events_stream_id", "events", ["stream_id"], unique=True)
    op.execute("""
        CREATE TABLE scene_event_clock (
            singleton boolean PRIMARY KEY CONSTRAINT scene_event_clock_singleton CHECK (singleton),
            position bigint NOT NULL
        )
    """)
    op.execute("INSERT INTO scene_event_clock SELECT true, COALESCE(MAX(stream_position), 0) FROM events")
    op.execute("""
        CREATE FUNCTION advance_scene_event_clock() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE scene_event_clock
            SET position = position + 1
            WHERE singleton
            RETURNING position INTO STRICT NEW.stream_position;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER advance_scene_event_clock
        BEFORE INSERT ON events
        FOR EACH ROW EXECUTE FUNCTION advance_scene_event_clock()
    """)


def downgrade():
    op.execute("DROP TRIGGER advance_scene_event_clock ON events")
    op.execute("DROP FUNCTION advance_scene_event_clock()")
    op.execute("DROP TABLE scene_event_clock")
    op.drop_index("ix_events_stream_id", table_name="events")
    op.drop_index("ix_events_stream_position", table_name="events")
    op.drop_column("events", "stream_id")
    op.drop_column("events", "stream_position")
