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
# Settings: TS_RUN_LIMIT seconds before the run is stopped (default 60),
# TS_SUDO (default "sudo -n"), TS_TARGET_BIN (default src/build/qnx/bin),
# TS_DEV_DIR (default /dev/twinslot). The last three exist for the host tests.
set -u
name=$1
scen=$2
probe=${3:-}
limit=${TS_RUN_LIMIT:-60}
sudo=${TS_SUDO-sudo -n}
top=$(pwd)
src=$top/src
bin=${TS_TARGET_BIN:-$src/build/qnx/bin}
case $bin in /*) ;; *) bin=$top/$bin ;; esac
devdir=${TS_DEV_DIR:-/dev/twinslot}
run=$top/run/$name
rm -rf "$run"
mkdir -p "$run"

json() { # the text with backslashes and double quotes escaped
    printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

system=$(uname -a | awk '{ $2 = "qnx-target"; print }')
printf '{"event":"run","target":"qnx","system":"%s","repo":"%s","scenario":"%s","script":"scripts/qnx-run.sh"}\n' \
    "$(json "$system")" "$(cat "$src/REVISION" 2>/dev/null || echo unknown)" "$(json "$name")"

installed=$(sed -n 's/^installed = //p' "$src/$scen/scenario.conf")
if ! "$bin/ts-run" --dev "$run/dev" --init --image "$src/$scen/installed/vehicle-app" \
        --name vehicle-app --version "$installed" > "$run/init.log" 2>&1 \
        || ! cp -R "$src/$scen/trusted" "$run/dev/trusted"; then
    printf '{"event":"end","rc":2,"timeout":false,"error":"device init failed"}\n'
    exit 2
fi

: > "$run/events.jsonl"
(
    cd "$src" || exit 2
    # shellcheck disable=SC2086 # $sudo is a command and its flags
    $sudo "$bin/ts-launch" --bin "$bin" --dev "$run/dev" --client config/client.conf \
        --boot config/boot.conf --scenario "$scen" > "$run/events.jsonl" 2> "$run/stderr.log"
    echo $? > "$run/rc"
) &

pids() { # pids this run started, as its own events report them
    grep -E '"event":"(abilities|spawn|start|ready|app)"' "$run/events.jsonl" \
        | sed -n 's/.*"pid":\([0-9][0-9]*\).*/\1/p' | sort -u
}

probed=
if [ "$probe" = --probe ]; then
    # Wait for ts-slotd, then write from this shell: a process ts-launch did not
    # name as the writer. ts-slotd must answer EACCES.
    tries=0
    while [ ! -f "$run/rc" ] && [ "$tries" -lt 200000 ]; do
        if grep -q '"event":"ready"' "$run/events.jsonl"; then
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

waited=0
timeout=false
while [ ! -f "$run/rc" ]; do
    if [ "$waited" -ge "$limit" ]; then
        timeout=true
        for p in $(pids); do kill -9 "$p" 2> /dev/null; done
        break
    fi
    sleep 1
    waited=$((waited + 1))
done
# A run that did not end even after its pids were stopped is left to its
# own sudo; the end line says so (rc 124, timeout true).
for _ in 1 2 3 4 5; do [ -f "$run/rc" ] && break; sleep 1; done
[ -f "$run/rc" ] && wait

# Paths on the target start with the user's home; keep them relative.
sed "s#$top/##g" "$run/events.jsonl"
if [ -n "$probed" ]; then
    printf '{"event":"probe","role":"other-process","file":"%s/active","result":"%s"}\n' \
        "$(json "$devdir")" "$(json "$probed")"
fi
for p in $(pids); do
    if kill -0 "$p" 2> /dev/null; then
        kill -9 "$p" 2> /dev/null
        printf '{"event":"leftover","pid":%s}\n' "$p"
    fi
done
rc=$(cat "$run/rc" 2> /dev/null || echo 124)
printf '{"event":"end","rc":%s,"timeout":%s}\n' "$rc" "$timeout"
