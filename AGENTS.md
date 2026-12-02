# Agent Living Lab

- Keep Phase 1 local and scoped to this directory. Leave ISO and Stock repositories untouched.
- Use Python 3.12, FastAPI, PostgreSQL 16, SQLAlchemy 2, Alembic, Docker Compose, and pytest.
- Keep API, queue, and Mock Worker boundaries separate. The Worker uses the queue protocol.
- Update Task, Run, and Event atomically on each state transition. Apply schema changes through Alembic.
- Publish the API on loopback only. Keep PostgreSQL on the Compose network.
- Run the PostgreSQL integration tests before reporting completion. Tests use temporary schemas.
- Document Windows commands in README.md. Keep real agent services outside Phase 1.
