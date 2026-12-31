# Architecture

mGBA runs the unmodified game (logic, collision, scripts, saves, audio); the
renderer replaces only how field scenes and menus are drawn. Hardware and ROM
measurements: [game-format.md](game-format.md). Design choices:
[decisions.md](decisions.md). Active presentation rules: [rules.md](rules.md).

![Architecture overview](images/architecture.svg)

`src/gba/`, `src/scene/`, `src/voxel/`, and `src/render/` never include mGBA or
SDL and use zero fixed ROM or RAM addresses.

## Static work and live state

`src/core/BuildCache.cpp` persists four deterministic build results locally:

- Cartridge ground tile counts (`src/gba/GroundTiles.cpp`), keyed by cartridge
  bytes.
- Pre-stitch area maps, keyed by map identity, cartridge fingerprint, master
  palette, pack rules, and eager models.
- Solved stitched terrain sheets (`src/voxel/PlanCache.cpp`), hashing every
  sheet channel after pack rules and neighbour constraints.
- Large prop meshes (`src/render/PropMesh.h`), keyed by voxel geometry,
  dimensions, scale, facing, window mask, and LOD level (palette bound
  separately).

Every cache key includes an algorithm revision; bump it whenever a computation
or record layout changes. Records carry checksums and bounded sizes. One
background writer shares a 64 MiB queue across workers (admitting a larger
record alone), publishes atomically by rename, and drains on shutdown; readers
see queued results immediately. Opening the cache evicts least-recently-read
records once total size exceeds 768 MiB (evicting down to 3/4 capacity).

Map entry runs in three steps, with only the last on the GL thread:

1. `src/render/RendererForesight.cpp` reads the next map from ROM, solves its
   terrain, bakes its props, and meshes near cliffs off-thread.
2. When the game enters that map, `WorldMap` adopts the prepared map cells and
   links, lays the live VRAM ring buffer over them, and compares
   `terrain_content()` with the prepared build.
3. On an exact hash match, `apply_terrain()` uploads the prepared buffers;
   otherwise terrain builds synchronously.

Finished terrain meshes are not cached to disk, and stitched neighbour scenes
are not promoted into the active area (neighbours clip edge fill, emit seam
skirts, and stand on static ROM walk maps). `PlanAtlas` checks the live map
footprint against the cartridge plan and re-decodes only changed cells before
cropping. Only the render thread uploads GL buffers; abandoned workers retire
via `Renderer::retire()` rather than blocking area entry. `MgbaHost` retains a
clean copy of the cartridge for worker reads because mGBA relocates its image
on ROM patches.

Work RAM identifies the active map, camera, player, and actors by structure.
PPU OAM supplies unrecorded sprites, dialogue, effects, and HUD; PRAM supplies
live palette fades; `FrameSnapshot` keeps the native 240×160 framebuffer for
the 2D fallback (`V`).

## Host and replay (`src/host/`, `src/replay/`)

