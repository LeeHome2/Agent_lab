# Current state — 2026-12-05

## Phase 9 — Development plan to owner review

The console registers a development plan in the configured project. A
project-scoped Windows Worker uses the operator's ChatGPT Codex sign-in and
an isolated clone. Independent offline Docker tests and the unmerged patch
are available in the console. The owner can approve the candidate or request
changes. See [development Worker setup and boundaries](DEVELOPMENT_WORKER.md).

- A real console-registered Tekken plan added a recording-directory
  write probe and two offline tests in a candidate based on `cb5da61`.
  The candidate passed seven offline tests and remained pending owner review.
- The PostgreSQL suite passed 107 tests with one skip, and Alembic reported
  no schema drift. The isolated check uses a read-only checkout and no network.
- The pilot is scoped to Tekken source and tests. Approving a review does not
  apply the patch or merge it. The original checkout stayed intact.

## Phase 9 — Tekken 8 replay Worker

The replay console job is claimed by a dedicated Windows Worker through a
project-scoped, loopback HTTP API. The operator selects a saved replay and arms
the OBS capture. A reviewed local MP4 can be uploaded privately through the
optional YouTube adapter. Receipts prevent automatic duplicate uploads when an
upload outcome is unknown. See the [setup and development handoff](TEKKEN_REPLAY_WORKER.md).

- Docker PostgreSQL tests passed (106 passed, one skipped) and the migration
  check reported no schema drift. The OBS and YouTube interactions were mocked.
- A native Windows virtual environment passed the dependency and import checks.
  The local Lab returned a successful authenticated empty-queue response and
  showed the configured Tekken project in the scene snapshot. Actual game
  capture and YouTube authorization/upload are pending.

## Phase 9 — Worker observability

The console reports active runs, queued work, known Worker presence, the
latest local CPU and Linux process RSS, and recent verified provider token
counters. The Live wallpaper reads a project-scoped summary and suspends
telemetry requests while hidden or paused. Alembic revision
`0014_worker_samples` adds a separate latest-sample table.

- Isolated Docker Compose build and startup succeeded. PostgreSQL
  `python -m pytest -q`: 100 passed, one skipped. `alembic check`: no drift.
- Wallpaper type check, 19 unit tests, and three package tests passed.
- Chrome showed the same selected-project run in the console and Live
  wallpaper. Pausing the wallpaper stopped telemetry polling. The updated
  local Ohouse stack served both views and reported a live CPU/RSS sample.
- Historical provider runs may lack counters. Collection is limited to the
  local Worker process; GPU, child processes and distributed resource
  measurements are still unavailable. Live provider requests were not run
  for this change. See [ADR 018](decisions/018-worker-observability.md).

## Phase 9.1 — Tedoori summer-house brief validation

The first project adapter is the [Tedoori summer-house brief](OHOUSE_SUMMER_BRIEF.md).
The sample contains assumed dimensions. A project-scoped local Worker
validates the porch, eave line, two seating positions, sliding-door pocket,
section line and shared camera definition, and records selected dimensions
and the input checksum in Core. [ADR 018](decisions/018-ohouse-brief-validation.md)
documents the read-only input boundary.

An isolated Compose stack passed Alembic drift and Core pytest (98 passed,
one Windows-only case skipped in Docker). A Chrome console run confirmed
queued, running and completed Events, a successful Run and its input digest.
The PostgreSQL suite also verified a failed Run with a bad section line.
This milestone stops at spec validation. Authored dimensions, Blender
blockout and booklet figures remain pending.

## Phase 8.3 — Data Lab queue and console verified locally

The console can queue the fixed UCI Student Performance experiment.
Only the project-scoped local Data Lab Worker claims those tasks. It
uses a renewable PostgreSQL lease, a 60-second child deadline and the
operator-mounted public CSV. The Worker validates the input SHA-256 and
stores MLflow run ID, scores, reference and checksums in Core.

Chrome verified console creation, a queued task with the Worker stopped,
and a completed run after starting the Worker on an isolated Compose stack.
The API recorded exactly one completed Run and queued, running, completed
Events. The MLflow Run and model checksum were read back from the persistent
Worker volume. The console showed the MLflow ID and Ridge MAE 3.463.
Alembic reported no drift. Core pytest passed 88 tests in Linux with one
Windows-only skip that passed separately. Data Lab pytest passed 16 tests.

The local Phase 8 workflow is verified. General dataset selection, remote
Data Lab execution and served artifact downloads remain outside this workflow.
See the [runbook](DATA_SCIENCE_LAB.md) and [ADR 017](decisions/017-data-lab-local-storage.md).

## Phase 8.2 — review follow-up and hash-locked verification

