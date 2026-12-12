#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build the attack scenarios in scenarios/attacks/ from config/release.conf with
# tools/ts-repo. Same inputs, same bytes: tests/test_verify.py rebuilds them in a
# temporary folder and compares with the committed copy.
#
#   bash scripts/make-attacks.sh [OUT_DIR]      (default scenarios/attacks)
#
# Each scenario folder: trusted/ (what the vehicle already trusts), repo/ (what
# the update server offers), installed/ (the image it runs now), scenario.conf (clock, ECU, installed version and the
# expected verdict). Run one with:
#   build/host/bin/ts-verify --client config/client.conf --scenario scenarios/attacks/<name>
set -euo pipefail
cd "$(dirname "$0")/.."

OUT=${1:-scenarios/attacks}
# shellcheck source=scripts/scenario-lib.sh
. scripts/scenario-lib.sh
mkdir -p "$OUT"

scenario update-ok "$WORK/old" "$WORK/new" "$NOW" "$PREV_VERSION" "ACCEPTED" \
    "A correctly signed new release. The only scenario that must be accepted."

scenario arbitrary-software "$WORK/old" "$WORK/new" "$NOW" "$PREV_VERSION" "REJECTED target-hash-mismatch" \
    "The server swaps the image for another file of the same length."
cp "$WORK/app-evil" "$OUT/arbitrary-software/repo/image/targets/$APP"

scenario rollback "$WORK/new" "$WORK/old" "$NOW" "$VERSION" "REJECTED rollback" \
    "The server replays the older, validly signed release to bring back old software."

scenario freeze "$WORK/new" "$WORK/new" "$((ISSUED + LIFETIME + CHECK))" "$VERSION" "REJECTED expired" \
    "The server keeps answering with the same signed metadata long after it expired, hiding newer fixes."

scenario mix-and-match "$WORK/old" "$WORK/new" "$NOW" "$PREV_VERSION" "REJECTED snapshot-mismatch" \
    "The server mixes files from two releases: new snapshot, old Image targets."
cp "$WORK/old/image/targets.json" "$OUT/mix-and-match/repo/image/targets.json"

scenario endless-data "$WORK/old" "$WORK/new" "$NOW" "$PREV_VERSION" "REJECTED length-exceeded" \
    "The server streams more image bytes than the signed length to fill the disk."
head -c 4096 /dev/zero >> "$OUT/endless-data/repo/image/targets/$APP"

publish "$WORK/partial" "$WORK/app-evil" image.targets.signers=1
scenario partial-key "$WORK/old" "$WORK/partial" "$NOW" "$PREV_VERSION" "REJECTED signature-quorum" \
    "The attacker holds the online keys and one of the two Image targets keys, and signs a build of their own."

echo "scenarios written to $OUT"
