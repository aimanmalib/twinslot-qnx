#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Serve the update replay dashboard (ui/) and the committed results/ on this machine only.
#
#   bash scripts/ui-serve.sh [PORT]      (default 8730), then open http://127.0.0.1:PORT/ui/
#
# The page reads result files with fetch(), which browsers block on file:// URLs.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${1:-8730}
echo "twinslot replay: http://127.0.0.1:$PORT/ui/  (Ctrl+C stops it)"
exec python3 -m http.server "$PORT" --bind 127.0.0.1
