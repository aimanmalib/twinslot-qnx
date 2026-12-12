#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Replay the attacker corpus and the codelab attack on the QNX 8.0 target and
# bring both back as results/qnx/attacker/{attacker,codelab}.jsonl, then check
# them with tools/qnx_attacker.py, which writes results/qnx/attacker.md.
#
#   bash scripts/qnx-sync.sh && bash scripts/qnx-build.sh   (once per commit)
#   bash scripts/qnx-attacker.sh [--out DIR]
#
# attacker: tools/attacker.py replay on the target, with the ts-verify that
#   make qnx built there; every package must get the verdict and reason the
#   host replay committed in results/attacker/report.json.
# codelab: docs/tutorial.md in a scratch copy on the target; the attack must
#   print the page's "before" line, and after the patch its "after" line.
# One ssh call each, to scripts/qnx-attacker-on-target.sh. Nothing runs as
# root and nothing is left running. Settings: scripts/qnx-lib.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh

OUT=results/qnx/attacker
if [ "${1:-}" = --out ]; then OUT=$2; shift 2; fi
tq_require_head

mkdir -p "$OUT"
for mode in attacker codelab; do
    tq "nice sh src/scripts/qnx-attacker-on-target.sh $mode" > "$OUT/$mode.jsonl.part"
    mv "$OUT/$mode.jsonl.part" "$OUT/$mode.jsonl"
    echo "ran $mode"
done
exec python3 tools/qnx_attacker.py --results "$OUT" --report results/qnx/attacker.md
