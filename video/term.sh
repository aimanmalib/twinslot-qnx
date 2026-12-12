#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Turn the shortened terminal take into the clip the video plays.
#
#   bash video/term.sh [CAST] [OUT]   (default video/assets/take.cast -> video/assets/term.mp4)
#
# agg draws the take with the dashboard's colours (ui/style.css), ffmpeg makes
# an H.264 clip of it. Needs agg and ffmpeg on PATH.
set -euo pipefail
cd "$(dirname "$0")/.."
cast=${1:-video/assets/take.cast}
out=${2:-video/assets/term.mp4}
size=${TS_TERM_FONT:-25}
# background, text, then the 16 terminal colours
theme=12261f,f4f1ea,0e1f19,f0937f,7fd3a8,f2c06f,a9bfb4,e8a23a,a9bfb4,f4f1ea,2f4d41,f0937f,7fd3a8,f2c06f,a9bfb4,e8a23a,a9bfb4,f4f1ea
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
agg --font-family "DejaVu Sans Mono" --font-size "$size" --line-height 1.3 --theme "$theme" \
    --idle-time-limit 2 --fps-cap 30 --last-frame-duration 1 "$cast" "$tmp/term.gif"
ffmpeg -loglevel error -y -i "$tmp/term.gif" -movflags +faststart -pix_fmt yuv420p \
    -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 18 -preset medium "$out"
echo "term.sh: $out"
