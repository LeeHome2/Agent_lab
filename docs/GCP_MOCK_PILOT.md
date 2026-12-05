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
