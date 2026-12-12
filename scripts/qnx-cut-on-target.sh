#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Runs ON the QNX target (POSIX sh), started by `scripts/qnx-run.sh --crashcut`
# from the work folder. One crash cut of one install, printed as JSON lines:
#
#   sh src/scripts/qnx-cut-on-target.sh NAME SCENARIO MODE K
#
# MODE agent  ts-agent stops itself at crash point K (--hold-at, src/qnx/ts-agent.c);
#             this script sends it `kill -9`; ts-launch ends; then ts-launch
#             --resume (and, when there was nothing to resume, the next update
#             check) must finish the install
# MODE slotd  the same hold, but `kill -9` goes to ts-slotd, the resource
#             manager behind /dev/twinslot; ts-agent then continues (SIGCONT)
# MODE app    no hold: `kill -9` goes to the new application as soon as it is
#             started for its trial boot (K is not used)
# After the cut the device is checked (ts-run --check), the trusted metadata is
# compared with the update's, and one more ts-launch --resume must find
# nothing to do (exit 5). Lines: the run header with "cut"; per ts-launch run a
# "phase" line, its events and a "phase-end" line with its exit code; "kill"
# (what got `kill -9`); "check"; "trusted"; "leftover" if any; "end".
# When ts-agent never reaches point K the install ran uncut: an "uncut" line
# and the end, nothing else (scripts/qnx-run.sh stops counting there).
# Only pids this run started are signalled. Settings: scripts/qnx-target-lib.sh.
set -u
name=$1
scen=$2
mode=$3
k=$4
# shellcheck source=scripts/qnx-target-lib.sh
. "$(dirname "$0")/qnx-target-lib.sh"

tl_header "$name" ",\"cut\":{\"mode\":\"$mode\",\"k\":$k}"
if ! tl_init "$scen"; then
    printf '{"event":"end","rc":2,"timeout":false,"error":"device init failed"}\n'
    exit 2
fi

pid_of() { # pid_of TAG FILTER: pid on the first line of TAG's events matching FILTER
    grep -E "$2" "$run/$1.events" | head -n 1 | sed -n 's/.*"pid":\([0-9][0-9]*\).*/\1/p'
}

phase() { # phase TAG ARGS...: one ts-launch run, printed with its exit code
    printf '{"event":"phase","phase":"%s"}\n' "$1"
    tag=$1
    shift
    tl_launch "$tag" --scenario "$scen" "$@"
    tl_wait "$tag"
    tl_print "$tag"
    printf '{"event":"phase-end","phase":"%s","rc":%s}\n' "$tag" "$tl_rc"
}

# 1. The cut. ts-agent prints "hold" and stops itself; then this shell sends
#    kill -9. The application is killed when its trial boot starts it.
if [ "$mode" = app ]; then
    tl_launch cut --scenario "$scen"
else
    tl_launch cut --scenario "$scen" --hold-at "$k"
fi
victim=
role=
held=
tries=0
while [ ! -f "$run/cut.rc" ] && [ "$tries" -lt 200000 ]; do
    if [ "$mode" = app ]; then
        victim=$(sed -n '/"event":"trial-boot"/,$p' "$run/cut.events" \
            | grep '"event":"spawn","role":"ts-vehicle-app"' | head -n 1 | sed -n 's/.*"pid":\([0-9][0-9]*\).*/\1/p')
        role=ts-vehicle-app
    else
        held=$(pid_of cut '"event":"hold"')
        if [ -n "$held" ]; then
            if [ "$held" != "$(pid_of cut '"event":"spawn","role":"ts-agent"')" ]; then
                victim=none
                role="hold pid is not the ts-agent this run started"
            elif [ "$mode" = agent ]; then
                victim=$held
                role=ts-agent
            else
                victim=$(pid_of cut '"event":"spawn","role":"ts-slotd"')
                role=ts-slotd
            fi
        fi
    fi
    [ -n "$victim" ] && break
    tries=$((tries + 1))
done
sent=false
if [ -n "$victim" ] && [ "$victim" != none ] && kill -9 "$victim" 2> /dev/null; then
    sent=true
fi
if [ "$mode" = slotd ] && [ -n "$held" ]; then
    kill -CONT "$held" 2> /dev/null
fi
printf '{"event":"phase","phase":"cut"}\n'
tl_wait cut
tl_print cut
printf '{"event":"phase-end","phase":"cut","rc":%s}\n' "$tl_rc"
if [ -z "$victim" ]; then
    printf '{"event":"uncut","k":%s}\n' "$k"
    tl_leftover
    printf '{"event":"end","rc":%s,"timeout":%s}\n' "$tl_rc" "$tl_timeout"
    exit 0
fi
printf '{"event":"kill","signal":"KILL","role":"%s","pid":%s,"k":%s,"sent":%s}\n' \
    "$(tl_json "$role")" "$([ "$victim" = none ] && echo 0 || echo "$victim")" "$k" "$sent"

# 2. Recovery: after a killed installer the next start resumes from its
#    journal; with no journal yet, the next update check installs again.
if [ "$mode" = agent ]; then
    phase resume --resume
    if [ "$tl_rc" = 5 ]; then
        phase next
    fi
fi

# 3. The device is whole, trusts the new metadata, and has nothing left to do.
if out=$("$bin/ts-run" --dev "$run/dev" --check 2>&1); then ok=true; else ok=false; fi
printf '{"event":"check","ok":%s,"detail":"%s"}\n' "$ok" "$(tl_json "$out")"
same=true
for r in director image; do
    for f in timestamp snapshot targets; do
        cmp -s "$run/dev/trusted/$r/$f.json" "$src/$scen/repo/$r/$f.json" || same=false
    done
done
printf '{"event":"trusted","new_metadata":%s}\n' "$same"
phase again --resume
tl_leftover
printf '{"event":"end","rc":0,"timeout":%s}\n' "$tl_timeout"
