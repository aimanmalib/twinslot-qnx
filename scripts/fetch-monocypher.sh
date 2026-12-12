#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Second crypto path only (make host CRYPTO=monocypher). Downloads Monocypher 4.0.2
# from the commit pinned in third_party/VERSIONS into the folder given as $1
# (default build/third_party/monocypher) and checks every file's sha256.
# Any mismatch stops the build and leaves no .verified marker. Nothing is committed.
set -euo pipefail
cd "$(dirname "$0")/.."

dest=${1:-build/third_party/monocypher}
pins=third_party/VERSIONS
base=$(awk '$1 == "fetch-source" && $2 == "monocypher" { print $4 }' "$pins")
if [ -z "$base" ]; then
    echo "fetch-monocypher: no pinned source in $pins" >&2
    exit 1
fi

if command -v sha256sum >/dev/null 2>&1; then
    sha() { sha256sum "$1" | awk '{ print $1 }'; }
else
    sha() { openssl dgst -sha256 -r "$1" | awk '{ print $1 }'; }
fi

mkdir -p "$dest"
rm -f "$dest/.verified"
count=0
while read -r tag upstream local want; do
    [ "$tag" = fetch-file ] || continue
    curl -fsSL --retry 2 -o "$dest/$local.part" "$base/$upstream"
    got=$(sha "$dest/$local.part")
    if [ "$got" != "$want" ]; then
        rm -f "$dest/$local.part"
        echo "fetch-monocypher: sha256 mismatch for $upstream (want $want, got $got)" >&2
        exit 1
    fi
    mv "$dest/$local.part" "$dest/$local"
    count=$((count + 1))
done < <(sed 's/^ *//' "$pins")

if [ "$count" -lt 5 ]; then
    echo "fetch-monocypher: expected 5 pinned files, found $count" >&2
    exit 1
fi
touch "$dest/.verified"
echo "fetch-monocypher: $count files verified in $dest"
