# 009 — Distributed Mock execution and restore fencing

The local pilot reserves distributed work through the optional Task
capability. Phase 6 assigns the single supported capability, Mock, through
a node's project grants. Existing tasks with no capability stay on the
legacy queue. A node lock serializes the credential recheck, one active
claim slot and claim request ID. Each route that modifies a run also
requires the authenticated node, process instance and lease token. The
original Task, Run and Event transitions remain transactional.

The Worker reads its credential from a protected file on each request.
Workers use TLS, bounded backoff and jitter, and keep a claim request ID
until receiving a definitive response. Presence records use PostgreSQL
time. A local queue reader can recover a distributed attempt past its
deadline without accepting a distributed task for execution. A separate
cloud recovery schedule will need validation before a service operates
without a polling Worker.

Restore into a separate database and hold both environments quiescent.
The restore operation revokes copied Worker credentials, clears presence,
abandons in-flight attempts, and changes the scene cursor epoch in one
transaction. It uses normal lifecycle events and the existing retry limit.
Reissue credentials after the operation, then reconnect a canary. Legacy
HTTP shared secrets live outside the database and require separate rotation
if the restored environment uses them.
