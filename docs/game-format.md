# Game Format and Hardware Measurements

Measured GBA PPU, memory, and cartridge structures for *Dragon Ball Z: The
Legacy of Goku II*. Every offset and signature is discovered by structure at
runtime so both ROM builds work without fixed addresses. Presentation rules
built on these structures live in [rules.md](rules.md).

Reproduce the reference field probe (frame 5600):

```bash
tools/scripts/probe.sh "roms/Dragon Ball Z - The Legacy of Goku II (USA).gba" field 5601
python3 tools/probe/layer_dump.py probe-out/field --frame 5600 --view
```

## Intro pictures and indoor items

- The opening time card uses three priority-zero sprites over an opaque BG0 at priority 1.
  An actor at priority 2 is still in OAM. The white transition likewise keeps a 16×32 actor
  while all 38,400 output pixels are RGB (222, 222, 222).
- The fire tableau has no OAM figures. BG1 is a 4×5 rectangle of tiles with indices 0 and 1
  inside the tiles. The four black RGBA opacity masks cycle every 20 frames in the order
  `c528d98112b9c4c3`, `76be699909f1a403`, `612e68598bd935fa`, `996a83d38cca6d9a`.
  BG2 is blended and BG3 fills the screen. The present-day card retains the field heap
  but only BG3 draws, with one repeated opaque priority-1 tile over the actor.
- A pickup stays allocated when clipped. The 16×16 book moved from screen (106,105)
  to (106,162) with the same OBJ tile and world box. In the allocated object, +0x0C
  holds the tile in its low half, +0x10 the OBJ attributes, +0x14 the ROM graphic
  descriptor (width, height, attributes), +0x18..24 the world box, +0x28..2C screen
  coordinates, and +0x30 a ROM placement with world x,y at +8,+12. The bottom of
  the box equals the sort key at +4. During a southward step the cached coordinates
  can change before BG scroll. The record disappears on collection.
- The living room screen extends onto four BG0 cells two columns east of the TV anchor,
  starting one row above it. The round table top is 34 half-pixel voxels high. Its centre
  is 4 px west and 7 px south of the shadowed book contact. The unshadowed book ends 29 px
  north of the cheering actor's foot. The hands reach 26 px high and about 1 px forward.

## Supported ROMs

| Property | ALFE (USA, primary) | ALFP (Europe) |
| --- | --- | --- |
| File | `roms/Dragon Ball Z - The Legacy of Goku II (USA).gba` | `roms/legacy-of-goku-ii.gba` |
| Header title | `DBZLGCYGOKU2` | `DRAGONBALL Z` |
| SHA-1 | `18e0715dec419f3501c301511530d2edcd590f8b` | `db36ff52fcd63f753f9d66439aa3d2216701c326` |
| CRC32 | `204142E1` | `20684433` |
| MD5 | `4e1565aa1f0627c2bf5e51019440cb70` | `d6a12374a2414be686480a4936a2ff48` |

Both builds boot deterministically on mGBA's HLE BIOS: language select (~frame
300), title screen (~960), file select (~1440), story intro (~1600–2700),
first field dialogue (~3400), and free roam (~5600). `tools/scripts/press-intro.sh`
encodes this schedule. VRAM layouts differ between builds (reference frame BG
hash `0xB1E00030` on ALFE vs `0x5E96E779` on ALFP).

## Field PPU state and ring buffers

Reference field (frame 5600, both builds):

```text
DISPCNT = 0x1F40   mode 0, BG0-BG3 on, OBJ on, OBJ 1D mapping, no windows
BG0CNT  = 0x1C83   priority 3, char base 0, screen base 28, 8bpp, 32x32   HOFS 88  VOFS  72
BG1CNT  = 0x1D83   priority 3, char base 0, screen base 29, 8bpp, 32x32   HOFS 88  VOFS 136
BG2CNT  = 0x1E83   priority 3, char base 0, screen base 30, 8bpp, 32x32   HOFS 88  VOFS 200
BG3CNT  = 0x1F83   priority 3, char base 0, screen base 31, 8bpp, 32x32   HOFS 88  VOFS 264
```

- `BGxHOFS` and `BGxVOFS` are write-only 9-bit registers; read them with
  `core->rawRead16`, never a bus read.
- All four BGs share char block 0 (1,024 8bpp tiles, 64 KiB) and own one
  32×32 screen block each in the last 8 KiB of BG VRAM.
- Field layers use BG1 priority 1 (drawn over walkers: crowns, roofs, upper
  furniture) and BG2/BG3 priority 3 (under walkers; OBJ wins priority ties).
