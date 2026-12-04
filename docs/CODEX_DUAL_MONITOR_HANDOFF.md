# Codex handoff — dual-monitor gallery
Start from branch design/dual-monitor-gallery (Phase 4 baseline c446e8ebc99b2c33ed742f08a727f86308bdbf59). Check git status and preserve uncommitted changes; create implementation branch from this design branch. Read root AGENTS.md, wallpaper/AGENTS.md, docs/DUAL_MONITOR_WALLPAPER.md, docs/CURRENT_STATE.md, docs/ROADMAP.md, EVENT_CONTRACT.md and VERIFICATION.md.

## Work sequence
1. W0 baseline: inspect host adapter, source lifecycle and build; run npm ci, typecheck, test, build; note existing warnings. Do not rewrite backend. Verify Docker only when doing Phase 5; last run blocked.
2. W1 left shell: add gallery entry + pure manifest validation/selector + local original placeholder artwork, no WebGL. Add tests for missing image, unknown project, connection override, statuses and extensibility. Use normalized layout, keep desktop icon space. Clearly label placeholder.
3. W2 packaging: retain right entry and create two independent import folders; add npm scripts and README commands, verify nested path/offline assets, no gallery Three chunk. Preserve host settings and existing 10 tests.
4. W3 authoring: add Blender asset production guide, manifest example and five lab concepts; if local Blender is available and approved, create one original sample installation and render; otherwise document exact manual workflow. No paid image calls.
5. W4 actual Windows host: import separately, assign left/right explicitly, don't alter unrelated profile without consent, test pause/reconnect/dual-monitor and benchmark. Record actual evidence. Restore profile if temporary test. Do not claim host run when unavailable.
6. W5 Phase 5 integration: restore Docker baseline, implement read-only REST snapshot and same shared source for both renderers; no independent mock clocks claimed as sync. Extend contracts with backward compatibility. Then versioned events/reconnect and renewable lease/heartbeat/fencing gates. No real CLI until gates and approval.

## Completion
Small commits; update CURRENT_STATE.md with commit, commands, results, limitations; document decisions. Stop after W1/W2 if no local host or Blender access, report blockers and next steps. Do not merge main or deploy without explicit approval. No external projects, secrets, subscription automation or paid API. Art quality needs user approval; functional placeholder is not final gallery.
