#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Watch one run on the QNX 8.0 target as it happens, in readable lines
# (tools/ts_show.py). Nothing is written to results/: use qnx-run.sh for that.
#
#   bash scripts/qnx-show.sh NAME            # a scenario, or "eacces"
#   bash scripts/qnx-show.sh --cut NAME K    # kill -9 ts-agent at crash point K
#   bash scripts/qnx-show.sh --brief NAME ...# one line per scenario: outcome, reason
#   bash scripts/qnx-show.sh --attacker      # the attacker corpus through ts-verify
#   bash scripts/qnx-show.sh --system        # uname -a, host name shown as qnx-target
#
# Same target, settings and pid rules as qnx-run.sh (scripts/qnx-lib.sh): the
# target must hold HEAD, built (qnx-sync.sh, qnx-build.sh).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh

scenario_dir() { # scenario_dir NAME: the folder of a scenario name
    if [ -d "scenarios/attacks/$1" ]; then echo "scenarios/attacks/$1"
    elif [ -d "scenarios/trial/$1" ]; then echo "scenarios/trial/$1"
    else echo "no scenario named $1" >&2; return 2
    fi
}

one() { # one NAME: the JSON lines of one scenario run on the target
    local scen probe=
    if [ "$1" = eacces ]; then scen=scenarios/trial/v2-silent; probe=--probe
    else scen=$(scenario_dir "$1")
    fi
    tq "nice sh src/scripts/qnx-on-target.sh '$1' '$scen' $probe"
}

tq_require_head
case "${1:-}" in
    "" | -h | --help)
        sed -n '3,13p' "$0" | sed 's/^# \{0,1\}//'
        exit 2 ;;
    --cut)
        [ $# -eq 3 ] || { echo "usage: qnx-show.sh --cut NAME K" >&2; exit 2; }
        case $3 in *[!0-9]* | "") echo "K must be a number, not '$3'" >&2; exit 2 ;; esac
        scen=$(scenario_dir "$2")
        name=$(printf '%s-k%02d' "$2" "$((10#$3))")
        tq "nice sh src/scripts/qnx-cut-on-target.sh '$name' '$scen' agent $((10#$3))" | python3 -u tools/ts_show.py ;;
    --system)
        tq_home 'uname -a' | awk '{ $2 = "qnx-target"; print }' ;;
    --attacker)
        tq "nice sh src/scripts/qnx-attacker-on-target.sh attacker" | python3 -u tools/ts_show.py ;;
    --brief)
        shift
        tmp=$(mktemp -d)
        trap 'rm -rf "$tmp"' EXIT
        for name in "$@"; do
            one "$name" > "$tmp/$name.jsonl" || true
            python3 tools/ts_show.py --brief "$tmp/$name.jsonl"
        done ;;
    *)
        [ $# -eq 1 ] || { echo "usage: qnx-show.sh NAME" >&2; exit 2; }
        one "$1" | python3 -u tools/ts_show.py ;;
esac
