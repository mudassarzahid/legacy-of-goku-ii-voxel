# Asset Pack

`assets/pack.ini` and its `include`d files under `assets/packs/` classify tiles
and bind `.vox` replacements without code changes. Edits to pack files or
loaded models hot-reload automatically. Every rule keys on an unfaded FNV-1a
content signature (`src/assets/Signature.h`) computed through the ROM master
field palette, so rules stay valid across VRAM layouts, palette fades, areas,
and both ROM builds (ALFE and ALFP). Authoritative parser:
[src/assets/AssetPack.h](../src/assets/AssetPack.h) and
[src/assets/AssetPack.cpp](../src/assets/AssetPack.cpp).

## Pack directives

Paths resolve relative to the current `.ini` file (or `assets/` as fallback for
models). Earlier entries win for `sprite`, `actor`, and `prop` collisions.

| Directive | Syntax and effect |
| --- | --- |
| `tile` | `tile <sig> role=ground\|wall\|void\|auto` and/or `lit=<sig>` — override height-model role, or swap a baked 2D ground shadow tile for its sunlit twin. |
| `picture` | `picture <mask-sig> [alt=<sig>,...] model=<path.vox> origin=x,y,depth [frames=...] [ticks=N] [scale=...]` draws one part of a sprite-free scene. Match a stationary BG by its black RGBA opacity mask within occupied tile bounds. Place parts in screen pixels from that centre, back to front. Positive depth groups are backlit. |
| `sprite` | `sprite <sig> model=<path.vox> \| energy=<name> [facing=south\|north\|east\|west\|<deg>] [scale=<px/vox>] [menu=<inventory.vox>] [offset=x,y,z] [ground=<px>] [solid=1]` — replace a sprite frame (lazily loaded). `ground=` marks a flat pad lifting walkers; `solid=1` separates overlapping walker meshes. |
| `actor` | `actor <cid>:<anim>:<dir>:<frame> model=<path.vox> \| energy=<name> [facing=...] [scale=...] [offset=...] [ground=<px>] [solid=1]` — bind a ROM `CharacterDef` slot directly from EWRAM (checked before `sprite`, surviving hit-flashes). |
| `energy` | `energy <folder>[/<prefix>] shape=beam\|coil\|bolt\|ball\|dart\|blade\|star\|burst\|ring\|shock\|spark [glow=r,g,b] [core=r,g,b] [coil=r,g,b] [smoke=r,g,b] [size=<x>] [light=<px>]` — procedural energy attack style (`assets/packs/characters/energy.ini`); all shapes except `spark` replace the `.vox` mesh. |
| `aura` | `aura <hero> [glow=r,g,b] [core=r,g,b] [coil=r,g,b] [smoke=r,g,b] [size=<x>] [light=<px>]` — transformation flames for `<hero>` while playing `transform_` poses. |
| `prop` | `prop <sig> model=<path.vox> clear=x0,y0,x1,y1[;...] [options]` — replace a BG-anchored world structure (options table below). |
| `prop` (fragment) | `prop <sig> fragment=north\|south\|west\|east confirm=<sig>@dx,dy clear=x0,y0,x1,y1[;...] [model=...] [drop_blocked=1]` — clear the clipped edge of a prop owned by an adjoining map (bounds must meet the named map edge). |
| `tree` | `tree <sig>[,...] model=<path.vox>[,...] [scale=...] [origin=x,y,z] [rotate=1\|4] [min_size=w,h] [min_cells=N] [clear_ground=<sig>,...] [clear_radius=N]` — replace detected `TreeProp`s with deterministic variants. |
| `forest` / `forest_tiles` | `forest <sig@dx,dy>[;...] model=<path.vox>[,...] [foot_dy=N] [foot_walk=N] [min_votes=N] [scale=...] [origin=x,y,z] [rotate=1\|4] [crown=x0,y0,x1,y1] [tiles=<sig>,...] [clear_ground=<sig>,...] [clear_radius=N]` and `forest_tiles <sig>[,...]` — hide repeating 2D canopies, restore woodland floor, and spawn trees by anchor voting (`assets/packs/biomes/forest.ini`). `crown=` sets suppression extent against weaker crowns; `foot_walk=` searches below centre for variable-length blocked trunks. |
| `cliff` / `cliff_tiles` | `cliff wall=<path.vox>[,...] [cap_grass=...] [cap_sand=...] [cap_cave=...] [cave=1] [tiles=<sig>,...]` and `cliff_tiles <sig>[,...]` — sculpt lifted (`>= 2`-tile) cliff faces with 2D-SDF rock kits (`assets/packs/biomes/cliffs.ini`). |
| `dome` | `dome <sig>[,...] [wall_rgb=r,g,b] [rim_rgb=r,g,b]` — fit a curved 3D interior dome wall and rim (`src/voxel/DomeMesh.cpp`). |
| `relief` | `relief <sig> [confirm=<sig>@dx,dy] cells=x0,y0,x1,y1:KIND[;...]` — explicit room heights in tiles from anchor (later boxes win): `f<lvl>` floor, `w<top>/<foot>` wall, `l<top>/<foot>` wall hanging over an opening, `s<top>/<foot>` north stairs, `c<lvl>` border coping, `x0` omitted border, `x-<lvl>` floor stairwell hole, `x<lvl>` in a cave: a chasm from that ledge down, `d<lvl>` a deck he walks on that a model draws. Check bindings with `LOG2V_OBJECT_INVENTORY=1 log2v --area-catalog FILE`. |
| `include` | `include <path.ini>` — include another pack file relative to current file (nested up to depth 4; missing files are skipped and watched). |