- Each BG streams through its 32×32 tilemap as a ring buffer. For world pixel
  `world = screen + unwrapped_ground_scroll`, layer `L` maps to
  `(world + scroll_L - scroll_ground) mod 256`. Offsets between layers wrap
  modulo 512 px and address the tilemap modulo 256 px. Past the map edge the
  engine streams blank entries (0). BG char VRAM updates on ~9% of walking
  frames.
- The story intro uses the field engine with a uniform walk map (all open at
  frames 1596–2001, all blocked at 2065–2667) at 70–100% black. Indoor hallways
  are 54–57% black with mixed walk cells. Door fades go 40% to 100% black in
  5 frames and stay black ~27 frames; edge transitions run ~48–52 frames
  (12 fade-out, ~32 black, ~8 fade-in).

## EWRAM field objects and walk maps

The EWRAM heap moves between saves, so `src/gba/FieldMemory.cpp` discovers
objects by structure:

- Layer objects sit at stride `0x2030` (3–4 objects sharing a ROM vtable word
  at `+0x00`; byte `+0x04` is the BG index). `+0x08` points to the ROM layer
  resource. `+0x0C` holds four pointers to the 2×2 window of 32×32-tile chunks
  around the camera, backed by the object's cache at `+0x28 + n * 0x800` or an
  empty ROM chunk. `+0x20/+0x24` hold signed chunk origin coordinates. When BG0
  is a blended weather layer, only BG3, BG2, and BG1 have layer objects and a
  small (<= `0x40`-byte) object can sit before the walk map.
- Walk map: a `0x2000`-byte block (256×256 bits, 1 bit per 8×8 cell, set =
  walkable) linked after the last layer object (or located as the third of
  three consecutive IWRAM pointers to `0x2000`-byte blocks during cutscenes on
  another map). Walk cells align to BG0's map position.
- Dynamic actors and static props: allocated EWRAM objects with a ROM vtable
  at `+0x00`, byte `+0x08` equal to `0x28` (`0x27` for lobbed projectiles),
  y-sort key at `+0x04`, active ROM piece pointer at `+0x3C`, screen `(x, y)`
  at `+0x40/+0x44`, `CharacterDef*` at `+0x48`, and animation pointer at
  `+0x4C`. Both builds contain 13 `Actor`-derived vtables.
- Global `Player*` singleton: stored in IWRAM (`0x03001FA8` on ALFE,
  `0x03001390` on ALFP). `FieldMemory` locates its address from ROM code by
  matching `Player::~Player()`'s unique Thumb prologue (cross-checked via
  `vtable[0]`), covering all five playable heroes and forms including the
  overworld subclass.

## Cartridge maps, chunks, and area tables

Discovered by `src/gba/FieldChunks.cpp` and `src/gba/FieldAreas.cpp`:

- Layer resource (`layer_obj +0x08`): width and height in 32×32-tile chunks at
  `+0x14/+0x15`, followed from `+0x18` by row-major ROM chunk pointers.
- Chunk format: `u32 kind`, `u32 size` (`0x800`), then payload. `kind == 0` is
  raw bytes; `kind` 1 and 2 are an MSB-first bit-LZ stream packed in
  little-endian 32-bit words (`1` literal; `01` interleaved-gamma match; `000`
  7-bit distance + 2-bit length, distance 0 = control; `001` 4-bit special
  code). Re-check with `python3 tools/probe/field_chunks.py ROM STATE.ss...`.
- Area table: contiguous `0x38`-byte entries (~327 field areas, 336 `FieldMap`
  structs on ALFE, 335 on ALFP). `+0x00` points to 1–4 `FieldMap*` story or
  season variants; `+0x0C` holds `region = byte 0` and `local_sub = byte 1 - 1`.

