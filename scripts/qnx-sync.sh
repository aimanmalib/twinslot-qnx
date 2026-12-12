#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copy the committed tree (git HEAD, not the working tree) to the QNX target:
# ~/<TS_QNX_DIR>/src, replaced as a whole, plus src/REVISION with the commit.
# qnx-run.sh refuses to run when REVISION is not the local HEAD.
#
#   bash scripts/qnx-sync.sh        (settings: scripts/qnx-lib.sh)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/qnx-lib.sh
. scripts/qnx-lib.sh

sha=$(git rev-parse HEAD)
if [ -n "$(git status --porcelain)" ]; then
    echo "note: uncommitted changes are not copied; the target gets $sha" >&2
fi
git archive --format=tar HEAD | tq_home "mkdir -p '$TS_QNX_DIR' && cd '$TS_QNX_DIR' && rm -rf src && mkdir src \
    && cd src && tar -xf - && echo $sha > REVISION"
echo "target ~/$TS_QNX_DIR/src = $sha"
