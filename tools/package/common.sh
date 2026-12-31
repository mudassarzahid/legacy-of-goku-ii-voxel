# Shared by macos.sh and windows.sh: pinned downloads, the files every package holds, its last check.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DOWNLOADS="$ROOT/.cache/package"
DIST="${DIST:-$ROOT/dist}"
JOBS="${JOBS:-$(getconf _NPROCESSORS_ONLN)}"
VERSION="${VERSION:-$(sed -nE 's/^project\(.* VERSION ([0-9.]+).*/\1/p' "$ROOT/CMakeLists.txt")}"
VERSION="${VERSION#v}"
SDL="2.32.10"
SDL_URL="https://github.com/libsdl-org/SDL/releases/download/release-$SDL"

# fetch URL SHA256: the unpacked folder's parent, downloaded once.
fetch() {
    local file="$DOWNLOADS/${1##*/}" into
    into="$DOWNLOADS/unpacked/$(basename "$file")"
    mkdir -p "$DOWNLOADS"
    [[ -f "$file" ]] || curl --fail --location --silent --show-error --output "$file" "$1"
    if [[ "$(python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$file")" != "$2" ]]; then
        echo "package: $file is not the expected download" >&2
        return 1
    fi
    [[ -d "$into" ]] || { mkdir -p "$into.part" && tar -xf "$file" -C "$into.part" && mv "$into.part" "$into"; }
    echo "$into"
}

build() {  # build DIR [cmake options]
    local dir="$1"
    shift
    cmake -S "$ROOT" -B "$dir" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DLOG2V_BUILD_PROBE=OFF -DLOG2V_BUILD_TESTS=OFF -DLOG2V_STATIC=ON "$@"
    cmake --build "$dir" --target log2v --parallel "$JOBS"
}

# add_files ASSETS_DIR PACKAGE_DIR SDL_LICENCE: models and packs, the player's README, the licences.
add_files() {
    mkdir -p "$1" "$2/licenses"
    tar -cf - -C "$ROOT/assets" --exclude='./dump' --exclude='.DS_Store' . | tar -xf - -C "$1"
    cp "$ROOT/tools/package/README.txt" "$2/README.txt"
    cp "$ROOT/LICENSE" "$2/licenses/LICENSE.txt"
    cp "$3" "$2/licenses/SDL2.txt"
    cp "$ROOT/third_party/mgba/src/third-party/zlib/LICENSE" "$2/licenses/zlib.txt"
    {
        echo "mGBA, Mozilla Public License 2.0, built unmodified from"
        echo "https://github.com/mgba-emu/mgba/tree/$(git -C "$ROOT" ls-files -s third_party/mgba | cut -d' ' -f2)"
        echo
        cat "$ROOT/third_party/mgba/LICENSE"
    } > "$2/licenses/mGBA.txt"
}

# pack PACKAGE_DIR: the ZIP, after making sure that no game data is in it.
pack() {
    local zip="$DIST/${1##*/}.zip" found
    found="$(find "$1" \( -iname '*.gba' -o -iname '*.bin' -o -iname '*.sav' -o -iname '*.srm' -o -iname '*.ss' \
        -o -iname '*.state' -o -name dump -o -name replays \) -print)"
    if [[ -n "$found" ]]; then
        echo "package: game data must not be in a package: $found" >&2
        return 1
    fi
    mkdir -p "$DIST"
    rm -f "$zip"
    (cd "$(dirname "$1")" && zip -r -y -q "$zip" "$(basename "$1")")
    echo "package: $zip ($(du -h "$zip" | cut -f1))"
}
