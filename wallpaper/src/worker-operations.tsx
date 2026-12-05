import { useEffect, useState } from 'react'

type WorkerActivity = {
  id: string
  operation: string
  project: string
  state: string
  cpu_percent?: number | null
  rss_bytes?: number | null
  token_state: string
}

export function WorkerOperations({ running }: { running: boolean }) {
  const [snapshot, setSnapshot] = useState<{
    workers: WorkerActivity[]
    usage: { input_tokens: number; output_tokens: number } | null
  } | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!running) return
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    let controller: AbortController

    async function read() {
      controller = new AbortController()
      const timeout = setTimeout(() => controller.abort(), 4000)
      try {
        const response = await fetch('/scene/operations', {
          signal: controller.signal, cache: 'no-store', mode: 'same-origin', credentials: 'omit', redirect: 'error',
        })
        if (!response.ok) throw new Error('Worker status unavailable')
        const data = await response.json()
        if (!Array.isArray(data.workers)) throw new Error('Invalid worker status')
        if (stopped) return
        const usage = data.last_token_usage
        setSnapshot({
          workers: data.workers.filter((worker: WorkerActivity) => worker.state === 'running'),
          usage: typeof usage?.input_tokens === 'number' && typeof usage?.output_tokens === 'number' ? usage : null,
        })
        setFailed(false)
      } catch {
        if (!stopped) setFailed(true)
      } finally {
        clearTimeout(timeout)
        if (!stopped) timer = setTimeout(() => void read(), 8000)
      }
    }

    void read()
    return () => {
      stopped = true
      clearTimeout(timer)
      controller?.abort()
    }
  }, [running])

  return (
    <div className="worker-operations" aria-label="Worker operations">
      {!running ? <span>Worker status paused</span> : failed ? <span>Worker status unavailable</span> :
        snapshot === null ? <span>Checking Worker status</span> : (
          <>
            <strong>{snapshot.workers.length} active {snapshot.workers.length === 1 ? 'Worker' : 'Workers'}</strong>
            {snapshot.workers.slice(0, 3).map((worker) => (
              <span key={worker.id}>
                {worker.project} · {worker.operation}
                {typeof worker.cpu_percent === 'number' && ` · CPU ${worker.cpu_percent}%`}
                {typeof worker.rss_bytes === 'number' && ` · ${Math.round(worker.rss_bytes / 1048576)} MiB`}
                {worker.token_state === 'awaiting_receipt' && ' · token receipt pending'}
              </span>
            ))}
            {snapshot.usage && <span>Last reported tokens · {snapshot.usage.input_tokens.toLocaleString()} in /
              {' '}{snapshot.usage.output_tokens.toLocaleString()} out</span>}
          </>
        )}
    </div>
  )
}
