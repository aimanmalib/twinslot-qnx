#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Runs ON the QNX target (POSIX sh) from the work folder, started by scripts/qnx-hog.sh.
#   sh src/scripts/qnx-hog-on-target.sh OUT RUNS HOGS
# Starts HOGS busy loops at this shell's own priority (the same as the update), plays
# scenarios/attacks/update-ok RUNS times through qnx-on-target.sh while they spin, and
# stops the loops by the pids it recorded. Writes OUT/update-ok-NN.jsonl (the run, then one
# {"event":"hogs",...} line: loops alive after the run and their priority) and OUT/hogs.
# Counts only: no wall-clock times and no durations are written.
set -u
out=$1
runs=$2
hogs=$3
rm -rf "$out"
mkdir -p "$out"
pids=
first=
stop() { for p in $pids; do kill -9 "$p" 2> /dev/null; done; }
trap stop EXIT INT TERM
h=1
while [ "$h" -le "$hogs" ]; do
    (while :; do :; done) < /dev/null > /dev/null 2>&1 &
    pids="$pids $!"
    [ "$h" -eq 1 ] && first=$!
    h=$((h + 1))
done
prio() { pidin -p "$1" 2> /dev/null | awk 'NR == 2 { print $4 }'; }
echo "self $(prio $$)" > "$out/hogs"
for p in $pids; do echo "hog $p $(prio "$p")" >> "$out/hogs"; done
i=1
while [ "$i" -le "$runs" ]; do
    f=$(printf '%s/update-ok-%02d.jsonl' "$out" "$i")
    sh src/scripts/qnx-on-target.sh "update-ok-hog" scenarios/attacks/update-ok > "$f"
    alive=0
    for p in $pids; do kill -0 "$p" 2> /dev/null && alive=$((alive + 1)); done
    printf '{"event":"hogs","alive":%s,"of":%s,"prio":"%s"}\n' "$alive" "$hogs" "$(prio "$first")" >> "$f"
    i=$((i + 1))
done
stop
pids=
exit 0
