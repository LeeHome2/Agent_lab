# 008 — Distributed Worker boundary

The local Worker gateway and credential lifecycle are implemented in [Phase 6A](../WORKER_GATEWAY.md). The cloud pilot topology is proposed.

## Context

The local HTTP Worker API admits all callers with one shared bearer token.
A claim carries a caller-supplied worker label. The run token introduced in
Phase 5 fences individual attempts. The local API also serves management and
wallpaper. Those roles need distinct access when a Worker connects remotely.

## Decision

Keep the existing Compose deployment and route contracts for local users.
Add an opt-in Worker v2 API. The local harness will run this API over
loopback TLS with the same application-level checks as the proposed pilot.
Each registered node receives a scoped application credential. Every claim
derives its owner from that credential. A run mutation requires the same
authenticated node, the run token, and a current lease.

The proposed cloud edge is a dedicated Cloud Run service with IAM invoker
authentication and a Worker-only ASGI app. Only Worker v2 routes and a
minimal health view are mounted in that app. Windows nodes dial outbound
over HTTPS. A supported identity provider and Workload Identity Federation
supply short-lived Cloud Run ID tokens. Cloud Run checks
`X-Serverless-Authorization`; the Worker API uses `Authorization` for its
node credential. Keep the management surface and wallpaper routes on their
own trust boundary. Workers have no inbound listeners or direct DB access.
[Cloud Run service authentication](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)

Cloud SQL PostgreSQL 16 is the proposed pilot source of truth. Run it with
private IP only and use Direct VPC egress with a private-IP Cloud SQL
connector for authenticated, encrypted DB connections. Use separate roles
for application runtime and migrations. A pilot uses a single database
writer environment and an explicit synthetic-data approval. The [pilot
plan](../DISTRIBUTED_WORKER_PLAN.md) gives the rollout gates.
[Cloud Run to Cloud SQL](https://docs.cloud.google.com/sql/docs/postgres/connect-run)

## Consequences

The separation protects console and wallpaper routes independently of the
node credential. Node identity can be revoked without reissuing credentials
to every node. The cloud pilot needs an approved external identity provider,
billing project, region, and budget. Validate token acquisition on Windows
before creating persistent cloud resources. A node without federation
remains in the local pilot until an identity provider is approved.
