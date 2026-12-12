#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Play scenarios on the QNX 8.0 target and bring the runs back as
# results/qnx/<name>.jsonl, then check them against the scenarios'
# expectations and write results/qnx/RUN.md (tools/qnx_results.py).
#
#   bash scripts/qnx-sync.sh && bash scripts/qnx-build.sh   (once per commit)
#   bash scripts/qnx-run.sh [--out DIR] [NAME ...]
#
# NAME is a folder in scenarios/attacks/ or scenarios/trial/, or "eacces":
# v2-silent (its trial keeps ts-slotd up for the whole trial) while another
# process writes /dev/twinslot/active. Without NAME every scenario runs.
# Each run is one ssh call to scripts/qnx-on-target.sh, which stops only the
# pids that run started. Settings: scripts/qnx-lib.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh

OUT=results/qnx
if [ "${1:-}" = --out ]; then OUT=$2; shift 2; fi
if [ $# -eq 0 ]; then
    for d in scenarios/attacks/*/ scenarios/trial/*/; do set -- "$@" "$(basename "$d")"; done
    set -- "$@" eacces
fi

if ! head=$(git rev-parse HEAD 2> /dev/null); then
    echo "not a git checkout: qnx-run.sh compares the target with HEAD; run scripts/qnx-sync.sh from a clone" >&2
    exit 2
fi
remote=$(tq 'cat src/REVISION' || true)
if [ "$remote" != "$head" ]; then
    echo "the target has '${remote:-nothing}', not HEAD $head: run scripts/qnx-sync.sh and qnx-build.sh" >&2
    exit 2
fi

mkdir -p "$OUT"
for name in "$@"; do
    probe=
    scen=
    if [ "$name" = eacces ]; then
        scen=scenarios/trial/v2-silent
        probe=--probe
    elif [ -d "scenarios/attacks/$name" ]; then
        scen=scenarios/attacks/$name
    elif [ -d "scenarios/trial/$name" ]; then
        scen=scenarios/trial/$name
    else
        echo "no scenario named $name" >&2
        exit 2
    fi
    tq "nice sh src/scripts/qnx-on-target.sh '$name' '$scen' $probe" > "$OUT/$name.jsonl.part"
    mv "$OUT/$name.jsonl.part" "$OUT/$name.jsonl"
    echo "ran $name"
done

python3 tools/qnx_results.py --results "$OUT" --report "$OUT/RUN.md"
