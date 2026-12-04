# Local Worker gateway

The optional Compose profile starts a separate Worker v2 app on
`https://localhost:8443`. It exposes `GET /health` and
`GET /worker/v2/nodes/{node_id}/identity`. The identity probe checks a
Worker's credentials. Phase 6B also adds presence, claim, status, lease
renewal and finish under `/worker/v2`.

## Development TLS

Create a private directory outside the Git worktree. On Windows, restrict
its ACL to your account before writing key material. Use a development CA
whose certificate the test Workers can read. Put only the server's private
key and certificate in the mounted server directory as `server.key` and
`server.crt`. The leaf certificate needs a `DNS:localhost` subject
alternative name and server authentication usage. Keep the CA signing key
outside the mount. Pass the CA certificate explicitly to the identity client.

From the repository root, set the mounted directory and start the gateway:

```powershell
$env:WORKER_GATEWAY_TLS_DIR = 'C:\path\to\private\server'
docker compose --profile worker-gateway up -d --build worker-gateway
```

Use `WORKER_GATEWAY_PORT` if 8443 is occupied. Compose binds the port to
127.0.0.1. The local management API and its legacy shared-token Worker
routes are served by their existing app.

## Enroll a node and check its identity

The local operator commands run against the Compose database. Keep credential
files in an access-restricted directory and transfer only to the assigned node.
The command prints IDs and writes the secret to a newly created file.

```powershell
$prefix = @('compose','--profile','worker-gateway')
$nodeJson = docker @prefix exec -T worker-gateway python -m app.worker_admin enroll 'mock-a'
if ($LASTEXITCODE) { throw 'Enrollment failed' }
$node = ($nodeJson | ConvertFrom-Json).node_id
$inside = "/tmp/$node.credential"
$credentialJson = docker @prefix exec -T worker-gateway python -m app.worker_admin issue $node --out $inside
if ($LASTEXITCODE) { throw 'Credential issuance failed' }
$credential = ($credentialJson | ConvertFrom-Json).credential_id
$workerFile = Join-Path $privateClientDir "$node.credential"
docker @prefix cp "worker-gateway:${inside}" $workerFile
if ($LASTEXITCODE) { throw 'Copy failed' }
docker @prefix exec -T worker-gateway rm -- $inside
py -3.12 -m app.worker_identity_client --url 'https://localhost:8443' --node $node --credential-file $workerFile --ca-file $caFile
```

Set `$privateClientDir` and `$caFile` to the protected Worker directory
and CA certificate path before running the example. Enroll a second,
different node and run its probe with its own credential file to verify
isolation. Missing or invalid credentials return 401. A valid credential
used against a different node's identity returns 403.

Run `python -m app.worker_admin --help` inside the gateway container for
the operator commands. The default credential lifetime is 24 hours. To
replace an existing credential, use
`rotate <node-id> <previous-credential-id> --out <new-file>`.
The old credential stops working immediately by default. Specify
`--overlap-hours` for a temporary overlap of up to 24 hours. The same
credential can be rotated once. `revoke <credential-id>` invalidates an
individual credential, and `disable <node-id>` blocks that node at the
gateway. The database stores only credential digests. The schema is managed
by Alembic migration 0009.

## Run a distributed Mock Worker

Grant a node access to a registered project through the local operator
command. The grant assigns eligibility for the pilot's Mock capability.

```powershell
docker @prefix exec -T worker-gateway python -m app.worker_admin allow-project $node $project
$env:WORKER_QUEUE_BACKEND = 'distributed'
$env:WORKER_GATEWAY_URL = 'https://localhost:8443'
$env:WORKER_CREDENTIAL_FILE = $workerFile
$env:WORKER_CA_FILE = $caFile
py -3.12 -m app.worker
```

Start two processes in separate shells with different node credentials. On
the local management API submit a Task with `"required_capability":"mock"`
to `POST /projects/{project_id}/tasks`. Tasks created without this field
continue to use the Phase 5 local path. The distributed path uses the
shared Mock payload and status contract.

Use `GET /tasks/{task_id}/routing` on the management API to inspect the
waiting reason. `GET /workers/overview` provides a node heartbeat age,
oldest queued wait and recovered-attempt count. The gateway logs rejected
ownership and replay conflicts without task payloads or credentials.
The [ADR](decisions/009-distributed-mock-and-recovery.md) describes claim
retry and restore behavior.
