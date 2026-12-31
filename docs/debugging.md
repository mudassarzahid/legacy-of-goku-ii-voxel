# Debugging and Capture Reference

Playbook, host quirks, CLI flags, and environment switches for diagnosing
scenes and running headless tools. Hardware and ROM layouts:
[game-format.md](game-format.md). Performance budgets:
[performance.md](performance.md). Active presentation rules:
[rules.md](rules.md).

## Diagnosis order

Check a wrong field scene in pipeline order: `DISPCNT` mode/enable -> `BGxCNT`
screen base -> `BGxHOFS`/`BGxVOFS` scroll -> OAM sprite list -> `--dump-map`
(reconstructed world) -> `--dump-heights` (solved heights).

Front-on 45° views hide oblique height errors because every height reprojects
onto the same 2D pixel (`z = y + h`). Orbit with `--yaw` or run `make audit`
(`tools/terrain_audit.py`) to verify terrain against collision across both ROMs.

## Host and macOS facts

- Read GBA IO registers via `core->rawRead16`, never a bus read: `BGxHOFS`,
  `BGxVOFS`, affine, window, and DMA registers are write-only and return open
  bus on bus reads (`src/host/mgba/MgbaHost.cpp`).
- Every BG layer carries its own 9-bit scroll register; offsets between layers
  apply modulo 512 px and address 32×32 maps modulo 256 px. Only the ground
  layer's scroll unwraps into the world camera.
- OAM `attr0` layout: y (0–7), affine (8), hide/double-size (9), mode (10–11).
  Hidden slots hide only themselves; `x >= 256` and `y >= 160` wrap negative.
  OBJ tile numbers count 32-byte units (`tile * 0x20`), so 8bpp sprites step by
  2 per 8×8 tile.
- `core->setVideoBuffer()` must precede `core->reset()` or every frame is black.
  Pixels use 32-bit XBGR `mColor` on macOS; `core->getMemoryBlock(core, id,
  &size)` requires a non-null `size` pointer.
- Raw mGBA save states (`core->saveState`) exclude EEPROM save data and ROM
  patches. Pair them with `MgbaHost::save_bytes()` and replay against an
  in-memory copy via `MgbaHost::use_save_bytes()`; store live `patch_rom32`
  words separately.
- EEPROM `.sav` files work across ALFE and ALFP; raw save states do not.
  Create a state on the other build by passing `--save COPY --press
  "320:A,1400:START,1500:A,1600:A" --snapshot DIR`, then navigate with
  `--warp-area`.
- On macOS Retina displays, `SDL_GetWindowSize` returns points while
  `SDL_GL_GetDrawableSize` returns pixels (2×). GL viewports and `glReadPixels`
  use drawable size. Headless `--capture` runs at 1× (`960×640`); `--bench`
  keeps 2× to match windowed cost.

## CLI flags (`build/log2v`)

`./build/log2v --help` lists them too; `src/app/CommandLine.cpp` reads them.

### Runtime, display, and camera

| Flag | Effect |
| --- | --- |
| `--rom PATH` | GBA ROM path (default: USA dump in `roms/`, else Europe dump; `--replay` auto-matches by CRC32) |
| `--bios PATH` | Optional GBA BIOS dump (uses mGBA HLE BIOS when omitted) |
| `--save PATH` / `--state PATH` | Override `.sav` or save-state path (default: alongside ROM) |
| `--assets DIR` | Asset pack directory containing `pack.ini` (default `assets`) |
| `--choose-rom` | Show the window that asks for the ROM, though one is remembered |
| `--keybinds PATH` | Keyboard bindings file (default: per-user app support folder) |
| `--2d` | Start in faithful 2D view |
| `--width N` / `--height N` | Window size in points (default `960×640`) |
| `--hidden` / `--mute` / `--verbose` | Hidden window / disable audio / verbose logs |
| `--pitch DEG` / `--yaw DEG` / `--distance N` | Camera pitch (default 45), capture yaw (default 0), distance (default 200) |
| `--follow` / `--auto-camera` | Centre camera on player / start with automatic camera (`C` toggles) |
| `--time SPEC` | Outdoor hour: `real` (default), `HH:MM`, hour, or `dawn`/`morning`/`noon`/`day`/`afternoon`/`sunset`/`dusk`/`night`/`midnight` |
| `--stitch-maps` / `--no-stitch-maps` | Enable (default) or disable 1-hop stitched outdoor neighbours |
| `--skip-intro` / `--full-intro` | Skip boot logos/intro to title (default in window) / play full intro |
| `-h`, `--help` | Print CLI usage and in-game controls |

