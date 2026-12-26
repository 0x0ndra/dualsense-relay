#!/bin/bash
# Run on the Pi: sudo ./install.sh /path/to/patched/pcble2gamepad
set -euo pipefail
checkout=${1:?checkout path}
here=$(cd -- "$(dirname -- "$0")" && pwd)

install -d /opt/switch-pad
install -m 755 "$checkout/build-pro/pcble2gamepad-pro-poc" "$here/bluez-mode.sh" /opt/switch-pad/
install -m 644 "$checkout/poc/pro-controller.xml" /opt/switch-pad/
[[ -e /etc/switch-pad.env ]] || install -m 600 "$here/switch-pad.env.example" /etc/switch-pad.env
chmod 600 /etc/switch-pad.env
install -m 644 "$here/switch-pad.service" "$here/switch-pad-bluez.service" /etc/systemd/system/
systemctl daemon-reload
