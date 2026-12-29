#!/bin/bash
# Called by each panel installer. Safe to stage in an empty directory for tests.
set -euo pipefail
build=${1:?build directory}
dir=${2:?panel directory}
panel=$(cd "$(dirname "$0")" && pwd)
install -d "$dir/public"
install -m 644 "$panel/gallery.json" "$dir/"
install -m 644 "$panel"/public/*.{css,html,js,svg,txt,woff2,webmanifest} "$panel"/public/relay-{180,192,512}.png "$panel"/public/edition-resident.png "$dir/public/"
python3 -I "$panel/../tools/gallery.py" --install "$build/gallery" "$dir/public"
