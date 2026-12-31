# AGENTS.md — Legacy of Goku II Voxel

Read this before touching code. If reality contradicts it, fix it in the same change. Read further
only for what you touch:

| Topic | Where |
| --- | --- |
| How the pieces fit, file by file | `docs/architecture.md` |
| Every rule of the voxel view | `docs/rules.md` |
| Flags, captures, environment switches, playbook | `docs/debugging.md` |
| Frame budget, benchmark | `docs/performance.md` |
| Asset pack format, models | `assets/README.md`, `src/assets/AssetPack.h`, `docs/character-models.md` |
| What the game keeps where; decisions; open work | `docs/game-format.md`, `docs/decisions.md`, `docs/roadmap.md` |

## 1. Mission

Run **Dragon Ball Z: The Legacy of Goku II** (GBA) natively with its world as a **3D voxel
diorama**, while the original game logic, saves and timing stay intact. The emulated GBA keeps
driving everything (input, scripts, collision, saves, audio); only the *presentation* is replaced.

Not goals: remaking gameplay, editing the ROM or its scripts, online play, mobile, distributing
ROMs or BIOS dumps.

## 2. Hard rules

1. **Never commit game data:** no `.gba`, `.bin`, `.sav`, saved states or extracted graphics.
   Ignored: `roms/`, `bios/`, `probe-out/` (scratch), `captures/`, `replays/`,
   `assets/dump/`, `.cache/`.
2. **Both ROMs must work**, and render identically: ALFE (USA, SHA-1
   `18e0715dec419f3501c301511530d2edcd590f8b`) and ALFP (Europe, SHA-1
   `db36ff52fcd63f753f9d66439aa3d2216701c326`). Their memory layouts differ, so never hard-code a
   ROM or RAM address: find game knowledge at runtime by structure or by content, and document the
   measurement it rests on.
3. **No BIOS dump is needed**; mGBA's own BIOS replacement runs the game.
4. **Licences.** The repository is MIT. `third_party/mgba` (MPL-2.0) stays unmodified. Do not copy
   code from the recompilation or voxel projects that served as references (PolyForm
   Noncommercial); reimplement ideas.
5. **Every path goes through `src/core/Path.h`** (`fs_path`, `open_file`): Windows takes a plain string
   for its own code page. Where files live is decided in `src/app/Places` alone.
6. **The renderer knows no host.** `src/scene/`, `src/voxel/` and `src/render/` never include mGBA
   or SDL; they consume a plain `FrameSnapshot`. Hosts live in `src/host/`.
7. **A faithful fallback always exists.** The 2D view stays one key away (`V`), and a scene that
   cannot be classified falls back to it instead of rendering garbage.
8. **Measure, don't guess.** Every heuristic about the game is backed by a measurement in
   `docs/game-format.md` or by one `tools/probe/` can repeat.

## 3. Repository

```
src/         main.cpp; app/ console/ input/ replay/ (the program), host/ (mGBA), gba/ (reading the game),
             scene/ (world cache), voxel/ (heights, terrain meshes), render/ (OpenGL), assets/, core/
shaders/     GLSL 150, embedded at configure time
assets/      pack.ini and packs/**/*.ini (what replaces which tile), models/**/*.vox
tools/       check.py (quality gate), terrain_audit.py, regress/ and hooks/ (pictures a commit changes),
             assets/ (model generators), package/ (launcher packages), probe/, scripts/
tests/       unit tests, no ROM needed
third_party/ mgba submodule
```

`docs/architecture.md` lists every source file by task; keep it current.

## 4. Build, run, probe

macOS on Apple Silicon with AppleClang, CMake 3.20+, Ninja, SDL2 and Python 3 with Pillow and NumPy
from Homebrew. Do not use Homebrew's `mgba`: a minimal `libmgba.a` is built from the submodule.
`tools/package/macos.sh` and `windows.sh` build the players' packages into `dist/`; Windows is
cross-built with a pinned llvm-mingw, and `cmake/mingw-w64.cmake` does the same for a plain build.

