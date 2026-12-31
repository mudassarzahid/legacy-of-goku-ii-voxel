#!/usr/bin/env bash
# Emit the --press schedule that walks the intro into the first playable field (ALFE and ALFP).
#
#   log2v-probe roms/game.gba --frames 7000 --every 200 \
#       --press "$(tools/scripts/press-intro.sh)"
#
# Intro timeline (see docs/game-format.md):
#   ~f300 language select -> A; ~f960 title -> START; ~f1440 file select -> A, A;
#   ~f1600 story intro -> mash A; ~f5600 free-roam field.
set -euo pipefail

parts=("320:A" "1400:START" "1460:A" "1560:A")
for frame in $(seq 1800 24 9000); do
    parts+=("${frame}:A")
done

IFS=,; printf '%s' "${parts[*]}"