### Capture, bundles, and diagnostics

| Flag | Effect |
| --- | --- |
| `--capture PATH` | Run headless, write PPM screenshot (PNG for `--asset-art` and `--asset-orbit`), exit |
| `--frames N` | Frames before capture (default 5600; default 1 with `--resume`) |
| `--press SPEC` / `--hold N` | Input schedule `FRAME:KEY,...` (see `tools/scripts/press-intro.sh`); hold each press `N` frames (default 6) |
| `--aim DEG` | Capture mode: aim/fire at angle (0 east, 90 south) independent of walk; `--trace` logs aim/shots/beams |
| `--sequence FROM:STEP` | Capture mode: also write `<capture>_<frame>.ppm` every `STEP` frames from `FROM` |
| `--bench FROM` | Capture mode: render every frame from `FROM` and print timing summary (with `--replay`, paces at game speed) |
| `--trace` / `--scene-dump` | Per-frame scroll/world/sprite log / decoded scene summary at capture frame |
| `--dump-heights PATH` | Capture mode: write solved terrain heights as a PPM (1 tile = 6 px) |
| `--dump-map` / `--dump-atlas` | Capture mode: dump flat reconstructed world / BG tile atlas |
| `--dump-assets DIR` | Capture mode: dump visible tiles and sprites as PNGs |
| `--smoke-frames N` / `--smoke-capture PATH` | Windowed smoke run exiting after `N` frames and saving window image |
| `--snapshot DIR` | Capture mode: write a reusable state bundle (`state.ss`, `view.ini`, etc.) |
| `--resume DIR` / `--fresh-heights` | Restore a saved state bundle; `--fresh-heights` re-solves heights from scratch |
| `--warp-area R/A` / `--warp-base DIR` | With `--resume`: patch exits in memory and walk into ROM area `R/A` (`--warp-base` repeatable fallback states) |

### Cartridge inspection tools (headless)

| Flag | Effect |
| --- | --- |
| `--asset-art QUERY` | Crop ROM BG art by signature query into `--capture` PNG |
| `--asset-orbit TSV` | Render model placements from a TSV at `--yaw` into `--capture` PNG |
| `--check-orbits` | Read placement TSV paths from stdin and check for blank or clipped views |
| `--area-catalog FILE` | Solve every ROM area from the cartridge and write group/backdrop counts to `FILE` |
| `--area-render DIR` | Render whole ROM areas at noon without emulation (`DIR/R-S-vV.png`) |
| `--terrain-audit FILE` | Count terrain-vs-collision discrepancies per ROM area into `FILE` (`make audit`) |
| `--area R/S[/V]` | Filter `--area-render` or `--terrain-audit` to specific areas (repeatable) |
| `--area-scale N` | `--area-render` scale in image px per map px (default 2) |
| `--area-view angled\|oblique` | `--area-render` projection: 3D angled (default) or 2D-aligned oblique |
| `--area-yaw DEG` / `--area-focus X,Y,R` | `--area-render` angled yaw (default 30°) / zoom to radius `R` tiles around `(X, Y)` |
| `--area-spots FILE` | Also render its close-ups, a line each (`NAME R/S/V X,Y,R YAW`), at twice the scale (`DIR/NAME.png`) |
| `--area-part I/N` | Render every N-th picture from the I-th on, to split the work between processes |
| `--stamp-areas DIR` | Write `rom_area=R/A` into a saved state bundle's `view.ini` (repeatable) |