| `FieldMap` offset | Contents |
| --- | --- |
| `+0x00` | `BLDCNT` (`u16`), `EVA`, `EVB` |
| `+0x04` | BG0–BG3 priorities |
| `+0x08` | Max camera scroll; walk-map size is `((max_x + 240) & ~7, (max_y + 160) & ~7)` px |
| `+0x0C`, `+0x10` | Animated tile sets: `u32 hdr` (`nframes = hdr & 0xFF`, `ntiles = (hdr >> 8) & 0xFF`, `vram_slot = hdr >> 16`) and frame pointers (`u32 delay` + kind-1 LZ stream of `ntiles * 64` bytes) |
| `+0x14..+0x20` | BG0–BG3 layer resources (words `+0x04/+0x08` scroll rate, `0x400` = 1:1 terrain; `+0x0C/+0x10` offset in 1/1024 px) |
| `+0x34`, `+0x38` | Compressed `0x2000`-byte static walk map and blast map |
| `+0x40`, `+0x44` | Exits: handler (`+0x00`), walk-px trigger box `x0,y0,x1,y1` (`+0x08`), `+0x10` (`dir` 0=S 1=N 2=W 3=E, `dest_region`, `dest_sub`), destination `x, y` (`+0x14`) |
| `+0x48` | Delta-encoded `u16` tileset manifest (`slot 0 = d[0]`; `gid += d[i] + 1`; `bank = gid >> 8`, `tile = gid & 0xFF`) |
| `+0x4C` | Compressed `0x4000`-byte 8bpp tile banks (167–168 banks); neighbour maps assign different VRAM indices to shared graphics |

There is no scenery object list in ROM; buildings, trees, bridges, and fences
exist only as BG art or map-placed static sprites.

## Cliff encoding, blast maps, and tile materials

Maps store no explicit elevation. Three structures encode outdoor terrain
(`src/gba/TileMaterial.h`, `src/gba/GroundTiles.h`, `src/voxel/TerrainPlan.cpp`):

- Blast map (`FieldMap +0x38`, mirrored in EWRAM beside the walk map): stops
  energy blasts while letting them pass over the foot of rising walls. Going
  north from open ground into a rising wall, the walk-blocked/blast-open foot
  strip is 3 rows deep (mode, 57% of columns); going south over a drop it is
  0 rows deep (62%). Present on 234 maps; 92 village/room maps leave it open.
  Along walls running due north it yields no foot strip.
- Over-walker overlap: higher ground in front draws on BG1 over walkable cells
  for 2–4 rows (91% of columns) regardless of height (correlation 0.17).
- Ground tiles (`src/gba/GroundTiles.cpp`): across all maps (42,919 unique
  tiles), any tile the walker crosses on >= 8 cells and > 5% of its placements
  identifies ground (covering 85% of blocked outdoor ground). Rooms are framed
  by >= 17% solid black cells (outdoor maps have <= 3).
- Stitched borders: 214 stitched outdoor map pairs span 10,231 border cells;
  40 of 392 links are one-way. Decoding maps individually leaves >= 2-tile
  disagreements on 25% of border cells; decoding stitched sheets together
  reduces that to 9% (5% after border sharing).

![Walk map vs blast map cliff strip: red blocks both, blue blocks walking only](images/blast-map.png)

All field BG tiles use one 256-colour master palette (`src/gba/FieldPalette.cpp`),
so palette indices identify materials consistently across both ROMs:

| Palette entries | Material | Measured signal |
| --- | --- | --- |
| 14, 27, 94, 95 | Cliff rock | Entry 27 is 10.1% of blocked cliff pixels vs 0.2% of walkable ground |
| 14, 27 vs 21, 22, 91, 92 | Shaded vs lit rock | Light comes from the west: east-facing walls are 81% shaded vs 36–55% on west-facing walls |
| 175 | Plateau rim-stone outline | 94% of pixels within 2 px are `is_rim_stone` entries |
| 72, 73 | Falling water streaks | 98% of waterfall cells, 19–31% of foam, 0% of pools |
| 66, 67 | Ice | Frozen lakes in region 13 only (plus 3 cells in 6/1) |
| 1, 13, 14, 102 | Dark rock / cave mouths | Cave openings (>= 40/64 px dark, 3–7 wide, <= 4 tall) |
| 2 | Snow | 52–65% of snow-field pixels vs 2–6% of roads |

## Sprites, OBJ palette, and character descriptors

Measured across both ROMs (`src/gba/Decode.cpp`, `tools/assets/lib/rom_sprites.py`):

- OAM `attr0`: y (bits 0–7), affine (8), hide/double-size (9), mode (10–11),
  mosaic (12), 256-colour (13), shape (14–15). `x >= 256` and `y >= 160` wrap
  negative. OBJ tile numbers count 32-byte units, so 8bpp sprites step by 2
  per 8×8 tile. UI sprites use priority 0; field actors use priority 2.
- Every walker carries a black contact ellipse at the bottom of its sprite
  (rows 28–31 of a 16×32 walker); feet sit at its vertical middle.
- Frame records use the same 4-byte-aligned `(u32 kind, u32 decoded_size,
  payload)` bit-LZ format as map chunks (not GBA BIOS LZ77).
