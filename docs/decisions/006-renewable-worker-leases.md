# 006 — Renewable execution leases

## Context

The original worker owned a run for 30 seconds measured from its start.
An active worker could lose the run while still making progress. When
recovery retried the task, the old worker could still be doing work.

## Decision

Use PostgreSQL time and the existing task row lock to serialize renewal,
recovery, cancellation and completion. An initial lease is 30 seconds from
the run start. Each successful heartbeat before expiry grants another
30 seconds from the database clock. A new worker uses a 10-second cadence
and retries temporary heartbeat failures after one second. The polling
loop covers Mock waits. Future blocking executors need an independent
heartbeat supervisor and cooperative cancellation before they can use
this contract.

Each renewable attempt receives an opaque lease token. Renewal and finish
require matching task, run and token. Treat successful finish retries with
the same outcome as idempotent. Recovery past the deadline records failure
and requeues within the existing attempt limit. Any late renewal or finish
for the abandoned attempt is rejected. A lease fences the database write.
External side effects will require task-specific idempotency controls.

Migration 0007 adds nullable fields to preserve all existing runs. Existing
HTTP clients keep the original fixed-lease protocol by omitting
`renewable_lease` from `POST /worker/claim`; new clients opt in and receive a
`lease_token`. The authenticated `POST /worker/runs/{run_id}/heartbeat`
takes `task_id` and `lease_token`, returning `lease_expires_at`. Renewable
finish requests include the same token. Management and scene responses omit
the token. Heartbeats update the run lease without generating task lifecycle
events. The shared loopback Worker API secret remains the admission control;
stable per-worker identity and remote access controls belong to Phase 6.
Upgrade the API and apply the migration before replacing an HTTP worker.
