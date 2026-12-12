#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Crash-cut test of the A/B installer on the host: for every crash point k of
# one install, kill the installer there (SIGKILL, like `kill -9` or a power
# cut), restart it with --resume, and check the device is whole again.
#
#   bash scripts/crashcut.sh [--bin DIR] [--report FILE] [--jsonl FILE]
#
# Both trial outcomes are cut: a healthy new version must end COMMITTED on
# version 2, a faulty one ROLLED-BACK on version 1. After recovery the device
# must pass `ts-run --check` (state whole, nothing pending, no journal, no
# leftover files, active image matches), trust the new metadata, and a second
# resume must find nothing to do. Exit 0 only when every point recovers.
# A kill before the journal exists leaves nothing to resume: the client's next
# update check then installs again, and that run must reach the same end.
# (The update keeps root version 1, so the trusted root.json is not replaced.)
# --report writes a Markdown table (results/host/crashcut.md). --jsonl writes the
# same run as JSON lines for the dashboard (results/host/crashcut.jsonl): one "run"
# line; per trial a "trace" line and the uncut install's own events from
# `ts-run --points --jsonl`; then one "cut" line per crash point.
set -euo pipefail
cd "$(dirname "$0")/.."

BIN=build/host/bin
REPORT=
JSONL=
while [ $# -gt 0 ]; do
    case $1 in
        --bin) BIN=$2; shift 2 ;;
        --report) REPORT=$2; shift 2 ;;
        --jsonl) JSONL=$2; shift 2 ;;
        *) echo "usage: crashcut.sh [--bin DIR] [--report FILE] [--jsonl FILE]" >&2; exit 2 ;;
    esac
done
[ -x "$BIN/ts-run" ] || make host >/dev/null

SCENARIO=scenarios/attacks/update-ok
APP=$(ls "$SCENARIO/installed")
OLD=$(sed -n 's/^installed = //p' "$SCENARIO/scenario.conf")
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
RUN=("$BIN/ts-run" --client config/client.conf --boot config/boot.conf --scenario "$SCENARIO")

fresh() { # fresh <dir>: a device running the old image, trusting the old metadata
    rm -rf "$1"
    "$BIN/ts-run" --dev "$1" --init --image "$SCENARIO/installed/$APP" --name "$APP" \
        --version "$OLD" >/dev/null
    cp -R "$SCENARIO/trusted" "$1/trusted"
}

# one_point <trial> <k> <want-outcome> <want-version>: prints "<point name>|<verdict>"
one_point() {
    local trial=$1 k=$2 outcome=$3 version=$4 dev=$WORK/dev out rc point why= how="resume"
    fresh "$dev"
    set +e
    out=$("${RUN[@]}" --dev "$dev" --trial "$trial" --kill-at "$k")
    rc=$?
    set -e
    point=$(printf '%s\n' "$out" | sed -n 's/^KILL at point [0-9]* //p')
    [ "$rc" -eq 137 ] && [ -n "$point" ] || why="not killed at point $k (exit $rc)"
    if [ -z "$why" ]; then
        set +e
        out=$("${RUN[@]}" --dev "$dev" --trial "$trial" --resume)
        if printf '%s\n' "$out" | tail -n 1 | grep "^IDLE after" >/dev/null; then
            how="nothing to resume, next check"
            out=$("${RUN[@]}" --dev "$dev" --trial "$trial")
        fi
        set -e
        printf '%s\n' "$out" | tail -n 1 | grep "^$outcome after" >/dev/null || why="resume: $(printf '%s\n' "$out" | tail -n 1)"
    fi
    if [ -z "$why" ]; then
        out=$("$BIN/ts-run" --dev "$dev" --check) || why="check: $out"
    fi
    if [ -z "$why" ]; then
        printf '%s\n' "$out" | grep " version $version " >/dev/null || why="runs the wrong version: $out"
    fi
    if [ -z "$why" ]; then
        local r f
        for r in director image; do
            for f in timestamp snapshot targets; do
                cmp -s "$dev/trusted/$r/$f.json" "$SCENARIO/repo/$r/$f.json" || why="trusted $r/$f.json is not the new metadata"
            done
        done
    fi
    if [ -z "$why" ]; then
        set +e
        "${RUN[@]}" --dev "$dev" --trial "$trial" --resume >/dev/null
        rc=$?
        set -e
        [ "$rc" -eq 5 ] || why="second resume was not idle (exit $rc)"
    fi
    printf '%s|%s\n' "${point:-?}" "${why:-recovered ($how): $outcome, version $version}"
}

