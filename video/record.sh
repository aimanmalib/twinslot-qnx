#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Record the demo video's terminal take on a real QNX 8.0 target.
#
#   TS_SSH_CONFIG=FILE TS_QNX_HOST=ALIAS bash video/record.sh [OUT_DIR]
#
# Runs video/steps.txt with video/play.sh inside asciinema, in this checkout
# (scripts/qnx-show.sh checks that the target holds HEAD, built). Writes
# OUT_DIR/take.cast and OUT_DIR/marks.txt (default video/work, ignored by git),
# then video/cast_cut.py caps the waits so the take shows no run length:
# OUT_DIR/cut.cast and OUT_DIR/marks.json. Nothing goes to results/.
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:-video/work}
command -v asciinema > /dev/null || { echo "record.sh: asciinema is not on PATH" >&2; exit 2; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "record.sh: commit first; the target must run exactly HEAD" >&2
    exit 2
fi
mkdir -p "$out"
rm -f "$out/marks.txt"
TS_MARKS="$out/marks.txt" asciinema rec --overwrite -q --cols "${TS_COLS:-104}" --rows "${TS_ROWS:-26}" \
    -c "bash video/play.sh video/steps.txt" "$out/take.cast"
python3 video/cast_cut.py "$out/take.cast" "$out/marks.txt" "$out/cut.cast" "$out/marks.json"