### `prop` options

Offsets are in tiles relative to the foot (`anchor + foot`) unless noted:

| Option | Effect |
| --- | --- |
| `alt=<sig>,...` / `confirm=<sig>@dx,dy` | Extra anchor signatures / required confirming tile at `(dx, dy)` |
| `foot=dx,dy` | Move placement foot away from anchor (used by `clear`, `origin`, and walk checks) |
| `facing=...` / `scale=...` / `origin=x,y,z` | World facing, voxel scale (px/voxel), and world-px offset from foot tile NW corner |
| `frames=f0.vox,...` / `ticks=N` / `light=1` | Animated `.vox` frames paced every `N` ticks (default 10); `light=1` matches blended light layers and draws unlit |
| `clear_floor=1\|all` / `clear_wall=x0,y0,x1,y1` | Replace blocked (`1`) or all (`all`) BG3 floor tiles inside `clear`; hide overlays on standing walls behind wall-backed props |
| `paving=x0,y0,x1,y1,sx,sy` | Repeat the 2×2 ground sample at `(sx, sy)` across `(x0..x1, y0..y1)` preserving collision |
| `verge=x,z` | World px from anchor (`-` for none) splitting ground types across a fence line |
| `foundation=x0,y0,x1,y1` / `span=x0,y0,x1,y1` | Level blocked land under a prop to foot height / mark elevated bridge deck over lower water or valley |
| `plain_cliffs=x0,y0,x1,y1` | Keep flat 2D cliff faces without sculpted rock kits or carved brows |
| `replace_surface=1` / `drop_blocked=1` | Model supplies the entire floor (even open cells) / treat blocked cells in `clear` as open air |
| `backdrop=room\|clouds\|ground` / `roof=1` / `shadow=0` | Cutaway backdrop revealing hidden walkers, or the map's ground going on past its edges / overhead roof drawn only from below (no shadow) / disable shadow casting and receiving |
| `under=1` / `on_top=1` | Match even when opaque art covers anchor / stand on highest model top at foot |
| `solid=1` / `ground=<px>` | Separate overlapping walker meshes without altering guest collision / flat pad lifting walkers |
| `blocked=1` / `open_back=N` / `exclusive=1\|2` | Require blocked foot / require open cell at `(0, -N)` / skip if foot (`1`) or anchor (`2`) lies inside an earlier prop's clear box |
| `screen=x0,y0,x1,y1,x,y,z[;...]` / `overlay=bgs,x0,y0,x1,y1,x,y,z` | Hang live animated map pixels (`x0..x1, y0..y1` px from anchor) at `(x, y, z)` from foot (`screen` includes sprites; `overlay` takes BG digit mask such as `23`, no sprites; mutually exclusive) |
| `clear_light=x0,y0,x1,y1` | Suppress only the blended tiles in this inclusive box relative to the foot, preserving the underlying floor. |
| `glow=r,g,b,reach,up[,east,south]` / `light_z=<px>` | Local lamp point light / vertical light-plane Z offset from anchor north edge |
| `jet=dx,dy,height,reach` | South-facing fountain water jet from 2-column water strip at `(dx, dy)` |
| `windows=idx\|lo-hi,...` | Palette indices (1–255) that emit warm lamplight and ground spill at night |

