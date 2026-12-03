# Agent Living Lab Wallpaper

The standalone Phase 2 scene shows four reusable zones and three named mock agents. Control, workspace, server and lounge are built from original primitives under a fixed orthographic camera. The activity strip shows each agent's room and simulated status. The management API and console run separately.

## Run on Windows

Use Node.js 20.19+ within the 20.x line or Node.js 22.12+.

```powershell
Set-Location wallpaper
npm ci
npm run dev
```

Open the URL printed by Vite. The default is `http://127.0.0.1:5173/`. Pause freezes the simulation and each pose. Resume continues from the current scene. Hidden tabs stop both timers. With reduced motion enabled, agents switch directly to distinct static poses as mock activity changes.

| State | Character motion | On-screen marker |
| --- | --- | --- |
| Idle | Gentle breathing and scanning | Dot |
| Working | Forward lean and alternating reaches | Waves and a green floor ring |
| Completed | One brief arm lift followed by an upright rest pose | Check and a blue floor ring |
| Failed | Short recoil followed by a lowered head | Exclamation and a warm red floor ring |

## Check and build

```powershell
npm run typecheck
npm test
npm run build
npm run preview
```

Open the preview URL printed by Vite to use the built `dist/` folder. The build uses relative asset URLs and bundles runtime dependencies. The app runs against deterministic fixtures without a backend or an asset CDN. WebGL 2 is required for the 3D canvas. The activity list remains available if the scene cannot start.

The mock adapter implements `SceneDataSource` and owns the simulation timer. The scene receives typed snapshots. Animation requests use a 20 FPS ceiling, with extra frames allowed on scene changes and resize.

## Import into Wallpaper Engine

1. Run `npm run build` in this directory.
2. In the Wallpaper Engine editor, choose **Create Wallpaper** and select `dist/index.html`. The editor copies the adjacent `assets/` directory into its local project. Rebuild and copy the updated output into the local project when testing changes.
3. Use the local editor preview or a named test window to check the scene. The **Pause** button freezes the mock state and pose. Wallpaper Engine's pause callback uses the same freeze path. The host FPS setting can lower the animation rate below 20 FPS.

See the [official web import guide](https://docs.wallpaperengine.io/en/web/first/gettingstarted.html) and the [Windows verification results](../docs/CURRENT_STATE.md).
