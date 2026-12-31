#!/usr/bin/env python3
"""Check every area map against its accepted terrain-collision counts.

Runs `log2v --terrain-audit` (src/voxel/TerrainAudit.h) on each ROM in roms/
and compares against tools/terrain_audit/<build>.tsv; any regression fails.

  python3 tools/terrain_audit.py                 audit, compare, exit 1 on regression
  python3 tools/terrain_audit.py --update        accept the current counts
  python3 tools/terrain_audit.py --bin DIR/log2v audit another build
"""
import argparse
import concurrent.futures
import csv
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
ACCEPTED = ROOT / "tools" / "terrain_audit"
ROMS = {
    "alfe": ROOT / "roms" / "Dragon Ball Z - The Legacy of Goku II (USA).gba",
    "alfp": ROOT / "roms" / "legacy-of-goku-ii.gba",
}
# Counts of places the player would notice: more is worse.
FAULTS = {
    "barriers": "invisible barriers",
    "buried": "walkable cells buried",
    "cut_ground": "cliffs across open ground",
    "not_rising": "rising walls not rising",
    "rock_tops": "cliff art lying on top",
}

Row = dict[str, int]


def read(path: pathlib.Path) -> dict[str, Row]:
    with path.open(newline="") as f:
        return {r.pop("area"): {k: int(v) for k, v in r.items()} for r in csv.DictReader(f, delimiter="\t")}


def write(path: pathlib.Path, rows: dict[str, Row]) -> None:
    columns = list(next(iter(rows.values())))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(["area", *columns])
        for area in sorted(rows, key=lambda a: [int(n) for n in a.split("/")]):
            out.writerow([area, *(rows[area][c] for c in columns)])


def audit(binary: pathlib.Path, rom: pathlib.Path, areas: list[str], shards: int) -> dict[str, Row]:
    """Every map of `rom`, the maps known already spread over `shards` processes."""
    parts = [areas[i::shards] for i in range(shards)] if areas else [[]]
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ThreadPoolExecutor(len(parts)) as pool:
        def run(i: int) -> dict[str, Row]:
            out = pathlib.Path(tmp) / f"{i}.tsv"
            picked = [arg for area in parts[i] for arg in ("--area", area)]
            done = subprocess.run([str(binary), "--terrain-audit", str(out), *picked, str(rom)],
                                  cwd=ROOT, capture_output=True, text=True, check=False)
            if done.returncode != 0 or not out.exists():
                sys.exit(f"terrain_audit: {binary} failed on {rom.name}:\n{done.stderr[-2000:]}")
            return read(out)
        return {area: row for rows in pool.map(run, range(len(parts))) for area, row in rows.items()}


def report(name: str, now: dict[str, Row], before: dict[str, Row]) -> int:
    """Prints the totals and the maps that got worse; returns how many did."""
    outdoors = [a for a, r in now.items() if not r["indoors"]]
    edges = sum(now[a]["edges"] for a in outdoors) or 1
    print(f"{name}: {len(now)} maps, {len(outdoors)} outdoors; "
          f"{100 * sum(now[a]['barriers'] for a in outdoors) / edges:.1f}% of blocked edges show nothing")
    for key, label in FAULTS.items():
        total, was = sum(r[key] for r in now.values()), sum(r[key] for r in before.values())
        print(f"  {label:28s} {total:7d}" + (f"  ({total - was:+d})" if before else ""))
    worse = {a: [f"{FAULTS[k]} {before[a][k]} -> {r[k]}" for k in FAULTS if r[k] > before[a][k]]
             for a, r in now.items() if a in before}
    worse = {a: what for a, what in worse.items() if what}
    for area, what in sorted(worse.items(), key=lambda item: -len(item[1])):
        print(f"  WORSE {area}: " + ", ".join(what))
    for area in sorted(set(before) - set(now)):
        print(f"  WORSE {area}: no longer builds")
    return len(worse) + len(set(before) - set(now))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bin", type=pathlib.Path, default=ROOT / "build" / "log2v", help="the build to audit")
    p.add_argument("--update", action="store_true", help="accept the counts as they are now")
    args = p.parse_args()
    jobs = {build: rom for build, rom in ROMS.items() if rom.exists()}
    if not jobs:
        sys.exit("terrain_audit: no ROM in roms/ (see AGENTS.md)")
    shards = max(1, (os.cpu_count() or 4) // (2 * len(jobs)))
    accepted = {j: read(ACCEPTED / f"{j}.tsv") if (ACCEPTED / f"{j}.tsv").exists() else {} for j in jobs}
    with concurrent.futures.ThreadPoolExecutor(len(jobs)) as pool:
        running = {j: pool.submit(audit, args.bin.resolve(), rom, list(accepted[j]), shards)
                   for j, rom in jobs.items()}
    worse = 0
    for name, job in running.items():
        now = job.result()
        worse += report(name, now, accepted[name])
        if args.update:
            write(ACCEPTED / f"{name}.tsv", now)
    if args.update:
        print(f"accepted -> {ACCEPTED.relative_to(ROOT)}/")
    elif worse:
        sys.exit(f"{worse} maps got worse; --update accepts them")


if __name__ == "__main__":
    main()
