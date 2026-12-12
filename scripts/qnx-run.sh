#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Play scenarios on the QNX 8.0 target and bring the runs back as
# results/qnx/<name>.jsonl, then check them against the scenarios'
# expectations and write results/qnx/RUN.md (tools/qnx_results.py).
#
#   bash scripts/qnx-sync.sh && bash scripts/qnx-build.sh   (once per commit)
#   bash scripts/qnx-run.sh [--out DIR] [NAME ...]
#   bash scripts/qnx-run.sh --crashcut [--out DIR]
#
# NAME is a folder in scenarios/attacks/ or scenarios/trial/, or "eacces":
# v2-silent (its trial keeps ts-slotd up for the whole trial) while another
# process writes /dev/twinslot/active. Without NAME every scenario runs.
# Each run is one ssh call to scripts/qnx-on-target.sh, which stops only the
# pids that run started. Settings: scripts/qnx-lib.sh.
#
# --crashcut (default --out results/qnx/crashcut): the crash-cut test on the
# target, one ssh call to scripts/qnx-cut-on-target.sh per cut, one file each.
# For update-ok (must end COMMITTED) and v2-bad (must end ROLLED-BACK):
# ts-agent gets `kill -9` at crash point k = 1, 2, ... until a run reaches no
# point k (that file holds the uncut install, so N = k - 1). Then for
# update-ok: ts-slotd gets `kill -9` while ts-agent holds at the trial point,
# and the new application gets `kill -9` during its trial boot. The files are
# checked by tools/qnx_crashcut.py, which writes results/qnx/crashcut.md.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh

OUT=results/qnx
CRASHCUT=
if [ "${1:-}" = --crashcut ]; then CRASHCUT=1; OUT=results/qnx/crashcut; shift; fi
if [ "${1:-}" = --out ]; then OUT=$2; shift 2; fi
if [ -z "$CRASHCUT" ] && [ $# -eq 0 ]; then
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
cut() { # cut NAME SCENARIO MODE K: one cut on the target into $OUT/NAME.jsonl
    tq "nice sh src/scripts/qnx-cut-on-target.sh '$1' '$2' $3 $4" > "$OUT/$1.jsonl.part"
    mv "$OUT/$1.jsonl.part" "$OUT/$1.jsonl"
}
if [ -n "$CRASHCUT" ]; then
    rm -f "$OUT"/*.jsonl
    for name in update-ok v2-bad; do
        scen=scenarios/attacks/$name
        [ -d "$scen" ] || scen=scenarios/trial/$name
        k=1
        while :; do
            if [ "$k" -gt 200 ]; then
                echo "$name: still cutting at point $k; stopping" >&2
                exit 1
            fi
            file=$(printf '%s-k%02d' "$name" "$k")
            cut "$file" "$scen" agent "$k"
            if grep '"event":"uncut"' "$OUT/$file.jsonl" > /dev/null; then
                echo "$name: $((k - 1)) crash points"
                break
            fi
            k=$((k + 1))
        done
    done
    # The trial point: where ts-agent holds after "pending", before the trial boot.
    trial_k=$(grep -l '"event":"hold".*"step":"trial"' "$OUT"/update-ok-k*.jsonl | head -n 1 \
        | sed -n 's/.*-k0*\([0-9][0-9]*\)\.jsonl$/\1/p')
    cut update-ok-slotd scenarios/attacks/update-ok slotd "${trial_k:?no trial point found}"
    cut update-ok-app scenarios/attacks/update-ok app 0
    exec python3 tools/qnx_crashcut.py --results "$OUT" --report results/qnx/crashcut.md
fi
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
