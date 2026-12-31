#!/usr/bin/env bash
# Capture a probe run of the default ROM into probe-out/<name>.
set -euo pipefail
cd "$(dirname "$0")/../.."

rom="${1:-roms/legacy-of-goku-ii.gba}"
name="${2:-field}"
frames="${3:-7000}"

[ -f "$rom" ] || { echo "ROM not found: $rom" >&2; exit 2; }
[ -x build/log2v-probe ] || { echo "build first: cmake -S . -B build -G Ninja && cmake --build build" >&2; exit 2; }

mkdir -p "probe-out/$name"
./build/log2v-probe "$rom" --frames "$frames" --every 200 --hold 6 \
    --press "$(tools/scripts/press-intro.sh)" --out "probe-out/$name"
echo "capture written to probe-out/$name"
