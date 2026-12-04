# Wallpaper implementation rules

Follow root AGENTS.md and docs/ROADMAP.md, EVENT_CONTRACT.md, VERIFICATION.md.

- Phase 2: standalone Vite React TypeScript + R3F; use primitives and an orthographic camera; modular control/workspace/server/lounge.
- Three clearly labeled mock agents, deterministic lifecycle, renderer-independent source adapter and state. Implement mock first; reserve API adapter interface, no live claims.
- Keep static assets relative and local. No external CDN, paid API, backend rewrite or real agents.
- Prefer reusable geometry/materials, modest lighting, fixed composition, bounded FPS, pause and reduced motion; dispose timers/subscriptions on unmount.
- Include README with Windows commands, npm scripts for typecheck/test/build, lockfile and limitations. Actual Wallpaper Engine import is Phase 4; do not claim it tested unless done.
- Keep management actions in /console/; wallpaper is observation-only. Update docs/CURRENT_STATE.md with actual evidence.

## Dual-monitor refinement (2026-12-04)
The Phase 2–4 rules above are historical baseline. Follow ../docs/DUAL_MONITOR_WALLPAPER.md and ../docs/CODEX_DUAL_MONITOR_HANDOFF.md for new work: independent left static image gallery and right live R3F; shared read-only state; no Three/WebGL on left; no spanning canvas; offline Blender authoring only.
