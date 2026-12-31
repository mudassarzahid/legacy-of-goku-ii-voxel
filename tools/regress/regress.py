#!/usr/bin/env python3
"""Compare rendered maps, spots.tsv close-ups, and snapshots before and after a change.

Runs as the pre-commit hook (`make hooks`) or directly (`make regress`), keeping
all cached renders in .cache/regress and opening a browser review page on diffs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "regress"
TREE = CACHE / "tree"
BUILD = CACHE / "build"
SPOTS = "tools/regress/spots.tsv"
# What a picture depends on.
INPUTS = ["src", "shaders", "assets", "cmake", "CMakeLists.txt", "third_party/mgba", SPOTS]
ROMS = {"18e0715dec419f3501c301511530d2edcd590f8b": "ALFE", "db36ff52fcd63f753f9d66439aa3d2216701c326": "ALFP"}
JOBS = max(2, min(6, (os.cpu_count() or 4) - 2))


def git(*args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, env={**os.environ, **(env or {})}, check=True,
                          capture_output=True, text=True).stdout.strip()


def working_tree() -> str:
    """The git tree of the files as they are on disk; the real index stays as it is."""
    index = CACHE / "work.index"
    shutil.copy(git("rev-parse", "--path-format=absolute", "--git-path", "index"), index)
    env = {"GIT_INDEX_FILE": str(index)}
    git("add", "--all", "--", *[i for i in INPUTS if (ROOT / i).exists()], env=env)
    return git("write-tree", env=env)


def key_of(tree: str) -> str:
    return hashlib.sha1(git("ls-tree", "-r", tree, "--", *INPUTS).encode()).hexdigest()[:16]


def find_rom() -> tuple[Path, str] | None:
    found = {}
    for path in sorted((ROOT / "roms").glob("*.gba")):
        name = ROMS.get(hashlib.sha1(path.read_bytes()).hexdigest())
        if name:
            found.setdefault(name, path)
    return next(((found[n], n) for n in ROMS.values() if n in found), None)


def snapshots(rom: str) -> dict[str, Path]:
    out = {}
    for folder in sorted((ROOT / "probe-out" / "snapshots").glob("*/state.ss")):
        view = folder.with_name("view.ini")
        if view.exists() and f"rom={rom}" in view.read_text(errors="replace"):
            out["bookmark-" + folder.parent.name] = folder.parent
    return out


def build(tree: str) -> Path:
    """Checks `tree` out next to its last state, so that only what changed is compiled again."""
    TREE.mkdir(parents=True, exist_ok=True)
    git("--work-tree", str(TREE), "read-tree", "--reset", "-u", tree, env={"GIT_INDEX_FILE": str(CACHE / "tree.index")})
    mgba = TREE / "third_party" / "mgba"  # a submodule: git leaves its folder empty
    if not (mgba / "CMakeLists.txt").exists():
        shutil.rmtree(mgba, ignore_errors=True)
        shutil.copytree(ROOT / "third_party" / "mgba", mgba, ignore=shutil.ignore_patterns(".git"))
    log = CACHE / "build.log"
    with log.open("w") as out:
        ok = True
        if not (BUILD / "CMakeCache.txt").exists():
            print("regress: first build, takes a minute or two")
            generator = ["-G", "Ninja"] if shutil.which("ninja") else []
            ok = not subprocess.run(["cmake", "-S", str(TREE), "-B", str(BUILD), *generator, "-DCMAKE_BUILD_TYPE=Release"],
                                    stdout=out, stderr=out).returncode
        ok = ok and not subprocess.run(["cmake", "--build", str(BUILD), "--target", "log2v", "--config", "Release",
                                        "--parallel", str(JOBS)], stdout=out, stderr=out).returncode
    if not ok:
        sys.exit("regress: does not build:\n" + "\n".join(log.read_text(errors="replace").splitlines()[-25:]))
    return next(p for p in (BUILD / "log2v", BUILD / "log2v.exe", BUILD / "Release/log2v.exe") if p.exists())


def draw(tree: str, rom: Path, rom_name: str) -> Path:
    """The folder with the pictures of `tree`; draws only those it lacks."""
    out = CACHE / "pictures" / f"{key_of(tree)}-{rom_name}"
    scenes = {n: p for n, p in snapshots(rom_name).items() if not (out / f"{n}.png").exists()}
    maps = not (out / "maps").exists()
    if not maps and not scenes:
        return out
    exe = build(tree)
    out.mkdir(parents=True, exist_ok=True)
    common = [str(exe), "--hidden", "--mute", "--rom", str(rom), "--assets", str(TREE / "assets")]
    runs = [[*common, "--save", str(CACHE / f"{n}.sav"), "--resume", str(p), "--fresh-heights", "--time", "noon",
             "--no-hud", "--width", "720", "--height", "480", "--capture", str(out / f"{n}.png")] for n, p in scenes.items()]
    if maps:
        runs = [[*common, "--save", str(CACHE / f"part{i}.sav"), "--area-render", str(out), "--area-scale", "1",
                 "--area-spots", str(TREE / SPOTS), "--area-part", f"{i}/{JOBS}"] for i in range(JOBS)] + runs

    def run(args: list[str]) -> str:
        done = subprocess.run(args, cwd=TREE, capture_output=True, text=True, errors="replace")
        return done.stderr[-400:] if done.returncode else ""

    with ThreadPoolExecutor(JOBS) as pool:
        errors = [e for e in pool.map(run, runs) if e]
    for scratch in CACHE.glob("*.sav"):
        scratch.unlink()
    if errors:
        raise RuntimeError(f"{len(errors)} of {len(runs)} runs failed: {errors[0]}")
    (out / "maps").touch()
    return out


def places(before: Path, after: Path) -> tuple[int, list[tuple[int, int, int, int]]]:
    """How many pixels differ visibly, and the few windows that hold most of them."""
    import numpy as np
    from PIL import Image
    a, b = (np.asarray(Image.open(p).convert("RGB")).astype(np.int16) for p in (before, after))
    if a.shape != b.shape:
        return a.shape[0] * a.shape[1], []
    differs = np.abs(a - b).max(axis=2) > 12
    total, (h, w), size, found = int(differs.sum()), differs.shape, 120, []
    while len(found) < 4 and differs.any():
        step = 12
        grid = np.add.reduceat(np.add.reduceat(differs, range(0, h, step), 0, int), range(0, w, step), 1)
        n = size // step
        sums = np.pad(grid, ((0, n), (0, n))).cumsum(0).cumsum(1)
        sums = np.pad(sums, ((1, 0), (1, 0)))
        window = sums[n:, n:] - sums[:-n, n:] - sums[n:, :-n] + sums[:-n, :-n]
        y, x = (int(v) * step for v in np.unravel_index(window.argmax(), window.shape))
        x, y = max(0, min(x, w - size)), max(0, min(y, h - size))
        part = differs[y:y + size, x:x + size]
        if found and part.sum() < 0.05 * total:
            break
        found.append((x, y, min(size, w), min(size, h)))
        part[:] = False
    return total, found


def compare(old: Path, new: Path) -> list[dict]:
    """The pictures that changed, most changed first, with their close-ups in the page's folder."""
    from PIL import Image
    page = CACHE / "page"
    shutil.rmtree(page, ignore_errors=True)
    page.mkdir(parents=True)
    names = {p.name for d in (old, new) for p in d.glob("*.png")}

    def look(name: str) -> dict | None:
        a, b = old / name, new / name
        if not (a.exists() and b.exists()):
            only = b if b.exists() else a
            shutil.copy(only, page / f"{Path(name).stem}-whole.png")
            return {"name": Path(name).stem, "pixels": 1 << 30, "note": "new" if b.exists() else "gone", "views": 0}
        if a.read_bytes() == b.read_bytes():
            return None
        pixels, windows = places(a, b)
        if not pixels:
            return None
        stem = Path(name).stem
        for side, path in (("before", a), ("after", b)):
            whole = Image.open(path).convert("RGB")
            whole.save(page / f"{stem}-0-{side}.png")
            for i, (x, y, w, h) in enumerate(windows, 1):
                whole.crop((x, y, x + w, y + h)).resize((6 * w, 6 * h), Image.Resampling.NEAREST).save(page / f"{stem}-{i}-{side}.png")
        return {"name": stem, "pixels": pixels, "note": "", "views": 1 + len(windows)}

    with ThreadPoolExecutor(JOBS) as pool:
        return sorted(filter(None, pool.map(look, sorted(names))), key=lambda c: -c["pixels"])