## Directory layout

- `assets/pack.ini` — top-level manifest and hand-written overrides.
- `assets/packs/{biomes,world,west_city,interiors,characters}/` — modular `.ini`
  packs (`playable.ini` and `npcs.ini` are generated).
- `assets/models/{characters,nature,buildings,west_city,ruins,props,interiors,items}/`
  — `.vox` models generated by matching scripts under `tools/assets/` (sharing
  `tools/assets/lib/voxlib.py`). A `.vox` can be hand-sculpted instead, but
  remove or retarget its generator so reruns do not overwrite it.
- `assets/dump/` (gitignored) — `F6` / `--dump-assets` dumps (`tiles/`,
  `sprites/`, `index.tsv`) and optional auto-carved fallback sprites from
  `tools/assets/characters/make_characters.py`.

## Model conventions

- MagicaVoxel `.vox`: first model in file; `+x` right, `+z` up, front faces
  `-y`; pivot at bottom-face centre on feet/anchor. 1 voxel = 1 GBA px unless
  `scale` overrides (characters, creatures, FX, and detailed furniture use
  `scale=0.5`). `facing` is world-space (`south` = toward default camera).
- Glass: palette entries with alpha < 255 draw blended back-to-front after
  opaque geometry without depth writes (`(r, g, b, a)` in
  `tools/assets/lib/voxlib.py`). Keep glass shells 1 voxel thick and model
  interiors behind them.
- Start a prop from a dumped sprite:
  ```bash
  python3 tools/assets/lib/sprite_to_vox.py assets/dump/<time>/sprites/<sig>.png assets/models/props/<name>.vox
  ```

## Adding models

Place new `.vox` files under `assets/models/` and bind them in `assets/pack.ini`
or an included pack.

- Fixed assemblies: parts that always appear together share the same anchor,
  `alt`, `confirm`, `light`, `blocked`, and `open_back` tests while keeping
  their own `scale`, `facing`, `foot`, and `origin`. Reused parts keep an
  independent entry; `exclusive` or differently gated placements stay separate.
- Poses and animation: keep one character per leaf folder under
  `assets/models/characters/` (see
  [docs/character-models.md](../docs/character-models.md)). For animated props,
  list `frames=` in playback order. When an NPC's bindings change, run
  `python3 tools/assets/characters/make_npc_vox.py --only <folder> --refresh-ini`
  and remove retired `.vox` files once unreferenced.
- Empty replacements: a valid `.vox` with zero voxels suppresses existing 2D
  art and is omitted from the model catalog.
- Validation: run `python3 tools/assets/model_catalog.py --check` (part of
  `make check`; needs no ROM) to verify pack bindings, headers, and that every
  nonempty model belongs to one catalog entry. Run
  `python3 tools/assets/object_inventory.py` on both ROMs after changing prop
  bindings and inspect `probe-out/objects/*.bindings.tsv` against 2D art
  ([coverage rule](../docs/rules.md#character-sized-objects-use-vox-models)).
  Inspect single angles with
  `python3 tools/assets/model_compare.py models/buildings/cabin_house.vox probe-out/cabin.png --yaw 45`.
