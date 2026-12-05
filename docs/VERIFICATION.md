# Verification and acceptance

## Baseline backend
Run from repository root with Docker Desktop Linux engine:
```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
Invoke-RestMethod http://127.0.0.1:8000/health
docker compose exec -T api python -m pytest -q
```
Check migrate exited 0, DB/API healthy, worker running, /console/ and queued→running→completed/failed/cancelled history. Do not delete DB volumes. If Docker unavailable, record that instead of claiming tests passed.

The [GitHub workflow](../.github/workflows/ci.yml) runs Compose, health,
Alembic drift checks and PostgreSQL pytest on the default branch, Phase 7,
Phase 8 and pull requests. Separate Windows and Linux jobs install the
Data Lab lock and run its tests. It generates a fresh database
password for each job unless `AGENT_LAB_CI_POSTGRES_PASSWORD` is set as
an Actions secret. It configures both `AGENT_LAB_POSTGRES_PASSWORD` and the
URL-encoded `AGENT_LAB_DATABASE_URL`. Local Compose uses its default credentials when both settings are
unset. Set both when overriding the local database credentials.
The workflow uses no provider or deployment credentials.

## Phase 2 gates
- Install dependencies with lockfile, run typecheck, relevant unit tests and production build; document exact commands.
- Browser shows orthographic modular office with three agents and clear mock mode; deterministic state changes; no required external asset requests.
- UI resizes without clipped scene at representative desktop resolutions. Avoid uncontrolled timers, dispose subscriptions and resources; support pause/resume, bounded rendering and reduced motion.
- Static output uses relative asset paths; serve built output locally to verify. Do not claim Wallpaper Engine compatibility until Phase 4 tests on actual host.
- Test adapter mapping and teardown; if browser/WebGL testing is unavailable, state limitation and provide manual check.
- Existing backend untouched or regression tests pass if necessary changes made. No real API calls, paid services, cloud changes or external repos.
- Update CURRENT_STATE with evidence and known limitations.

## Phase 5 gates

- Upgrade an existing local database and bootstrap a fresh schema through
  Alembic. Confirm legacy Task, Run and Event history stays available.
- Exercise local and HTTP Mock Workers. Verify renewal before expiry,
  temporary heartbeat errors, concurrent claim protection, cancellation
  and rejection of late results after recovery.
- Verify the snapshot and scoped event cursor against committed database
  state. Reconnect after a gap and exercise paginated replay, reversed
  identity allocation and concurrent uncommitted events.
- Run the packaged views in Chrome and the Wallpaper Engine host. Confirm
  real Mock state changes, stale/disconnected display, and recovery after
  the API becomes reachable. Keep split-monitor resource checks separate.

## Phase 6 gates

Use the [local gateway guide](WORKER_GATEWAY.md) for the 6A Windows TLS
probe and the [distributed Worker plan](DISTRIBUTED_WORKER_PLAN.md) for
per-node authentication, route isolation, capability eligibility, offline
queueing and recovery. Use the [recovery runbook](RECOVERY_RUNBOOK.md) for
the restore drill. GCP IAM, private networking, billing and Cloud SQL
recovery require a separately approved pilot.

## Phase 7 gates

Run the [provider canary](PROVIDER_ADAPTER_PLAN.md) for each provider.
Confirm timeout, output bounds, ownership loss, malformed or incomplete
output and challenge mismatch. Run the Windows process-tree cases in
`tests/test_probe_supervision.py` and the PostgreSQL lease cases in
Compose. Before enabling live dispatch, verify provider account usage,
effective sandbox and connector configuration, and bounded control-plane
requests.

For the subscription canary, use the offline tests in
[ADR 015](decisions/015-count-subscription-inference-at-transport.md).
Verify that a model catalog GET can open its own connection, one model
POST is admitted, and HTTP 503 produces no second POST. Check that an
unpatched binary or a missing subscription login cannot start a turn.
Check PostgreSQL refuses a second subscription claim for the same Task.
The live gate requires fresh approval, a new Task, authenticated
preflight, a 45-second deadline and no replay.

## Phase 8 gates

Create a separate Python 3.12 environment and install the hash-pinned
lock. Root pytest discovers Core's `tests/`. Invoke the Data Lab suite
explicitly in its own environment.

```powershell
py -3.12 -m venv data_lab/.venv
data_lab/.venv/Scripts/python.exe -m pip install --require-hashes --only-binary=:all: -r data_lab/requirements.lock
data_lab/.venv/Scripts/python.exe -m pip check
data_lab/.venv/Scripts/python.exe -m pytest data_lab -q
```

- Confirm the standalone CLI disables MLflow telemetry before import.
  The test removes the CI and pytest environment flags, runs the real
  CLI entry point with network calls denied, checks flags at first import,
  and confirms that MLflow has no telemetry client.
- Repeat the public dataset run twice. Compare dataset, split and lock
  SHA-256 fingerprints, holdout metrics, and model artifact SHA-256.
  Verify MLflow's Run status, metrics and artifact readback.
- From the console, create a Data Science task with its Worker stopped.
  Confirm the task waits, then run the project-scoped Worker and check one
  completed Run, the three ordered Events, visible scores, and matching
  MLflow Run ID and model checksum.
- Confirm that G1 and G2 never enter the feature set, the training split
  alone fits preprocessing, and both support categories reach the model.

See the [Data Lab guide](DATA_SCIENCE_LAB.md) for the reference values
and [ADR 017](decisions/017-data-lab-local-storage.md) for storage boundaries.

## Phase 9.1 gates

Run the [Tedoori summer-house brief](OHOUSE_SUMMER_BRIEF.md) through its
dedicated local Worker. Confirm the task waits without the Worker, a
successful run persists the assumed basis and input SHA-256, and a bad
section line produces one failed Run with an actionable error. Check
project scoping and confirm Mock and provider workers leave the task queued.
No rendering is required for this spec-only milestone.

## Later gates
Before running real providers, verify identity, authorization and approvals.
A blocking executor must supervise heartbeats independently. Real task
completion requires task-specific verification evidence, beyond process
exit status.