- Piece tables: contiguous runs of >= 4 12-byte structs
  `{i8 dx, dy; u8 w, h; u16 attr0, attr1; u32 record_ptr}`. Both builds hold
  612 sprite sets (8,309 pieces).
- Master field OBJ palette: fixed 256-colour RGB555 table starting with 8
  primary entries (`1f7c 0000 ff7f 007c e003 1f00 e07f 1f64`), unique in both
  ROMs. Both builds yield the exact same 7,300 non-semi-transparent sprite
  FNV-1a signatures (`src/assets/Signature.h`).
- Character descriptors: runs of >= 4 piece pointers in 4-direction groups
  (`0` south, `1` north, `2` west unflipped, `3` east H-flipped). Both ROMs
  contain 345 descriptors in alphabetical order, including 20 contiguous
  playable hero form blocks (3,439 unique non-semi-transparent signatures).

## Pause menu, Switch Characters, and ROM text

Discovered by `src/gba/GameMenu.cpp` across all five languages:

- Display state: Mode 0, OBJ off (`DISPCNT & 0x1F07 = 0x0E00`; `0x0F00` with a
  BG0 confirmation box). BG2 holds the page, BG1 rails and shoulder buttons,
  BG3 clouds. Fades move `BLDCNT`/`EVA` only (`3E5F`/`2F4F` open/close, `0844`
  page turn, `2C4E` confirmation darken) while the palette stays fixed.
- Pause page heap object (EWRAM, words from `i`): `i`/`+5` left/right buttons,
  `+10`/`+17` L/R buttons, `+24` active tab, `+25` next page (`0xFF` none, `0`
  field, `1` prev, `2` next), `+26/+27` list class and chosen row (options
  stores row at `+26`), `+28/+34` up/down buttons, `+40` entry count then
  entries (items: `{count, item_ptr, index}`; journal: 43 active + 43 done
  slots). Button records hold `{class, page, state | id << 8, vram, picture}`
  with state `0` active, `1` pressed, `2` grey.
- Switch Characters (`DISPCNT & 0x1F07 = 0x1E00`, `BLDCNT = 0x3E5F`): EWRAM
  heap object (`0xD8`–`0x120` B) with `{vtable, pad, count, 6 * {fighter_id,
  actor_ptr}, chosen, chosen_actor}` at `+0x00` and an embedded menu page at
  `+0x50` (4 buttons at `obj + 0x88`). Slot actors hold `CharacterDef*` at
  `+0x48` and facing at `+0x10` (`0` available, `1` turned away).
- Party state (IWRAM): six 28-byte records (Gohan, Piccolo, Vegeta, Trunks,
  Goku, Hercule): HP, max HP, EP, max EP (`u16`), STR/POW/END (bytes 11, 13,
  15), XP (`u32` at 16), unlocked techniques bitmask (`u32` at 20: bit 2 melee,
  bit 3 energy, bit 4 special). Settings (text speed, sound, music, 0–8) lie
  `0x14` B before the party on ALFE and `0x158` B after on ALFP (with language
  as a fourth byte).
- Cartridge menu tables: three fonts (256 halfword offsets starting at 256,
  each glyph `{width, col_halfwords..., 0}`), text pointer table starting with
  `Yes`, `No`, `Start`, `Options` (stride 1 on ALFE, stride 5 languages on
  ALFP), 56-byte item records (sharing field sprite signatures across builds),
  XP level table (`0, 50, 150, 325, ...`), and 64×64 portrait pointers.

## Field movement mechanics

Measured in 2D mode for `src/input/CameraRelative.cpp` (`AnalogWalk` fallback
when `FieldMemory` is absent) and `src/app/WalkSteer.cpp`:

| D-pad input | Motion |
| --- | --- |
| One cardinal held | 1.25 px/frame |
| Two axes held (diagonal) | 1.25 px/frame per axis (unnormalised) |
| Minor axis duty cycle `t` with cardinal held | Heading `atan(t)` off cardinal; sprite keeps cardinal facing |
| Double-tap one cardinal (run) | 2.5 px/frame; continues across a 1-frame gap or minor-axis taps (max `atan(0.5) = 26.6°`); ends if major key changes |
| Blocked cardinal | 0 px/frame; adding minor axis slides at 1.25 px/frame |

![Closed-loop D-pad steering paths per camera yaw](images/voxel-analog-walk.png)

## Unverified areas

- Whether any late-game field area uses 4bpp BG tiles.
- Rare battle, menu, or affine-room `DISPCNT` transitions in later chapters.
