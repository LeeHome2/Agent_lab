# Gallery asset production

The primary wallpaper uses one baked image with a fixed camera. Keep the Blender master, linked textures and source renders in the private local asset library. The application ships the selected export and attribution. The existing SVG is an original layout placeholder.

## Create the Blender master

1. Use a 16:9 frame at 2560×1440, or render a 2× master and downsample once. Set an orthographic, slightly elevated three-quarter camera. Lock its rotation, position, orthographic scale, exposure and color management.
2. Block out a charcoal concrete enclosure and five dark timber plinths. Leave roughly 20% of the left and upper area quiet enough for icons. Review thumbnail, FHD, QHD and 16:10 letterboxed views before detailing.
3. Make linked collections for the original, brand-neutral ivory CRT, plinth, materials, moss and lighting. Reuse the same scale and light direction across all installations. Add a broad warm key and a restrained cool fill. Put glow inside the scene unless it needs to change with state.
4. Render a beauty pass, inspect edges around light gradients and foliage, and export opaque QHD WebP at quality 85–92. Keep alpha WebP or PNG for optional small glow overlays. Use versioned filenames and keep the previous export for rollback.
5. Put approved exports under `wallpaper/public/gallery-art/` and update `wallpaper/src/gallery/gallery-manifest.json`. Leave `placeholder: true` while the image is a study. Verify the packaged gallery stays under the initial 5 MiB budget.

| Stable key | Installation to model |
| --- | --- |
| `core-meta` | Observing CRT with copper branches, a small archive and warm points of light |
| `iso` | Architectural mock-up with miniature building, drafting plate and planted terraces |
| `stock` | Research greenhouse with layered abstract chart glass, planted terraces and brass markers |
| `data-science` | Experiment garden with trays, graph plate and notebooks. The research topic remains open |
| `security` | Separate watch tower with a shield-shaped opening and sparse perimeter lighting |

## Update the manifest

The [checked-in example](../wallpaper/src/gallery/gallery-manifest.json) shows the required dimensions, attribution, image path, unique lab IDs, normalized anchors and explicit project mapping. Coordinates start at the top-left of the art and remain aligned when it letterboxes. Blank project mappings display Unknown in the optional status preview. Demo project IDs are fixtures. Replace them with approved real mappings when a Phase 5 source supplies project assignments.

An optional `overlay` path uses a local transparent image. Add `glow: { x, y, w, h }` to constrain its bounds, or leave it full-frame. The status preview shows this layer while active or needing attention. Check it under reduced motion and keep the baked background readable when the overlay is hidden.

A new lab takes a Blender composition update, a fresh export and one manifest entry. Run `npm run typecheck`, `npm test` and `npm run build`. Re-import the gallery package or copy the complete rebuilt contents into its local Wallpaper Engine project.

## Performance comparison

Use the same two QHD monitors, Windows power plan, display settings and app coverage for all four cases. Let each case settle for 5 minutes and measure for 10 minutes. Repeat at least three times if the host and workload allow.

| Condition | Left display | Right display |
| --- | --- | --- |
| Static baseline | Static image | Static image |
| Previous span | Phase 4 wallpaper across both displays | Same spanning instance |
| Operations only | Static image | Live Operations |
| Split | Gallery | Live Operations |

Record Wallpaper Engine version, GPU driver, revision, playback cap and state (idle, working, maximized). Report CPU and RAM of the Wallpaper Engine process tree, GPU engine utilization and dedicated/shared memory, frame time or clear counts, and power when available. Keep raw readings locally and record medians and p95 or ranges in the verification record. Use an uninstrumented gallery for resource measurement. The short layout and pause check is independent of this comparison.
