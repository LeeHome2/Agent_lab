# ADR 003 — Character state motion

Date: 2026-12-03

Status: Accepted

## Context

The mock activity transitions are deterministic. The scene needs clear visual differences between idle, working, completed and failed while retaining the Phase 2 fixed view, relative assets, playback controls and reduced-motion support.

## Decision

- Keep visual motion downstream of the existing snapshot contract. A pure pose sampler takes the current display state, elapsed animation time and a fixed per-agent offset. Idle breathes and looks around. Working leans forward and alternates arm reaches. Completion lifts the arms once. Failure briefly recoils and settles into a lowered pose.
- Interpolate from the last pose over 350 ms on state changes. Actor location still follows the snapshot's room. Room changes use the new room's anchor because there is no walkable path graph between modules.
- Keep status glyphs and floor rings available with static poses for reduced motion. Pause and hidden-page handling freeze the last pose and stop both timers. Reduced motion keeps discrete fixture updates. The existing demand renderer has one paced 20 Hz animation interval, and resize or snapshot changes can request an additional frame.
- Reuse articulated primitive meshes and their materials. Each rendered frame adjusts the transforms of the body, head and two arms.

## Consequences

Motion has the same elapsed-time behavior in tests and the scene, with operating-system motion preferences handled separately. Browser frame observations measure the software WebGL run. GPU load, thermals and Wallpaper Engine behavior remain Phase 4 verification items.
