# Presentation Rules

Current-state specification of how the voxel view is built from GBA PPU, OAM, EWRAM, and ROM state.
Sections follow the runtime pipeline from frame pacing to UI overlays. Hardware measurements:
[game-format.md](game-format.md). Debug flags and switches: [debugging.md](debugging.md).

## Contents

1. [Game time comes from the clock, not from presents](#game-time-comes-from-the-clock-not-from-presents)
2. [Mostly-black frames stay 2D, rooms do not, and fade-ins recover pack rules](#mostly-black-frames-stay-2d-rooms-do-not-and-fade-ins-recover-pack-rules)
3. [Tile graphics stream while the map scrolls](#tile-graphics-stream-while-the-map-scrolls)
4. [The world is the ring buffer, placed right](#the-world-is-the-ring-buffer-placed-right)
5. [The game's walk map says what blocks the walker](#the-games-walk-map-says-what-blocks-the-walker)
6. [The next map is built before he enters it](#the-next-map-is-built-before-he-enters-it)
7. [Outdoor terrain stands on the walk map](#outdoor-terrain-stands-on-the-walk-map)
8. [Heights come from the oblique projection](#heights-come-from-the-oblique-projection)
9. [Art drawn over the walker on cells he can enter is ground](#art-drawn-over-the-walker-on-cells-he-can-enter-is-ground)
10. [A path through a gap in a ridge is a pass, built as stairs between its faces](#a-path-through-a-gap-in-a-ridge-is-a-pass-built-as-stairs-between-its-faces)
11. [A level once shown stays](#a-level-once-shown-stays)
12. [Objects stand up from the walk map](#objects-stand-up-from-the-walk-map)
13. [Trees](#trees)
14. [Character-sized objects use .vox models](#character-sized-objects-use-vox-models)
15. [Never emit two coincident faces](#never-emit-two-coincident-faces)
16. [Upright faces fade by the art they project onto](#upright-faces-fade-by-the-art-they-project-onto)
17. [A layer the PPU alpha-blends over the others is light](#a-layer-the-ppu-alpha-blends-over-the-others-is-light)
18. [Outdoor sky, sun, and glowing windows follow the selected clock](#outdoor-sky-sun-and-glowing-windows-follow-the-selected-clock)
19. [Actors are depth-tested voxel volumes standing on the lifted ground](#actors-are-depth-tested-voxel-volumes-standing-on-the-lifted-ground)
20. [Energy attacks are light](#energy-attacks-are-light)
21. [Camera default is screen-anchored](#camera-default-is-screen-anchored)
22. [The D-pad follows the camera](#the-d-pad-follows-the-camera)
23. [The pause menu is drawn anew from the game's own data](#the-pause-menu-is-drawn-anew-from-the-games-own-data)
24. [Dialogue boxes modernize the GBA frame](#dialogue-boxes-modernize-the-gba-frame)
25. [The command bar is an app overlay](#the-command-bar-is-an-app-overlay)

## Game time comes from the clock, not from presents

Emulation advances at 59.7275 Hz from wall-clock time rather than display present counts.

- `FramePacer` locks to 60/120 Hz vsync, catches up at most 6 late frames per tick, and sleeps
  when occluded or off-vsync.

Files: `src/app/FramePacer.h`, `src/app/AppLoop.cpp`.

## Mostly-black frames stay 2D, rooms do not, and fade-ins recover pack rules

Only active Mode 0 field scenes enter the 3D world view, and signatures always decode through the
unfaded ROM master palette.

- `looks_like_field()` requires Mode 0, OBJ on, BG3 + >= 1 other BG, standard char/screen bases,
  and no whole-screen menu alpha blend (BG0 off, `BLDCNT` mode 1 over BG1–BG3+OBJ, `EVB = 0`).
- Frames > 90% black stay 2D; frames > 55% black stay 2D only when the on-screen walk map is
  uniform (all open or all blocked), keeping dark-bordered rooms 3D and story-intro screens 2D.
- Mode 1 affine world-map flight matches the flier via unfaded colours and applies live fade tint
  (`Renderer::draw_flight`).
- A cutscene that has a field's layers but no walk map is a painted picture (the death screen): its
  layers stay as painted, its figures and glass boxes are models in front of them, and the game's
  fade covers both (`Renderer::draw_picture`). Fully covered sprites do not block glass boxes.
  For sprite-free pictures a matching layer silhouette can replace the composition with animated
  pack models. Alternate silhouettes share the same fire while each walking pose follows
  its own mask. Unmatched pictures keep their original art. A single stationary, opaque
  foreground tile covering the whole screen also uses the picture path with a live field heap.
- A solid-colour frame covers all models, except during seamless crossings that suppress the fade.
- `FieldPalette` locates the master palette via `[BG ptr, OBJ ptr, 0x05000200]` (PRAM/EWRAM/ROM
  fallback); per-frame PRAM fits `out = in * scale + bias` for clean black/white fades.

Files: `src/gba/Decode.cpp`, `src/gba/FieldPalette.cpp`, `src/render/Renderer.cpp`, `src/render/RendererPicture.cpp`.

## Tile graphics stream while the map scrolls

Only changed VRAM tiles re-decode, and terrain rebuilds key on content hashes rather than fades or
tile animation.

- `TileArray` tracks `sig_version` through the unfaded palette so fades never invalidate terrain.
- Tiles changing 3 times within 96 updates mark animated for 240 updates and draw flat unless
  mapped to a water surface (such as a fountain jet).
- ROM-table areas build from cartridge tiles and ROM animated-tile lists, keeping animated wall
  screens stable.
- Terrain checks rebuild on world revision, area, snapped window, or (off-ROM) `tiles_read`
  change, skipping builds whose `terrain_content()` matches live terrain. Detail-centre moves
  reuse the last pre-dome height solve.
- Active-area windowed rebuilds run off-thread over copied state while previous terrain (padded 8
  tiles past view) stays drawn; uncached entries and headless captures build synchronously.

Files: `src/render/Atlas.cpp`, `src/render/RendererTerrain.cpp`.

## The world is the ring buffer, placed right

`WorldMap` places each world BG layer's 32×32 ring buffer into a sparse 16×16-tile cache anchored
to walk-map coordinates.

- ROM-table areas (`FieldAreaIndex`) read map identity and camera from work RAM with world tile
  `(0, 0)` at walk-map origin, so live and pre-built maps match cell for cell. Ground is the whole
  map's floor layer (`WorldMap::rom_ground`), even when off-screen (clouds over Kami's Lookout).
  Only the visible 240×160 px refresh from VRAM; a ring buffer disagreeing on > 20% of shown cells
  skips copy as mid-transition. Filler ground uses the whole map's modal tile.
- During cutscenes on another map, `live_walk_map` picks the third of three consecutive IWRAM
  pointers to `0x2000`-byte blocks, falling back to the block after the layer objects.
- Off-ROM maps reset on scroll jumps > 64 px, ground-layer or ROM-resource change, > 20% cell
  disagreement, or return from non-field with < 32 overlapping cells, recovering in place when a
  deeper opaque 1:1 layer covers the floor (> 2× denser, >= 512 tiles). Mode 0 scenes without
  EWRAM field-layer objects fall back to 2D.
- Blended and parallax layers (ROM scroll rate != `0x400`, or drifting scroll vs ground) never
  serve as ground or reset cache. Under-walker layers (`priority >= 2`) beat over-walker layers
  (`priority < 2`). Non-light layers behind ground (`WorldMap::behind_ground`) draw behind cutouts
  and never classify as walls; blended parallax behind floor excludes on frame 1. Valley relief
  samples the densest complete cartridge block; cloud platforms use two sky layers beneath.
- Whole-map loading (`FieldChunks.cpp`) decodes all 32×32 raw/bit-LZ chunks from each layer
  object's `+0x08` resource, falling back to the 2×2 EWRAM chunk window (64×64) and live VRAM.
- Stitched outdoor neighbours (`--no-stitch-maps` / `LOG2V_STITCH_MAPS=0` disables; rooms never
  stitch): outer-edge exits <= 32 px from the edge decode off-thread into a 16-area LRU cache with
  own 64 KiB tilesets and animated tiles (phase-locked to live VRAM when sharing art/slots, else
  ticked by ROM delay). Equal-span reciprocals mark a slide handler; one-way or mismatched exits
  on a slide handler slide when walk-map seam fit ties or beats trigger midpoint. Two maps past
  one edge with passages > 32 px apart both stay, clipped at midpoint (`clip_lo/hi`, `uClip`).
- Planned neighbours align `(Y, Z)` via shared `PlanLand` zero (`seam_dy`); unplanned ones use
  median open-walk seam height. Neighbours pad only stitched edges solid (unless edge fill is on),
  suppress outer drop rims on stitched seams, emit inset rock skirts down to `-kMaxRunRows` on
  off-path drops (starting at 0 when foot row is blank; omitted under level-0 open water), extend
  north-seam plateau tops to the neighbour's first row, and cast sun shadows. `beyond_maps` draw
  one hop past neighbours (including diagonal border-sharing maps on fresh loads). Edge-clipped
  trees stand up to 8 tiles past the edge in play where roots touch plain ground, or on blocked
  ground under their crown on overlooks/standalone renders.
- Seamless crossings (`SeamCrossing.cpp`, `AppCrossing.cpp`): instead of the 77–97-frame fade/step
  exit, the player strides smoothly across the 24–39 px gap while the game runs unseen at 8
  ms/frame, landing at `seam_landing` using unseen stride poses (`SeamCrossing::learn`), standing
  on `stand_on_land`, carrying camera (`AutoCamera::carry`) and runs, with `SoundStream` playing
  continuously then crossfading to the best-matching point on landing (never dropping queued
  audio). Neighbours build at 160 px, foresight at 200 px; rooms and doors keep fades.
- Opt-in edge fill (`LOG2V_EDGE_FILL=1`, off by default): on whole-ROM outdoor maps without blank
  or opaque-black perimeters (palette `#000000`, never transparent colour 0), unstitched blocked
  border bands tile outward at best period for `max(8, 22 - band_depth)` tiles (`filler`),
  skipping stitched and `beyond_maps` boxes. Non-periodic bands (< 25% match) repeat only their
  outer line. Objects stop at filler; filler scraps < `kMinVotingRegion` (8) walled by rock merge
  (`absorb_fill_scraps`). South faces end at `rom_extent`; west/east fill copies its border
  column's solved cell; flat foot fill rock marks `ArtCell::bare` (`hide_flat_fill_rock`).
- Void and indoor detection: blank ground marks past the map edge. Connected solid `#000000`
  (`TileRole::Void`) masses >= 24 cells or touching the edge mark `ArtCell::outside`; smaller
  enclosed black patches stay wall art. When >= 20% of a room's outline is black, blank joins void
  (`join_blank_to_void`) and `nothing_beyond` suppresses outer ground. `indoors()` holds in room
  mode or when `outside * kIndoorGroundPerVoid >= ground` (`kIndoorGroundPerVoid = 4`, >= 25%).
  Enclosed maps inherit walls across blocked holes between explicit walls and keep open
  auto-classified floor continuous across underlying rock.

Files: `src/scene/WorldMap.cpp`, `src/gba/FieldChunks.cpp`, `src/gba/FieldAreas.cpp`, `src/render/RendererNeighbors.cpp`, `src/app/SeamCrossing.cpp`, `src/app/AppCrossing.cpp`, `src/app/SoundStream.cpp`.

## The game's walk map says what blocks the walker

Walkable collision is live EWRAM OR the cartridge's static walk map, with unreachable live-opened
pockets kept closed.

- `FieldMemory` locates the 3–4 EWRAM layer objects (`0x2030` stride) and 256×256-bit walk map by
  structure.
- `WorldMap::walk()` ORs live EWRAM with `FieldMap +0x34` so NPCs on roads/bridges never read as
  scenery while dynamic gates still block. Off-ROM maps open actor-blocked cells matching nearby
  ground (`open_actor_footprints`).
- Live-opened cells disconnected from reachable open ground stay blocked (`UnreachedWalk`), so an
  actor leaving a wall cannot carve a stairway through it.

Files: `src/gba/FieldMemory.cpp`, `src/scene/WorldMap.cpp`, `src/scene/UnreachedWalk.cpp`.

## The next map is built before he enters it

Approaching an exit pre-builds terrain, stitched neighbours, and cast actors off-thread,
committing on entry only if the live content hash matches.

- Within 200 px of an exit trigger (or ~30 black frames ahead when EWRAM names the next map),
  `RendererForesight` builds terrain, props, and near cliffs around arrival, then neighbours.
- On entry, `terrain_content()` hashes every cell, walk bit, tile, rule, and seam; equal hashes
  upload via `apply_terrain()`, while mismatches rebuild cleanly (no near-matches).
- Dynamically opened arrival walk bits persist per `(map, source_map)` across launches. Live
  rebuilds with unchanged content hash skip (ignoring patrolling enemies toggling walk bits).
- `RendererCast` loads and meshes actors named in work RAM ahead of draw, active pose frames first.

Files: `src/render/RendererForesight.cpp`, `src/render/RendererCast.cpp`, `src/render/RendererTerrain.cpp`, `src/render/TerrainBuild.h`.

## Outdoor terrain stands on the walk map

Outdoor ROM maps keep every cell on its walk-map row (`z = y`), solve heights jointly across
stitched sheets, and sculpt cliffs and water at 1 voxel per pixel. Rooms, caves, void-framed
non-cliff/non-wood scenes (`lay_level`), floating space fields, and off-ROM maps use the oblique
solver below.

- Every cell stays at `z = y`; height lifts vertically only, and actors, props, trees, lights,
  camera, and neighbours share `HeightModel::depth_shift` and `stand_point`. `compute_terrain`
  uses ROM layer order and closes enemy-cleared walk bits over rock/water (`close_footprints`).

| Cell class | Classification rule (`HeightPlan.cpp`, `TileMaterial.h`) |
| --- | --- |
| Rock | Blocked, >= 13/64 rock px, >= 10% of mass carries a cliff-kit tile (< 12-cell masses go to objects first and ignore kit tiles that are ground elsewhere; <= 3-col trunks under leaves stay trees). Blocked falling water counts as rock; rock inside a prop box stays cliff when < 1/3 of box is rock. Brown soil tiles appearing >= 3 times alone in ground are excluded. |
| Water and bridges | >= 32/64 water px (>= 50% streaks = falling water; foam and ice are level; pools continue under shore leaves via `join_pools`; walkable water > 1 cell deep = ford). `span=` props and >= 3×3 walkable plank strips over water (`find_painted_decks`, `open_bridges`) keep water below and deck at bank height. |
| Ground and tops | Blocked cells with `GroundTiles` (2×2 minimum on overlays). Blocked over-walker art showing ground, pale rim stones (`is_edge`, distinct from brown logs/bricks), or cliff forms a plateau top (closing ringed open cells >= 25% covered via `close_ringed_tops`). |
| Objects, walls, forests | Objects/trees stand on the levelled map first (3:1–5:1 unbacked strips drop to 2-tile rails; unmatched leaf masses with tip/crown/trunk become cliff trees via `stand_cliff_trees`; >= 5-cell lines <= 2 thick of non-floor tiles between floors stand 2 tiles high as fences via `stand_fences`). Masonry >= 4 cols wide over walkable floor (`PlanWalls`) stands to its row count, copies repeating patterns onto hidden sides (`find_wall_patterns`), and keeps floor behind (`ground_behind_wall`); masonry supporting an upper floor/rail over water or lower floor forms a basin cliff with stairs at gaps. Ground-layer crown patches >= 24 cells with < 80% crown border mark lower sunken forests (`find_lower_forests`, `ArtCell::sunken`). |

| Stage | Solver rules (`TerrainPlan.cpp`, `PlanLand.cpp`, `PlanHoles.cpp`, `PlanRim.cpp`, `TerrainSlopes.cpp`) |
| --- | --- |
| Height votes | Surfaces split at rim stones and solve together. Rock votes <= row count + prop-hidden rows (`Link::spare`); runs > 24 rows vote only if >= 6 adjacent cols share top and bottom (`find_straight_faces`). Over-walker overlap votes +3 unless firmer faces override (`believe_faces`). |
| Side walls and spurs | Side walls rise >= 8 (or row count) where blasts enter their foot or west-lit shading shows a facing wall (read past 3 rim cols when >= 8 wide); >= 5-wide off-map spurs decouple flanks (`find_strips`). Side walls entering blasts over 16 rows or running off-map anchor to adjacent floor unless rim-lined; rock <= 6 wide between grounds anchors to lower (`find_feet_beside`). Flanked hillside spurs rise to cliff rows and taper (`raise_spurs`). |
| Tops, floors, verges | Tops level except along paths climbing >= 6 tiles (`choose_leaning`), above hidden ground (`raise_rims`, `raise_ledges`). Floors flatten (`flatten_floors`, `follow_floors`), then wide fields re-level (`level_fields`, flattening < 3-tile drops while keeping `find_dead_ends` and `keep_shares`). Unlined verges match floor (`join_verges`); ground past >= 6 rim stones rises >= 2 (`raise_lined_ground`); ground >= 4 rows north behind rim stones drops >= 2 (`lower_ground_behind_stones`, `keep_below`). Scraps <= 10 cells and small props unify (`calm_scraps`, `fill_pits`, `level_round_objects`, `stand_small_models`); road paving <= 2×6 takes road (`pave`); gates/stones <= 40 cells take the path behind. |
| Pools, bridges, woods | Pools keep one level below shores (>= 3 below rimmed backs, >= 2 below rimmed banks, level with rimless beaches via `level_shores`; off-map seas > 40 cells share one level via `level_seas`; fords match pool; internal rim crossings raise 1 tile as kerbs). E–W bridges >= 3 rows tall sit at painted height over water. Narrow links between levels become ramps (<= 1 tile/step). Trees behind rim stones drop 3; woods between levels slope (`slope_woods`); sunken forests drop by tree height; trees hidden past mid-crown drop (`find_tree_ground`). |
| Upright cliffs | Cliffs lean 5:1 (`stand_cliffs`), anchored at foot where walked/in water and at brink where walked only above. Walked-both-sides cliffs show a 1/4-height brow (1/2 on straight cliffs > 12 tiles), tapering into trees (`carry_brows`). Long mountainsides rise evenly (`find_mountainsides`); unseen tops rise 8–12 (`raise_unseen_tops`); hidden feet follow adjacent walls (`stand_beside`, `join_falls`); off-map drops reach sea (>= 8 down) or painted depth (capped by width past 12); level slivers (< 3 wide) rise <= 3 (1.25 at cliff ends, 0 under leaves); notches and 1-wide >= 4-long slots fill (`fill_notches`, `fill_slots`); >= 2-row overhanging tops form outcrops; waterfalls over paths leave 3.5 tiles headroom. |
| Holes and rims | Cave mouths (3–7 wide, <= 4 tall, >= 40/64 dark px, rock above and beside) and rock arches close during solving (>= 2 tiles cave roof) then carve open (`PlanHoles`, `PlanCell::vault`, `way_into_cave`). Cut-off sides drop 1 block below ground or deeper neighbour (`cut_side_foot`). Overlooks over painted parallax land hang a 21-tile cliff leaning 24 px (`PlanRim`). |
| Stitched sheets | Stitched maps decode as one sheet on one zero (`PlanLand`, `PlanAtlas`) with 4-cell sculpted borders; non-fitting variants decode afterwards against `PlanMap::known`; story-altered maps re-decode only changed cells (`decode_changed`). Exit offsets <= 3 cells off align by painted borders (`SeamFit`). Borders slope halfway to `PlanBorder` (`corner_height`), unseparated blocked ground leans up to 4.5 tiles (`lean_to_neighbours`), walkers stand on the drawn slope (`ground_on_plan`). |
| Tops, slopes, reveal | Overhanging tops shift south onto their own cells (`lay_tops`, front slope <= 2.3 tiles/row). `TerrainSlopes` sculpts rock, edges, and waterfalls at 1 voxel/px; side/unpainted faces quilt rock from the map (`RockTexture`) or the ROM's first wide cliff (`CommonRock`). Cliff-less maps sculpt edges where rim stones cover >= 2/3 of the edge; cliff-top ground shows 3 px turf over rock. Hidden ground borrows the nearest matching field pattern (excluding `odd_tiles` and paving), keeping BG3 behind models (`find_ground_behind_models`) and ignoring overhang tops (`shows_top`). Water lies level in pools, drops down slopes (`find_drop`), and floats painted decks (`lay_decks`). Camera-to-player occlusion opens a 34 px dithered hole (`update_reveal`), showing shaded ground (`lay_ground_under_cliffs`) with dark backing (`darken_inside`). |

![Walk map vs blast map cliff strip](images/blast-map.png)

Files: `src/voxel/HeightPlan.cpp`, `src/voxel/TerrainPlan.cpp`, `src/voxel/PlanLand.cpp`, `src/voxel/PlanHoles.cpp`, `src/voxel/PlanRim.cpp`, `src/voxel/PlanWalls.cpp`, `src/voxel/HeightEdges.cpp`, `src/voxel/TerrainRaise.cpp`, `src/voxel/TerrainSlopes.cpp`, `src/voxel/RockTexture.cpp`, `src/voxel/RockPaints.cpp`, `src/render/PlanAtlas.cpp`, `src/render/CommonRock.cpp`, `src/gba/TileMaterial.cpp`, `src/gba/GroundTiles.cpp`, `src/gba/SeamFit.cpp`.

## Heights come from the oblique projection

Maps outside the walk-map plan (rooms, caves, floating space fields, non-plan scenes, off-ROM
maps) infer height `h` from wall column runs and lift `(x, y)` to `(x, h, y + h)`.

Constants: `kMaxLift = 62`, `kMaxRoofLift = 64`, `kMaxRunRows = 24`, `kMinFaceTiles = 3`,
`kFirmColumns = 4`, `kOverMesaRise = 8`.

- Vote filtering (`HeightVotes.cpp`): runs of `3..kMaxLift` wall cells between >= 8-cell
  non-filler regions (or south foot filler) vote drop `h`; same-level runs lie flat. Pure
  `over_layer` runs never vote south drops; art under a 64/64 opaque non-light layer is ignored.
  Runs steeper than 3 rows/col along their upper region, contradicted by more thin-rim (1–2 row)
  cols N->S, 1–2 col runs of 3 rows, and 1–2 col votes lifting water over land do not vote.
- Region placement (`HeightRegions.cpp`, `HeightVotes.cpp`): ±1 votes reinforce into a maximum
  spanning forest preferring firm edges (>= 4 cols); levels 1 tile off a 4× larger level snap to
  it. Without votes, floor anchors at 0 before >= 64-cell `over_mesa` plateaus anchor at
  `kOverMesaRise`. Unplaced regions propagate across standing art (radius 4 then 12), open floor,
  or north thin rims; water bays inherit nearby water or lowest touching level. Blocked ground
  behind >= 3 raised thin rims drops unless backed north by a higher plateau. Valleys between a
  firm south cliff and >= 4 south thin rims align the two ledges. Opaque (>= 62/64 px) non-light
  layers occlude water; coastal canopies inherit nearest dry bank.
- Rims, summits, hanging cliffs, and brows (`HeightLift.cpp`, `TerrainGrid.cpp`):
  - Tall runs beside a lower terrace split at the flank (within 2 cols of 4+ lower rows, 3 on
    double cliffs, or across a walkable lobe).
  - North-edge summits: blocked runs from north edge (>= 8 rows, or 3–7 explicit rock rows with
    north fill, suppressed on stitched south neighbours; >= 3 half-wall rows or 2-row scraps in
    void-framed caves) rise to `kMaxLift` (`ArtCell::summit`), level side by side
    (`level_summit_runs`), and build a back body to the north map edge using foot ground or
    sand-capped cliff art. Non-cave sand-cap kits on tall rock tops emit a value-noise `full_cap`
    (`sand_noise`).
  - South-edge hanging cliffs reserve headroom below lowest floor for the longest firm run
    (keeping 12 tiles below `kMaxLift`), absorb 1-cell specks (`absorb_hanging_cliff_specks`),
    hang faces under deep crowns over >= 3 rock rows, and settle plateau-edge crowns onto lower
    neighbours (`south_tail`).
  - Concave bays (`ha == hb`) split and fill with phase-matched ground. Short outdoor faces over
    open paths anchor at their bottom row and reach up; faces keep <= 1 walk-open foot row when
    >= 3 blocked rows stay above.
  - Per-pixel rim carving flood-fills transparent cliff-rim `Deco` (`rim_mask`) to match 24×24
    SDFs; mixed turf/rock brows carve along rock pixels (`art_brow`) and hang art grass fringes
    (`CliffColumn::fringe`) without a bevel lip. Side-on explicit rock bands (>= 6 rows) stand at
    their top (`stand_side_on_rock_bands`); 1–2 col sunk `Deco` slits (>= 3 rows) close flush
    (`close_deco_slits`); >= 3 folded side rock tiles on one row join intervening rock.
- Hidden strips (`TerrainGrid.cpp`, `GroundPattern.h`): rows behind raised blocks continue
  phase-matched dry ground within 24 cols or synthesize the level's repeating `(Px, Py)` pattern
  (repeating water where floor is water).

Files: `src/voxel/HeightModel.cpp`, `src/voxel/HeightRegions.cpp`, `src/voxel/HeightVotes.cpp`, `src/voxel/HeightLift.cpp`, `src/voxel/TerrainGrid.cpp`, `src/voxel/GroundPattern.h`.

## Art drawn over the walker on cells he can enter is ground

World layers with lower PPU priority than OBJ actors (`WorldMap::over_layer`, latched 30 frames
per area) represent canopies, roofs, or overhangs rather than walls.

- Trailing `Walk::Open` foot rows on lifted cliffs keep walkers at `below_stand`. Over-walker runs
  with unknown cells above, over blended water, or at map edges stay flat, except lone 1-tile
  indoor posts (3–8 rows) at the south edge, which stand wrapped in their own art.
- `over_mesa` plateaus: interior blocked non-wall `over_layer` cells repeating `BG3` ground (>= 64
  cells) form mesa tops, sealing uncliffed edges (`kSealedMesa`) and rising `kOverMesaRise` (8).
  Adjacent open `over_layer` cells within 5 tiles mark `ArtCell::overhang` so `BG3` stays at
  walker level while over-layer art splats at mesa height. `align_over_mesa_north_edges` pulls
  outdoor north rims to their walk boundary unless covered art holds more cliff face than top.
- On non-fill tops, 64/64 opaque upper layers occlude lower layers. Blocked strips beside cliffs
  (`side_flank`) skip `HeightObjects` and borrow adjacent ground; folded bands (>= 2 cols) between
  lower ground and an `over_mesa` carve recesses along median-5 visible rock scanlines.
- Outdoor gaps whose open approach rejoins the upper region form recessed doorways (no drop vote;
  >= 3-col agreement unifies the ridge); dark thresholds (3–8 open tiles, >= 50% black, >= 3 path
  rows between jambs) carve recessed entrances.
- `overlay_only` props before explicit `role=wall` faces clear only overlay art
  (`prop_overlay_clear`); `light=1` props match only while their light layer is active (or
  remembered in `observed_bg_mask_`).

Files: `src/scene/WorldMap.cpp`, `src/voxel/HeightRegions.cpp`, `src/voxel/HeightLift.cpp`, `src/voxel/TerrainGrid.cpp`.

## A path through a gap in a ridge is a pass, built as stairs between its faces

A narrow walkable gap between matching cliff faces bridges upper and lower regions with 45°
notched stairs.

- Qualifies when `3..kMaxPassColumns` (8) wide, <= 64 cells, separating upper `U` and lower `L`
  (`U - L >= 2`), flanked by blocked >= 5-row cliff faces (or >= 4-row walk-map faces >= 50% pack
  cliff tiles), aligned within ±2 rows or a >= 2-col ridge against a taller wall.
- Gaps opening directly to map edge or outdoor void stay flat at exit level; only void-enclosed
  indoor windows (`indoors()`) let void stand in for one flank.
- Stairs of grid depth `D` for climb `H = U - L` consume `D + H` art rows: `D = H` when the gap
  fits, else `clamp(gap - H, ceil(H/2), H)` with step `k` at `L + ceil(k * H / D)`, digging back
  into upper ground when needed.

Files: `src/voxel/HeightLift.cpp`, `src/voxel/TerrainGrid.cpp`.

## A level once shown stays

Whole-ROM maps solve heights once in a fixed window; VRAM-only areas remember firm solved levels
as the camera scrolls.

- When `WorldMap::rom_extent` covers the area, heights solve once over the whole map (clearing
  per-cell memory) and only mesh/relief detail tracks the camera every 8 tiles.
- In VRAM-only areas, `HeightModel` stores firm per-cell levels (>= 4-col votes, >= 6 tiles inside
  known world) and attaches new regions to the nearest remembered cell in the vote tree. Lifts
  store relative to window `base()`; world heights are absolute.

Files: `src/voxel/HeightModel.cpp`, `src/render/RendererTerrain.cpp`.

## Objects stand up from the walk map

Blocked art directly north of open floor (or a walkable-touching prop clear box) raises into
boxes, stepped roofs, doorways, furniture, and room walls.

- Boxes, roofs, and doorways: art north of a blocked footprint sets height; free-standing posts
  hitting a wall behind lift their over-walker rows as `overhang` and clear them from the wall.
  Outdoors (without void), deep tops step at 45° up to `kMaxRoofLift` (64) with eaves and back
  cards. Wall tops spanning <= `kMaxDoorway` (6) open cols between matching jambs (or <= 7 rows
  recessed indoors) hang flush lintels, except stairwells (< 2 arch rows, open rows < recess
  depth) which build 45° stairs, and closed wall doors (open rows >= recess depth, or overlay-free
  flat doors) which stay closed. Rock runs hang as lintels only with >= 2 over-walker bottom rows.
  Bright opaque under-walker cave exits (mean RGB >= 170, 1–3 open + 1–4 blocked rows) stay clear
  of cliff voxels at floor height.
- Open-backdrop rooms and pack relief: rooms over parallax landscapes (`in_the_open`) or clouds
  (`over_clouds`) cut sharp with no frontier fade, stripping exterior black or `role=void` borders
  (`cut_open_border`) so clear wall pixels act as windows. Pack `relief` entries (`lay_relief`)
  supply explicit floors (`f`), walls (`w`), walls hanging over an opening (`l`), stairs (`s`), copings (`c`), holes (`x`), and decks that a model draws (`d`). Floor
  under curving wall feet strips wall-only colours (`lay_floor_under_wall_feet`); room border
  trims stay in front of overlapping props (`border_over`).
- Indoor walls, furniture, and south cutaway: pieces stepping >= 2 rows south of a flanking wall
  cap at furniture height (<= 2 unless their own layer rises higher). Indoor walls adopt modal
  height across curved flanks and split wings (laying taller columns' extra top rows flat and
  holding plain wall foot behind wide shelves > `kWallReach` = 8), trim extra curved void-border
  rows, and never emit outdoor seam skirts. Where a south cutaway rim lies 2–4 rows north of the
  walk-blocked south wall, `TerrainGrid` uncovers/fills floor (including hallway runners and water
  up to the rim), shifts the flat/curved cutaway rim, doorway pockets, `bg0` rim glows
  (`light_art`), and foreground props (`prop_shift_z`) to the true walk boundary, keeping open
  floor under cutaway at rim height. Caves are exempt: the stones along their floor run up and down.
- A way out at a room's side (`SidePassage.cpp`): the picture shows the passage's north wall with its
  border right under it, while the walk map is open for 2–6 rows from that border on, or from the
  wall's last painted row on. The room's floor pattern goes on over those rows, the border moves to
  where the walk map closes, and the room's side wall next to it lies flat like the rest of that side.
  A way out to the front that is painted black between the ends of the border gets the room's floor.
- Rugs: where a model replaces furniture that stood on a rug, the rug's own pattern goes on under it
  (`rug_goes_on`); the floor under a carpet's edge never takes the carpet's colour, told apart by hue
  (`on_carpet`), not by brightness, which shading changes too.
- Non-plan ridges and void flanks: outdoor blocked `role=wall` masses >= 3 rows (> 8 steps from
  cliff votes) rise as `Face`, unifying mesas, closing <= 320-cell top pits (`fill_mesa_top_pits`),
  spreading tops <= 640 cells (`spread_mesa_tops`) and rims (`spread_mesa_rims`), and adding
  `back_stairs` behind thin ridges. Narrow (<= 8 col, >= 1/3 rock) bands running from path to void
  mark `void_side` (`drop_void_flanks`) so the edge hangs a cliff down to the overlook.
- Exclusions: masses near cliff votes, <= 2-high unoverhung outdoor pieces, runs into unknown
  cells, > 18-row map-edge forest belts, under-walker `role=ground`, and
  `forest_tiles`/`clear_ground` stay flat.

Files: `src/voxel/HeightObjects.cpp`, `src/voxel/HeightModel.cpp`, `src/voxel/TerrainGrid.cpp`, `src/voxel/TerrainColumns.cpp`.

## Trees

Standalone trunks under overhanging leaf crowns become pack `.vox` trees or procedural 1-px voxel
models.

- `HeightTrees` requires leaf pixels (`drop_false_trees` drops >= 8-cell leafless shapes), detects
  <= 3×4 stumps (searching <= `kMaxStumpRows` = 4 ground-layer cells outdoors for pine stems,
  never crossing open ground from loose overlay masonry), assigns touching crowns to nearest trunk
  across, requires bilateral overhang (keeping offset roofs as buildings), and evaluates
  edge-clipped trees by full width (`MatchedTree::beyond` seats south-clipped trunks past the
  edge).
- Matched `tree` pack entries clear root stickers by colour family and hide hanging canopy art up
  to 5 rows below the foot (`hide_hanging_tree_art`).
- Unmatched `TreeProp`s build procedural 1-px voxel models (`TreeModel`) on workers (up to 64
  cached) with exact 45°-visible front/top pixels.

Files: `src/voxel/HeightTrees.cpp`, `src/voxel/TreeModel.cpp`, `src/render/RendererTerrain.cpp`.

## Character-sized objects use .vox models

Every non-flat world structure, landmark, large furniture piece, and sprite object at least
character-sized uses an authored `.vox` model across both ROMs.

Survey coverage with `python3 tools/assets/object_inventory.py` (`<ROM>.tsv` for BG candidates,
`<ROM>.sprites.tsv` for map-placed sprites; live status via `LOG2V_DEBUG_ACTORS=1`). Full pack
syntax: [assets/README.md](../assets/README.md).

- Furniture uses `scale=0.5` (2 voxels/px), animated tiles via `frames=`/`screen=`/`overlay=`, and
  shared helpers in `tools/assets/interiors/home_shapes.py`. Items bind via
  `assets/packs/world/items.ini`. Static sprites not placed by the current area never synthesize
  off-screen (`FieldAreaIndex::places_prop`). Door sprites (`assets/packs/world/doors.ini`) place
  fronts 5 px ahead of feet to meet recessed entrances; pedestal sprites lift by pedestal height
  (`assets/packs/world/statues.ini`); stasis-pod lids animate per frame and hide actors inside.
- Fire painted as animated tiles stands as looping flame volumes (`frames=`, `shadow=0`, a warm
  `glow=`; `tools/assets/nature/make_street_fire.py`), never as a flat picture on wall or floor.
- World props (`prop`): anchor on unoccluded non-light BG tiles (ignoring replaced forest canopy,
  or occluded anchors when `under=1`), first solid rule winning. `clear_wall=` (automatic when
  `clear=` hits bottom 1–3 rows of flanked standing indoor walls) restores missing plaster from
  unmarked wall tiles (`WallPlaster`). `screen=` flattens overlapping speaker sprites onto the
  opening; `backdrop=room` disables frontier fade; `backdrop=ground` lays the map's own ground on
  past its edges, for a model larger than its map (`GroundBeyond.cpp`); alpha < 255 palette entries draw back-to-front
  after opaques without depth writes (`draw_glass`).
- Forests (`forest` / `forest_tiles`): hide 2D canopies and `clear_ground`, restore biome floor,
  and spawn `.vox` trees by anchor voting (stronger votes suppress weaker crowns inside `crown=`;
  trunk-only votes yield to crown-backed trees; `foot_walk=N` locates variable-length trunks;
  props claim a tree only on its trunk row or blocked foot). Ground canopies >=
  `kMinSunkenForestCells` (24) sink by model height (`sunken`); low-pitch `uNearFade` dithers
  leaves near the lens.
- Domes and rounded rooms: `dome` fits ellipses (`p90 - p10 >= 4` tiles, >= 80% within 2.5 tiles)
  into 256-segment inward rings with a 6 px cutaway curb (`DomeMesh.cpp`). `TerrainRound.cpp`
  replaces stepped indoor corners (straight >= 3 col or alcove shoulder, >= 4 levels, stepping
  south 2–12 cols) and convex cylindrical walls with 8 px-thick 2 px-segmented arcs sampled from
  plain straight columns, clipping floor and light layers. Indoors, a >= 5-level stood wall whose
  top row is over-walker art, or a tile the room's own border is made of, lays that row flat as a
  roof one level lower.
- 3D cliffs (`cliff` / `cliff_tiles`, `CliffMesh.cpp`): lifted faces (>= 2 tiles, skipping
  `art_brow`, `plain_cliffs`, `ramp`) sculpt via a 13-bit 2D-SDF LUT in 16×16 chunks (near <= 24
  tiles immediate, far at 2 ms/frame). Active kits merge into one 254-colour palette (columns take
  topmost matching kit). `cave=1` kits suppress cave doorway lintels, thicken walls 3 tiles into
  N/W/E void, and close narrow blocked crevices.
- Closed caves (`CaveRock.cpp`, `TerrainCave.cpp`): void-framed `cave=1` maps close into a hollow
  sloping from back walls to a low front boulder rim, wearing painted/grown rock (`RockTexture`)
  fading dark upward (`cave_light`), keeping walkable cells, models, exits (`lay_ways_out`),
  painted tunnel holes (`painted_holes`, `wall_up_holes`), and >= 5-tile bridged chasms
  (`open_chasms`, `under_bridge`) open. The pack can give a chasm (`relief` `x<level>`) and the bridge
  over it (`d<level>`): the wall behind goes on down in its painted dark, and the rock fades to black
  (`CliffField::chasm`). Walls measure >= 3 tiles above local floor (`floor_levels`).
  Blocks <= 2 tiles high under the rock, or inside a model's `clear_wall`, are not drawn. Floor that
  goes on under the rim keeps step with its two-tile pattern (`floor_near`).
  Rim stones painted over cells he walks on, within 2 tiles of void painted over him, are left out
  (`near_dark`).
- Meshing and shadows: closed `.vox` models cull hollow interiors and draw opaque CCW without
  `discard`; windowed props below `kPropLodPx` (2 drawable px/voxel) use worker half-res LOD (no
  corner AO, every occupied 2×2×2 block kept in the colour its open faces show most: a cloth one
  voxel thick hides the wood under it). Static casters cache in a 2048×2048 shadow map
  rebuilt on terrain change, > 24 px focus shift, or sun move. The 3072-px filler plane subdivides
  8×8 to avoid depth bleed.

Files: `src/assets/AssetPack.cpp`, `src/render/RendererTerrain.cpp`, `src/render/RendererModels.cpp`, `src/render/RendererCliffs.cpp`, `src/render/PropScreens.cpp`, `src/voxel/CliffMesh.cpp`, `src/voxel/DomeMesh.cpp`, `src/voxel/TerrainRound.cpp`, `src/voxel/CaveRock.cpp`, `src/voxel/TerrainCave.cpp`.

## Never emit two coincident faces

Flush layers and relief sides separate by small fixed offsets so depth tests never Z-fight.

- Per-pixel relief side walls inset 0.02 px; `.vox` props apply a small negative `glPolygonOffset`
  so landings and channels win depth ties; 3D cliff kits skip pass stair columns owned by `Terrain`.

Files: `src/voxel/TerrainColumns.cpp`, `src/render/RendererFrame.cpp`, `src/voxel/CliffMesh.cpp`.

## Upright faces fade by the art they project onto

Frontier fade dissolves via a 4×4 ordered dither from each face's projected art row, and fog
closes before mesh and void edges.

- Tops sample frontier fade from their own cell; upright faces sample from the art row they project
  onto. Standalone whole-area renders pad all edges opaque and end faces at level 0 (only stitched
  maps add below-0 seam skirts).
- Indoors (`indoors()`), fog and clear colour hold `kIndoorFog` across 70..330 px past distance.
- Outdoors, distance fog spans 0.5×..1.5× screen-top ground distance at `medium` up to
  0.92×..2.75× at `max` (capped at 1600, pulled in <= 35% in storms), closing before `mesh_radius`
  and uncovered void (`void_reach`, >= `distance + 200`, near clamped to 0.55..0.75× far).

Files: `src/voxel/Terrain.cpp`, `src/render/RendererFrame.cpp`, `shaders/terrain.frag`, `shaders/mesh.frag`.

## A layer the PPU alpha-blends over the others is light

`BLDCNT` first-target world layers never count as wall and draw in blended passes for water, light
beams, or weather.

- Indoor partial-height light layers (window beams) project flush onto standing walls, but never onto
  the sculpted rock of a cave, where they would break into strips; partial-face spray filtering applies
  only outdoors.
- Ground-priority blended layers (`WorldMap::ground_light_layer`) separate water from dry land:
  open cells bordering blocked water stay shallow water, while open paths behind falls stay dry.
  Bank rock through water votes its full drop; off-plan maps keep water flush on its bed at one
  height; cleared outdoor props keep underlying water except on bridge decks. South faces >= 3
  tall and >= 2/3 covered by water skip rock relief. Fountain `jet=dx,dy,height,reach` emits an
  animated stream and splash sampled from the live tile array when the 2-column strip is present.
- North map-edge top-cropped cliff faces beside an equal-lift plateau synthesize a flush top cap.
- Weather (`RendererWeather.cpp`): parallax blended layers >= 90% opaque and >= 85% uniform tint
  shift fog to storm slate, grade the frame (`shaders/atmosphere.*`), and draw scroll-animated 3D
  rain (`shaders/rain.*`) when bright streaks cover 0.2%–15% of pixels. Scrolling dust layers
  drive sandstorm haze; sparse flakes on an empty layer emit 3D snow.

Files: `src/voxel/Terrain.cpp`, `src/voxel/HeightRegions.cpp`, `src/render/RendererWeather.cpp`, `shaders/atmosphere.frag`, `shaders/rain.frag`.

## Outdoor sky, sun, and glowing windows follow the selected clock

`DayCycle` drives outdoor sky, sun/moon lighting, shadows, clouds, vistas, and night windows from
the local clock, a compressed game-time cycle, or a fixed hour.

- Sky (`shaders/sky.*`) blends horizon to zenith with solar/lunar halo, night stars, and
  fair-weather clouds (omitted over panoramas, space, and rooms). `sky_fog()` blends far high art
  toward sky; `hold_hue` preserves painted hues under bright noon light.
- Sun arcs East (06:00) -> overhead (12:00) -> West (18:00) tilted south; night uses a low
  southern full moon with blue light and long shadows, cross-faded at dawn/dusk, with
  upwind-extended caster bounds.
- Night windows (`WindowLamp.h`): props with `windows=` and unmodeled outdoor cyan/blue building
  glass emit deterministic flickering lamplight and ground-spill lights (`kSpillReach = 1.3`,
  `kSpillGain = 1.6`, `(1-(d/r)^2)^2` falloff, nearest `PointLightSet::kMax` fading over 72 px).
- Baked 2D shadow removal: outdoor flat ground tiles that are darkened copies (`r >= 0.80`) of
  sunlit biome ground touching a 3D caster (excluding tiles with > 8 px darker than 1/3 lit
  ground, such as drains) replace with sunlit ground; town lawns re-pass via `find_lawn`, and
  non-biome ground uses `tile <sig> lit=<sig>`.
- Distant 3D vistas (`DistantVista*`, cached per map, canyon drawn after opaques; adjacent maps
  joined to an overlook share one world-fixed vista via `RendererBelow.cpp`):

| Backdrop | Detection rule | 3D geometry |
| --- | --- | --- |
| Enclosed window | Non-blended parallax, >= 64 samples, mean luma >= 55; >= 30% white/lavender/pale blue = West City, else valley | West City streets 191 px below deck with facade/balcony (40–360 × 56–136 px) |
| Coastal town | Single backdrop behind ground, >= 4,096 non-dark px, >= 1/32 red + green, >= 1/10 white, >= 1/5 blue | Red-roofed town 230 px below cliff opening north to bay |
| Outdoor panorama | >= 25% drawn, >= 50% earth/foliage, 8 rows >= 60% sky (>= 32 px); foliage < 10% canyon, 10–50% autumn, >= 50% green | Rust-streaked canyon mesas (`shaders/vista.frag`) or river valley with 3 stepped ranges |
| Tiled land (`ParallaxRelief`) | Outdoor backdrop without horizon | Repeating 2×2-height relief 160 px below at 2 px/texel; overlooks extend kit cliffs 24 tiles down, no filler plane |
| Space (`SpaceBackdrop`, `FloatingRock`) | Non-blended backdrop >= 85% near-black, 0.1–6% white stars, <= 12% colour | Flat field (`settle_floating_field`), bent rim, dark-shelled faceted underside, 3 star layers, banded planet (live lava-crack glow), 10:00 light |
| Cloud edge (`ends_in_clouds`) | Outdoor map with no backdrop and no neighbour | Clouds beneath with solid rock sides |

![Four 3D overlook vistas](images/overlook-vistas.png)
![Floating field in space with bent rim and underside](images/space-floating-field.png)

Files: `src/render/DayCycle.cpp`, `src/render/WindowLamp.h`, `src/render/DistantVista.cpp`, `src/render/DistantVistaMesh.cpp`, `src/render/DistantVistaCity.cpp`, `src/render/ParallaxRelief.cpp`, `src/render/SpaceBackdrop.cpp`, `src/voxel/FloatingRock.cpp`, `src/render/RendererBelow.cpp`, `shaders/sky.frag`, `shaders/vista.frag`.

## Actors are depth-tested voxel volumes standing on the lifted ground

Sprites render as `.vox` models or chamfer voxel volumes anchored to the contact shadow ellipse at
the lifted ground height.

- Unmodeled opaque sprites extrude into south-facing chamfer volumes (mirrored darker back);
  semi-transparent sprites draw as flat billboards. Feet sit at the vertical middle of the black
  contact ellipse, split onto ground as a flat shadow (soft blob when absent, omitted on props and
  pads).
- Feet on the lower half of a cliff face stand at its foot (`actor_stand_point`); upper half stands
  on top (<= 1 cell south of face). Shadowless small objects painted over a cliff's first rock row
  shift to adjacent floor (`off_the_rock`). Under a two-level `span=` bridge, live BG priority
  places occluded walkers on the lower passage and deck walkers above.
- Depth bias (`uDepthBias = min(8, 2.25 / sin(elevation))`) clears ground relief, zeroed under
  `span=` bridges and behind higher-priority blended light.
- Off-screen pickups keep their OBJ graphics while their allocated world box, ROM placement,
  and graphic descriptor agree. The displayed scroll gives their screen position. Visible pickups follow OAM.
- Off-screen actors and static props synthesize from EWRAM on known terrain (`frontier >= 2`, never
  taking camera focus); broken level gates and their numbers stay hidden once visibility (`+0x10`)
  or tiles clear. Fixtures on left maps stay standing (`note_standing`). Floating 8 px damage
  numbers anchor above targets (`place_numbers`); framed 8 px HUD bars stay screen-pinned
  (`is_hud_bar_sprite`).
- Indoors, actors on blocked void cells or blocked raised wall cells wholly occluded by
  higher-priority non-blended BG layers (`sprite_hidden_by_bg`) are hidden.
- Canonical `actor <cid>:<anim>:<dir>:<frame>` precedes `sprite <sig>` so hit-flashing actors keep
  `.vox` models with live OAM effect tints. Playable/NPC generators share palette slots 241–255;
  16×32 sprites use chibi `scale=0.5`, 64×64 bosses use adult proportions. `solid=1` boulders and
  props separate overlapping walkers in presentation space; centred 32×16 gate numbers ride the
  gate front face; `ground=<px>` pads draw at `depth_bias=0` before shadows and lift walkers. A pad
  of `kDeck` (48) px or more is a deck: the art draws walkers on it that much further north, so they
  and the camera also move south by its height.
- In Mode 1 affine flight, matched opaque priority-1 sprites swap in their flying `.vox` pose and
  infill the 2D sprite mask from adjacent landscape scanline pixels.

Files: `src/render/RendererActors.cpp`, `src/render/Renderer.cpp`, `src/gba/FieldMemory.cpp`, `src/gba/Decode.cpp`.

## Energy attacks are light

Energy attacks compose procedurally each frame from work RAM and sprites, lighting nearby terrain,
props, and actors along up to 8 active light lines (`uBlazeA`).

- `energy <folder>[/<prefix>]` and `aura <hero>` rules (`assets/packs/characters/energy.ini`,
  `EnergyStyle.h`) select shapes (`beam`, `coil`, `bolt`, `ball`, `dart`, `blade`, `star`,
  `burst`, `ring`, `shock`, `spark`); all except `spark` replace the `.vox` mesh. `EnergyPass`
  draws opaque hot cores and voxel chips before back-half glow shells.
- Beams read whole from EWRAM (`FieldMemory::beams`), suppressing raw OAM sprites so beams stay
  intact across cliffs and off-screen. They start at firing hands (re-anchoring from charge hands
  on release; giant beams > 18 px over feet use `ShownBeam::over_feet`) and stop at rising terrain.
- Electric bolts read from EWRAM (or stitched 8×8 sprites) as two crossing 1-px lightning strands
  shifting every other frame with voxel sparks and no ground shadow.
- Balls, darts, crescents, and stars track frame-to-frame at shooter hand height along the oblique
  ray, popping into 1-px voxel cubes on impact. Firing/charging poses recolour baked hand flashes
  (or add a palm flash) to match. `burst` and `shock` emit 1-px voxel cubes in sprite colours,
  hollowing and thinning over lifetime.
- `aura <hero>` wraps `transform_` poses in flames, fading within 2 s once transformed.

![Procedural energy attacks and aura](images/energy-attacks.png)

Files: `src/render/EnergyShow.cpp`, `src/render/EnergyPass.cpp`, `src/render/RendererEnergy.cpp`, `src/assets/EnergyStyle.h`, `src/gba/FieldMemory.cpp`, `shaders/energy.vert`, `shaders/energy.frag`.

## Camera default is screen-anchored

The camera tracks the GBA scroll centre eased onto player height by default, moves over the
shoulder into first person at close zoom, and clamps far zoom against map void.

| Mode / distance | Framing and limits (`Camera.h`, `RendererFrame.cpp`) |
| --- | --- |
| Default (`distance = 200`) | Pitch 45°, FOV 40°, screen-anchored (`--follow` centres on player). Past stitched edges, `EdgeFollow` tracks EWRAM player position and eases back on scroll (resetting after 90 undrawn frames). |
| Auto-camera (`C` / `--auto-camera`) | Smooth follow, look-ahead, trailing yaw (pausing during dialogue or ~1.75 s after manual yaw), sightline avoidance, front-facing indoors (`yaw -> 0°`, `pitch >= 42°`, `distance <= 195`). |
| Shoulder (`< kShoulder` = 90) | Focus shifts to player (`kEyeHeight = 19` px), clamping ahead of terrain and models >= 16 px tall (including neighbours, excluding enclosures the player stands in); peephole and lens dither off. |
| First person (`< kOwnEyes` = 24) | Eye at `kOwnEyesHeight = 28` px, 74° FOV, mouse look (`Esc`, overlays, or pause release cursor); indoor fog keeps overhead start distance. |
| Far zoom (`200..320`) | FOV widens linearly 40° -> 60° (`zoom_fov_deg`). On edge-filled maps, `edge_zoom_limit` eases distance toward 200 before exposing void. |

Player identity comes from the IWRAM `Player*` singleton discovered by `FieldMemory`, falling back
to nearest-to-centre actor when unreadable.

Files: `src/render/Camera.h`, `src/render/AutoCamera.cpp`, `src/render/EdgeFollow.h`, `src/render/RendererFrame.cpp`, `src/app/AppCamera.cpp`.

## The D-pad follows the camera

In voxel field play (never 2D or dialogue; area banners count as field), D-pad and stick inputs
rotate into world space and drive 360° walking, running, and aiming.

- With `FieldMemory`, `WalkSteer` holds one steady cardinal D-pad for clean animation/running
  while writing exact 360° 8.8 fixed-point positions with walk-map wall sliding and rotating new
  projectiles. Without `FieldMemory`, `AnalogWalk` (`CameraRelative.cpp`) steers 8-way in closed
  loop.
- Running continues through turns (`WalkSteer::keep_running`): turning updates facing and the
  active run key (`find_run_keys_and_exit`), and runs resume across <= 12 released frames or
  stitched seams. Inside an exit trigger, moving toward the exit faces it even while wall-sliding.
- Independent aim (`AimControl`, `ThrownAim`, `BeamAim`): in first person, aim follows camera;
  with `Left Shift`, arrows turn and walk along the aim line; clicking fires toward the pointer
  along a light trail. Standing turns delay fire 1–2 frames and start the next same-direction step
  within 24 frames on a diagonal so the tap never triggers a run. Charged/lobbed projectiles
  rotate ground velocity (`ThrownAim`). Turned beams advance their test box along the aim line
  (`BeamAim`, growing 3 px per clear tip check and alternating target tests, storing angle in
  spare `FieldBeam` bytes for replays; 2D reverts to axis-aligned). While he aims, a held beam
  swings after the aim about his hands (`kSwing`, within `kWidest` of his facing), shortened where
  the blast map blocks its new line; without an aim it keeps the line it was fired on.
- First-person strikes (`draw_own_body`): active strike poses draw limbs ahead of the chest below
  the neck (`kNeck = 14` px, crouch-adjusted) over the world; fired attacks start at those hands
  and sink to gameplay height within 80 px.
- Controllers: left stick walks at any angle (acts as D-pad in menus/dialogue); right stick orbits
  camera. Auto-camera yaw latches on key change so camera turns do not curl held walks. The 3D
  player model faces move or aim heading within 56° of sprite facing and holds it on release.

![Closed-loop D-pad steering paths per yaw](images/voxel-analog-walk.png)

Files: `src/app/WalkSteer.cpp`, `src/input/CameraRelative.cpp`, `src/input/AimControl.cpp`, `src/input/ThrownAim.cpp`, `src/input/BeamAim.cpp`, `src/render/RendererModels.cpp`, `src/app/AppCamera.cpp`.

## The pause menu is drawn anew from the game's own data

Pause, Switch Characters, Title, Options, and File Select read live state from work RAM and
cartridge tables and draw at native resolution while the game handles all input.

- Menu detection reads EWRAM/IWRAM and display/blend registers rather than screen colours, staying
  active across fades and reverting to 2D if unreadable or in 2D mode.
- Status shows stats, XP bar, and the 3D fighter in live portrait clothes (`kForms`) showing
  unlocked techniques (`MoveShow`). Items list the whole bag with `.vox` models matched by field
  sprite (`assets/models/items/`). Journal marks the active quest.
- Switch Characters (`DISPCNT & 0x1F07 = 0x1E00`) shows all offered fighters side by side
  (selected lit/animated, others dimmed, locked turned away) with button states and fades.
- Title, Title Options, and File Select draw across all five ROM languages, cutting the logo from
  live title graphics (`extract_title_art`) and showing saved party/location/level/erase dialogs.
  Windowed launches skip logos and intro film unseen (`AppIntro.cpp`, recorded as normal frames;
  `--skip-intro` enables headlessly, `--full-intro` disables).
- `TitleFight` runs a deterministic 720-tick looping 3D choreography of eight fighters on a floating
  arena (`MenuCanvas::arena_3d`) with orbiting camera loops (`kTitleLoops`) framed clear of UI;
  Piccolo sheds and re-equips cape/turban within the loop. `TitleWait` taps `L` every 5 s to
  prevent the 26 s demo timeout. `TitleTransition` bridges blank display-register frames between
  menu pages.
- All text comes from the cartridge's three fonts and localized string tables; never hard-code
  menu text. Menu clouds draw at quarter resolution (`MenuCanvas::sky`); models load once per
  opening via `cast_first`.

![Native-resolution pause menu: status, moves, items, journal](images/pause-menu.png)

Files: `src/gba/GameMenu.cpp`, `src/render/RendererMenu.cpp`, `src/render/MenuCanvas.cpp`, `src/render/MoveShow.cpp`, `src/render/TitleFight.cpp`, `src/render/TitleTransition.h`, `src/app/AppIntro.cpp`, `src/app/TitleWait.h`, `shaders/menu.vert`, `shaders/menu.frag`.

## Dialogue boxes modernize the GBA frame

Priority-0 metallic scanline boxes and location banners stitch structurally and draw at native
resolution in brushed silver and fill-tinted dark glass.

- `DialogueBox` stitches contiguous grids of 3 px silver-framed boxes (black even rows, uniform or
  `'Z'`-watermarked odd rows, affine-scaled or unscaled), pairs adjacent 64×64 portraits, and
  modernizes the 240×16 location banner at row 128 even under overlapping boxes (OAM order).
  Unrecognized priority-0 sprites fall back to `draw_hud_overlay`.
- `shaders/dialogue.{vert,frag}` draws ~90% opaque glass tinted by live box fill, preserving fades
  and emitting the smooth `'Z'` watermark only where the GBA box has one (never on choice boxes or
  banners).
- Shout shake applies only to coloured dialogue boxes, to spoken text in ALL CAPS or ending in two
  or more exclamation marks (one closes a third of all lines and stays calm).
  `classify_dialogue_shout` strips leading all-caps `SPEAKER:` prefixes and holds `Pending` while
  the line may still go on; `DialogueShaker` drives a ~0.4 s camera impact shake plus sustained box
  tremble (frozen when paused).

Files: `src/render/DialogueBox.cpp`, `shaders/dialogue.vert`, `shaders/dialogue.frag`.

## The command bar is an app overlay

`T` opens a bottom translucent overlay rendered with a built-in 5×8 bitmap font, pausing emulation
and holding camera while open.

- Supports `/` completion, Up/Down history, Tab completion, and `Esc` close.

| Command | Effect |
| --- | --- |
| `/help [command]` | List commands or explain one |
| `/time [realtime\|cycle [min]\|20-mins]` | Follow wall clock or compressed game-time day cycle |
| `/set-time [day\|sunset\|night\|dawn\|dusk\|noon\|midnight\|HH:MM]` | Hold one solar hour |
| `/render-distance [low\|medium\|high\|max]` | Set `mesh_radius`/`relief_radius`: 32/12, 80/24, 128/32, 192/48 (default) |
| `/key-bindings [action [key]] \| reset` | View, interactively rebind, or reset the 10 GBA buttons in `keybinds.ini` (app keys reserved) |
| `/clear` | Clear command log |

Files: `src/console/Console.cpp`, `src/console/ConsoleCommands.cpp`, `src/console/ConsoleFont.h`.
