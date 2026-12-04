# PostgreSQL recovery runbook

## Local restore drill

Use a disposable QA database with synthetic records and a PostgreSQL 16
client. Stop QA writes before collecting the counts used to compare the
source and target. Put the archive in an access-restricted location because
a real archive contains task data and credentials. Use a new, empty target
with no published port. On Windows, copy the binary archive with
`docker cp`; the archive should travel as bytes.

1. Capture the source migration revision and Project, Task, Run and Event
   counts. Capture the scene event counter and a fingerprint of event UUIDs
   in replay order.
2. Use `pg_dump --format=custom --file=<archive> <source_database>` inside the
   source container. Record the SHA-256 of the copied archive and compare it
   with the archive in the isolated restore container.
3. Run `pg_restore --exit-on-error --single-transaction --no-owner
   --no-privileges --dbname=<empty_target> <archive>`. Configure runtime
   roles separately because this rehearsal omits source ownership and grants.
4. Compare the migration revision, counts, replay fingerprint and counter.
   Inside a throwaway transaction, insert a synthetic lifecycle Event and
   confirm the counter advances and matches the new replay position. Roll
   back the test write.
5. For a production-style exercise, start the API against the restored
   target with Workers disabled. Verify health, historic Task and Run
   retrieval, scoped replay and credential revocation before re-enabling
   dispatch. Record the elapsed time and gaps. Remove temporary local copies
   under the retention policy.

The Phase 6 planning drill restored the synthetic Phase 5 database into a
network-disabled PostgreSQL 16 container. Revision `0008_scene_event_order`,
2 projects, 6 Tasks, 6 Runs, 18 Events, the ordered event fingerprint and
position 18 matched. A rolled-back Event insert verified the restored
trigger. The archive was 15,681 bytes and its SHA-256 matched after transfer.
The full drill took about 2 seconds on this QA fixture. That measurement
covers the database round-trip and cannot predict the cloud recovery time.
[PostgreSQL pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) ·
[PostgreSQL pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html)

## Fence a restored Phase 6 database

With the restored database isolated and all Workers stopped, point the
operator process at that target and run the command below. Use the target
database name as confirmation. It revokes copied node credentials,
abandons active runs, and creates a fresh replay epoch in one transaction.

```text
python -m app.worker_admin prepare-restored-db --confirm-database restore_probe
```

Reissue one canary credential after reconciling node permissions and
revocations with the approved record. If the deployment also uses the
legacy shared Worker token, rotate it in its secret source. Start the
canary after verifying the fresh snapshot and the expected queue state.

In the Phase 6C local drill the custom archive checksum matched, an active
attempt survived into a network-isolated PostgreSQL 16 restore, and the
recovery command revoked the copied credentials and requeued the task.
The old credential received HTTP 401. A fresh credential still received
HTTP 409 when submitting the restored attempt's result. The previous
scene cursor also received HTTP 409 and required a fresh snapshot.

## Cloud pilot recovery

1. Disable claims and prevent the old service revision and database from
   receiving writes. Log the last known-good time and automation or operator
   that paused the pilot. Keep the old database isolated for investigation.
2. Restore the selected backup or point in time to a separate private
   Cloud SQL instance. Confirm network, role grants, schema revision, data
   and operational settings before deployment. Measure elapsed time from
   pausing dispatch and the gap from the latest verified state.
3. Keep execution fenced while validating. Revoke or rotate restored node
   credentials against the authoritative revocation records. Reconcile any
   running attempts recovered from the backup as failed and requeue eligible
   tasks atomically, with normal lifecycle events. Workers with an old
   attempt token must fail their next renewal and completion.
4. Verify health, queue contents and event replay against the restored DB.
   Require a fresh scene snapshot at cutover and exercise stale cursors.
   Re-enable one synthetic canary Worker. Compare outcomes and confirm
   that only one environment can write.
5. Open the pilot to approved Workers after the canary. If validation
   fails before cutover, keep writes paused and investigate. After cutover,
   returning to the original DB requires reconciling post-cutover writes
   rather than switching the connection string back.

Cloud backups, restore timing and cutover are pilot acceptance tests.
[Cloud SQL point-in-time recovery](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/pitr)