def review(changes: list[dict]) -> dict[str, str]:
    """Opens the page; returns the pictures to fix, with a note each. The terminal can answer too."""
    import secrets
    import threading
    import webbrowser
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    page, token, answer, done = CACHE / "page", secrets.token_hex(8), {}, threading.Event()
    html = (Path(__file__).with_name("page.html")).read_text()
    (page / "index.html").write_text(html.replace("/*CHANGES*/[]", json.dumps(changes)).replace("TOKEN", token))

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_args: object) -> None:
            pass

        def do_POST(self) -> None:  # noqa: N802
            body = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1 << 20))
            good = self.path == f"/{token}"
            self.send_response(204 if good else 403)
            self.end_headers()
            if good:
                answer.update(json.loads(body))
                done.set()

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(page)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"regress: look at {url}\n         or answer here: a + Enter accepts all, q + Enter stops")
    webbrowser.open(url)

    def ask() -> None:
        try:
            with open("CON" if os.name == "nt" else "/dev/tty") as terminal:
                for line in terminal:
                    if line.strip().lower() in ("a", "q"):
                        if line.strip().lower() == "q":
                            answer.update({c["name"]: "" for c in changes})
                        done.set()
                        return
        except OSError:
            pass  # no terminal: the page alone answers

    threading.Thread(target=ask, daemon=True).start()
    try:
        done.wait()
    except KeyboardInterrupt:
        answer.update({c["name"]: "" for c in changes})
    time.sleep(0.2)  # the page gets its answer
    return answer


