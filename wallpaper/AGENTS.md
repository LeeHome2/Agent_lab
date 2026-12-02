# Wallpaper implementation rules

Follow root AGENTS.md and docs/ROADMAP.md, EVENT_CONTRACT.md, VERIFICATION.md.

- Phase 2: standalone Vite React TypeScript + R3F; use primitives and an orthographic camera; modular control/workspace/server/lounge.
- Three clearly labeled mock agents, deterministic lifecycle, renderer-independent source adapter and state. Implement mock first; reserve API adapter interface, no live claims.
- Keep static assets relative and local. No external CDN, paid API, backend rewrite or real agents.
- Prefer reusable geometry/materials, modest lighting, fixed composition, bounded FPS, pause and reduced motion; dispose timers/subscriptions on unmount.
- Include README with Windows commands, npm scripts for typecheck/test/build, lockfile and limitations. Actual Wallpaper Engine import is Phase 4; do not claim it tested unless done.
- Keep management actions in /console/; wallpaper is observation-only. Update docs/CURRENT_STATE.md with actual evidence.
