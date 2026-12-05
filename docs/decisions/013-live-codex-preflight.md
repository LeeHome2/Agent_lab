# ADR 013 — Live Codex network and credential preflight

## Native Windows finding

On Codex CLI 0.173.0-alpha.4.1, an MXC test set
`features.network_proxy=true`, enabled profile networking, and allowed
`api.openai.com` only. With `allow_local_binding=false`, MXC refused to
start. With the default setting, unauthenticated HTTPS to
`api.openai.com/v1/models` returned 401, the other HTTPS tunnel returned
403, and a direct connection to the API IP failed. The process could
still connect to a test listener on the Windows host's loopback. Keep the
verified offline MXC mode for fixtures. The provider runner requires a
network boundary around the CLI process itself, including its service
requests. [Codex permissions](https://learn.chatgpt.com/docs/permissions) ·
[MXC networking limits](https://github.com/openai/codex/blob/main/codex-rs/mxc-sandbox/README.md)

## Local Docker candidate

On Docker Desktop's Linux engine, a disposable worker used a bridge
created with `--internal` and IPv4 gateway mode `isolated`. It had no
default route, no working public DNS resolution, no port published, and
no host mounts. A test relay used that private bridge and a separate
outbound bridge. It listened on the private address and accepted only a
TLS CONNECT tunnel to `api.openai.com:443`.

| Test from the worker | Observed |
| --- | --- |
| Unauthenticated HTTPS GET to the provider through the relay | 401 from OpenAI |
| HTTPS to a second domain through the relay | 403 from the relay |
| Direct TCP to the API IP | Blocked |
| Direct TCP to an active listener on the separate bridge | Blocked, with a successful control from that bridge |
| Public DNS resolution and an IPv4 default route | Absent |

The relay, networks and test containers were removed. Keep the eventual
CLI container off the Compose DB and control networks. Keep queue
ownership and lease checks in the supervisor, with no DB credentials
or Docker socket in the CLI container. [Docker isolated bridge mode](https://docs.docker.com/engine/network/port-publishing/#gateway-modes)

## Credential scope

On Windows, an empty temporary `CODEX_HOME` reported logged out. The
installed CLI recognized a synthetic key after `login --with-api-key`
read it from stdin and saved it in the disposable test home. The stored
credential was the synthetic API key alone. The full value stayed out
of CLI output and the temporary directory was removed. This was a local
storage check. `login status` did not accept an environment-only
`OPENAI_API_KEY` in this test.

Use a dedicated OpenAI Platform project and a restricted API key for
the proposed one-shot runner. Start with Responses write access. Add
endpoint permissions only if required by the pinned launch path and
approved. Supply `AGENT_LAB_PROVIDER_KEY` to the approved Codex process only,
through the named provider's `env_key`, with an ephemeral `CODEX_HOME`.
Keep the key out of the container
configuration, task payload, queue worker environment, logs and Git.
The CLI should receive it for that invocation from the operator's
approved local secret source. API-key authentication uses API billing.
[Codex automation authentication](https://learn.chatgpt.com/docs/non-interactive-mode) ·
[OpenAI project key permissions](https://help.openai.com/en/articles/9186755-managing-your-work-in-the-api-platform-with-projects)

## Official CLI transport check

The official npm Linux x86-64 archive for CLI 0.173.0-alpha.4.1 matched
the registry SHA-512 digest. A read-only, non-root Docker container
with `--network none` ran the CLI against a fake HTTP server on its own
loopback. A named Responses provider used the dedicated synthetic
environment key, disabled WebSockets, and set both retry counts to zero.
The CLI ran with a fresh home, ignored user config and rules, disabled
shell and web search, and used a disposable workspace.

The stub received exactly one Responses POST bearing the synthetic key.
Codex treated the stub's 401 as failure. No credential file was written
and the full key was absent from observed CLI output. Attempts using the
built-in provider did not validate a one-shot route. Its ID rejected
retry overrides and its unmodified test launch timed out. Use the
named provider for the eventual supervised launch.

The Docker relay and the CLI-to-stub check used separate disposable
environments. The combined launch through the relay with a real project
key still needs verification. After approval, first verify the pinned
configuration without inference. Permit one fixed synthetic Task, one
inference request with a 45-second deadline, and no automatic replay.
Keep live dispatch disabled until then. No real model was called in this
preflight.
