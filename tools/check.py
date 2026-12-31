#!/usr/bin/env python3
"""Code quality, static analysis, dead-code, and repo-hygiene checker.

Runs with AppleClang and Python stdlib, and uses `clang-tidy` and `ruff` when
available on PATH.

Usage:
    python3 tools/check.py                  # incremental (changed C++ + all Python/hygiene/dead-code)
    python3 tools/check.py --all            # full Clang Static Analyzer across every C++ file
    python3 tools/check.py --only python hygiene
    python3 tools/check.py --no-build       # skip `cmake --build build`
"""
import argparse
import ast
import concurrent.futures
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / "build"
COMPILE_DB = BUILD_DIR / "compile_commands.json"

ALL_CHECKS = ("build", "tests", "warnings", "analyze", "dead-cpp", "python", "hygiene")

# Symbols intentionally kept even if temporarily uncalled (e.g. future extension hooks).
ALLOW_DEAD_CPP_SYMBOLS: set[str] = set()

# Analyzer checkers: high-signal bugs, dead stores, nullability, and stream misuse.
ANALYZER_CHECKERS = "core,cplusplus,deadcode,nullability,unix.Stream"

COMMENT_STRING_RE = re.compile(
    r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
    re.MULTILINE,
)


def rel(path: pathlib.Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except (ValueError, OSError):
        return str(path)


def strip_cpp_comments_and_strings(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        s = m.group(0)
        return "\n" * s.count("\n") if s.startswith(("//", "/*")) else '""'

    return COMMENT_STRING_RE.sub(_repl, text)


def changed_repo_files() -> set[pathlib.Path]:
    """Return modified, staged, or untracked files under the repo."""
    out: set[pathlib.Path] = set()
    try:
        res = subprocess.run(
            ["git", "status", "--porcelain", "-uall"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return out
    for line in res.stdout.splitlines():
        if len(line) < 4:
            continue
        raw = line[3:].strip()
        if " -> " in raw:
            raw = raw.split(" -> ", 1)[1]
        raw = raw.strip('"')
        p = (ROOT / raw).resolve()
        if p.exists():
            out.add(p)
    return out


def our_compile_entries() -> list[dict]:
    if not COMPILE_DB.exists():
        return []
    db = json.loads(COMPILE_DB.read_text())
    out = []
    for entry in db:
        f = pathlib.Path(entry["file"]).resolve()
        r = rel(f)
        if r.startswith(("src/", "tests/", "tools/")):
            entry = dict(entry)
            entry["_path"] = f
            entry["_rel"] = r
            out.append(entry)
    return out


def expand_cpp_targets(entries: list[dict], check_all: bool) -> list[dict]:
    """Select C++ TUs to check: all with --all, otherwise changed .cpp + header dependents."""
    if check_all:
        return entries
    changed = changed_repo_files()
    if not changed:
        return []
    changed_headers = {p for p in changed if p.suffix in (".h", ".hpp")}
    changed_cpps = {p for p in changed if p.suffix in (".c", ".cc", ".cpp", ".mm")}

    # Build direct include graph across src/ and tools/probe/ so editing a header
    # checks every TU that transitively includes it.
    affected_headers: set[pathlib.Path] = set(changed_headers)
    if affected_headers:
        inc_re = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.MULTILINE)
        src_root = ROOT / "src"
        all_files = (
            list(src_root.rglob("*.h"))
            + list(src_root.rglob("*.cpp"))
            + list((ROOT / "tools/probe").rglob("*.cpp"))
        )
        # Map header path -> files including it
        included_by: dict[pathlib.Path, set[pathlib.Path]] = {}
        for f in all_files:
            try:
                txt = f.read_text(errors="ignore")
            except OSError:
                continue
            for m in inc_re.finditer(txt):
                inc = m.group(1)
                for base in (src_root, f.parent):
                    cand = (base / inc).resolve()
                    if cand.exists():
                        included_by.setdefault(cand, set()).add(f.resolve())
                        break
        queue = list(affected_headers)
        seen = set(affected_headers)
        while queue:
            cur = queue.pop()
            for dep in included_by.get(cur, ()):
                if dep not in seen:
                    seen.add(dep)
                    if dep.suffix in (".h", ".hpp"):
                        queue.append(dep)
                    else:
                        changed_cpps.add(dep)

    return [e for e in entries if e["_path"] in changed_cpps]


def strip_output_flags(cmd: list[str]) -> list[str]:
    out = []
    i = 0
    while i < len(cmd):
        if cmd[i] == "-o":
            i += 2
            continue
        if cmd[i] == "-c":
            i += 1
            continue
        out.append(cmd[i])
        i += 1
    return out


# ---- 1. Build and unit tests ------------------------------------------------

def check_build(_ctx: dict) -> list[str]:
    if not BUILD_DIR.exists():
        return ["build/ directory missing; run: cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release"]
    r = subprocess.run(["cmake", "--build", str(BUILD_DIR)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        msg = (r.stdout + "\n" + r.stderr).strip()
        return [f"cmake --build build failed:\n{msg}"]
    return []


def check_tests(_ctx: dict) -> list[str]:
    errors = []
    for name in ("log2v-tests", "log2v-rock-tests", "log2v-aim-tests"):
        tests = BUILD_DIR / name
        if not tests.exists():
            errors.append(f"{name} is not built; run: cmake --build {BUILD_DIR.name}")
            continue
        r = subprocess.run([str(tests)], capture_output=True, text=True)
        if r.returncode != 0:
            errors.append((r.stdout + r.stderr).strip() or f"{name}: exit {r.returncode}")
    return errors


# ---- 2. Strict compiler warnings (-Werror) ----------------------------------

def check_warnings(ctx: dict) -> list[str]:
    targets = ctx["cpp_targets"]
    if not targets:
        return []

    def _one(entry: dict) -> tuple[str, list[str]]:
        cmd = strip_output_flags(shlex.split(entry["command"])) + ["-fsyntax-only", "-Werror"]
        r = subprocess.run(cmd, cwd=entry["directory"], capture_output=True, text=True)
        if r.returncode != 0 or r.stderr.strip():
            return entry["_rel"], [r.stderr.strip() or f"exit {r.returncode}"]
        return entry["_rel"], []

    issues: list[str] = []
    workers = min(8, max(1, os.cpu_count() or 2))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for file_rel, errs in pool.map(_one, targets):
            for e in errs:
                issues.append(f"[{file_rel}]\n{e}")
    return issues


# ---- 3. Clang Static Analyzer (+ optional clang-tidy) -----------------------

def _find_clang_tidy() -> str | None:
    exe = shutil.which("clang-tidy")
    if exe:
        return exe
    brew_llvm = pathlib.Path("/opt/homebrew/opt/llvm/bin/clang-tidy")
    return str(brew_llvm) if brew_llvm.is_file() else None


def check_analyze(ctx: dict) -> list[str]:
    if ctx["skip_analyzer"]:
        return []
    targets = ctx["cpp_targets"]
    if not targets:
        return []

    def _analyze_one(entry: dict) -> tuple[str, str]:
        cmd = strip_output_flags(shlex.split(entry["command"])) + [
            "--analyze",
            "-Xanalyzer",
            "-analyzer-output=text",
            "-Xanalyzer",
            f"-analyzer-checker={ANALYZER_CHECKERS}",
            "-o",
            "/dev/null",
        ]
        r = subprocess.run(cmd, cwd=entry["directory"], capture_output=True, text=True)
        err = r.stderr.strip()
        if r.returncode != 0 or ": warning:" in err or ": error:" in err:
            return entry["_rel"], err or f"analyzer exited {r.returncode}"
        return entry["_rel"], ""

    issues: list[str] = []
    workers = min(8, max(1, os.cpu_count() or 2))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for file_rel, err in pool.map(_analyze_one, targets):
            if err:
                issues.append(f"[clang-analyze {file_rel}]\n{err}")

    # Optional external clang-tidy when installed
    clang_tidy = _find_clang_tidy()
    if clang_tidy and (ROOT / ".clang-tidy").exists():
        def _tidy_one(entry: dict) -> tuple[str, str]:
            r = subprocess.run(
                [clang_tidy, "-p", str(BUILD_DIR), "--quiet", str(entry["_path"])],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            out = (r.stdout + "\n" + r.stderr).strip()
            if r.returncode != 0 or ": warning:" in out or ": error:" in out:
                return entry["_rel"], out
            return entry["_rel"], ""

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for file_rel, err in pool.map(_tidy_one, targets):
                if err:
                    issues.append(f"[clang-tidy {file_rel}]\n{err}")
    elif ctx["strict_external"]:
        issues.append("clang-tidy not installed (install with `brew install llvm`)")

    return issues


# ---- 4. Cross-TU C++ dead-code & orphan scan --------------------------------

def _demangle_short_name(demangled: str) -> str | None:
    """Return unqualified function name, or None for ctors/dtors/operators/anon."""
    if "(anonymous namespace)" in demangled or "~" in demangled:
        return None
    if "operator" in demangled or "vtable for" in demangled or "typeinfo" in demangled:
        return None
    head = demangled.split("(", 1)[0].strip()
    parts = head.split("::")
    if len(parts) < 2:
        return None
    # Skip constructors (Foo::Foo)
    if len(parts) >= 2 and parts[-1] == parts[-2]:
        return None
    name = parts[-1]
    if "<" in name or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
        return None
    return name


def _is_decl_or_def_line(line: str, name: str) -> bool:
    """True if a stripped source line declares or defines `name` rather than calling it."""
    s = line.strip()
    # Ignore obvious call sites (`foo(...)`, `obj.foo(...)`, `ptr->foo(...)`, `return foo(...)`, etc.)
    if re.search(rf"(?:->|\.)\s*{re.escape(name)}\b", s):
        return False
    if re.match(rf"^(?:return|if|else|for|while|switch)\b", s):
        return False
    # Declaration in class/namespace or out-of-line definition: `<ret-type> [Qual::]name(`
    # with no `=` before `name` (rules out `auto x = foo(...)` or `y = foo(...)`).
    before = s.split(name, 1)[0]
    if "=" in before or "(" in before or "," in before:
        return False
    # Must have a type/qualifier token before `name` (plain `foo(x);` is a call, not a decl).
    if not before.strip():
        return False
    return bool(re.search(rf"\b{re.escape(name)}\s*\(", s))


def check_dead_cpp(_ctx: dict) -> list[str]:
    issues: list[str] = []
    cmake_txt = (ROOT / "CMakeLists.txt").read_text()

    # 4a. Orphaned .cpp files in src/
    for cpp in sorted((ROOT / "src").rglob("*.cpp")):
        r = rel(cpp)
        if r not in cmake_txt:
            issues.append(f"orphaned C++ source not in CMakeLists.txt: {r}")

    # 4b. Orphaned .h files in src/
    cpp_and_h = (
        list((ROOT / "src").rglob("*.cpp"))
        + list((ROOT / "src").rglob("*.h"))
        + list((ROOT / "tools/probe").rglob("*.cpp"))
    )
    stripped_by_file: dict[pathlib.Path, str] = {}
    for f in cpp_and_h:
        stripped_by_file[f] = strip_cpp_comments_and_strings(f.read_text(errors="ignore"))
    raw_combined = "\n".join(f.read_text(errors="ignore") for f in cpp_and_h)

    for hdr in sorted((ROOT / "src").rglob("*.h")):
        inc_rel = str(hdr.relative_to(ROOT / "src"))
        if f'"{inc_rel}"' not in raw_combined and f'"{hdr.name}"' not in raw_combined:
            issues.append(f"orphaned header never #included: {rel(hdr)}")

    # 4c. Unused free inline functions in src/**/*.h
    combined_stripped = "\n".join(stripped_by_file.values())
    inline_fn_re = re.compile(
        r"^\s*inline\s+(?:constexpr\s+)?[A-Za-z0-9_:<>&*\s]+?\b([a-z_][A-Za-z0-9_]*)\s*\(",
        re.MULTILINE,
    )
    for hdr in sorted((ROOT / "src").rglob("*.h")):
        txt = stripped_by_file[hdr]
        for m in inline_fn_re.finditer(txt):
            name = m.group(1)
            if name in ("if", "for", "while", "switch", "return", "operator"):
                continue
            if len(re.findall(rf"\b{re.escape(name)}\b", combined_stripped)) <= 1:
                lineno = txt[: m.start()].count("\n") + 1
                issues.append(f"{rel(hdr)}:{lineno}: unused inline function '{name}'")

    # 4d. Whole-program dead-strip linker check (macOS ld64 -dead_strip -map)
    if sys.platform == "darwin" and (BUILD_DIR / "build.ninja").exists() and shutil.which("ninja"):
        try:
            cmds = subprocess.check_output(
                ["ninja", "-C", str(BUILD_DIR), "-t", "commands", "log2v"],
                cwd=ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            ).splitlines()
        except (OSError, subprocess.SubprocessError):
            cmds = []
        link_cmd = next((c for c in reversed(cmds) if " -o log2v" in c), None)
        if link_cmd:
            with tempfile.TemporaryDirectory(prefix="log2v-dead-") as tmp:
                tmp_bin = pathlib.Path(tmp) / "log2v"
                tmp_map = pathlib.Path(tmp) / "dead.map"
                test_cmd = link_cmd.replace(
                    " -o log2v",
                    f" -o {shlex.quote(str(tmp_bin))} -Wl,-dead_strip -Wl,-map,{shlex.quote(str(tmp_map))}",
                )
                r = subprocess.run(test_cmd, shell=True, cwd=BUILD_DIR, capture_output=True, text=True)
                if r.returncode == 0 and tmp_map.exists():
                    mp = tmp_map.read_text(errors="ignore")
                    idx = mp.find("# Dead Stripped Symbols:")
                    if idx >= 0:
                        dead_syms = []
                        for line in mp[idx:].splitlines()[2:]:
                            parts = line.split("\t")
                            if len(parts) >= 3:
                                sym = parts[2].split("] ", 1)[-1].strip()
                                if sym.startswith(("__ZN5log2v", "__ZNK5log2v")):
                                    dead_syms.append(sym)
                        if dead_syms and shutil.which("c++filt"):
                            demangled = subprocess.check_output(
                                ["c++filt"] + dead_syms, text=True
                            ).splitlines()
                            checked_names: set[str] = set()
                            for d in demangled:
                                if d in ALLOW_DEAD_CPP_SYMBOLS:
                                    continue
                                short_name = _demangle_short_name(d)
                                if not short_name or short_name in checked_names:
                                    continue
                                checked_names.add(short_name)
                                pat = re.compile(rf"\b{re.escape(short_name)}\b")
                                non_decl_hits = 0
                                for txt in stripped_by_file.values():
                                    for line in txt.splitlines():
                                        if pat.search(line) and not _is_decl_or_def_line(line, short_name):
                                            non_decl_hits += 1
                                            break
                                    if non_decl_hits:
                                        break
                                if non_decl_hits == 0:
                                    issues.append(f"dead C++ function (0 call sites, stripped by linker): {d}")

    return issues


# ---- 5. Python syntax, AST lint & dead-code (+ optional ruff) ---------------

def _line_has_noqa(lines: list[str], lineno: int) -> bool:
    return 1 <= lineno <= len(lines) and "# noqa" in lines[lineno - 1]


def _check_python_ast(py_files: list[pathlib.Path]) -> list[str]:
    issues: list[str] = []
    texts: dict[pathlib.Path, str] = {}
    trees: dict[pathlib.Path, ast.AST] = {}
    tokens: dict[pathlib.Path, set[str]] = {}

    for p in py_files:
        src = p.read_text(encoding="utf-8")
        texts[p] = src
        try:
            tree = ast.parse(src, filename=str(p))
            compile(tree, str(p), "exec")
        except SyntaxError as e:
            issues.append(f"{rel(p)}:{e.lineno}: syntax error: {e.msg}")
            continue
        trees[p] = tree
        tokens[p] = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", src))

    for p, tree in trees.items():
        lines = texts[p].splitlines()
        rp = rel(p)

        # Collect Name/Attribute loads in this file
        used_names: set[str] = set()
        used_attrs: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used_names.add(node.id)
            elif isinstance(node, ast.Attribute):
                used_attrs.add(node.attr)
                if isinstance(node.value, ast.Name):
                    used_names.add(node.value.id)

        # 5a. Unused module-level imports
        if p.name != "__init__.py":
            for node in tree.body:
                if _line_has_noqa(lines, getattr(node, "lineno", 0)):
                    continue
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        name = alias.asname or alias.name.split(".")[0]
                        if name not in used_names:
                            issues.append(f"{rp}:{node.lineno}: unused import '{name}'")
                elif isinstance(node, ast.ImportFrom):
                    if node.module == "__future__":
                        continue
                    for alias in node.names:
                        if alias.name == "*":
                            continue
                        name = alias.asname or alias.name
                        if name not in used_names:
                            issues.append(f"{rp}:{node.lineno}: unused import '{name}'")

        # 5b. Unused top-level functions and classes (cross-file checked)
        other_tokens: set[str] = set()
        for q, toks in tokens.items():
            if q != p:
                other_tokens |= toks
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = node.name
                if name == "main" or name.startswith("__") or _line_has_noqa(lines, node.lineno):
                    continue
                if name not in used_names and name not in used_attrs and name not in other_tokens:
                    kind = "class" if isinstance(node, ast.ClassDef) else "function"
                    issues.append(f"{rp}:{node.lineno}: unused top-level {kind} '{name}'")

        # 5c. Per-function unused locals, mutable defaults, bare except, unreachable, dup dict keys
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                if not _line_has_noqa(lines, node.lineno):
                    issues.append(f"{rp}:{node.lineno}: bare 'except:' (catch Exception or specific error)")

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not _line_has_noqa(lines, node.lineno):
                    for d in list(node.args.defaults) + [x for x in node.args.kw_defaults if x is not None]:
                        if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                            issues.append(f"{rp}:{node.lineno}: mutable default argument in '{node.name}'")

                loaded: set[str] = set()
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                        loaded.add(sub.id)
                    elif isinstance(sub, (ast.Global, ast.Nonlocal)):
                        loaded.update(sub.names)

                assigned: dict[str, int] = {}

                def _collect_assigns(stmts: list[ast.stmt]) -> None:
                    for st in stmts:
                        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                            continue
                        if isinstance(st, ast.Assign):
                            for t in st.targets:
                                if isinstance(t, ast.Name):
                                    assigned.setdefault(t.id, st.lineno)
                        elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) and st.value is not None:
                            assigned.setdefault(st.target.id, st.lineno)
                        for attr in ("body", "orelse", "finalbody"):
                            sub_stmts = getattr(st, attr, None)
                            if isinstance(sub_stmts, list):
                                _collect_assigns(sub_stmts)
                        if isinstance(st, ast.Try):
                            for h in st.handlers:
                                _collect_assigns(h.body)

                _collect_assigns(node.body)
                for var, lineno in assigned.items():
                    if var.startswith("_") or _line_has_noqa(lines, lineno):
                        continue
                    if var not in loaded:
                        issues.append(f"{rp}:{lineno}: unused local variable '{var}' in '{node.name}'")

            if isinstance(node, ast.Dict):
                seen_keys: dict[tuple[type, object], int] = {}
                for k in node.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, (str, int, float, bool)):
                        key_id = (type(k.value), k.value)
                        if key_id in seen_keys and not _line_has_noqa(lines, k.lineno):
                            issues.append(f"{rp}:{k.lineno}: duplicate dict key {k.value!r}")
                        seen_keys[key_id] = k.lineno

            for attr in ("body", "orelse", "finalbody"):
                stmts = getattr(node, attr, None)
                if not isinstance(stmts, list):
                    continue
                for idx, st in enumerate(stmts[:-1]):
                    if isinstance(st, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                        nxt = stmts[idx + 1]
                        if not _line_has_noqa(lines, nxt.lineno):
                            issues.append(
                                f"{rp}:{nxt.lineno}: unreachable statement after {type(st).__name__.lower()}"
                            )
                        break

    return issues


def check_python(ctx: dict) -> list[str]:
    scan_dirs = [d for d in ("tools",) if (ROOT / d).is_dir()]
    py_files = sorted(p for d in scan_dirs for p in (ROOT / d).rglob("*.py"))
    issues = _check_python_ast(py_files)

    ruff = shutil.which("ruff")
    if ruff:
        r = subprocess.run([ruff, "check", *scan_dirs], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            out = (r.stdout + "\n" + r.stderr).strip()
            issues.append(f"[ruff]\n{out}")
    elif ctx["strict_external"]:
        issues.append("ruff not installed (install with `brew install ruff`)")

    return issues


# ---- 6. Repo hygiene, architecture rules, shaders, assets, shell ------------

def check_hygiene(ctx: dict) -> list[str]:
    issues: list[str] = []

    # 6a. Hard rule 6: src/{scene,voxel,render} must not include SDL or mGBA.
    for sub in ("src/scene", "src/voxel", "src/render"):
        for p in sorted((ROOT / sub).rglob("*")):
            if p.suffix not in (".cpp", ".h"):
                continue
            for lineno, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
                if re.match(r'^\s*#\s*include\s*[<"].*(SDL|mgba|MgbaHost)', line):
                    issues.append(f"{rel(p)}:{lineno}: violates AGENTS.md rule 6 (host/SDL include): {line.strip()}")

    # 6b. Hard rule #1: never track game data, saves, or asset dumps in git.
    try:
        tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    except (OSError, subprocess.SubprocessError):
        tracked = []
    for path in tracked:
        bad_ext = path.endswith((".gba", ".sav", ".ss", ".bin", ".state"))
        bad_dir = path.startswith(("probe-out/", "assets/dump/"))
        bad_rom_dir = path.startswith(("roms/", "bios/")) and not path.endswith("README.md")
        if bad_ext or bad_dir or bad_rom_dir:
            issues.append(f"violates AGENTS.md rule #1 (tracked game/scratch data): {path}")

    # 6c. Shaders: every shader on disk is embedded in CMakeLists.txt and vice versa.
    cmake_txt = (ROOT / "CMakeLists.txt").read_text()
    m = re.search(r"set\s*\(\s*LOG2V_SHADERS\s+([^)]+)\)", cmake_txt)
    if m:
        listed = set(m.group(1).split())
        on_disk = {p.name for p in (ROOT / "shaders").iterdir() if p.is_file() and not p.name.startswith(".")}
        for missing in sorted(listed - on_disk):
            issues.append(f"shader listed in CMakeLists.txt missing on disk: shaders/{missing}")
        for extra in sorted(on_disk - listed):
            issues.append(f"orphaned shader not embedded in CMakeLists.txt: shaders/{extra}")

    # Use the same included packs, path resolution and ownership as the model comparison tool.
    cmd = [sys.executable, "tools/assets/model_catalog.py", "--check"]
    if ctx["check_all"] and any(e["_rel"] == "src/render/ModelOrbit.cpp" for e in our_compile_entries()):
        cmd.extend(["--renderer", str(BUILD_DIR / "log2v")])
    check = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if check.returncode:
        issues.extend(check.stderr.strip().splitlines() or ["model catalog failed"])

    # 6e. Shell script syntax check
    sh_files = sorted((ROOT / "tools" / "scripts").glob("*.sh")) if (ROOT / "tools" / "scripts").is_dir() else []
    if sh_files:
        r = subprocess.run(["bash", "-n"] + [str(p) for p in sh_files], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            issues.append(f"[shell syntax]\n{(r.stdout + r.stderr).strip()}")

    return issues


CHECK_FNS = {
    "build": check_build,
    "tests": check_tests,
    "warnings": check_warnings,
    "analyze": check_analyze,
    "dead-cpp": check_dead_cpp,
    "python": check_python,
    "hygiene": check_hygiene,
}


def run_checks(
    *,
    check_all: bool = False,
    no_build: bool = False,
    skip_analyzer: bool = False,
    strict_external: bool = False,
    only: list[str] | None = None,
    verbose: bool = False,
) -> tuple[bool, list[str]]:
    selected = list(only) if only else list(ALL_CHECKS)
    if no_build and "build" in selected:
        selected.remove("build")

    all_issues: list[str] = []
    ctx: dict = {
        "check_all": check_all,
        "skip_analyzer": skip_analyzer,
        "strict_external": strict_external,
        "cpp_targets": [],
    }

    t0 = time.monotonic()
    for name in selected:
        # Refresh compile_commands target list right after `build` (or before first C++ check).
        if name in ("warnings", "analyze") and not ctx["cpp_targets"]:
            entries = our_compile_entries()
            ctx["cpp_targets"] = expand_cpp_targets(entries, check_all)

        ts = time.monotonic()
        errs = CHECK_FNS[name](ctx)
        dt = time.monotonic() - ts
        scope = ""
        if name in ("warnings", "analyze"):
            n = len(ctx["cpp_targets"])
            scope = f" ({n} TUs)" if n else " (no C++ changes)"
        status = "PASS" if not errs else f"FAIL ({len(errs)})"
        if verbose or errs:
            print(f"[check] {name:<9} {status}{scope}  {dt:.2f}s", flush=True)
        for e in errs:
            print(f"  ERROR [{name}]: {e}", flush=True)
            all_issues.append(f"[{name}] {e}")
        # If the build itself failed, don't cascade misleading downstream errors.
        if name == "build" and errs:
            break

    total = time.monotonic() - t0
    if not all_issues:
        mode = "all" if check_all else "changed"
        print(f"[check] OK ({', '.join(selected)}; mode={mode}; {total:.2f}s)", flush=True)
        return True, []
    print(f"[check] FAILED with {len(all_issues)} issue(s) in {total:.2f}s", flush=True)
    return False, all_issues


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--all", action="store_true", help="run warnings & Clang Static Analyzer on all C++ TUs")
    p.add_argument("--no-build", action="store_true", help="skip `cmake --build build`")
    p.add_argument("--skip-analyzer", action="store_true", help="skip Clang Static Analyzer")
    p.add_argument("--strict-external", action="store_true", help="fail if optional clang-tidy/ruff are missing")
    p.add_argument("--only", nargs="+", choices=ALL_CHECKS, help="run only specific checks")
    p.add_argument("-v", "--verbose", action="store_true", help="print timing for every check")
    a = p.parse_args()

    ok, _ = run_checks(
        check_all=a.all,
        no_build=a.no_build,
        skip_analyzer=a.skip_analyzer,
        strict_external=a.strict_external,
        only=a.only,
        verbose=a.verbose,
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