The local CLI now disables MLflow telemetry before its first import. A
clean-process regression strips automatic pytest and CI opt-outs and denies
socket calls. It checks both opt-out flags at the first MLflow import and
verifies that no telemetry client was initialized. A temporary copy with
the previous configuration failed this test before import. Earlier Phase
8.1 runs used an ineffective setting. Actual outbound telemetry from those
runs was not measured.

A clean Windows Python 3.12 environment installed the 58-entry lock with
`pip --require-hashes --only-binary=:all:` and passed `pip check`. The
Data Lab suite passed eight tests. The current Core source passed 87
PostgreSQL tests with one Windows-only skip, and default root discovery
collected only Core tests. Actionlint passed the Windows/Linux CI matrix.

The real public-data benchmark ran twice with socket calls denied. The
split, metrics and model artifact matched both reruns and the Phase 8.1
reference values. The local MLflow evidence includes the dependency lock
SHA-256. [ADR 017](decisions/017-data-lab-local-storage.md) defines the
storage boundary. Agent Core queue and console routing remain pending.

## Phase 8.1 — Student Performance baseline verified

The [Data Science Lab baseline](DATA_SCIENCE_LAB.md) runs locally with an
80/20 fixed holdout and preprocessing fitted on training rows only. The
public UCI Mathematics CSV produced 316 training rows and 79 held-out rows.
Two MLflow runs reproduced the same split, metrics, and model artifact.
The median and ridge MAE were 3.620 and 3.463 points, and their RMSE were
4.534 and 4.363 points. Three Phase 8 tests passed, including held-out
label isolation and MLflow artifact readback.

The benchmark is a reproducible first exercise while the longer-term
Data Lab topic remains open. Agent Core Worker and console routing for
these experiments remain pending.

## Phase 7 closeout — supervised local provider adapters

