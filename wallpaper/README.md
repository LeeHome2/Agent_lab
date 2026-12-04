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
npm run test:packages
npm run preview
```

Open the preview URL printed by Vite to use the built `dist/` folder. The build uses relative asset URLs and bundles runtime dependencies. The app runs against deterministic fixtures without a backend or an asset CDN. WebGL 2 is required for the 3D canvas. The activity list remains available if the scene cannot start.

The mock adapter implements `SceneDataSource` and owns the simulation timer. The scene receives typed snapshots. Operations requests animation at up to 15 FPS, with extra frames allowed on scene changes and resize.

## Two independent Windows wallpaper packages

`npm run build` creates `dist/gallery/index.html` for the primary display and `dist/live/index.html` for the secondary display. Each folder carries its own local dependencies. Vite preview still opens Live Operations from its root. Open `/gallery/index.html` for the gallery and append `?status=mock` for the optional demo overlay.

The gallery starts with the original five-lab SVG placeholder. In its default mode it uses no WebGL, simulation timer or animation frame loop. Live Operations keeps the original 3D lab, lets you select an agent to view its available details, and requests animation at up to 15 FPS or the lower host limit. Both packages operate with local assets. Their mock views have independent lifecycles and use the same snapshot contract. The read-only REST source and real project selection are Phase 5 work.

See the [asset production guide](../docs/GALLERY_ASSET_GUIDE.md) for Blender workflow, replacement exports and performance comparison.

## Import into Wallpaper Engine

1. Run `npm run build` in this directory.
2. In the Wallpaper Engine editor, choose **Create Wallpaper** and select `dist/gallery/index.html`. Repeat with `dist/live/index.html`, giving the two projects distinct names. Keep each folder's asset paths intact.
3. In the display selector choose **Wallpaper per monitor**. Use the physical left display for Gallery and the physical right display for Live Operations. If testing temporarily, save the current profile first and reload it afterward.
4. Use the local editor preview or a named test window to check the scene. The **Pause** button freezes the mock state and pose. Wallpaper Engine's pause callback uses the same freeze path. The host FPS setting can lower the animation rate below 15 FPS.

See the [official web import guide](https://docs.wallpaperengine.io/en/web/first/gettingstarted.html) and the [Windows verification results](../docs/CURRENT_STATE.md).
