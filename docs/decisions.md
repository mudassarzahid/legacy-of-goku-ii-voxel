# Technical Decisions

Core design choices and the constraints behind them.

## Runtime host: mGBA behind `FrameSnapshot`

`src/host/mgba/MgbaHost.cpp` embeds the pristine `third_party/mgba` submodule
(MPL-2.0) with its HLE BIOS and emits a plain `FrameSnapshot` after every
frame (`src/gba/FrameSnapshot.h`). Every module under `src/gba/`, `src/scene/`,
`src/voxel/`, and `src/render/` has zero mGBA or SDL dependencies.

Why mGBA instead of a static recompilation host (`gbarecomp`):

- Both retail ROMs the project supports — ALFE (USA) and ALFP (Europe) — run
  under mGBA's HLE BIOS with no retail GBA BIOS dump. Static recompilation is
  pinned to ALFE addresses and cannot run ALFP.
- mGBA exposes raw memory blocks (`getMemoryBlock`) and write-only IO registers
  (`rawRead16`), which scene decoding and discovery rely on.
- Emulation costs about 0.5 ms per frame on Apple Silicon.

Because the host exposes no game symbols and ALFE/ALFP lay out ROM and VRAM
differently, all memory tables and palettes are discovered by structure at
runtime (`docs/game-format.md`). An ALFE-only `gbarecomp` backend remains
possible behind the same `FrameSnapshot` boundary.

## Presentation backend: OpenGL 3.2 core via SDL2

The renderer targets OpenGL 3.2 core through SDL2 (`src/render/`), using
GLSL 150 shaders embedded from `shaders/` at CMake configure time.

- Both the 3D voxel scene and the 2D fallback (`V`) render through one GL
  context.
- OpenGL 3.2 core / GLSL 150 is the newest profile guaranteed on macOS and
  builds directly on Windows and Linux without maintaining two backends.
- All GL calls stay inside `src/render/`, keeping a future Metal or Vulkan
  backend isolated from scene and voxel code.

## Host-boundary replay recorder

`src/replay/ReplayRecorder.cpp` attaches to `MgbaHost` through
`src/host/GuestLog.h` and records every mutation that reaches the emulated GBA.
`src/replay/ReplayPlayer.cpp` (`--replay`) verifies or re-renders sessions.

Why recording sits at the host boundary:

- `MgbaHost` is the sole entry point into the guest: `set_keys` + `run_frame`,
  `write_ram32` (`src/app/WalkSteer.cpp`), `patch_rom32`
  (`src/app/AreaWarp.cpp`), and `load_state`.
- Off-axis walking rewrites player EWRAM coordinates alongside cardinal D-pad
  keys, so raw keyboard input alone cannot reproduce steered movement.
- mGBA's raw save state excludes EEPROM save data and ROM patches, so every
  checkpoint stores `state.ss`, `game.sav` (`MgbaHost::save_bytes()`), and
  `rom_patches.tsv` together (`checkpoint.ini` written last).

| Stream | Contents | Purpose |
| --- | --- | --- |
| Guest ops | `FRAME keys fingerprint`, `W32 addr val`, `ROM32 addr val` in call order | Exact replay and divergence detection |
| Checkpoints | `state.ss`, `game.sav`, `rom_patches.tsv` | Mid-session seek; valid `--resume` bundle |
| Intent | Per steered frame: pre-steer GBA keys, `input_yaw`, `walk_relative`, voxel flag | Re-running steering with `--resteer` |
| View | Active camera (yaw, pitch, distance), follow, voxel, hour | Rendering with the original camera |

Segments span 600 frames (10 s), each starting at a raw checkpoint (~50 MB/hr).
Every `load_state` (`F8`, `--resume`, `--warp-area`) starts a `load_cut`
segment whose checkpoint is never thinned. Retention keeps 1 hour of ops, every
checkpoint from the last 10 minutes, and 1 per minute before that, capped at
256 MiB per session and 512 MiB across earlier sessions in the same root
(`src/replay/ReplayRecorder.h`). Recording is opt-in with `--record ROOT`. Either
`--no-record` or `LOG2V_REPLAY=0` disables it.

Verification runs `--replay SESSION` headless against an in-memory save copy
(`MgbaHost::use_save_bytes()`), exiting 0 on full match or 1 at the first
snapshot-hash mismatch (writing `SESSION/divergence-N/`).

Determinism was verified across 110 states (395,600 frames, 308 area changes,
both ALFE and ALFP) with `tools/scripts/determinism.sh`: fresh cores,
mid-run checkpoints loaded into used cores, and separate processes all produce
byte-identical per-frame fingerprints (`src/gba/SnapshotHash.h`), and a control
run that drops one EWRAM write diverges. Measured overhead on Apple Silicon:
snapshot hash 0.027–0.028 ms/frame (~390 KB), raw `state_bytes()` 0.04–0.06 ms
(397,312 B), `save_bytes()` <= 0.005 ms (8,192 B), zlib level-1 checkpoint
compression 1.7–2.5 ms (53–87 KB).

## Outdoor terrain on the walk map

Outdoor areas stand directly on the game's walk map (`z = y`) with height
raising cells vertically (`src/voxel/TerrainPlan.cpp`, `src/voxel/HeightPlan.cpp`),
rather than projecting art to `(x, h, y + h)`.

- The game's 2D art is not a true 45° oblique projection: plateaus overlap
  ground behind them by 2–4 rows in 91% of measured columns regardless of cliff
  height (correlation 0.17 across 52 measured plateaus).
- Under `(x, h, y + h)`, any height reprojects identically onto the 2D frame at
  45° (zero heights match 84% of reference pixels; solved heights match 53%),
  so front-on captures cannot detect height errors.
- Keeping cells on their walk-map rows prevents cliffs from landing on walkable
  cells or hiding collision boundaries. Indoor rooms, caves, floating space
  fields, and maps outside the ROM table keep the oblique height solver
  (`src/voxel/HeightModel.cpp`).

Measured collision and map-encoding data live in [game-format.md](game-format.md);
active terrain rules live in [rules.md](rules.md).
