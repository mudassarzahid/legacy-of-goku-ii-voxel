# Character Modeling Guide

Conventions for authoring and verifying 2× sculpted `.vox` character models
under `tools/assets/characters/` (`scale=0.5`, 2 voxels per GBA pixel).

## Reference inspection

1. Save a local copy of the character's leaf folder and pack entries under
   gitignored `probe-out/` before editing.
2. Inspect every animation, facing, and frame. For NPCs, read ROM frames via
   `SpriteSource.actor("cid:anim:dir:frame")` in
   `tools/assets/model_compare.py`; for playable heroes, use signature bindings
   in `assets/packs/characters/playable.ini`. Compare front, profile, and rear
   at integer zoom and check palette variants and repeated frames.
3. Measure sole, hip, shoulder, eye, and crown heights, profile depth, negative
   space, and limb overlap in GBA pixels. Generators face `-Y` with `+Z` up;
   keep pivot and ground contact consistent across poses.
4. Use chibi proportions for 16×32 humanoids and source proportions for taller
   64×64 bosses. Lock silhouettes (hair, helmet, frill, clothing, stance) first,
   then facial features, cuffs, and insignia at gameplay scale. Wrap facial
   details around temples so expressions read in profile, and keep intentional
   gaps clear.
5. Favour clean silhouettes over voxel noise, and verify palette colours under
   lighting (playable and NPC generators share palette slots 241–255; keep
   existing slot assignments stable).

## Poses and animation

- Match the drawing rather than trusting pose filenames. Keep separate effect
  models (muzzle flames, energy) out of the character mesh, and keep attached
  gear in the limb's local frame along the firing axis.
- Follow the ROM's frame slots and held poses. Check rendered loops for
  accidental duplicate geometry, unreferenced frames, or unintended shared
  bindings.
- Give idle loops grounded feet and a stable root; in flight, trail hair,
  feet, clothing, or tail behind the torso with varied phase.
- For walks, verify passing foot, weight transfer, and opposite arm/leg swing;
  for attacks, verify anticipation, contact, and recovery; keep recoil and
  defeat visually distinct.
- Compare all four directions independently. Use `_directional` in
  `tools/assets/characters/npc_vox/mapping.py` when views use distinct motions.
  Mirror limb targets rather than finished volumes whenever hair, badges, or
  weapons are asymmetric.
- Orbit previews auto-fit each pose's occupied bounds independently: keep
  occupied bounds, centre, and farthest surface vertex steady across idle
  frames so idle loops do not appear to zoom.

## Generators and checks

Use `tools/assets/characters/npc_vox/sculpt_kit.py` (shared rig and `Volume`
builder) and keep character-specific geometry in its own module under
`tools/assets/characters/npc_vox/` (examples: `android_16.py`, `alligator.py`,
`destroyer.py`, `cooler.py`, `cooler_poses.py`, `triceratops_juv.py`).

```bash
python3 tools/assets/characters/make_npc_vox.py --only cooler --jobs 4
python3 tools/assets/characters/make_playable_vox.py --only goku_base --no-ini \
    --verify-rom roms/legacy-of-goku-ii.gba --jobs 4
python3 tools/check.py --only python hygiene
python3 tools/assets/model_catalog.py --check
```

- `--only` on `make_npc_vox.py` is a substring filter; check which modules
  match and add `--refresh-ini` when bindings change, then remove unreferenced
  `.vox` files from the leaf folder.
- Always pass `--no-ini` when running `make_playable_vox.py --only` so it does
  not overwrite `assets/packs/characters/playable.ini` with a partial manifest.
  Regenerate full manifests centrally (playable before NPCs if signatures
  changed) and check primary animation stems in
  `tools/assets/model_compare.py`.
- Inspect every pose from all directions for clipping, floating voxels, visible
  joints, grounded feet, and skin between the hair and the collar at the back
  where the sprite draws none. Keep extracted ROM graphics in gitignored
  `probe-out/`.