def write_spots(folder: Path) -> None:
    """Turns saved scenes into close-ups anyone can draw from their own ROM."""
    import re
    rows, count = [], {}
    for view_file in sorted(folder.glob("*/view.ini")):
        view = dict(line.split("=", 1) for line in view_file.read_text().splitlines() if "=" in line)
        scene = view_file.with_name("scene.txt")
        text = scene.read_text(errors="replace") if scene.exists() else ""
        at = re.search(r"walk map: found=1 at map px \((-?\d+),(-?\d+)\)", text)
        area = [int(v) for v in view.get("rom_area", "").split("/") if v.isdigit()]
        if not at or len(area) < 2:
            continue
        x, y = int(at[1]) / 8 + 15, int(at[2]) / 8 + 11  # the middle of the game's screen
        reach = min(16.0, max(7.0, float(view.get("distance", 200)) * 0.06))
        place = f"{area[0]}-{area[1]}"
        count[place] = count.get(place, 0) + 1
        rows.append((*area[:2], f"spot-{place}-{count[place]}\t{area[0]}/{area[1]}/{area[2] if len(area) > 2 else 0}"
                                f"\t{x:.0f},{y:.0f},{reach:.0f}\t{float(view.get('yaw', 0)):.0f}"))
    (ROOT / SPOTS).write_text("".join(row[-1] + "\n" for row in sorted(rows)))
    print(f"regress: {len(rows)} close-ups in {SPOTS}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", action="store_true", help="compare the files as they are, not the staged ones")
    parser.add_argument("--base", default="HEAD", help="what to compare with (default HEAD)")
    parser.add_argument("--list", action="store_true", help="only print what changed; exit 1 if anything did")
    parser.add_argument("--accept", action="store_true", help="accept what this run finds without looking")
    parser.add_argument("--write-spots", type=Path, metavar="DIR", help="write spots.tsv from a folder of saved scenes")
    args = parser.parse_args()
    if args.write_spots:
        write_spots(args.write_spots)
        return 0
    CACHE.mkdir(parents=True, exist_ok=True)
    old, new = git("rev-parse", f"{args.base}^{{tree}}"), working_tree() if args.work else git("write-tree")
    accepted = CACHE / "accepted" / f"{key_of(old)}-{key_of(new)}"
    if key_of(old) == key_of(new) or accepted.exists():
        return 0
    rom = find_rom()
    if not rom:
        print("regress: no known ROM in roms/, pictures not compared")
        return 0
    start = time.time()
    print("regress: drawing the maps before and after this change")
    try:
        before = draw(old, *rom)
    except RuntimeError as error:
        print(f"regress: {args.base} cannot be drawn, so nothing is compared: {error}")
        return 0
    changes = compare(before, draw(new, *rom))
    print(f"regress: {len(changes)} pictures changed ({time.time() - start:.0f} s)")
    for c in changes[:200] if args.list else []:
        print(f"  {c['name']:24} {c['note'] or str(c['pixels']) + ' px'}")
    if changes and args.list and not args.accept:
        return 1
    to_fix = review(changes) if changes and not args.accept else {}
    if to_fix:
        todo = CACHE / "to-fix.txt"
        todo.write_text("".join(f"{name}: {note or 'looks wrong'}\n  {CACHE / 'page' / name}-*-before.png / -after.png\n"
                                for name, note in to_fix.items()))
        print(f"regress: not committed; {len(to_fix)} to fix, listed in {todo.relative_to(ROOT)}")
        return 1
    accepted.parent.mkdir(exist_ok=True)
    accepted.touch()
    for stale in sorted((CACHE / "pictures").iterdir(), key=lambda p: -p.stat().st_mtime)[4:]:
        shutil.rmtree(stale)
    return 0


if __name__ == "__main__":
    sys.exit(main())
