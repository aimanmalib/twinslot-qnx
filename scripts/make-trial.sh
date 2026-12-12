#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build the trial boot scenarios in scenarios/trial/ from config/release.conf.
# Their updates are correctly signed, so the verifier accepts them; what they
# test is the trial boot on QNX (ts-launch + src/core/trial.c): the new
# application misbehaves and the vehicle must go back to the slot it ran before.
#
#   bash scripts/make-trial.sh [OUT_DIR]      (default scenarios/trial)
#
# Each scenario.conf adds "outcome", the installer result a QNX run must end
# with (scripts/qnx-run.sh, tools/qnx_results.py).
set -euo pipefail
cd "$(dirname "$0")/.."

OUT=${1:-scenarios/trial}
# shellcheck source=scripts/scenario-lib.sh
. scripts/scenario-lib.sh
mkdir -p "$OUT"

for behaviour in crash silent; do
    image=$WORK/app-$behaviour
    printf 'twinslot demo %s, version %s\nbehaviour = %s\n' "$APP" "$VERSION" "$behaviour" > "$image"
    publish "$WORK/$behaviour" "$image"
done

scenario v2-bad "$WORK/old" "$WORK/crash" "$NOW" "$PREV_VERSION" "ACCEPTED" \
    "A correctly signed release whose application crashes on its trial boot." "outcome = ROLLED-BACK"

scenario v2-silent "$WORK/old" "$WORK/silent" "$NOW" "$PREV_VERSION" "ACCEPTED" \
    "A correctly signed release whose application starts but never reports healthy." "outcome = ROLLED-BACK"

echo "scenarios written to $OUT"
