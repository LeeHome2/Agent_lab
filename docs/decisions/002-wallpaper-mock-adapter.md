# ADR 002 — Standalone observation and scene scheduling

Date: 2026-12-02

Status: Accepted

## Context

Phase 2 needs a deterministic scene before the Control API offers a versioned snapshot or stream. The wallpaper should preserve the last mock frame when paused, support assistive motion preferences, and run under a nested static path. The backend and management console already have their own runtime.

## Decision

- Use one local `SceneDataSource` per wallpaper instance. Add a synchronous `getSnapshot()` to the proposed contract so the renderer can display the initial or paused frame before subscribing. The four `RoomId` values reflect the initial room catalog. A stale connection is displayed as stale without changing the underlying execution status.
- Keep the normalized snapshot in React state. One source and one view do not yet need a shared store. The adapter owns the fixture clock and stops it when its last subscriber leaves.
- Use an orthographic React Three Fiber scene assembled from original primitives. Project 3D anchor points into ordinary React DOM labels. The Drei HTML portal trial repeatedly omitted the Control label and emitted React render-time unmount errors in Chromium. One stable DOM layer fixes the label lifecycle and removes the extra dependency. Demand rendering is paced at 20 FPS for optional motion. Pause and hidden-page handling stop both intervals. Reduced motion disables animation frames while allowing discrete scene updates.
- Compile the adapter tests with TypeScript and use the Node test runner with an injectable scheduler. This keeps tests deterministic without adding a browser-specific test dependency.
- Build with Vite's relative base and load all runtime assets locally. Production HTML and JavaScript can be served from a nested location.

## Consequences

The wallpaper can run from static files served by a local web server, and Phase 1 API, database, and management console remain independently deployable. Real data adapters can implement the same contract when the transport is defined. Phase 4 will validate Wallpaper Engine import, hardware performance, and host pause behavior.
