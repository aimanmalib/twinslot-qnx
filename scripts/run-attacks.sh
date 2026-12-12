#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run every scenario in scenarios/attacks/ through ts-verify and compare the
# verdict with the one written in its scenario.conf. Exit 0 only when all match.
#
#   bash scripts/run-attacks.sh [--jsonl FILE] [SCENARIO_DIR]   (default scenarios/attacks)
#
# --jsonl writes the run as JSON lines for the dashboard (results/host/attacks.jsonl):
# one "run" line, then per scenario a "scenario" line and ts-verify's own "verify" line.
set -euo pipefail
cd "$(dirname "$0")/.."

BIN=${TS_BIN:-build/host/bin}
JSONL=
if [ "${1:-}" = --jsonl ]; then JSONL=$2; shift 2; fi
DIR=${1:-scenarios/attacks}
[ -x "$BIN/ts-verify" ] || make host >/dev/null

if [ -n "$JSONL" ]; then
    mkdir -p "$(dirname "$JSONL")"
    printf '{"event":"run","target":"host","system":"%s %s","script":"scripts/run-attacks.sh"}\n' \
        "$(uname -s)" "$(uname -m)" > "$JSONL"
fi
total=0
passed=0
for s in "$DIR"/*/; do
    name=$(basename "$s")
    expect=$(sed -n 's/^expect = //p' "$s/scenario.conf")
    out=$("$BIN/ts-verify" --client config/client.conf --scenario "$s" || true)
    verdict=$(echo "$out" | awk '$1 == "ACCEPTED" { print $1; next } { print $1 " " $2 }')
    total=$((total + 1))
    if [ "$verdict" = "$expect" ]; then
        passed=$((passed + 1))
        mark=pass
    else
        mark=FAIL
    fi
    printf '%-20s %-34s %s\n' "$name" "$verdict" "$mark"
    if [ -n "$JSONL" ]; then
        printf '{"event":"scenario","name":"%s","expect":"%s","pass":%s}\n' \
            "$name" "$expect" "$([ "$mark" = pass ] && echo true || echo false)" >> "$JSONL"
        { "$BIN/ts-verify" --client config/client.conf --scenario "$s" --jsonl || true; } >> "$JSONL"
    fi
done
echo "$passed/$total scenarios gave the expected verdict"
[ "$passed" -eq "$total" ]
