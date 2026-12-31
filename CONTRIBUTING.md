# Contributing

Bug reports, fixes, models and ports are welcome!

## Set up

Build as the [README](README.md#build-from-source) says, put your own ROM into `roms/`, then:

```bash
make hooks     # checks every commit, see below
make help      # everything else
```

## Where a change belongs

| What is wrong | Change |
| --- | --- |
| A tile is taken for the wrong thing, a model is missing or misplaced | A line in `assets/packs/**/*.ini` ([format](assets/README.md)); the running game reloads it |
| A model looks wrong | Its generator in `tools/assets/`, then run it; or a hand-made `.vox` in `assets/models/` |
| A whole class of places is wrong: heights, walls, water, camera | The code in `src/`, by its [rules](docs/rules.md) |

A report is most useful with a screenshot (`F12`), the game's own picture of the same spot (`V`),
and where in the game it is.

## Rules

- **No game data in git:** no ROM, BIOS, save, saved state or extracted graphics.
- **No fixed addresses, coordinates or map numbers in `src/`.** Everything about the game is found
  by its structure or by the content of its tiles, so that both ROMs work.
- `src/scene`, `src/voxel` and `src/render` know neither mGBA nor SDL. `third_party/mgba` stays as
  it is upstream.
- C++20, no compiler warnings, one class per concern. Comments say why, not what.
- A change to a rule of the view changes [docs/rules.md](docs/rules.md) too.

[AGENTS.md](AGENTS.md) has the same rules in more detail, with a map of the repository.

## Checks

| Command | What it does |
| --- | --- |
| `make check` | Warnings, static analysis, dead code, lint, stray files (`make check-all`: the whole tree) |
| `make test` | Unit tests; they need no ROM |
| `make audit` | Compares the built terrain with where the game lets you walk, on every map |
| `make regress` | Shows every picture of the game your change alters |
| `tools/package/macos.sh`, `windows.sh` | Build the players' packages into `dist/` (both on a Mac; Windows also on Linux) |

### Pictures that change

With `make hooks`, each commit draws every map and a list of close-ups before and after your change
and opens a page with the places that differ. `A` accepts a picture, `X` marks it as wrong, `Space`
flips between before and after, `Shift+A` accepts all, `Enter` finishes. If you mark any, the commit
stops and `.cache/regress/to-fix.txt` lists them. `git commit --no-verify` skips the check.

The first run builds the game twice and takes a few minutes; later ones take about half a minute.
The pictures stay on your machine. To watch another place, add a line to `tools/regress/spots.tsv`:
name, map, tile and radius, viewing angle. For a local scene, capture a state with
`--snapshot probe-out/snapshots/NAME`. Give each scene a unique name so the comparison
can reuse its render.

## Pull requests

One topic each. Say what was wrong and where, and add a picture from before and after if it shows.
