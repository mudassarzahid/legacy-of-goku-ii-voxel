# Performance

Target: hold display refresh (60 or 120 Hz via `src/app/FramePacer.h`) in
windowed mode at macOS Retina resolution, including free look toward the
horizon.

## Frame budget

Walking loop (`tools/scripts/bench.sh`, 1920×1280 Retina, noon, shadows on,
Apple M1):

| Scene | Mean | p95 | Worst (area entry) |
| --- | ---: | ---: | ---: |
| Autumn forest, pitch 32° | 7.3 ms | 9.6 ms | ~80 ms |
| Goku's house | 6.9 ms | 9.7 ms | ~75 ms |
| Jungle bridge | 7.4 ms | 13.2 ms | ~70 ms |

Per-stage breakdown (autumn forest): `.vox` props and cliffs ~4.5 ms, terrain
and sky ~2 ms, shadow map ~1.4 ms, actors ~1.2 ms, everything else < 1.5 ms,
mGBA emulation ~0.5 ms. On Apple tile-based GPUs, opaque overdraw is cheap and
vertex count is the primary bottleneck.

### Area entry and seam crossings

Measured with `--bench` over a recorded replay (`--replay`, game-paced so
workers get real lead time) across 10 crossings around West City at 1920×1280
Retina on M1 (ordinary frames: 12–14 ms):

| Cost | Warm cache | Cold cache (first launch) |
| --- | ---: | ---: |
| Render frame showing the new map | 21–40 ms | 22–39 ms (94–155 ms on dynamic walk-open maps) |
| Terrain, cliffs, and props upload | 2–7 ms | 2–7 ms (68–128 ms on first visit to 4/3, 4/5) |
| `WorldMap` update on entry frame | <= 3 ms | <= 3 ms |

Cold-resumed save states build their initial map synchronously on frame 1
(0.06–0.41 s). During seamless crossings (`src/app/AppCrossing.cpp`), the 77–97
hidden exit frames run at ~8 ms per display frame (~50 ms total) while the
player strides across, leaving one ~33 ms takeover frame when foresight hits.

## Active optimizations

- Persistent build cache (`src/core/BuildCache.cpp`): reuses cartridge ground
  counts, area maps, solved stitched sheets (`src/voxel/PlanCache.cpp`), and
  packed large prop meshes across launches; see
  [architecture.md](architecture.md#static-work-and-live-state).
- Indexed pack matching (`src/assets/AssetPack.cpp`): rules index once by tile
  signature so each active window scans in one pass.
- Exit foresight (`src/render/RendererForesight.cpp`): builds the next map, its
  props, near cliffs, and stitched neighbours off-thread while approaching an
  exit; entry compares `terrain_content()` and uploads on match.
- Content-hash skip (`src/render/RendererTerrain.cpp`): rebuilds hash all inputs
  first and exit early when live terrain matches (ignoring patrolling enemies
  toggling walk bits).
- Background character cast (`src/render/RendererCast.cpp`): loads and meshes
  area actors ahead of draw; the player turns via uniform rather than per-angle
  meshes.
- Off-thread neighbours (`src/render/RendererNeighbors.cpp`): decodes tilesets,
  maps, and props on workers, leaving 2–7 ms of GL upload.
- CPU tile mips (`src/render/Atlas.cpp`): decodes BG tiles through a colour
  table, generates mipmaps on CPU, and uploads in one pass.
- Parallel cliffs and off-thread terrain (`src/render/RendererCliffs.cpp`,
  `src/render/RendererTerrain.cpp`): up to 4 near cliff chunks build in
  parallel, far chunks pack on 2 workers and upload at 2 ms/frame; active-area
  `compute_terrain()` runs off-thread (~1.2 ms GL upload).
- Background plan atlas (`src/render/PlanAtlas.cpp`): up to 3 threads decode
  all outdoor ROM maps from startup (~1.4 s total on M1); cold resumes decode
  the active map's sheet first (0.04–0.37 s; largest sheet 495×630 cells takes
  ~0.2 s, one third in `solve_differences`).
- Cached static shadow map (`src/render/RendererModels.cpp`): static casters
  render into a dedicated 2048×2048 depth buffer blitted each frame before
  drawing actors.
- Hollow-culled `.vox` meshes and prop LOD (`src/render/RendererModels.cpp`):
  greedy quads emit outward faces through a shared index buffer; windowed props
  below `kPropLodPx` (2 drawable px/voxel) draw worker-built half-resolution
  meshes (flat-shaded, no corner AO, every occupied 2×2×2 block kept).
- Instancing (`src/render/ModelBatches.h`): props that share a mesh draw in one call per 48 px ring of
  distance, in the main and the shadow pass (a farm map has over 1,000 corn plants).
- Frustum culling and quarter-res menu clouds (`src/render/RendererFrame.cpp`,
  `src/render/MenuCanvas.cpp`): props and cliff chunks frustum-cull in main and
  shadow passes; pause-menu clouds render at 1/4 width and height (10–12 ms per
  menu frame at 2072×1534 on M1).

## Measuring

Run `tools/scripts/bench.sh STATE_DIR [log2v args]` for a noon walking loop
reporting mean/p95/max render times and rebuild costs. Combine with the
profiling and binary-override environment switches in
[debugging.md](debugging.md#environment-switches) to inspect per-stage CPU/GPU
timings and compare builds. Headless `--capture` runs synchronously without LOD.

## Optimization backlog

Ordered by expected frame-time impact:

1. Seam-crossing takeover frame (~33 ms on foresight hit, 57–70 ms on first
   visit to maps that open walk cells on entry).
2. Frustum-cull procedural trees (`draw_tree_models` in
   `src/render/RendererModels.cpp` draws every active tree without `aabb_visible`).
3. Prop vertex load: store colour and corner AO in a 3D texture so greedy
   meshing merges across leaf noise.
4. Texel-snap the static shadow light matrix over a larger margin so walking
   reuses the static depth buffer longer.
5. Per-frame CPU: batch actor uploads into one buffer and precompute tall
   terrain bounds for low-pitch near-lens checks.
6. Half-resolution far cliff chunks and chunked frustum-culled terrain if
   `mesh_radius` expands.
7. Quality controls: extend `/render-distance` to `kPropLodPx` and shadow map
   resolution.
8. Metal or wgpu backend only if GPU captures show OpenGL driver overhead
   dominating content cost.
