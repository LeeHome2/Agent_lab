# ADR 018 — Observe workers through Core

The management console needs the actual current run, recent provider token
counters and worker resource usage. The Live wallpaper needs a project-scoped
summary with no management actions.

- Keep run ownership and activity in Task and Run. A claimed run whose lease
  expired never appears as active, even before queue recovery.
- Store only the latest local process sample per worker identity, separately
  from task transitions. The collector samples CPU time every five seconds and
  reads Linux resident memory. CPU is relative to one logical core and can
  exceed 100%. A stale or missing sample supplies no metrics. Distributed nodes
  retain existing presence signals. No Docker socket or host metrics service is
  required, and child-process, GPU, host and distributed resource counters are
  outside this collector's scope.
- Normalize numeric token counters from verified Codex and Claude receipts.
  Preserve input, output, cache read and cache creation as separate fields
  because providers account for their caches differently. Prior runs without
  usage remain unreported. These counters do not represent a subscription
  allowance or billing total.
- Serve the console at `GET /operations/workers` and the Live wallpaper at
  `GET /scene/operations` over the existing loopback origin. The wallpaper
  receives activity labels and the latest observed counters only for configured
  scene projects. Task titles and worker host identities remain in the console.
  The Live wallpaper stops requests when hidden or paused.
