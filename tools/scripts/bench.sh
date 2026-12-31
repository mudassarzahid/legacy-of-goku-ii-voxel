#!/usr/bin/env bash
# Frame-time benchmark walking a 4-way loop from a saved state so terrain rebuilds are included.
#
#   tools/scripts/bench.sh STATE_DIR [extra log2v args, e.g. --distance 600]
#   LOG2V_BIN=other/log2v tools/scripts/bench.sh ...   (compare two builds)
#
# Prints [bench] lines and, with LOG2V_PROFILE=1, per-rebuild stage costs.
set -euo pipefail
cd "$(dirname "$0")/../.."
bin="${LOG2V_BIN:-build/log2v}"
[ -x "$bin" ] || { echo "build first: make build" >&2; exit 2; }

state="${1:-}"
[ -n "$state" ] && [ -f "$state/state.ss" ] || { echo "usage: $0 STATE_DIR [log2v args]" >&2; exit 2; }
shift

press=()
for leg in "100 RIGHT" "400 DOWN" "700 LEFT" "1000 UP"; do
    read -r from key <<<"$leg"
    for f in $(seq "$from" 6 $((from + 294))); do press+=("$f:$key"); done
done
spec=$(IFS=,; printf '%s' "${press[*]}")

out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
"$bin" --resume "$state" --capture "$out/bench.png" --frames 1320 --bench 60 \
    --press "$spec" --hold 6 --hidden --time 12:00 --save "$out/scratch.sav" "$@" 2>&1 |
    grep -E '^\[(bench|stages)\]|^\[profile\] (build|rebuild)'
