#!/bin/bash
# Add the passive input preview to an existing, idle Relay administration panel.
set -euo pipefail
checkout=$(realpath "${1:?Usage: install-preview.sh BUILD_DIRECTORY}")
cd "$(dirname "$0")"
dir=/opt/switch-pad-panel
[[ -f $dir/radios.py && -f $dir/router.py && -f $checkout/build-pro/relay-pro2.so ]]
if systemctl is-active --quiet switch-pad-admin.service; then
    echo "Close the dashboard, finish any pairing, then wait for the admin process to exit." >&2
    exit 1
fi
backup=$(mktemp -d /opt/.relay-before-pro2-XXXXXXXX)
cp -a "$dir" "$backup/panel"
echo "Previous panel saved under $backup"
install -m 644 "$checkout/build-pro/relay-pro2.so" "$dir/relay-pro2.so.new"
mv -T "$dir/relay-pro2.so.new" "$dir/relay-pro2.so"
install -m 644 admin.py pro2.py meter.py padstream.py web.py "$dir/"
install -m 644 public/{pro2.js,pro2.css,remap.js,inputs.js,app.js,map.js,radios.js,index.html} "$dir/public/"
systemctl try-restart switch-pad-web.service
