# Phase 6 distributed Worker plan

This plan starts from the Phase 5 HTTP Pull Worker, renewable run leases and
commit-ordered Core events. The first deliverable is a local two-node Mock
pilot on the existing Windows machine. Cloud deployment is a separate
approval gate. [ADR 008](decisions/008-distributed-worker-boundary.md)
describes the boundary between the Worker service and the local UI.

## Topology

```mermaid
flowchart LR
  Worker["Windows Mock Workers"] -->|"Outbound HTTPS, node and lease credentials"| Edge["Worker-only TLS endpoint"]
  Edge --> API["Worker v2 API"]
  API -->|"Private network in cloud pilot"| DB[("PostgreSQL 16")]
  Local["Local Compose console and wallpaper"] --> LocalDB[("Local PostgreSQL 16")]
```

The pilot uses synthetic projects in the cloud and keeps the existing local
database separate. Future synchronization of the management and wallpaper
views needs a dedicated authenticated read path and a chosen source of
truth before the two environments share any project data.

## Identity and protocol

| Concern | Initial design |
| --- | --- |
| Stable identity | Operator enrolls a WorkerNode UUID. Hostname and process ID are diagnostic labels. A startup instance UUID identifies a process and is carried through retries. |
| Credential | An operator issues a high-entropy secret scoped to one enabled node. The server stores a credential ID, a secret digest, expiry and revocation metadata. Rotation supports a bounded overlap. TLS verification stays enabled. The node loads the secret from a user-restricted file or OS credential store. |
| Cloud admission | Restrict Cloud Run invoker IAM to the pilot identities. Supply a short-lived audience-bound ID token in `X-Serverless-Authorization`. The app validates the node credential from `Authorization` on every Worker v2 request. Separate pilot workload identities and test revocation at both layers. |
| Node presence | An authenticated presence report updates the last-seen time using the database clock. Node presence also refreshes on a valid claim or heartbeat. A proposed 45-second offline threshold with a 15-second presence cadence is observable without writing task lifecycle events. |
| Claim | The server selects work from registered capabilities and project allowlists. The client supplies a request UUID for idempotent transport retries. A repeated claim from the same node and instance returns its same active attempt while that lease is current. The first pilot admits one active attempt per node. |
| Renewal and finish | Use the current task, run and lease token checks with an additional authenticated node and worker instance check. Give each retry a new attempt and token. Credential rotation can preserve the same node assignment. Disable or revoke a node to block new operations and let its existing lease expire for recovery. |
| Legacy compatibility | Keep the local shared-token routes and PostgreSQL adapter as they are. Worker v2 uses separate routes. Add node ownership and routing requirements through Alembic as optional fields so existing histories and Tasks remain valid. |

For the local pilot, use a development CA trusted explicitly by the Workers
and exercise certificate verification. The HTTPS client reads the operator-rotated credential from its configured
secret source and supports an optional provider for cloud ID tokens. Never put credentials in URLs, results, event payloads or logs.
The Worker-only app exposes no console, scene feed, management routes or
public OpenAPI. Restrict the runtime database role to required operations and
apply migrations with a separate role.

## Scheduling and outages

- Start with a single capability, `mock`, and one explicit project
  allowlist per node. An administrator controls capabilities. A task without
  distributed routing requirements stays eligible for the existing local
  queue. A distributed task enters the same public `queued` state and stays
  reserved for eligible registered nodes.
- Claim eligibility filters enabled nodes, project assignment, required
  capability and a free slot before choosing work. Acquire node locks before
  task locks for v2 requests and coordinate revocation on the same node lock.
  Reuse the current Task/Run/Event transaction. Expired attempts become
  recoverable even when their node never reconnects. Exercise
  simultaneous claims and retries against PostgreSQL.
- If no eligible Worker is online, keep the Task queued. Surface a
  read-only waiting reason separately from Task status. There is no automatic
  fallback to paid compute. On an unavailable API, use bounded backoff and
  jitter for polling. Apply idle backoff before the cloud pilot to avoid
  frequent billable empty claims.
- Keep node presence and run leases independent. A current attempt uses the
  Phase 5 lease cadence. Use a separate supervisor before introducing a
  blocking executor. The process must stop accepting work on shutdown, stop
  or cancel in-flight work after ownership is lost, and tolerate 409 without
  publishing a stale result. External side effects need their own
  idempotency or approval before enabling those executors.
- A lost claim response is retried with its original request UUID. A new
  process cannot reuse an interrupted process's ownership. A lost finish
  response can be retried with the same outcome under the existing
  idempotency rule.

## Local implementation order and evidence

| Step | Scope | Acceptance |
| --- | --- | --- |
| 6A | [Worker-only ASGI entry, node registry, credential lifecycle and TLS harness](WORKER_GATEWAY.md) | Verified with two Mock identity processes on Windows. Missing, expired, revoked and wrong-node credentials are denied. Routes are isolated. |
| 6B | [Presence, capability routing, claim idempotency and node ownership](decisions/009-distributed-mock-and-recovery.md) | Two Windows Mock nodes ran real queue attempts through HTTPS. PostgreSQL tests covered duplicate request replay, project eligibility, offline waiting, and ownership fencing. |
| 6C | [Recoverability and operational metrics](RECOVERY_RUNBOOK.md) | A separate PostgreSQL restore verified revocation, lease invalidation, fresh scene cursors, and requeueing. Management exposes heartbeat age, queue wait and recoveries. The gateway logs claim conflicts. |
| 6D | Approved cloud pilot | TLS, IAM and Windows token acquisition pass. No public DB interface. Restore to a fresh Cloud SQL instance and verify an operational budget before admitting Workers. |

## Backup, recovery and cost

The proposed pilot targets a recovery point within **15 minutes** and a
recovery time within **2 hours**. Record observed timings and approve them
before treating these as service targets. Enable automated backups and
point-in-time recovery explicitly. Take an on-demand backup before schema
changes. Restore into a separate instance, verify it, and cut over only
after halting claims on both sides. The [recovery runbook](RECOVERY_RUNBOOK.md)
covers the local exercise and the cloud procedure.
[Cloud SQL PITR configuration](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/configure-pitr)

Before any cloud resource is created, approve the GCP project and billing
account, region, identity provider and monthly spend ceiling. Compare the
always-on Cloud SQL baseline, storage and backups, Cloud Run requests,
artifact storage, logging and network charges using the proposed region.
Set budget alerts and name someone who can stop the pilot. Start with
request-based Cloud Run billing, zero minimum instances and a small maximum.
Cloud Run service caps may apply if eligible. Track Cloud SQL and other
uncovered charges separately. The pilot stops dispatch on an over-budget
signal. Confirm costs from the project billing data after stopping the
pilot. [Google Cloud spend cap scope](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps)