```bash
make build                                         # mGBA submodule, configure (Release, Ninja), build
./build/log2v                                      # play
make test                                          # unit tests
make check                                         # quality gate on changed files (check-all: everything)
make audit                                         # terrain against the game's collision, both ROMs
make regress                                       # which pictures of the game your change alters

# headless capture of a frame; the intro schedule starts a NEW GAME, which writes the save: keep it out of roms/
./build/log2v --capture probe-out/3d.ppm --frames 5600 --save probe-out/scratch.sav \
    --press "$(tools/scripts/press-intro.sh)" --hidden --scene-dump
# whole maps without playing
./build/log2v --hidden --area-render probe-out/maps --area 2/19 --area-focus 15,11,7
```

**Fix at the right tier:** data (`assets/pack.ini`, `assets/packs/**/*.ini`, keyed by the content of
the unfaded tile) for misread tiles and bindings; the engine (`src/`) for whole classes of heights,
layers, rendering or camera, never with coordinates, map numbers or addresses in it; generators
(`tools/assets/**/*.py`) for models. A `.vox` may also be sculpted by hand: remove or retarget its
generator then, because running it overwrites the file. `assets/packs/characters/playable.ini` and
`npcs.ini` are generated; hand-written lines go into `assets/pack.ini`.

Search the big packs (`packs/biomes/cliffs.ini`, `packs/characters/playable.ini`) with `grep -n`
instead of reading them. Scratch output goes into `probe-out/`; never write to `roms/` or a player's
`.sav`.

## 5. Code conventions

- C++20, no exceptions across module boundaries, `-Wall -Wextra` clean, namespace `log2v`; mGBA types
  only inside `src/host/mgba/`.
- One class per concern, explicit ownership (`std::unique_ptr`), no globals except the SDL and mGBA
  entry points. A class too large for one file splits by concern across `Name.cpp` and
  `NamePart.cpp` behind one header; a function does one phase.
- Units: GBA pixels and tiles. 1 tile = 8×8 px = 1 voxel cell; world Y is up; +Z is south (screen
  down). Tile array UVs: layer row 0 is `v=0`, the **top** of the tile.
- Keyboard bindings are SDL **keycodes**, not scancodes.
- Shaders: GLSL 150 (OpenGL 3.2 core), each listed in `LOG2V_SHADERS` in `CMakeLists.txt`.
- Python tools share helpers (`tools/assets/lib/voxlib.py`) instead of copying them.
- Comments say *why* (a hardware quirk, a measured value), not *what*, and stay short. No report
  numbers, dates or history.
- Environment switches are read only through `core/Env.h` and listed in `docs/debugging.md`.

## 6. Rules of the view (index)

Full current-state spec: [`docs/rules.md`](docs/rules.md); read the section
before changing the stage it governs. A fix that refines a rule updates
`docs/rules.md` in place (concise, no report diaries); this index changes only
when a rule is added or renamed.

