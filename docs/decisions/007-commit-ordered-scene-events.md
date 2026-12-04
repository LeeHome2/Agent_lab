# 007 — Commit-ordered scene replay

## Context

The wallpaper polls a read-only projection and can continue from a durable
cursor. PostgreSQL identity values are allocated during inserts and can be
observed out of commit order, so the existing Event IDs cannot serve as a
global replay boundary.

## Decision

Migration 0008 preserves the existing Task, Run and Event records and
assigns each Event an opaque public UUID plus a private position. A database
trigger increments a transactional singleton row before each Event insert.
Concurrent Event writers serialize on that row until commit or rollback.
Existing events occupy positions in legacy ID order, before the replay
endpoint becomes available. Current writers lock task rows before emitting
events. The recovery-and-claim path uses SKIP LOCKED for subsequent task
selection. Keep that lock order in future multi-task write paths.

The snapshot resolves visible state and its latest visible Event in one SQL
statement. Cursors contain a digest of the approved scene configuration and
the last visible event's opaque ID. The cursor carries no global sequence.
Replay advances only across visible events. Scope changes and unknown
markers return HTTP 409 and require a new snapshot. Event UUIDs let clients
deduplicate repeated pages.

Use a cursor-based HTTP pull stream for local clients. It keeps one bounded
request per polling cycle, shares the existing visibility and pause
lifecycle, and avoids keeping PostgreSQL transactions or HTTP streams open.
The wallpaper reads a single replay record as an invalidation signal and
then refreshes the entire authoritative snapshot. History consumers can
read successive pages for every visible event. The 30-second full snapshot
refresh covers out-of-band project registration. This serializes lifecycle
event writes across projects. Remote push and higher-throughput ordering
are separate design decisions if workload measurements justify them.
