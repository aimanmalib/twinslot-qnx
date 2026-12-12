#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Runs ON the QNX target (POSIX sh), started by scripts/qnx-attacker.sh from
# the work folder (~/twinslot). Prints one run as JSON lines on stdout:
#   {"event":"run",...}       header: uname -a (host name replaced), commit, mode
#   attacker: one {"event":"package",...} line per package of the committed
#     attacker corpus, replayed by tools/attacker.py through the ts-verify that
#     make qnx built on this target (the same replay as on the host)
#   codelab: the codelab of docs/tutorial.md in a scratch copy of the source:
#     build, attack (must be accepted), patch, build, attack (must be refused),
#     one {"event":"codelab","step":...} line per step
#   {"event":"end","rc":N,"timeout":false}
# No wall-clock times, no durations, no root: ts-verify only reads files, so
# nothing is started in the background and nothing is left to stop.
#
#   sh src/scripts/qnx-attacker-on-target.sh attacker|codelab
set -u
mode=$1
tl_script=scripts/qnx-attacker.sh
# shellcheck source=scripts/qnx-target-lib.sh
. "$(dirname "$0")/qnx-target-lib.sh"

# relative TEXT: TEXT with the work folder path cut out, as a JSON string body
relative() {
    tl_json "$(printf '%s' "$1" | sed "s|$top/||g; s|$top|.|g")"
}

# step NAME RC LOG: one codelab line; the last line of LOG is its output
step() {
    printf '{"event":"codelab","step":"%s","rc":%s,"line":"%s"}\n' "$1" "$2" \
        "$(relative "$(tail -n 1 "$3" 2> /dev/null)")"
}

build() { # build NAME: the two tools the codelab uses, in the scratch copy
    make build/qnx/bin/ts-verify build/qnx/bin/ts-repo > "$run/$1.log" 2>&1
    rc=$?
    step "$1" "$rc" "$run/$1.log"
    return "$rc"
}

attack() { # attack NAME: the page's attack; ts-verify exits 0 (accepted) or 1 (refused)
    sh -e "$run/attack.sh" > "$run/$1.log" 2>&1
    step "$1" $? "$run/$1.log"
}

tl_header "$mode"
rc=0
case $mode in
attacker)
    TMPDIR=$run/tmp
    export TMPDIR
    mkdir -p "$TMPDIR"
    python3 "$src/tools/attacker.py" replay --bin "$bin" --report-dir "$run/report" --jsonl \
        2> "$run/replay.err"
    rc=$?
    ;;
codelab)
    repo=$run/repo
    mkdir -p "$repo"
    cp -R "$src/." "$repo/" && rm -rf "$repo/build" && cd "$repo" || rc=2
    if [ "$rc" = 0 ]; then
        python3 tools/codelab.py attack --bin build/qnx/bin > "$run/attack.sh" || rc=2
    fi
    if [ "$rc" = 0 ] && build build-before; then
        attack before
        python3 tools/codelab.py patch > "$run/lifetime.diff"
        patch -p1 < "$run/lifetime.diff" > "$run/patch.log" 2>&1
        prc=$?
        step patch "$prc" "$run/patch.log"
        if [ "$prc" = 0 ] && build build-after; then
            attack after
        else
            rc=1
        fi
    else
        rc=1
    fi
    cd "$top" || rc=2
    ;;
*)
    echo "mode must be attacker or codelab, not '$mode'" >&2
    rc=2
    ;;
esac
printf '{"event":"end","rc":%s,"timeout":false}\n' "$rc"
