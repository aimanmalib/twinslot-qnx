#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Runs ON the QNX target (POSIX sh), started by scripts/qnx-run.sh from the
# work folder (~/twinslot). Plays one scenario through ts-launch and prints
# the run as JSON lines on stdout:
#   {"event":"run",...}   header: uname -a (host name replaced), commit, scenario
#   every ts-launch / ts-slotd / ts-agent / ts-vehicle-app event, in order
#   {"event":"probe",...} with --probe: another process writes /dev/twinslot/active
#   {"event":"leftover","pid":N}  a pid this run started that was still alive (then killed)
#   {"event":"end","rc":N,"timeout":false}
# No wall-clock times and no durations are written.
#
#   sh src/scripts/qnx-on-target.sh NAME SCENARIO [--probe]
#     SCENARIO  folder relative to src/, e.g. scenarios/attacks/update-ok
#
# Only ts-launch is started with "sudo -n": it locks its abilities and switches
# back to this user before it starts anything (docs/decisions/0005). At the end
# this script stops only the pids this run recorded (kill, never by name).
# Settings and shared steps: scripts/qnx-target-lib.sh.
set -u
name=$1
scen=$2
probe=${3:-}
# shellcheck source=scripts/qnx-target-lib.sh
. "$(dirname "$0")/qnx-target-lib.sh"

tl_header "$name"
if ! tl_init "$scen"; then
    printf '{"event":"end","rc":2,"timeout":false,"error":"device init failed"}\n'
    exit 2
fi
tl_launch main --scenario "$scen"

probed=
if [ "$probe" = --probe ]; then
    # Wait for ts-slotd, then write from this shell: a process ts-launch did not
    # name as the writer. ts-slotd must answer EACCES.
    tries=0
    while [ ! -f "$run/main.rc" ] && [ "$tries" -lt 200000 ]; do
        if grep -q '"event":"ready"' "$run/main.events"; then
            if (echo a > "$devdir/active") 2> "$run/probe.err"; then
                probed=written
            elif grep -q 'ermission denied' "$run/probe.err"; then
                probed=EACCES
            else
                probed="error: $(head -n 1 "$run/probe.err")"
            fi
            break
        fi
        tries=$((tries + 1))
    done
    [ -n "$probed" ] || probed=missed
fi

tl_wait main
tl_print main
if [ -n "$probed" ]; then
    printf '{"event":"probe","role":"other-process","file":"%s/active","result":"%s"}\n' \
        "$(tl_json "$devdir")" "$(tl_json "$probed")"
fi
tl_leftover
printf '{"event":"end","rc":%s,"timeout":%s}\n' "$tl_rc" "$tl_timeout"
