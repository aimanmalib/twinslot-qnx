# SPDX-License-Identifier: Apache-2.0
# Shared by scripts/qnx-on-target.sh, qnx-cut-on-target.sh and
# qnx-attacker-on-target.sh (sourced, POSIX sh, ON the QNX target, from the
# work folder). Sets top, src, bin, devdir,
# limit, sudo and run=$top/run/$1, and gives:
#   tl_json TEXT             TEXT with \ and " escaped for a JSON string
#   tl_header NAME [EXTRA]   the run header line (host name replaced, no time;
#                            the host script it names = $tl_script)
#   tl_init SCEN             a fresh device in $run/dev for scenario SCEN
#   tl_launch TAG ARGS...    start ts-launch in the background; its events go
#                            to $run/TAG.events, its exit code to $run/TAG.rc
#   tl_pids                  every pid this run started (from its own events)
#   tl_wait TAG              wait for TAG to end and set tl_rc (124 when it
#                            did not end); at the limit stop its pids
#                            (tl_timeout=true)
#   tl_print TAG             TAG's events with work-folder paths made relative
#   tl_leftover              stop and report pids of this run still alive
# Settings: TS_RUN_LIMIT seconds per ts-launch run (default 60), TS_SUDO
# (default "sudo -n"), TS_TARGET_BIN (default src/build/qnx/bin), TS_DEV_DIR
# (default /dev/twinslot). The last three exist for the host tests.
# shellcheck disable=SC2034 # the variables are read by the scripts that source this
limit=${TS_RUN_LIMIT:-60}
sudo=${TS_SUDO-sudo -n}
top=$(pwd)
src=$top/src
bin=${TS_TARGET_BIN:-$src/build/qnx/bin}
case $bin in /*) ;; *) bin=$top/$bin ;; esac
devdir=${TS_DEV_DIR:-/dev/twinslot}
run=$top/run/$1
rm -rf "$run"
mkdir -p "$run"
tl_timeout=false

tl_json() {
    printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

tl_header() {
    printf '{"event":"run","target":"qnx","system":"%s","repo":"%s","scenario":"%s","script":"%s"%s}\n' \
        "$(tl_json "$(uname -a | awk '{ $2 = "qnx-target"; print }')")" \
        "$(cat "$src/REVISION" 2> /dev/null || echo unknown)" "$(tl_json "$1")" "${tl_script:-scripts/qnx-run.sh}" "${2:-}"
}

tl_init() {
    "$bin/ts-run" --dev "$run/dev" --init --image "$src/$1/installed/vehicle-app" --name vehicle-app \
        --version "$(sed -n 's/^installed = //p' "$src/$1/scenario.conf")" > "$run/init.log" 2>&1 \
        && cp -R "$src/$1/trusted" "$run/dev/trusted"
}

tl_launch() {
    tag=$1
    shift
    : > "$run/$tag.events"
    (
        cd "$src" || exit 2
        # shellcheck disable=SC2086 # $sudo is a command and its flags
        $sudo "$bin/ts-launch" --bin "$bin" --dev "$run/dev" --client config/client.conf \
            --boot config/boot.conf "$@" > "$run/$tag.events" 2> "$run/$tag.stderr"
        echo $? > "$run/$tag.rc"
    ) &
}

tl_pids() {
    cat "$run"/*.events | grep -E '"event":"(abilities|spawn|start|ready|app)"' \
        | sed -n 's/.*"pid":\([0-9][0-9]*\).*/\1/p' | sort -u
}

tl_wait() {
    waited=0
    while [ ! -f "$run/$1.rc" ]; do
        if [ "$waited" -ge "$limit" ]; then
            tl_timeout=true
            for p in $(tl_pids); do kill -9 "$p" 2> /dev/null; done
            break
        fi
        sleep 1
        waited=$((waited + 1))
    done
    # A run that did not end even after its pids were stopped is left to its
    # own sudo; its rc reads 124.
    for _ in 1 2 3 4 5; do [ -f "$run/$1.rc" ] && break; sleep 1; done
    [ -f "$run/$1.rc" ] && wait
    tl_rc=$(cat "$run/$1.rc" 2> /dev/null || echo 124)
}

tl_print() {
    sed "s#$top/##g" "$run/$1.events"
}

tl_leftover() {
    for p in $(tl_pids); do
        if kill -0 "$p" 2> /dev/null; then
            kill -9 "$p" 2> /dev/null
            printf '{"event":"leftover","pid":%s}\n' "$p"
        fi
    done
}
