#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build twinslot natively on the QNX 8.0 target (make qnx with the target's own
# clang; nothing is cross-compiled on this machine). Run qnx-sync.sh first.
#
#   bash scripts/qnx-build.sh       (settings: scripts/qnx-lib.sh)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh

tq "cd src && nice make qnx 2>&1 | tail -n 40; test -x build/qnx/bin/ts-launch"
echo "target build ok: $(tq 'cat src/REVISION')"
