#!/usr/bin/env bash
# Replay determinism check (docs/decisions.md): walks all eight directions with
# ki blasts from a saved state, then checks that fresh cores replay identically
# within one process and across two processes. Writes fingerprints to probe-out/determinism/.
#
#   tools/scripts/determinism.sh STATE_DIR [ROM] [FRAMES]
set -euo pipefail
cd "$(dirname "$0")/../.."

dir="${1:?usage: tools/scripts/determinism.sh STATE_DIR [ROM] [FRAMES]}"
rom="${2:-roms/Dragon Ball Z - The Legacy of Goku II (USA).gba}"
frames="${3:-3600}"
[ -f "$dir/state.ss" ] || { echo "no state.ss in $dir" >&2; exit 2; }
[ -f "$rom" ] || { echo "ROM not found: $rom" >&2; exit 2; }
[ -x build/log2v ] || { echo "build first: make build" >&2; exit 2; }

# Each press is held 20 frames; pressing a direction every 20 frames holds it.
# A direction lasts 240 frames, cycling through the four cardinals and the four
# diagonals; B (ki blast) every 300 frames, A every 900.
dirs=(UP RIGHT DOWN LEFT UP+RIGHT RIGHT+DOWN DOWN+LEFT LEFT+UP)
press=""
for ((f = 0; f < frames; f += 20)); do
    for key in ${dirs[$(((f / 240) % 8))]//+/ }; do press+="$f:$key,"; done
    if ((f % 300 == 140)); then press+="$f:B,"; fi
    if ((f % 900 == 460)); then press+="$f:A,"; fi
done

out="probe-out/determinism/$(basename "$(cd "$dir" && pwd)")-$(basename "$rom" .gba | tr ' ' '_')"
mkdir -p "$out"
run() {
    ./build/log2v --rom "$rom" --resume "$dir" --determinism "$1" --frames "$frames" \
        --hold 20 --press "$press"
}
run "$out/run1.tsv"
echo "[determinism] second process ..."
run "$out/run2.tsv" | grep -E "PASS|FAIL" || true
if cmp -s "$out/run1.tsv" "$out/run2.tsv"; then
    echo "[determinism] separate processes: ok (identical fingerprints, $out)"
else
    echo "[determinism] separate processes: FAIL (diff $out/run1.tsv $out/run2.tsv)"
    exit 1
fi
