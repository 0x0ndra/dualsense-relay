#!/bin/bash
# Build in a new directory. A local Git mirror can be used for offline builds.
set -euo pipefail
backend=$(cd -- "$(dirname -- "$0")/../backend" && pwd)
checkout=${1:?Usage: build.sh NEW_DIRECTORY [UPSTREAM_GIT_REPOSITORY]}
upstream=${2:-https://github.com/wozt/pcble2gamepad.git}
commit=$(cat "$backend/UPSTREAM_COMMIT")
if [[ -e "$checkout" ]]; then
    echo "Choose a new directory, $checkout already exists" >&2
    exit 1
fi
git clone --no-checkout -- "$upstream" "$checkout"
git -C "$checkout" checkout --detach "$commit"
git -C "$checkout" apply --check "$backend/upstream.patch"
git -C "$checkout" apply "$backend/upstream.patch"
cp "$backend"/*.[ch] "$checkout/poc/"
meson setup --buildtype=release "$checkout/build-pro" "$checkout/poc"
meson compile -C "$checkout/build-pro"
meson test -C "$checkout/build-pro" --print-errorlogs