count_points() { # count_points <trial>: crash points of one uncut install
    local dev=$WORK/count
    fresh "$dev"
    { "${RUN[@]}" --dev "$dev" --trial "$1" || true; } | sed -n 's/^[A-Z-]* after \([0-9]*\) crash points$/\1/p'
    if [ -n "$JSONL" ]; then
        fresh "$dev"
        printf '{"event":"trace","trial":"%s"}\n' "$1" >> "$JSONL"
        { "${RUN[@]}" --dev "$dev" --trial "$1" --points --jsonl || true; } >> "$JSONL"
    fi
}

json_str() { # json_str <text>: the text with \ and " escaped for a JSON string
    printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

if [ -n "$JSONL" ]; then
    mkdir -p "$(dirname "$JSONL")"
    printf '{"event":"run","target":"host","system":"%s %s","script":"scripts/crashcut.sh","scenario":"%s"}\n' \
        "$(uname -s)" "$(uname -m)" "$SCENARIO" > "$JSONL"
fi

N_OK=$(count_points ok)
N_FAIL=$(count_points fail)
TOTAL=0
PASSED=0
ROWS=
for trial in ok fail; do
    if [ "$trial" = ok ]; then n=$N_OK; want=COMMITTED; ver=$(sed -n 's/^release_version = //p' config/release.conf)
    else n=$N_FAIL; want=ROLLED-BACK; ver=$OLD; fi
    k=1
    while [ "$k" -le "$n" ]; do
        line=$(one_point "$trial" "$k" "$want" "$ver")
        point=${line%%|*}
        verdict=${line#*|}
        TOTAL=$((TOTAL + 1))
        case $verdict in recovered*) PASSED=$((PASSED + 1)); mark=pass ;; *) mark=FAIL ;; esac
        echo "$mark trial=$trial k=$k $point -> $verdict"
        if [ -n "$JSONL" ]; then
            printf '{"event":"cut","trial":"%s","k":%d,"step":"%s","what":"%s","pass":%s,"after":"%s"}\n' \
                "$trial" "$k" "$(json_str "${point%%: *}")" "$(json_str "${point#*: }")" \
                "$([ "$mark" = pass ] && echo true || echo false)" "$(json_str "$verdict")" >> "$JSONL"
        fi
        ROWS="$ROWS| $trial | $k | $point | $verdict |
"
        k=$((k + 1))
    done
done
echo "crashcut: $PASSED/$TOTAL crash points recovered (trial ok: $N_OK points, trial fail: $N_FAIL points)"

if [ -n "$REPORT" ]; then
    mkdir -p "$(dirname "$REPORT")"
    {
        echo "# Crash-cut test of the A/B installer (host)"
        echo
        echo "Generated by \`scripts/crashcut.sh --report\`. Do not edit by hand."
        echo
        echo "For every crash point k of one install of \`$SCENARIO\` the installer"
        echo "(\`ts-run\`) is killed with SIGKILL at point k, started again with \`--resume\`,"
        echo "and the device is checked: state whole, nothing pending, no journal, no"
        echo "leftover \`.tmp\`/\`.part\` file, active image matches its signed SHA-256, the"
        echo "new metadata is trusted, and a second resume finds nothing to do."
        echo "A healthy trial must end on the new version, a faulty trial on the old one."
        echo
        echo "**Result: $PASSED of $TOTAL crash points recovered** (healthy trial: $N_OK points,"
        echo "faulty trial: $N_FAIL points)."
        echo
        echo "| trial | k | killed at | after resume |"
        echo "|---|---|---|---|"
        printf '%s' "$ROWS"
    } > "$REPORT"
fi
[ "$PASSED" -eq "$TOTAL" ]
