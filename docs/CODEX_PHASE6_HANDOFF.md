# Codex handoff — Phase 6 local-first operations
Base branch design/phase6-distributed-operations; Phase 5 890361d66f33aa31efda79490d8bba8210e22cdb. Preserve local changes and create separate implementation branch. Read AGENTS.md, PHASE6_DISTRIBUTED_OPERATIONS.md, RESOURCE_BUDGET_POLICY.md, PHASE6_SECURITY_GATES.md, CURRENT_STATE.md, EVENT_CONTRACT.md, VERIFICATION.md and ADR 006/007. No deployments, credentials, paid calls, external repo changes or main merge. Hardware-dependent work waits for actual availability/approval; no disk wipe.
 
| ID | Task | Depends | Acceptance |
| --- | --- | --- | --- |
| F6-00 | baseline | Phase 5 | 30 DB, 19 wallpaper, 3 package tests or exact blocker |
| F6-01 | stable identity + auth | F6-00 | additive migrations, scoped worker/observer/admin, revoke, wrong-node denial, legacy local only |
| F6-02 | capability admission + node liveness | F6-01 | atomic slot claims, offline/drain/wait reason, concurrency tests |
| F6-03 | blocking executor supervisor | F6-01 | synthetic long child >60s, independent heartbeat, cancel/expiry/kill/fencing/idempotency |
| F6-04 | security CI | F6-00 | read-only scans, pinned actions, no public sensitive findings |
| F6-05 | budget and telemetry | F6-02 | synthetic usage ledger, unknown quota, reservations, CPU/GPU/disk limits; no real provider |
| F6-06 | local mini-PC runbook + backup | F6-01, actual hardware | inventory, isolated Compose restore test, approval before cutover |
| F6-07 | two-host private integration | F6-02/03/04/05/06 | authenticated TLS, ACL, remote Mock only, both wallpaper states, reconnect and revocation |
| F6-08 | Phase 7 readiness review | F6-07 | actual evidence, approval, remaining independent verification and provider policy gates identified |
 
First implement F6-00..03 locally with synthetic fixtures, F6-04 in parallel if authorized by repo policy. Then F6-05; no speculative all-in-one rewrite. F6-06/07 hardware and network actions require explicit user approval. F6-08 is a review, not permission to run real agents. Preserve W4 pending host benchmark and final art. Document incremental migration and rollback; update CURRENT_STATE with actual tests and limitations after each commit. Do not mark Phase 6 complete on documentation alone.