| Files | Role |
| --- | --- |
| `src/host/mgba/MgbaHost.h`, `src/host/mgba/MgbaHost.cpp` | Vendored `libmgba` with HLE BIOS; per-frame copy of VRAM, OAM, PRAM, IWRAM, EWRAM, and write-only IO (`rawRead16`); audio, EEPROM saves, save states, 240×160 framebuffer. Sole location of mGBA types. |
| `src/host/GuestLog.h` | Sink for every guest mutation (`set_keys` + `run_frame`, `write_ram32`, `patch_rom32`, `load_state`). |
| `src/replay/ReplayFormat.h`, `src/replay/ReplayFormat.cpp`, `src/replay/ReplayRecorder.h`, `src/replay/ReplayRecorder.cpp`, `src/replay/ReplayPlayer.h`, `src/replay/ReplayPlayer.cpp` | Rolling 1-hour replay sessions in `replays/` (600-frame segments + checkpoints), exact verification, `--resteer` ([decisions.md](decisions.md#host-boundary-replay-recorder)). |
| `src/replay/Determinism.h`, `src/replay/Determinism.cpp` | `--determinism` verification harness (`tools/scripts/determinism.sh`). |
| `src/replay/Trailer.h`, `src/replay/Trailer.cpp` | Hero model swap catalog, `edit.ini` keyframes, ffmpeg H.264 export. |

## Decoding and discovery (`src/gba/`)

| Files | Role |
| --- | --- |
| `src/gba/FrameSnapshot.h` | Plain per-frame machine state consumed by all downstream stages. |
| `src/gba/Decode.h`, `src/gba/Decode.cpp` | Mode 0 BG layers, blend state, 128 OAM sprites -> `Scene`; sprite roles (priority 0 UI vs field actors); `looks_like_field()`. |
| `src/gba/FieldMemory.h`, `src/gba/FieldMemory.cpp` | Structural EWRAM/IWRAM discovery: layer objects (`0x2030` stride), 256×256-bit walk map, `Player*` singleton and motion state, off-screen actors and pickups, projectiles, and beams. |
| `src/gba/FieldChunks.h`, `src/gba/FieldChunks.cpp` | Raw and bit-LZ 32×32 ROM map chunks; sprite frame records. |
| `src/gba/FieldAreas.h`, `src/gba/FieldAreas.cpp` | ROM area table (`0x38` stride), `FieldMap` structs, exits, static walk/blast maps, animated tiles, tileset manifests, 1-hop outdoor neighbours. |
| `src/gba/SeamFit.h`, `src/gba/SeamFit.cpp` | Aligns stitched outdoor borders up to 3 cells off exit offsets using painted edges. |
| `src/gba/TileMaterial.h`, `src/gba/TileMaterial.cpp` | Per-tile pixel masks by master palette entry: rock (shaded/lit), rim stones, leaves, falling water, ice, dark rock. |
| `src/gba/GroundTiles.h`, `src/gba/GroundTiles.cpp` | Whole-ROM ground-tile table (tiles crossed by the walker anywhere in the cartridge). |
| `src/gba/GameMenu.h`, `src/gba/GameMenu.cpp` | Live pause menu, Switch Characters, Title, Options, and File Select state from work RAM, plus `MenuBook` (ROM fonts, strings, items, XP levels, portraits). |
| `src/gba/FieldPalette.h`, `src/gba/FieldPalette.cpp` | Unfaded master field palette discovery and per-frame fade fit (`out = in * scale + bias`). |
| `src/gba/SnapshotHash.h` | Per-frame guest state fingerprint for replays. |

## World (`src/scene/`)

| Files | Role |
| --- | --- |
| `src/scene/WorldMap.h`, `src/scene/WorldMap.cpp`, `src/scene/WorldUpdate.cpp`, `src/scene/TileMath.h` | Ground-layer selection, unwrapped world camera, 16×16-tile sparse world cache (ROM whole map, chunk window, live VRAM), live OR static walk map, stitched neighbours, opt-in edge fill. |
| `src/scene/UnreachedWalk.h`, `src/scene/UnreachedWalk.cpp` | Keeps unreachable live-opened walk cells closed. |

## Heights and meshing (`src/voxel/`)

| Files | Role |
| --- | --- |
| `src/voxel/HeightModel.h`, `src/voxel/HeightModel.cpp`, `src/voxel/HeightSolve.h` | Public height solver driver, stand queries, debug grid, and shared solver state. |
| `src/voxel/HeightRegions.cpp`, `src/voxel/HeightVotes.cpp`, `src/voxel/HeightLift.cpp` | Oblique solver (rooms, caves, off-plan maps): 4-connected regions, column-run votes, spanning-forest levels, passes, terraces, bays, summits, sunken canopies. |
| `src/voxel/HeightObjects.cpp`, `src/voxel/HeightObjectsInternal.h` | Walk-map objects: boxes, stepped roofs, eaves, doorways, room walls, furniture, standalone ridges. |
| `src/voxel/HeightTrees.cpp`, `src/voxel/TreeModel.h`, `src/voxel/TreeModel.cpp` | Trunk/crown detection (`TreeProp`) and worker-built procedural 1-px voxel trees. |
| `src/voxel/HeightPlan.cpp`, `src/voxel/PlanPaint.h`, `src/voxel/HeightEdges.cpp` | Outdoor walk-map stage: cell material classification, level-map object standing, pixel-level rock/top edge finding (`PlanEdges`), raising onto the solved plan. |
| `src/voxel/TerrainPlan.h`, `src/voxel/TerrainPlanInternal.h`, `src/voxel/TerrainPlan.cpp`, `src/voxel/PlanSurfaces.cpp`, `src/voxel/PlanSolve.cpp`, `src/voxel/PlanRock.cpp`, `src/voxel/PlanCliffs.cpp` | Standalone outdoor elevation decoder from walk and blast maps (`tests/terrain_plan_test.cpp`, `tests/terrain_ground_test.cpp`, `tests/terrain_rock_test.cpp`): surfaces/links, least-squares height solve, rock slope shaping, and upright cliffs. |
| `src/voxel/PlanLand.h`, `src/voxel/PlanLand.cpp`, `src/voxel/PlanCache.cpp` | Multi-map stitched sheet layout, parallel decoding (`LandDecoder`), 4-cell border cropping (`PlanBorder`), disk cache. |
| `src/voxel/PlanHoles.h`, `src/voxel/PlanHoles.cpp`, `src/voxel/PlanRim.h`, `src/voxel/PlanRim.cpp`, `src/voxel/PlanWalls.h`, `src/voxel/PlanWalls.cpp` | Cave/arch cutouts (`PlanCell::vault`), overlook cliffs, and back-approached masonry walls. |
| `src/voxel/Terrain.h`, `src/voxel/Terrain.cpp`, `src/voxel/TerrainInternal.h`, `src/voxel/TerrainGrid.cpp`, `src/voxel/TerrainCutaway.cpp`, `src/voxel/TerrainRaise.cpp`, `src/voxel/TerrainColumns.cpp` | `build_terrain()` driver, column grid, planned-map raising, per-pixel relief, smooth slopes, rim masks, cards/eaves, cutaway room walls. |
| `src/voxel/TerrainSlopes.cpp`, `src/voxel/RockTexture.h`, `src/voxel/RockTexture.cpp`, `src/voxel/RockPaints.h`, `src/voxel/RockPaints.cpp` | Pixel-resolution sculpted outdoor cliffs, edges, waterfalls, and quilted unpainted rock textures. |
| `src/voxel/CaveRock.h`, `src/voxel/CaveRock.cpp`, `src/voxel/TerrainCave.cpp` | Closed hollow cave shells, tunnel openings, and bridged chasms. |
| `src/voxel/TerrainRound.cpp`, `src/voxel/DomeMesh.h`, `src/voxel/DomeMesh.cpp` | Rounded indoor room corners and curved elliptical interior domes. |
| `src/voxel/CliffMesh.h`, `src/voxel/CliffMesh.cpp` | 2D-SDF `.vox` cliff kits, planned slopes/vaults, greedy brick meshing, corner AO. |
| `src/voxel/SidePassage.cpp`, `src/voxel/GroundBeyond.h`, `src/voxel/GroundBeyond.cpp` | Ways out at a room's side and floor in its front doorways; a map's ground going on past its edges. |
| `src/voxel/FloatingRock.h`, `src/voxel/FloatingRock.cpp` | Floating space field: bent rim and faceted underside. |
| `src/voxel/TerrainAudit.h`, `src/voxel/TerrainAudit.cpp` | Terrain-vs-collision discrepancy audit (`--terrain-audit`, `make audit`). |
| `src/voxel/GroundPattern.h`, `src/voxel/TileColour.h` | Repeating biome ground-pattern synthesis and tile colour families. |

## Renderer (`src/render/`, OpenGL 3.2 core, `shaders/` GLSL 150)

`Renderer` is one class split across concern files behind `src/render/Renderer.h`:

| Files | Role |
| --- | --- |
| `src/render/Renderer.h`, `src/render/Renderer.cpp`, `src/render/RendererCommon.h`, `src/render/GlCommon.h`, `src/render/GlLoader.cpp`, `src/render/Shader.h`, `src/render/Shader.cpp`, `src/render/Mesh.h`, `src/render/Mesh.cpp`, `src/render/Atlas.h`, `src/render/Atlas.cpp`, `src/render/Camera.h` | GL setup, 2D view, mode-1 flight substitution, shaders, meshes, 2D-array tile atlas, camera math. |
| `src/render/RendererFrame.cpp`, `src/render/VoxelFrame.h`, `src/render/RendererPasses.cpp` | One frame (`draw_voxel()`): what it shows, camera, light; then its passes: sky/filler -> terrain -> solid models -> dithered fades -> actors -> glass, own body, energy -> light layers -> weather -> HUD/dialogue. `VoxelFrame` is what the steps hand each other. |
| `src/render/TerrainBuild.h`, `src/render/TerrainBuild.cpp`, `src/render/RendererTerrain.cpp`, `src/render/PlanAtlas.h`, `src/render/PlanAtlas.cpp`, `src/render/CommonRock.h`, `src/render/CommonRock.cpp` | Thread-safe terrain build (`compute_terrain()`, `terrain_content()`), its worker and hand-over, sharp cliff-face paint, plan atlas for the whole cartridge. |
| `src/render/TerrainMatch.h`, `src/render/PropMatch.cpp`, `src/render/ForestMatch.cpp`, `src/render/GroundPatch.cpp`, `src/render/BakedShadows.cpp` | What a terrain build finds in the art: props, a painted forest's trees and floor, clean ground and walls under models, painted shadows. |
| `src/render/RendererForesight.cpp`, `src/render/RendererCast.cpp`, `src/render/RendererNeighbors.cpp`, `src/render/RendererNeighborBuild.cpp` | Exit-ahead terrain pre-builds, background character loading/meshing, 16-area stitched-neighbour LRU and seam alignment. |
| `src/render/RendererCliffs.cpp`, `src/render/RendererModels.cpp`, `src/render/PropMesh.h`, `src/render/ModelBatches.h`, `src/render/PropScreens.h`, `src/render/PropScreens.cpp` | 16×16 cliff chunk cache (far chunks amortized 2 ms/frame), greedy `.vox` meshing and worker LOD, instanced copies, shared palettes, static shadow cache, live animated prop screens. |
| `src/render/RendererActors.cpp`, `src/render/RendererEnergy.cpp`, `src/render/EnergyShow.h`, `src/render/EnergyShow.cpp`, `src/render/EnergyPass.h`, `src/render/EnergyPass.cpp` | OAM + off-screen actors, chamfer volumes, contact shadows, hit-flash tints, procedural energy attacks and auras. |
| `src/render/RendererMenu.cpp`, `src/render/MenuCanvas.h`, `src/render/MenuCanvas.cpp`, `src/render/MoveShow.h`, `src/render/MoveShow.cpp`, `src/render/TitleFight.h`, `src/render/TitleFight.cpp`, `src/render/TitleTransition.h` | Native-res pause menu, Switch Characters, Title, Options, File Select, move demos, and title arena choreography. |
| `src/render/DayCycle.h`, `src/render/DayCycle.cpp`, `src/render/WindowLamp.h`, `src/render/RendererWeather.cpp` | Outdoor clock lighting, shadows, night window lamps, storm/rain/sandstorm/snow effects. |
| `src/render/DistantVista.h`, `src/render/DistantVista.cpp`, `src/render/DistantVistaMesh.h`, `src/render/DistantVistaMesh.cpp`, `src/render/DistantVistaCity.cpp`, `src/render/ParallaxRelief.h`, `src/render/ParallaxRelief.cpp`, `src/render/SpaceBackdrop.h`, `src/render/SpaceBackdrop.cpp`, `src/render/RendererBelow.cpp` | Distant 3D city/valley/canyon vistas, tiled parallax relief, space backdrop, and cross-seam vista sharing. |
| `src/render/AutoCamera.h`, `src/render/AutoCamera.cpp`, `src/render/EdgeFollow.h`, `src/render/DialogueBox.h`, `src/render/DialogueBox.cpp` | Automatic follow camera, cross-seam camera follow, modernized dialogue boxes and shout shake. |
| `src/render/RendererPicture.cpp`, `src/render/PictureMask.h` | Cutscene layers, silhouette matching, animated models and dialogue. |
| `src/render/RendererArea.cpp`, `src/render/RendererCatalog.cpp`, `src/render/AreaView.h`, `src/render/ModelOrbit.h`, `src/render/ModelOrbit.cpp`, `src/render/RendererDebug.cpp` | Headless whole-area renders (`--area-render`), whole maps for the catalog and the audit, a model seen from all round, atlas/map/height debug dumps, `F6` asset dumps. |

## Assets (`src/assets/`, `assets/`)

| Files | Role |
| --- | --- |
| `src/assets/AssetPack.h`, `src/assets/AssetPack.cpp`, `src/assets/PackParser.cpp`, `src/assets/PackFiles.h`, `src/assets/Signature.h`, `src/assets/EnergyStyle.h`, `src/assets/Vox.h`, `src/assets/Vox.cpp` | Hot-reloaded `assets/pack.ini` parser, unfaded FNV-1a content signatures, energy styles, MagicaVoxel `.vox` loader. Format: [assets/README.md](../assets/README.md). |

## Application, input, console, and core (`src/app/`, `src/input/`, `src/console/`, `src/core/`)

| Files | Role |
| --- | --- |
| `src/main.cpp`, `src/app/CommandLine.h`, `src/app/CommandLine.cpp` | What the command line asks for: the game, or one of the headless tools. |
| `src/app/App.h`, `src/app/App.cpp`, `src/app/AppSession.h`, `src/app/AppInternal.h`, `src/app/AppLoop.cpp`, `src/app/AppInput.h`, `src/app/AppInput.cpp`, `src/app/AppCamera.cpp`, `src/app/AppCapture.cpp`, `src/app/AppBundle.cpp`, `src/app/AppIntro.cpp`, `src/app/TitleWait.h` | Session lifecycle, windowed loop, SDL input/audio, camera/aim controls, headless capture/bench/video, save-state bundles (`--resume`, `--snapshot`), unseen intro skip, title keep-alive. |
| `src/app/Places.h`, `src/app/Places.cpp`, `src/app/RomCheck.h`, `src/app/RomCheck.cpp`, `src/app/RomSetup.h`, `src/app/RomSetup.cpp`, `src/app/RomWindow.h`, `src/app/RomWindow.cpp`, `src/app/FileDialog.h`, `src/app/FileDialog.cpp`, `src/app/FileDialogMac.mm` | Where assets, saves, states and settings live (a package or a checkout); the ROM's check by SHA-1 and the window that asks for it. |
| `src/app/SeamCrossing.h`, `src/app/SeamCrossing.cpp`, `src/app/AppCrossing.cpp`, `src/app/SoundStream.h`, `src/app/SoundStream.cpp` | Seamless stride across stitched outdoor exits and gapless crossfaded audio catch-up. |
| `src/app/WalkSteer.h`, `src/app/WalkSteer.cpp`, `src/app/AreaWarp.h`, `src/app/AreaWarp.cpp`, `src/app/AreaCatalog.h`, `src/app/AreaCatalog.cpp`, `src/app/AssetArt.h`, `src/app/AssetArt.cpp` | 360° EWRAM walk/run/aim steering, exit-patched ROM area warping, whole-ROM area cataloging, ROM art cropping (`--asset-art`). |
| `src/app/FramePacer.h`, `src/app/FrameProfile.h` | 59.7275 Hz vsync pacing and `LOG2V_PROFILE` timings. |
| `src/input/Keybinds.h`, `src/input/Keybinds.cpp`, `src/input/CameraRelative.h`, `src/input/CameraRelative.cpp`, `src/input/AimControl.h`, `src/input/AimControl.cpp`, `src/input/ThrownAim.h`, `src/input/ThrownAim.cpp`, `src/input/BeamAim.h`, `src/input/BeamAim.cpp`, `src/input/GbaKeys.h`, `src/input/GbaKeys.cpp` | Keybind persistence (`keybinds.ini`), camera-relative D-pad fallback, independent aim, projectile/beam angle steering, GBA key masks and `--press` schedules. |
| `src/console/Console.h`, `src/console/Console.cpp`, `src/console/ConsoleCommands.h`, `src/console/ConsoleCommands.cpp`, `src/console/ConsoleFont.h` | `T` command bar overlay, command handlers, and built-in 5×8 font. |
| `src/core/BuildCache.h`, `src/core/BuildCache.cpp`, `src/core/Env.h`, `src/core/Path.h`, `src/core/Sha1.h`, `src/core/Sha1.cpp`, `src/core/Hash.h`, `src/core/Math.h`, `src/core/Parallel.h`, `src/core/Png.h`, `src/core/Png.cpp`, `src/core/StageClock.h` | Persistent disk cache, environment switch accessors, FNV-1a hashing, math, thread helpers, PNG encoding, slow-frame stage clock. |