Phase 7 is complete for the approved local Codex and Claude subscription
canaries. The Codex trial reported one admitted model POST in 4.34 seconds.
The Claude trial reported one verified turn in 2.406 seconds with the retry
budget set to zero. Both persisted a completed Task, one Run and ordered
Events. [GitHub PostgreSQL integration](https://github.com/LeeHome2/Agent_lab/actions/runs/47498908960)
passed on the verified closure baseline. Unattended routing and any
additional live requests remain separately scoped. Phase 8 starts with the
reproducible UCI Student Performance baseline and local MLflow evidence.

## Phase 7E.4 — verified live Claude Pro subscription canary

The approved fresh synthetic task ran once on Windows Claude Code 2.1.336
using Claude Pro subscription authentication and Claude Haiku 4.5. The
confirmation matched and the CLI reported one turn in 2.406 seconds
under the 45-second deadline with the retry budget set to zero.
PostgreSQL persisted a completed Task, exactly one completed Run, and
the queued, running, completed Event sequence. Only sanitized evidence
was stored. See [ADR 016](decisions/016-claude-canary-output.md#verified-live-claude-pro-canary).

This verifies the local subscription canary for both providers. The
Claude run receipt reports a verified turn. The native launch did not
independently count live HTTP POSTs. Unattended provider routing remains
a separate milestone.

## Phase 7E.3 — Claude response diagnostics verified offline

The Claude subscription probe asks for a short exact confirmation with an
ephemeral nonce. The verifier distinguishes an invalid CLI envelope, an
empty or non-text body, a wrong confirmation, and an unexpected turn count.
Only the failure category is persisted. A PostgreSQL test verified a failed
Run and ordered status Events without persisting the response text.

The pinned Claude CLI passed four loopback checks in Docker with
`--network none`: exact confirmation, wrong confirmation, and HTTP 503
with zero or one retry. The two HTTP 503 checks produced one and two model
POSTs respectively. The Compose PostgreSQL pytest suite passed 87 tests
and skipped one Windows-only case, which passed separately on Windows.
No live Claude invocation occurred in this increment. The next live trial
requires new approval for one task, a 45-second deadline, and zero retries.

## Phase 7E.2 — approved live run of the tool-free Claude canary

The revised runner at commit 2596c0d passed its local Claude Pro subscription
preflight. The separately approved, fresh synthetic task made one CLI
invocation with a 45-second limit and the zero-retry setting. It returned
invalid_output in 2.438 seconds. The local API confirmed one failed Run and
the queued, running, failed Event sequence. No second invocation was made.

The verifier maps malformed or unexpected CLI envelopes and a missing or
invalid inner JSON result to the same error. The run retained only the error
code, so the source of invalid_output is undetermined. The live model POST
count was not independently observed. See [ADR 016](decisions/016-claude-canary-output.md).

## Phase 7E.1 — approved Claude subscription attempt and offline correction

The approved Claude Pro canary made one CLI attempt with a 45-second
deadline and a zero-retry setting. It returned verification_failed in
6.672 seconds. PostgreSQL recorded one failed Run and queued, running,
and failed Events. No second live invocation was made.

An offline reproduction with the official CLI showed that the original
structured-output tool can report two turns for one model POST. The revised
tool-free JSON command verified the answer and nonce in one turn and one
loopback model POST. The live attempt's raw output and HTTP request count
were not retained. See [ADR 016](decisions/016-claude-canary-output.md). A
new approved live task is needed to verify the revised command. The Compose
PostgreSQL pytest suite passed 63 tests and skipped the Windows-only case.

## Phase 7E — Claude subscription preflight

Windows Claude Code 2.1.336 reported a first-party Claude Pro login via
`claude.ai`. The project-scoped synthetic queue now accepts `--provider claude`.
Its PostgreSQL test verified one completed Run with synthetic Claude
evidence and queued, running, and completed Events. Codex remains the
default fixture. The Compose API image ran `python -m pytest -q -p no:cacheprovider`
with the updated source mounted read-only: 61 passed and 1 skipped.
The skipped Windows Job Object case passed separately on Windows.

The [Claude offline retry test](PROVIDER_ADAPTER_PLAN.md#claude-subscription-preflight)
observed one model POST for zero retries and two for one retry against
a local HTTP 503 stub. The Docker container had no external network
and used a dummy fixture key. A live Claude subscription request remains
pending confirmation that Usage credits are disabled and approval for
one synthetic request with a 45-second deadline and zero retries.

## Phase 7D.5 — verified one-shot Codex subscription canary

The approved run checked ChatGPT account authentication, a usable usage
window, and model availability from the isolated Linux Worker before
claiming a new Task. The runtime used the request-level policy from
[ADR 015](decisions/015-count-subscription-inference-at-transport.md).
The relay allowed ChatGPT and blocked the public API and login refresh
destinations during execution.

The queue-backed synthetic challenge completed in 4.34 seconds as measured
by the host launcher. The guard admitted three startup reads and one
model POST, recorded no second inference attempt and blocked two other
requests. The JSONL output and final file matched the same challenge.
PostgreSQL persisted one completed Run at attempt 1 and ordered queued,
running, and completed Events. The earlier failed Task remained failed.
The disposable Worker, temporary login and relay were removed.

This verifies the supervised Codex subscription path for one synthetic
task. Live Claude validation and unattended routing remain pending and
require separate approval.

## Phase 7D.4 — separate startup reads and model requests

The connection-limit reproduction confirmed that a catalog read can
consume the only allowed connection before a model POST. The prior
live trace contained encrypted connection counts only. The exact
identity of its first request remains unknown.

The [request-level repair](decisions/015-count-subscription-inference-at-transport.md)
separates approved read-only startup traffic from the single Responses
POST inside the pinned Codex client. The relay keeps end-to-end TLS.
The queue now claims the specified Task only, and refuses it if any Run
already exists. No database migration was needed.

- Offline Rust tests passed the method and path classification and
  sticky admission marker. The patched HTTP module's loopback
  integration test passed across separate connections.
- The full pinned Codex CLI built successfully. In an offline Docker
  mock it admitted two startup reads and one Responses POST. The model
  stub returned HTTP 503 and received no second POST.
- Four offline Python launcher tests passed. Compose health and Alembic
  checks passed. PostgreSQL pytest passed 60 tests with one
  Windows-only skip and the existing Starlette/httpx warning.
- No model was called during the repair. The approved validation
  that followed is recorded above.

## Phase 7D.3 — attempted one-shot subscription canary

The isolated Linux CLI completed device login. Its ChatGPT account,
rate-limit and model catalog reads succeeded before inference. The
effective configuration used the first-party ChatGPT Codex URL and
zero HTTP and stream retries. An unauthenticated TLS probe reached the
ChatGPT host, and a second CONNECT was blocked.

The single queue-backed run timed out within the 45-second limit. The
relay accepted one encrypted TLS connection and denied seven additional
connection attempts. It did not inspect HTTP traffic, so the first
connection's inference submission status is unknown. No Codex result
was verified and no second Worker execution was started.

The QA API confirmed one failed Task, one failed Run at attempt 1, and
the queued, running, and failed Events. The dedicated login container,
relay, networks and image were removed. The core continues to route
synthetic fixtures as before. See
[ADR 014](decisions/014-codex-subscription-preflight.md).

## Phase 7D.2 — ChatGPT subscription preflight

The operator selected ChatGPT subscription authentication for the local
Codex canary. The API-key setup stopped without issuing a key or making
a billed request. The existing Windows Codex session could read its
account and rate-limit status without inference.

- In the isolated Docker network, the approved ChatGPT service and
  authentication hosts were reachable, and the relay denied the public
  OpenAI API host. The worker had no direct egress or public DNS access.
- The pinned Linux CLI sent exactly one request to an offline stub that
  returned HTTP 503 with the named provider's retry counts set to zero.
  This was a synthetic transport check.

At this checkpoint, device login and the combined subscription route
were still pending. The existing queue ran only the bundled fixture. See
[ADR 014](decisions/014-codex-subscription-preflight.md).

## Phase 7D.1 — live Codex preflight

The [preflight decision](decisions/013-live-codex-preflight.md) records
the network and credential tests. Windows MXC allowed a connection to
the host loopback listener when its managed proxy was enabled, and
refused the strict no-loopback setting. Use the isolated Docker network
candidate for the live runner.

- The disposable Docker topology reached the unauthenticated OpenAI
  HTTPS endpoint through the relay. Another domain, direct API access,
  a listener on another bridge, and public DNS resolution were blocked.
- An empty Windows Codex test profile reported logged out. A synthetic
  API key supplied over stdin enabled local API-key status in that
  profile. The test used no personal login and kept the full key out
  of displayed output.
- The official Linux Codex CLI sent one Responses request with a synthetic
  key to an offline stub. It stopped on the stub's 401, with no key file
  or full key in CLI output. The live CLI through the provider relay
  remains unverified.
- The focused Windows provider and process supervision tests passed
  21 cases. No new Core runtime or schema changes were needed.

At this checkpoint, the API credential and billing decision was still
pending. The operator subsequently selected subscription authentication.

## Phase 7D — local queue with a synthetic Codex fixture

The project-scoped one-shot Worker claims only `provider_probe` tasks.
The existing Mock Workers continue to claim their own routes. The
PostgreSQL smoke verified a completed Task, one Run with synthetic
evidence, and queued, running, and completed Events. Alembic revision
0011 widens the existing capability check. See
[ADR 012](decisions/012-local-synthetic-provider-queue.md) and the
[local smoke commands](PROVIDER_ADAPTER_PLAN.md#phase-7d-local-queue-smoke).

- The isolated Compose build, `/health`, and `alembic check` passed.
  The API was published on loopback and PostgreSQL had no published port.
- PostgreSQL pytest passed 58 tests with one Windows-only skip and an
  existing Starlette/httpx deprecation warning. The focused Windows run
  passed 21 tests, including the Job Object assignment failure case.
- The separate Windows MXC check confirmed workspace write access while
  blocking reads and writes to a sibling sentinel, access to the test
  loopback listener, and inheritance of a synthetic parent marker.
  The unrestricted control verified that those test resources were reachable.

Next gate: verify network and credential scope in the intended live
launch configuration, then obtain approval for one supervised
queue-backed Codex request. The Windows check used an offline profile
and synthetic values. Current queue execution uses the bundled fixture
and has no provider credentials or live dispatch code.

## Phase 7C — process tree and lease supervision

The synthetic launcher now waits for containment before starting. Windows
uses a kill-on-close Job Object and Linux uses a dedicated process group.
The separate queue supervisor renews and checks cancellation while the
probe is blocked. Loss of ownership stops the subprocess tree and
prevents the probe from publishing a late result. See [ADR 011](decisions/011-process-tree-and-lease-supervision.md).

- Windows Python ran 21 focused tests. The process-tree cases verified
  descendant cleanup after normal parent exit and after ownership loss.
  Job assignment failure left the launcher unreleased.
- Isolated Compose build, `/health` and `alembic check` passed. The
  PostgreSQL suite passed 57 tests with one Windows-specific case skipped
  in Linux and checked separately on Windows.
- A synthetic process finished after its original lease deadline when
  renewals succeeded, despite a temporary outage. A persistent outage
  stopped the process, blocked the late result, and allowed normal
  recovery. A real API cancellation stopped the descendant and preserved
  the cancelled Run.

Real provider dispatch stays gated on process sandbox, credential scope,
and bounded remote control calls. The verified code uses synthetic
processes and keeps the existing queue routes.

## Phase 7B — supervised Codex output verification

One explicitly approved Codex CLI invocation used the existing local
ChatGPT login, a disposable synthetic Git repository, read-only mode and
a 45-second deadline. The request produced one observed completed turn
and exit code zero. The Lab verifier returned `invalid_output` and did
not accept the result. The receipt retained only allowlisted event kinds
and the diagnostic code. The original output was discarded, so the
specific mismatch cannot be reconstructed.

The separately approved diagnostic invocation ran once under the same
read-only limits. Its temporary final response file and JSONL assistant
message matched the same synthetic challenge. The receipt recorded one
completed turn, no tool activity and one completed `error` item before
`turn.started`. The previous parser rejected that sequence. Codex can
emit startup warnings in this form. The parser now counts the pre-turn
warning without storing its text. In-turn errors, fatal errors and
unexpected activity still fail. A local regression replayed the same
event shape with synthetic values. The original provider text was
discarded with the test workspace.

The supervised output check succeeded. In the isolated local Compose
stack, `alembic check` and all 51 pytest tests passed. Phase 7C records
subsequent synthetic containment and lease-supervision evidence.

## Phase 7A — local CLI provider canary

The [provider plan](PROVIDER_ADAPTER_PLAN.md) records the installed Windows
CLI versions, local login state and live-canary approval boundary. The
local synthetic probe checks Codex JSONL and Claude structured output
without making provider requests or sending output to the Core. No queue
routing or database schema changes were required.

Both Windows PowerShell probes succeeded. In an isolated Compose stack,
the build, health check and `alembic check` passed. All 46 pytest tests
passed, including missing terminal output, wrong challenge, malformed
JSON, oversized output, nonzero exit, timeout and ownership loss.

The Phase 7A setup checked local login status only. Account usage limits,
OS-level containment and independent lease supervision still need
verification before enabling dispatch.

## Phase 6D — supervised Seoul GCP pilot

The approved free-trial project has a KRW 26,000 pre-credit budget alert,
a private Seoul PostgreSQL 16 instance and a Cloud Run Worker gateway.
The pilot used synthetic data and a short-lived, audience-bound token for
a dedicated IAM Invoker service account. The app also verified the node
credential. The service database role and migration database role are
separate.

Verified from Windows that anonymous requests were denied, a credential
could not access a different node, a lost claim response replayed the
same run, and the Mock Worker completed idempotently. A separate Cloud
Run verification Job read one Task, one completed Run and three ordered
Events over encrypted PostgreSQL with the instance CA verified.

An on-demand backup succeeded. A separate private SQL PITR restored the
pre-completion running attempt. The restore Job revoked the copied node
credential, reset the replay epoch, failed the abandoned Run and requeued
the Task. Unattended external identity federation remains separate.

See the [GCP pilot operations](GCP_MOCK_PILOT.md) and
[recovery runbook](RECOVERY_RUNBOOK.md).

## Phase 6 — distributed Worker local pilot

The [implementation plan](DISTRIBUTED_WORKER_PLAN.md) and
[ADR 008](decisions/008-distributed-worker-boundary.md) specify node identity,
authenticated TLS, offline routing and the cloud approval gate.

### 6A — local Worker gateway

The opt-in [Worker gateway](WORKER_GATEWAY.md) has a loopback HTTPS endpoint,
Worker-only ASGI app, node credential lifecycle, and a Windows identity probe.
Migration 0009 adds two registry tables without changing Task, Run or Event.
The existing Compose profile and Worker execution path remain compatible.

- In an isolated Compose project, upgraded from 0008 to 0009. Compose config,
  `alembic check` and all 31 PostgreSQL integration tests passed.
- Verified two independent Windows Python 3.12 processes against the running
  TLS gateway. The tests rejected an untrusted hostname, absent credentials,
  a different node's credential, revoked credentials and a disabled node.
  Valid credentials stayed scoped to the gateway. The integration test
  also covered credential expiry and bounded rotation overlap.
- Phase 6A admits and identifies nodes. Distributed work uses the separate
  6B claim and ownership protocol.

The [recovery runbook](RECOVERY_RUNBOOK.md) records a local PostgreSQL 16
dump and restore from Phase 5 QA data. The archive checksum, revision, data
counts, ordered event fingerprint, and restored event trigger passed.
Compose configuration, API health, `alembic check`, and all 30
PostgreSQL integration tests passed again on the Phase 5 baseline.
### 6B and 6C — local execution and recovery

- Two Windows Mock Workers connected over verified localhost TLS. One
  completed a Task and one failed as requested. Each produced exactly one
  Run and the expected lifecycle Events. The legacy Worker could not claim
  the distributed Tasks while both assigned Workers were offline.
- The final isolated Compose build and 0009 to 0010 upgrade passed
  `alembic check` and all 34 PostgreSQL tests. Wallpaper type checking and
  all 19 unit tests passed. The public legacy status contract stays intact.
- The 6C restore used a network-isolated PostgreSQL 16 database. The command
  verified the target, revoked copied Worker credentials, fenced a restored
  active Run and requeued its Task. The copied credential, stale lease under
  a fresh credential and old scene cursor were rejected. See
  [recovery runbook](RECOVERY_RUNBOOK.md).
- The [local Worker gateway](WORKER_GATEWAY.md) and its companion management
  endpoints report heartbeat age, queue wait, and recoveries. Versioned
  lifecycle events remain available after cutover.

Step 6D uses the separately approved, supervised Seoul free-trial pilot.

## Phase 5 / W5 — Core state, event replay and renewable leases

Phase 5 local gates verified on `phase5/core-scene-rest`. Both wallpaper packages can opt in
to the same authoritative [Core snapshot](SCENE_SNAPSHOT.md) through the
local API origin. The gallery art and right mock remain their packaged
defaults. Project slots use an explicit display allowlist and need no
database migration. The renderer-neutral adapter owns polling, stale and
disconnected states, pause, and reconnect.

| Check | Result |
| --- | --- |
| Pre-change baseline | Isolated Compose build and health checks, PostgreSQL integration tests (22 passed), and `alembic check` passed. |
| With snapshot | Isolated Compose build and health checks, PostgreSQL integration tests (24 passed), and `alembic check` passed. |
| Wallpaper | Final typecheck, 19 unit tests, production build and three independent package checks passed. The existing Vite live bundle warning remains. |
| Chrome smoke | Both production packages used the same PostgreSQL-backed API in a loopback browser session. One Mock task drove idle, working and completed UI states. The existing task history recorded queued, running and completed. Both views requested the replay endpoint. Browser offline/online produced stale, disconnected and restored completed states in both views. Default gallery art and right Mock mode also loaded. |
| Worker lease | [ADR 006](decisions/006-renewable-worker-leases.md) and migration 0007 add renewable leases and an attempt-specific token. Isolated Compose upgrade and health checks, `alembic check` and PostgreSQL integration tests (27 passed) verified heartbeat retry, expiry fencing, and legacy worker compatibility. |
| Core event replay | [ADR 007](decisions/007-commit-ordered-scene-events.md) and migration 0008 add scoped cursors, typed lifecycle events and commit-ordered replay. The final isolated Compose build, health checks and `alembic check` passed. The PostgreSQL suite (30 passed) includes reversed legacy ID allocation, an uncommitted writer, pagination, and allowlist changes. |
| Native live mode | Wallpaper Engine 2.8.52 loaded both loopback views in separate temporary pop-outs. The gallery showed active/completed without a WebGL canvas. The 3D scene showed working/completed with a canvas. A read-only loopback diagnostic proxy simulated unavailability. Each view changed from stale to disconnected, then restored the authoritative outcome of a task that finished during the interruption. The temporary pop-outs were closed and the desktop profile was left in place. |
| Follow-up | W4 split-monitor resource benchmarks, simultaneous native live placement and final artwork remain separate. Phase 6 requires an approved distributed plan. Blocking executors still need heartbeat supervision and real task verification. |

## Dual-monitor wallpaper — 2026-12-04

Implementation on `feature/dual-monitor-gallery` at `d358da682fdd2a10a95bf107397cbc055c9fa9b4`, based on the approved design commit `e0d7be9`. W0–W3 are complete. W4 has desktop layout and render evidence, with native pause/restart and the controlled resource benchmark still open.

| Check | Result |
| --- | --- |
| W0 baseline | `npm ci --no-audit --no-fund`, `npm run typecheck`, `npm test` (10 tests) and the original production build passed. |
| W1/W2 implementation | The left default is one original five-installation SVG placeholder. Optional Mock status uses explicit project mappings, labels unmapped labs Unknown, and stops the subscription while paused or hidden. The right keeps the three agents and four rooms, offers read-only agent detail, and requests animation at up to 15 FPS or the lower host setting. The shared host adapter retains its Phase 4 cap and callbacks. Both builds are independent. |
| W1/W2 final tests | Typecheck, 15 unit tests, production build and three package tests passed. Windows Chrome SwiftShader loaded both packages at a nested loopback path with external requests blocked. Confirmed 1920×1080, 2560×1440 and 1680×1050 gallery layout, an art-only mode with no intervals, animation frames or WebGL requests, a missing-image fallback, Mock pause/resume, agent selection and the right host FPS and manual-pause behavior. The gallery pack was 28,360 bytes and contained no Three entry bundle. Vite's existing live bundle-size warning remains. |
| W3 authoring | Added the [Blender guide](GALLERY_ASSET_GUIDE.md) and manifest example. Blender 4.4.3 rendered one original Core / Meta installation at 1280×720, using Cycles CPU and 16 samples. The study and Blender master are held locally for review. The runtime gallery still uses the original placeholder. |
| W4 Windows desktop | On Wallpaper Engine 2.8.52, installed separate local test copies on two 2560×1440 displays. The left loaded its local art with zero WebGL clears observed. The right reported three labels and about 15 clears per second during active playback. The native right renderer received a pause callback and recorded zero clears on its first paused launch. Maximizing/restoring the test window did not reproduce a full pause/resume cycle for the split layout. Temporary instrumentation was removed and the prior desktop profile restored. |
| Pending | Retest monitor-specific native automatic pause and resume on the split layout. Run the controlled resource comparison against static, prior span, and right-only cases. Measure CPU, GPU utilization, dedicated/shared VRAM and RAM rather than inferring savings from frame counts. Final gallery art remains subject to review. |
| W5 / backend | Both packages now share the read-only Core REST contract. See the Phase 5 update above. |

## Phase 4 — Wallpaper Engine compatibility

Completed on the Windows desktop on `phase4/wallpaper-engine`. [ADR 004](decisions/004-wallpaper-engine-playback.md) records the host adapter and the decision to reuse the portable Vite build.

| Check | Result |
| --- | --- |
| Type check, unit tests and build | `npm run typecheck`, `npm test` and `npm run build` passed. Ten unit tests include host settings delivered before subscription, subscriber cleanup and FPS validation. The existing bundle size warning remains. |
| Native import and relative assets | Imported the production HTML into Wallpaper Engine 2.8.52 on Windows. Its copy of the HTML, CSS and JS matched the build by hash. The imported scene showed all four rooms, three agents and changing mock states. |
| Native resolutions and GPU | The 1149×994 editor preview and named 1280×720 and 1600×900 test windows rendered on an NVIDIA RTX 3070 Ti using ANGLE/D3D11. A temporary probe counted roughly 20 WebGL color clears per second at the editor's 60 FPS host setting and roughly 15 per second at the pop-outs' 15 FPS host setting. These are short render counts rather than GPU utilization or long-running metrics. The test windows ran successfully one at a time across two 2560×1440 displays. |
| Native pause and resume | In the 1600×900 pop-out, the on-screen Pause held the scene and mock activity with zero WebGL color clears per second. Resume restored roughly 15 clears per second. The engine-wide pause command produced no observable callback or freeze in the pop-out. See the desktop follow-up below for application-rule testing. |
| Browser callbacks and responsive layout | Windows Chrome with SwiftShader, using the production output over loopback. Calling the documented host callbacks produced 28 WebGL color clears in 1.5 seconds at the 20 FPS cap, 12 at 8 FPS and zero during host pause. Host resume respected a manual pause. Four viewport sizes passed without clipped labels or horizontal overflow (1024×768, 1920×1080, 2560×1080 and 2560×1440). Requests stayed local. |
| Simultaneous displays | Opening two native test windows left one black. The same build rendered on each display in isolation. See the desktop follow-up below for per-monitor, duplicate and span results. The temporary probe was removed from the imported project. |
| Backend | `docker compose config --quiet` passed. Docker Desktop's Linux engine pipe was unavailable, so the existing Compose and PostgreSQL integration suite could not be rerun. The backend, Alembic migrations, Compose and backend tests match the Phase 3 baseline. The last verified backend run is recorded under Phase 2 below. |

### Windows desktop follow-up — 2026-12-04

- Verified Wallpaper Engine 2.8.52 on two 2560×1440 displays with the same production assets used for the editor and pop-out tests. Span mode rendered a 5120×1440 viewport at roughly 15 WebGL color clears per second. Duplicate mode produced two active 2560×1440 renderers. Both display slots were then assigned the wallpaper in per-display mode, with two renderers reporting independently.
- With the existing rule to pause each monitor when another app is maximized, maximizing a local Chrome test window generated a native `setPaused(true)` callback. Restoring the window after approximately 12 seconds generated `setPaused(false)`. The affected renderer recorded zero additional WebGL color clears and held its mock states over that interval. It resumed at about 15 clears per second, while the other renderer had continued to update. The engine-wide pause/play commands also delivered native callbacks to the active renderer.
- The earlier one-black-window result was observed in the simultaneous pop-out test. The desktop run checked active renderers, layout mode and playback behavior through the host UI and temporary loopback instrumentation. It did not diagnose the pop-out behavior or profile resource use across other hardware or mixed HDR configurations.
- Restored the original desktop profile after testing. The imported HTML was restored and verified against the production build by hash. Re-ran type checking, all 10 unit tests, the production build and Compose configuration. Docker Desktop's Linux engine was unavailable for a fresh integration test run.

**Next** is the local Phase 6 Worker-only API and node credential lifecycle. A supervised heartbeat loop for blocking executors is required before connecting real long-running workers.

## Phase 3 — Character states and animations

Completed and verified on Windows on `phase3/character-animation`. Implementation commit `325a1fa16c22b711c138d88438c24c285450582f`.

Idle, working, completed and failed use distinct poses and glyphs. Completion and failure motions play once, then settle. State changes blend from the previous pose over 350 ms. Pause and hidden-page handling freeze the current pose and stop the simulation and render intervals. Reduced motion preserves discrete state changes with static poses. [ADR 003](decisions/003-wallpaper-character-motion.md) records the decision.

| Check | Result |
| --- | --- |
| `npm run typecheck` and `npm test` | Passed. Eight unit tests cover mock playback, state signatures, deterministic blends, terminal poses, pause and reduced motion. |
| `npm run build` and `npm run preview -- --port 5173 --strictPort` | Build and local serving passed. The existing Vite chunk-size warning remains. |
| Chrome WebGL2 on Windows with SwiftShader | Verified distinct moving frames, completion and failure glyphs, an unchanged paused frame, reduced motion, hidden-page timer cleanup, local asset requests, and 1440×900 plus 390×844 layouts. Observed 28 frame clears over 1.44 s while active and zero over 0.70 s while paused. |
| Backend compatibility | Git comparison with the Phase 2 base shows the API, DB migrations, backend tests and Compose files are unchanged. Phase 1's 22-test run is recorded below. |

The Phase 3 browser result used software WebGL. See Phase 4 above for native host results.



## Phase 2 — Wallpaper Foundation

Completed and verified on Windows on `phase2/wallpaper-foundation`, based on `b681bbc`. Implementation commit `48e1d0d65afe85e598c08a4f83f8240d10ae9863`.

- `wallpaper/` contains the independent React, TypeScript, Vite and React Three Fiber application. Its fixed orthographic scene has four primitive-built zones and three labeled agents.
- The mock adapter provides deterministic, versioned snapshots. Pause and hidden-page handling stop both timers. Reduced motion disables the animation timer and preserves discrete simulated activity updates.
- Production assets use relative URLs. The wallpaper reads its local fixtures and the existing management console retains the backend management surface.
- [Wallpaper commands](../wallpaper/README.md) and [ADR 002](decisions/002-wallpaper-mock-adapter.md) describe the adapter, scheduler and projected DOM labels.

### Verification

| Scope | Command or check | Result |
| --- | --- | --- |
| Phase 1 baseline | `docker compose config --quiet` and `docker compose up -d --build --wait --wait-timeout 90` in a temporary project with an isolated volume and loopback port | Database and API healthy, migration exited 0, Worker running, `/health` and `/console/` responded |
| Phase 1 compatibility | `docker compose exec -T api alembic check` and `docker compose exec -T api python -m pytest -q` on the isolated stack | No migration drift. 22 tests passed with the existing Starlette test-client warning. Application, migrations, backend tests and Compose checked against the base ref |
| Wallpaper setup | `npm ci --no-audit --no-fund` and `npm run typecheck` | Passed using Node.js 22.19.0 |
| Adapter | `npm test` | 3 passed for deterministic fixture progression, timer sharing and teardown, resume, and stale/offline presentation |
| Wallpaper build | `npm run build` | Passed. The JavaScript bundle is about 1,126 kB minified and 308 kB gzip. Vite reports its chunk size warning |
| Browser | `npm run dev -- --port 5173 --strictPort` and an isolated static HTTP server serving `dist/` at a nested path | Chrome WebGL2 with SwiftShader. Dev at 1280×720 and static at 1440×900, 1920×1080 and 390×844. Four room labels, three agents, pause/resume, reduced motion, visibility-event timer cleanup, local asset requests and scene bounds verified |

### Limitations and next step

The Chrome run used software WebGL and exercised page visibility through the browser event path. Actual GPU performance and Wallpaper Engine import, pause and multi-display behavior are Phase 4 checks. React Three Fiber reports a Three.js Clock deprecation warning. The account connections, common event transport and renewable lease remain future milestones.

Next is Phase 3 character states and animations. Extend visual transitions for the deterministic mock scene, retain reduced-motion behavior and measure the animation cost before the Wallpaper Engine phase. See the [v3.2 roadmap](ROADMAP.md).

## Phase 1 initial static review

Reviewed baseline main commit `ac19950bdf3ba5e70509e2ab4bc9b6ac1cb07989` (Implement Agent Living Lab Phase 1). This is a static repository review, not a local runtime verification.

## Present in code
- FastAPI routes for projects, task creation/list/summary/search/export, cancel, retry, run/event history and health; static /console/ polls every 3 seconds.
- PostgreSQL 16 + Compose + six Alembic migrations; loopback API and internal DB.
- Project, Task, Run, Event models; atomic transitions, SKIP LOCKED claims, unique task/attempt, bounded retries, cancellation and late-result rejection.
- Mock Worker supports delay up to 5 seconds and intentional failure. Queue protocol supports direct PostgreSQL and token-protected HTTP Pull (claim/cancellation/finish).
- Integration tests in tests/test_workflow.py use temporary PostgreSQL schemas, including concurrency, rollback, recovery, HTTP and cancellation scenarios. Test execution is NOT independently verified.
- Existing README documents Windows commands. Preserve existing working features.

## Gaps / risks
- No wallpaper frontend, WebSocket/SSE, global snapshot or versioned activity events yet. Current events contain status, task/run IDs and creation time only.
- Fixed 30-second lease measured from started_at; no renewal/heartbeat, no stable node registry. Not suitable for long real tasks.
- Shared worker token and local development DB password; no production auth/TLS. No independent verification/inbox/session models yet. GitHub Actions workflow not present in reviewed tree.
- Public repository: never store secrets, private datasets or full prompts/transcripts. Do not expose local API to network.

### Next at the initial review
Phase 2 Wallpaper Foundation. Run existing baseline tests if Docker is available; implement mock-only standalone UI, record npm build/typecheck/tests and manual observations. Do not label Phase 1 runtime verified without actual evidence. No backend rewrite, GCP deployment, real AI or other project integration.

After each milestone append date, commit/ref, actual test results, unresolved issues and next task.
