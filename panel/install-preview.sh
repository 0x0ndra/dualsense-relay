#!/bin/bash
# Add the input preview and opt-in controller test to an existing, idle Relay administration panel.
set -euo pipefail
checkout=$(realpath "${1:?Usage: install-preview.sh BUILD_DIRECTORY}")
cd "$(dirname "$0")"
dir=/opt/switch-pad-panel
[[ -f $dir/radios.py && -f $dir/router.py && -f $checkout/build-pro/relay-pro2.so ]]
if systemctl is-active --quiet switch-pad-admin.service switch-pad-input@{pi,usb1,usb2}.service; then
    echo "Close the dashboard, finish any pairing, then wait for the admin process to exit." >&2
    exit 1
fi
backup=$(mktemp -d /opt/.relay-before-pro2-XXXXXXXX)
cp -a "$dir" "$backup/panel"
echo "Previous panel saved under $backup"
install -m 755 "$checkout/build-pro/relay-input-test" /opt/switch-pad/relay-input-test
install -m 644 switch-pad-input@.service /etc/systemd/system/
install -m 644 "$checkout/build-pro/relay-pro2.so" "$dir/relay-pro2.so.new"
mv -T "$dir/relay-pro2.so.new" "$dir/relay-pro2.so"
install -m 644 admin.py input_test.py radios.py router.py pro2.py meter.py padstream.py web.py "$dir/"
install -m 644 public/{colors.css,editions.js,colors.js,tuning.css,tuning.js,pro2.js,pro2.css,style.css,remap.js,inputs.js,app.js,map.js,radios.js,index.html,locale.js} "$dir/public/"
install -m 644 native.py "$dir/"
systemctl daemon-reload
systemd-analyze verify switch-pad-input@pi.service switch-pad-input@usb1.service
systemctl try-restart switch-pad-router.service switch-pad-web.service
