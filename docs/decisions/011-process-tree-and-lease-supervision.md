# 011 — Supervise a synthetic process tree under a renewable Lease

Phase 7C registers the trusted Windows canary launcher with a Job Object
before releasing its stdin gate. Closing the job terminates its processes,
including children that outlive the launcher. An assignment failure leaves
the launcher gated and fails the run. On Linux containers the trusted probe
uses a new POSIX process group and keeps its leader unreaped until cleanup.
The hard timeout, output bound and ownership checks remain in the reader
supervisor.

The queue control loop runs in a separate thread from the subprocess and
its stdout reader. It waits for the first renewal before launch and checks
cancellation while the subprocess runs. Temporary transport failures can
retry within the last confirmed lease. Each successful renewal is bounded by
the local monotonic time at which the request began, plus the configured
server lease duration. An expired local deadline latches ownership loss,
including while a renewal request is blocked. A late successful response
cannot revive that local run. Queue completion still validates ownership
and deadline in PostgreSQL before persisting the synthetic outcome.

This verifies lifecycle containment for the trusted canary. Job Objects and
process groups do not impose filesystem or network policies. Before exposing
real dispatch, validate the provider launcher under the OS sandbox, scope
provider credentials, and use bounded control-plane request timeouts. A
request already in flight can finish server-side after the local process has
stopped. The supervisor does not publish that run's results.
