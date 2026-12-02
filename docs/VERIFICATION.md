# Verification and acceptance

## Baseline backend
Run from repository root with Docker Desktop Linux engine:
```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
Invoke-RestMethod http://127.0.0.1:8000/health
docker compose exec -T api python -m pytest -q
```
Check migrate exited 0, DB/API healthy, worker running, /console/ and queued→running→completed/failed/cancelled history. Do not delete DB volumes. If Docker unavailable, record that instead of claiming tests passed.

## Phase 2 gates
- Install dependencies with lockfile, run typecheck, relevant unit tests and production build; document exact commands.
- Browser shows orthographic modular office with three agents and clear mock mode; deterministic state changes; no required external asset requests.
- UI resizes without clipped scene at representative desktop resolutions. Avoid uncontrolled timers, dispose subscriptions and resources; support pause/resume, bounded rendering and reduced motion.
- Static output uses relative asset paths; serve built output locally to verify. Do not claim Wallpaper Engine compatibility until Phase 4 tests on actual host.
- Test adapter mapping and teardown; if browser/WebGL testing is unavailable, state limitation and provide manual check.
- Existing backend untouched or regression tests pass if necessary changes made. No real API calls, paid services, cloud changes or external repos.
- Update CURRENT_STATE with evidence and known limitations.

## Later gates
Verify renewable lease, late completions, duplicate claims, network loss, snapshot consistency and replay, worker authentication, authorization and approval. Real task completion requires task-specific verification evidence, not merely process exit. Data science requires reproducible splits, no preprocessing leakage, metrics and versioned artifacts.
