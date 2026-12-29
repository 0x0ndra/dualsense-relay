#!/bin/bash
# Add up to two dedicated ASUS USB-BT500 adapters to an installed panel.
set -euo pipefail
checkout=$(realpath "${1:?Usage: install-radios.sh BUILD_DIRECTORY}")
cd "$(dirname "$0")"
dir=/opt/switch-pad-panel
units=/etc/systemd/system
[[ -f /etc/switch-pad/panel.env && -f /etc/switch-pad/bridge.env ]]
[[ -x $checkout/build-pro/pcble2gamepad-pro-poc ]]
[[ -f $units/switch-pad.service.d/relay.conf ]]
# Keep the original binary, settings and controller identities intact.
install -m 755 "$checkout/build-pro/relay-input-test" /opt/switch-pad/relay-input-test
install -m 644 switch-pad-input@.service /etc/systemd/system/
install -m 644 "$checkout/build-pro/relay-pro2.so" "$dir/"
install -m 755 "$checkout/build-pro/pcble2gamepad-pro-poc" /opt/switch-pad/relay-usb
install -m 755 "$checkout/build-pro/relay-pro2" /opt/switch-pad/relay-pro2
rm -f "$units/switch-pad-native.service"
install -m 644 native.py admin.py input_test.py pro2.py radios.py router.py pairing.py meter.py padstream.py web.py pair_agent.py "$dir/"
bash install-assets.sh "$checkout" "$dir"
radio=$(sed -n 's/^PAD_RADIO=//p' /etc/switch-pad/panel.env)
PAD_RADIO=$radio python3 -B -s "$dir/radios.py" enroll
[[ -f /etc/switch-pad/usb1/radio ]] || { echo "No dedicated BT500 found"; exit 1; }
install -m 644 switch-pad-router.service switch-pad@.service switch-pad-native@.service "$units/"
install -m 644 native-radio.conf "$units/switch-pad.service.d/zz-radio.conf"
systemctl daemon-reload
systemd-analyze verify switch-pad-input@usb1.service
systemd-analyze verify switch-pad.service switch-pad@usb1.service switch-pad-router.service switch-pad-native@usb1.service
systemctl enable switch-pad-router.service
systemctl restart switch-pad-router.service
systemctl try-restart switch-pad-web.service switch-pad-admin.service