- [World is the ring buffer](docs/rules.md#the-world-is-the-ring-buffer-placed-right): `WorldMap` world-tile cache in the walk map's coordinates; map and camera from work RAM; whole area from the ROM (`gba/FieldChunks`), VRAM fallback; outdoor maps stitch their neighbours, and he walks over the seam without a stop; filling past other edges with their border band is opt-in (`LOG2V_EDGE_FILL=1`).
- [Heights from the oblique projection](docs/rules.md#heights-come-from-the-oblique-projection): a cliff is a wall-tile column run as tall as its drop.
- [Outdoor terrain stands on the walk map](docs/rules.md#outdoor-terrain-stands-on-the-walk-map): every cell in its row, height only raises it; cliffs stand upright in their own painted art, or rock grown from it; caves and arches are holes in them; a cave map is a hollow closed all round; stitched maps are decoded together and meet at one height.
- [Passes](docs/rules.md#a-path-through-a-gap-in-a-ridge-is-a-pass-built-as-stairs-between-its-faces): stairs through ridge gaps.
- [A level once shown stays](docs/rules.md#a-level-once-shown-stays): heights solved over the whole ROM map; per-area memory where only VRAM streams.
- [Upright faces fade by their art](docs/rules.md#upright-faces-fade-by-the-art-they-project-onto): ordered dither, never haze.
- [Sky, sun, windows follow the selected clock](docs/rules.md#outdoor-sky-sun-and-glowing-windows-follow-the-selected-clock) (`--time` / `LOG2V_TIME`, `/time`, `/set-time`); overlooks show a 3D city, valley or canyon under that sky. A starfield backdrop floats the field in space (flat top, bent rim, underside).
- [D-pad follows the camera](docs/rules.md#the-d-pad-follows-the-camera): any-angle walk steered in closed loop, field only; a run goes on through turns and over seams; he can look and fire another way than he walks, beams too.
- [No coincident faces](docs/rules.md#never-emit-two-coincident-faces): relief walls inset 0.02.
- [Actors are depth-tested voxel volumes](docs/rules.md#actors-are-depth-tested-voxel-volumes-standing-on-the-lifted-ground); pack models by signature (sprites, `prop`, `forest`, `cliff`).
- [Energy attacks are light](docs/rules.md#energy-attacks-are-light): composed anew each frame from work RAM and sprites, `energy` lines in the pack; beams read as one object, drawn off screen too.
- [Out of his own eyes](docs/rules.md#the-d-pad-follows-the-camera) he sees the arms and legs he strikes with, under a sky with clouds; bright light keeps the painted hue.
- [Walk map blocks the walker](docs/rules.md#the-games-walk-map-says-what-blocks-the-walker): found in EWRAM by structure.
- [Art over the walker on enterable cells is ground](docs/rules.md#art-drawn-over-the-walker-on-cells-he-can-enter-is-ground).
- [Character-sized objects use .vox models](docs/rules.md#character-sized-objects-use-vox-models) across both ROMs. Survey with `python3 tools/assets/object_inventory.py`.
- [Objects stand up from the walk map](docs/rules.md#objects-stand-up-from-the-walk-map); [trees](docs/rules.md#trees).
- [Alpha-blended layer is light](docs/rules.md#a-layer-the-ppu-alpha-blends-over-the-others-is-light), never wall.
- [Camera default is screen-anchored](docs/rules.md#camera-default-is-screen-anchored); `--follow` centres the player; a map's edge holds the zoom in; near him it goes over his shoulder into first person.
- [Mostly-black frames stay 2D, rooms do not](docs/rules.md#mostly-black-frames-stay-2d-rooms-do-not-and-fade-ins-recover-pack-rules); signatures read the unfaded palette.
- [Game time comes from the clock](docs/rules.md#game-time-comes-from-the-clock-not-from-presents) (`app/FramePacer`).
- [The next map is built before he enters it](docs/rules.md#the-next-map-is-built-before-he-enters-it): by a worker, shown only if its `terrain_content()` equals the live one's.
- [Tile graphics stream while the map scrolls](docs/rules.md#tile-graphics-stream-while-the-map-scrolls).
- [The pause menu is drawn anew from the game's own data](docs/rules.md#the-pause-menu-is-drawn-anew-from-the-games-own-data), title and file select too: read from work RAM, never from the picture; the game's fonts and texts.
- [Dialogue boxes modernize the GBA frame](docs/rules.md#dialogue-boxes-modernize-the-gba-frame): native-res silver frame, glass tinted by the box fill, smooth `'Z'` watermark, shake on a shout (ALL CAPS or closing `!!`). Area names use the frame without the watermark or shake.
- [The command bar is an app overlay](docs/rules.md#the-command-bar-is-an-app-overlay): `T`; `/time`, `/set-time`, `/render-distance`, `/key-bindings`.

## 7. Definition of done

1. `make check` passes (`make check-all` for broad changes): no warnings and no analyzer, dead-code,
   lint or hygiene errors.
2. `make test` passes, and new engine rules have a test that fails without them.
3. `make regress` shows only the changes you meant, looked at in close-up. The 45° view cannot show a
   wrong height, because every height projects onto the same 2D frame: turn the camera.
4. `make audit` gets no worse on any map of either ROM (`ARGS=--update` accepts new counts).
5. Both ROMs still draw the same maps.
6. `docs/rules.md`, `docs/architecture.md` and this file describe the new state, without its history.
