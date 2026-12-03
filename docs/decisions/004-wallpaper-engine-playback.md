# ADR 004 — Wallpaper Engine playback settings

## Context

Wallpaper Engine 2.8.52 loaded the existing production `wallpaper/dist/index.html` and its relative Vite bundles directly in the Web wallpaper editor. The same source also runs as an ordinary browser preview.

## Decision

Keep one production build. Register `window.wallpaperPropertyListener` before the React root mounts and expose its latest pause and FPS settings through a small subscribable store. That allows React to read settings delivered before its first render and unsubscribe on unmount.

The host FPS is limited to 1–20 for the periodic animation timer. Missing or invalid settings retain the previous value and browsers start at 20. Resize and discrete scene changes can request a render outside the animation timer. Host pause, manual pause and a hidden document each stop both periodic timers. Reduced motion continues updating the mock activity and renders static poses as needed.

The [Wallpaper Engine API reference](https://docs.wallpaperengine.io/web/api/propertylistener) documents the callbacks. The [FPS guide](https://docs.wallpaperengine.io/en/web/performance/fps.html) documents how the host supplies the performance setting. See [CURRENT_STATE.md](../CURRENT_STATE.md) for the checks that ran on Windows.
