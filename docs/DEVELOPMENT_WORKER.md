# Development plans and review

In the local console, select the configured Tekken project and add a
**Development plan** task. Include the intended change and acceptance
criteria. The native Windows Worker claims the plan over the capability-scoped
loopback API and checks that the Codex CLI is signed in using ChatGPT.

The Worker clones the current committed revision into a per-run directory,
removes its Git remote, and invokes Codex with workspace-write sandboxing,
no shell network and no interactive escalation. The first check profile
accepts changes to Tekken adapter source and tests only. A separate Docker
container runs the Python checks against the candidate with no network and a
read-only checkout. The original repository is outside the writable checkout.

The task detail shows the base revision, proposed patch and test output.
Approve the exact candidate or record a change request. This review action
records the review decision. Applying the patch, merging and deployment are
separate operations. Review is scoped to the local operator console.

## Operator setup

- Set `DEVELOPMENT_WORKER_PROJECT` and a dedicated
  `DEVELOPMENT_WORKER_TOKEN` on the local Compose API.
- Use a Windows Python environment with the Lab dependencies, an official
  Codex CLI with a working Windows sandbox, and the locally built
  `agent-lab-tekken:local` test image.
- Set the same `DEVELOPMENT_WORKER_TOKEN` in the Windows process. Run one
  plan by default. Add `--watch` to keep polling the configured project.

```powershell
python -m app.development_worker --repo '<local Agent Lab checkout>' --output '<separate local run folder>' --codex '<codex.exe>'
```

The run directory holds the isolated checkout, a patch and diagnostic logs.
Keep that directory outside version control. The application does not load
OpenAI API keys from the Worker's environment. A Codex error, expired lease or
timeout leaves the original repository intact.

[Official Codex non-interactive mode](https://developers.openai.com/codex/noninteractive)