### Replay, verification, and video export

| Flag | Effect |
| --- | --- |
| `--record ROOT` / `--no-record` | Start a rolling 1-hour replay under `ROOT` / disable recording (off by default) |
| `--replay SESSION` | Verify exact playback headless (exit 0/1, writing `SESSION/divergence-N/` on mismatch), or render with `--capture` / `--video` |
| `--from F` / `--to F` | Replay frame range (seeks to checkpoint at or before `F`) |
| `--resteer` | Re-run current `WalkSteer` on recorded intent; divergences report without failing |
| `--hero NAME` | Swap 3D playable hero model without altering emulation (`goku`, `goku-ssj`, `vegeta-ssj`, `piccolo`, `gohan-ssj2`, ...) |
| `--time-sweep A..B` | Interpolate outdoor hour `A` -> `B` across a replay |
| `--no-hud` | Hide priority-0 HUD overlay |
| `--edit FILE` / `--video OUT.mp4` | Apply trailer `edit.ini` keyframes (`cam=YAW,PITCH,DIST[,SHIFT_X,SHIFT_Z]` also moves the centre, world px, to frame a pair) / pipe 60 fps RGB24 to `ffmpeg` H.264 MP4 |
| `--determinism FILE` | With `--resume DIR`: verify deterministic replay across cores and dropped-write control (`tools/scripts/determinism.sh`) |

`build/log2v-probe` (`tools/scripts/probe.sh`) captures raw PPU `scene.txt` +
PPMs; `tools/probe/layer_dump.py` extracts per-layer PNGs.

## Environment switches

Runtime switches in `src/` are read through `src/core/Env.h`. Boolean flags are
enabled by any non-empty value not starting with `0`.

