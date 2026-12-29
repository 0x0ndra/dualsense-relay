#!/bin/bash
# Install without restarting the bridge or changing unrelated Serve routes.
set -euo pipefail
cd "$(dirname "$0")"
host=${1:?Tailscale DNS name including port}
admin=${2:?trusted admin Tailscale IPv4}
[[ $host =~ ^[a-z0-9.-]+\.ts\.net:8443$ && $admin =~ ^100\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
if [[ -f /etc/switch-pad/panel.env ]]; then
    radio=$(sed -n 's/^PAD_RADIO=//p' /etc/switch-pad/panel.env)
else
    [[ ! -e /sys/class/bluetooth/hci0/device/../idVendor ]] || { echo "Install the onboard radio first"; exit 1; }
    radio=$(hciconfig hci0 | awk '/BD Address/ {print $3}')
fi
[[ $radio =~ ^([A-F0-9]{2}:){5}[A-F0-9]{2}$ ]]
python3 - "$admin" <<'PYTHON'
import dbus, gi, ipaddress, sys
if ipaddress.IPv4Address(sys.argv[1]) not in ipaddress.ip_network("100.64.0.0/10"):
    sys.exit("Use the Tailscale IPv4 address of your admin client.")
PYTHON
id -u switch-pad-web &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin switch-pad-web
dir=/opt/switch-pad-panel
install -d "$dir/public" /etc/systemd/system/switch-pad.service.d
install -m 644 native.py admin.py input_test.py pro2.py radios.py router.py pairing.py meter.py padstream.py web.py pair_agent.py "$dir/"
bash install-assets.sh "${3:-../build}" "$dir"
install -d -m 700 /etc/switch-pad /var/lib/pcble2gamepad
umask 077
printf 'PAD_HOST=%s\nPAD_ADMIN=%s\nPAD_RADIO=%s\n' "$host" "$admin" "$radio" >/etc/switch-pad/panel.env
if [[ ! -L /etc/switch-pad.env ]]; then
    [[ ! -e /etc/switch-pad/bridge.env ]]
    install -m 600 /etc/switch-pad.env /etc/switch-pad/bridge.env
    ln -s /etc/switch-pad/bridge.env /etc/switch-pad/config.link
    mv -Tf /etc/switch-pad/config.link /etc/switch-pad.env
fi
[[ $(readlink -f /etc/switch-pad.env) == /etc/switch-pad/bridge.env ]]
umask 022
printf '[Service]\nEnvironment=PAD_RADIO=%s\nExecCondition=/usr/bin/python3 -B -s %s/admin.py --check\n' "$radio" "$dir" >/etc/systemd/system/switch-pad.service.d/relay.conf
install -m 644 switch-pad-*.{service,socket} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now switch-pad-{admin,web}.socket
systemctl try-restart switch-pad-web.service switch-pad-admin.service
systemd-analyze verify switch-pad.service switch-pad-{admin,web}.{socket,service}
