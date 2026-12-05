# GCP Mock pilot

The supervised Phase 6D test uses Seoul (`asia-northeast3`), synthetic data
and an approved free trial. The project-scoped budget alert tracks pre-credit
usage at 50%, 90% and 100% of KRW 26,000. The budget is an alert and does not
stop resources. Cloud SQL compute is paused after the smoke test. Retained
database storage, backups, images and secrets can still consume credit.

## Runtime boundaries

- `agent-lab-pilot-worker` serves only the Worker app on Cloud Run. It
  requires the Invoker IAM check. The authenticated edge accepts Windows
  canary traffic over HTTPS and the existing node credential at the app.
- `agent-lab-pilot-pg` is a private-IP PostgreSQL 16 Enterprise singleton.
  Cloud Run uses Direct VPC egress; the SQL driver encrypts the connection
  and verifies the instance-specific CA. A one-off Cloud Run Job migrates
  and provisions the database. The service uses a separate limited DB role
  and runtime secrets.
- The supervised Windows canary gets an audience-bound short-lived ID
  token via IAM Credentials for a dedicated Invoker service account.
  Cloud Run receives it in `X-Serverless-Authorization`, and the Worker app
  reads the scoped node credential from `Authorization`. This verifies the
  two checks without distributing a service-account key. Unattended
  external Worker federation remains separate.

## Verification results — 2026-12-05

- Applied Alembic revision `0010_distributed_mock_queue` from a Cloud Run
  bootstrap Job to the private database. A separate verification Job
  confirmed PostgreSQL TLS, one completed Mock Task and Run, and ordered
  queued, running and completed Events.
- A Windows canary obtained a token through IAM Credentials. The test
  rejected unauthenticated calls, a missing Worker credential, a different
  node identity and the console route. Retrying a deliberately dropped
  claim response returned the same Run. Retrying completion was idempotent.
- The on-demand backup completed. The point-in-time restore used
  `2026-12-05T02:08:26Z`, just before the source Worker finish request.
  A first check expected the later completed state. Comparing the request
  timestamps established that the restored Task and Run should still be
  running. The follow-up Job verified that state, revoked the copied node
  credential, failed the abandoned Run, reset the replay epoch, and
  requeued the Task with the expected ordered Events.
- The canary used an operator-authorized short-lived IAM token. Any
  unattended Windows federation or production cutover needs its own test.

## Retained resources — 2026-12-05

Read-only project queries confirmed the following inventory. This check
did not start, change or delete any resource.

| Resource | Observed state |
| --- | --- |
| Cloud SQL | Source and restore instances both reported `STOPPED` and activation policy `NEVER`. Each retained a provisioned 10 GB disk. |
| Cloud SQL backups | Two successful backup records for the source and one for the restore. |
| Cloud Run | One Worker service reported Ready with no service- or revision-level minimum instance setting. Three pilot Jobs remained defined. |
| Artifact Registry | One Seoul Docker repository with three image packages, 12 image entries and 66,933,488 bytes reported by the repository. |
| Secret Manager | Seven pilot secrets remained. Only names were listed during the check. |
| Compute Engine | The pilot VPC and default network remained. No VM instances, forwarding rules or Cloud Routers were listed. |

The inventory records resource state. No billing totals were queried.

## Resume and pause

Confirm the CLI is configured for the approved pilot project, then resume
only the pilot instance:

```text
gcloud sql instances patch agent-lab-pilot-pg --activation-policy=ALWAYS --project=<pilot-project>
```

At the end of a supervised window, pause the instance again:

```text
gcloud sql instances patch agent-lab-pilot-pg --activation-policy=NEVER --project=<pilot-project>
```

Check the resulting policy and review the current spend and available
recovery timestamp before scheduling a restore. Follow the
[recovery runbook](RECOVERY_RUNBOOK.md) for fencing and cutover.

[Cloud Run IAM authentication](https://docs.cloud.google.com/run/docs/authenticating/service-to-service) ·
[Cloud SQL stop behavior](https://docs.cloud.google.com/sql/docs/postgres/start-stop-restart-instance) ·
[Google Cloud budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets)