| Variable | Where read | Effect |
| --- | --- | --- |
| `LOG2V_TIME` | `src/main.cpp`, `src/app/App.cpp` | Fixed outdoor time of day (`SPEC` as `--time`) |
| `LOG2V_CACHE_DIR` | `src/app/RomSetup.cpp` | Persistent build cache directory; empty disables (default: SDL pref `cache/` in windowed play, off in headless runs) |
| `LOG2V_PROFILE` | `src/core/Env.h` | Log rebuild costs, foresight hits, slow-frame stages, and periodic `[frame]` CPU/GPU timings |
| `LOG2V_DEBUG_HEIGHTS` | `src/core/Env.h` | `1`: votes/passes/objects; `2`: solved cell grid; `3`: column votes; `4`: walk × layer grid (legends below) |
| `LOG2V_DEBUG_TREES` | `src/voxel/TreeModel.cpp` | Log procedural tree fit details |
| `LOG2V_DEBUG_CHUNKS` | `src/scene/WorldMap.cpp` | Log ROM map and chunk-window loading |
| `LOG2V_NO_CHUNKS` | `src/scene/WorldMap.cpp` | Disable EWRAM 2×2 chunk-window loading |
| `LOG2V_NO_ROM_MAP` | `src/scene/WorldMap.cpp` | Disable whole-ROM map loading |
| `LOG2V_LIVE_WALK` | `src/scene/WorldMap.cpp` | Use live EWRAM walk map alone (skip ROM static walk map OR) |
| `LOG2V_EDGE_FILL` | `src/scene/WorldMap.cpp` | Enable outdoor border edge fill (`1`; off by default) |
| `LOG2V_DEBUG_FILL` | `src/scene/WorldMap.cpp` | Trace border edge-fill band detection |
| `LOG2V_WINDOW_HEIGHTS` | `src/render/RendererTerrain.cpp` | Solve heights in camera-centred window instead of whole ROM map |
| `LOG2V_OBJECT_INVENTORY` | `src/render/RendererCatalog.cpp` | Log matched prop/relief bindings and unclaimed candidates during `--area-catalog` (`tools/assets/object_inventory.py`) |
| `LOG2V_STITCH_MAPS` | `src/app/App.cpp` | Set `0` to disable stitched outdoor neighbours |
| `LOG2V_DEBUG_NEIGHBORS` | `src/render/RendererNeighbors.cpp` | Trace stitched-neighbour loading and seam alignment |
| `LOG2V_NO_SEAMLESS_TRANSITION` | `src/app/AppCrossing.cpp` | Disable seamless seam-crossing stride (keep game fade) |
| `LOG2V_DEBUG_ACTORS` | `src/gba/FieldMemory.cpp`, `src/render/RendererActors.cpp` | Log actors and sprite signatures (and whether each has a model) |
| `LOG2V_NO_OFFSCREEN_ACTORS` | `src/gba/FieldMemory.cpp` | Disable off-screen EWRAM actor synthesis |
| `LOG2V_TRACE_OAM` | `src/app/AppCapture.cpp` | Log raw OAM entries and walk hash during capture |
| `LOG2V_TRACE_MAPS` | `src/app/AppCapture.cpp` | Write per-frame scroll and screen-block trace to path |
| `LOG2V_TRACE_VRAM_AT` | `src/app/AppCapture.cpp` | Dump binary VRAM snapshot at frame `N` |
| `LOG2V_DEBUG_MAP_AT` | `src/render/RendererDebug.cpp` | Centre `--dump-map` / `--dump-heights` on world tile `x,y` |
| `LOG2V_DEBUG_MAP_LAYERS` | `src/render/RendererDebug.cpp` | Bitmask of BG layers drawn by `--dump-map` |
| `LOG2V_DEBUG_MAP_WALK` | `src/render/RendererDebug.cpp` | Darken walk-blocked cells in `--dump-map` |
| `LOG2V_WARP_TRACE` | `src/app/AreaWarp.cpp` | Trace exit-patching route search |
| `LOG2V_WARP_SHOT` | `src/app/AreaWarp.cpp` | Save 2D failure frame to PPM when `--warp-area` fails |
| `LOG2V_REPLAY` | `src/main.cpp` | Set `0` to disable replay recording |
| `LOG2V_REPLAY_LIMITS` | `src/app/App.cpp` | Override replay limits (`segment=N,keep=N,dense=N,sparse=N,bytes=N,others=N`) |
| `LOG2V_SMOKE_KEYS` | `src/app/AppLoop.cpp` | Scripted windowed key presses (`FRAME:KEY,FROM-TO:KEY,...`; avoid `F5`) |
| `LOG2V_SMOKE_SEQUENCE` | `src/app/AppLoop.cpp` | With `--smoke-capture`, capture every `STEP` frames from `FROM` (`FROM:STEP`) |
| `LOG2V_CONSOLE_OPEN` | `src/app/AppLoop.cpp` | Open `T` command bar on startup |
| `LOG2V_CONSOLE_CMD` | `src/app/AppLoop.cpp` | Execute one command in the command bar on startup |
| `LOG2V_CONSOLE_TYPE` | `src/app/AppLoop.cpp` | Leave typed text in the command bar input on startup |
| `LOG2V_BIN` | `tools/scripts/bench.sh` | Override `build/log2v` binary path when comparing builds |

### `LOG2V_DEBUG_HEIGHTS` legends

Level `2` prints two characters per cell: kind then lift (`0-9`, `A-Z`, `a-z`
for levels 0–61).

| Mode | Kind character | Meaning |
| --- | --- | --- |
| Oblique / stood | `a`–`z` | Ground region index mod 26 |
| Oblique / stood | `=`, `F`, `/` | Deco, Face, Ramp |
| Oblique / stood | `.`, `_`, `\|` | `outside` void, `bare` flat fill rock, `void_side` summit flank |
| Planned outdoor | `a`, `/`, `g`, `~`, `R`, `C`, `#`, `\|` | Floor, ramp, blocked land, water, rock, crest rock, bridge deck, undrawn (`F`/`=` stay stood objects) |

Level `4` prints walk × layer per cell: `.` open, `,` open under overlay, `g`
blocked, `#` blocked with overlay, `;` open under over-walker layer, `@`
blocked over-walker layer.
