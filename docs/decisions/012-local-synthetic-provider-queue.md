# ADR 012 — Local synthetic provider queue

## Decision

Phase 7D reserves `provider_probe` for the fixed Codex-shaped fixture.
A local operator invokes the one-shot Worker with an explicit project
UUID. It claims the oldest eligible task with the existing PostgreSQL
lock and renewable lease. Task payload data has no role in selecting the
executable, environment, provider, or fixture scenario. Completion uses
the same Task, Run, and Event transaction and records only the verified
synthetic evidence. No real provider route is installed.

The Alembic revision broadens the capability constraint. Existing
untagged tasks and distributed `mock` tasks keep their claim paths.
A queued probe reports `awaiting_local_probe` and stays out of the
distributed Worker wait metric. Downgrading to revision 0010 requires a
database without `provider_probe` rows. PostgreSQL rejects the downgrade
transaction if those rows exist, preserving the task and run history.

## Isolation verification

The queue Worker executes the bundled, trusted Python fixture. The
process supervisor provides cancellation and descendant cleanup. Its
temporary directory and filtered environment are part of the fixture
launch contract. File and network enforcement were verified separately
using a local Windows MXC probe with an explicit limited profile.

The Windows probe allowed access to a disposable workspace and the
Python runtime, disabled networking, and set an environment allowlist
with `SYSTEMROOT` for Windows process startup. The unrestricted control
could read and write the sibling test path, connect to a temporary
listener on loopback, and see a synthetic parent environment marker.
MXC preserved the expected workspace write and denied the other four
checks. The probe did not use a provider login or contact a provider.
[Windows MXC](https://learn.chatgpt.com/docs/windows/windows-sandbox) ·
[Permission profiles](https://learn.chatgpt.com/docs/permissions)

Live dispatch requires a separate launch path with a provider-specific
network allowlist and a supported, narrowly scoped credential source.
Verify those controls with the exact intended launch configuration
before requesting approval for one supervised queue-backed provider run.
