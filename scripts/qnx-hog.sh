#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Install an update on the QNX target while busy loops compete for every CPU.
#   bash scripts/qnx-hog.sh [RUNS] [HOGS]      (default 30 runs, 4 loops; settings: scripts/qnx-lib.sh)
# Run scripts/qnx-sync.sh and qnx-build.sh first. The target plays scenarios/attacks/update-ok
# RUNS times while HOGS loops spin at the update's own priority, then stops them by pid.
# Writes results/qnx/hog/update-ok-NN.jsonl and results/qnx/hog/RUN.md. Counts only: no
# wall-clock times or durations are taken.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh
runs=${1:-30}
hogs=${2:-4}
OUT=results/qnx/hog
tq_require_head
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tq "sh src/scripts/qnx-hog-on-target.sh hog '$runs' '$hogs' 2> /dev/null"
tq 'tar -cf - hog && rm -rf hog' | tar -xf - -C "$tmp"
rm -rf "$OUT"
mkdir -p "$OUT"
cp "$tmp"/hog/update-ok-*.jsonl "$tmp/hog/hogs" "$OUT/"
python3 tools/qnx_hog.py --results "$OUT" --runs "$runs" --hogs "$hogs"
