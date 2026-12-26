#!/bin/bash
set -euo pipefail
dropin_dir=/run/systemd/system/bluetooth.service.d
dropin=$dropin_dir/90-switch-pad.conf

case ${1:-} in
    isolate)
        mkdir -p "$dropin_dir"
        printf '[Service]\nExecStart=\nExecStart=/usr/libexec/bluetooth/bluetoothd --compat --noplugin=*\n' > "$dropin"
        ;;
    restore)
        rm -f "$dropin"
        rmdir "$dropin_dir" 2>/dev/null || true
        ;;
    *) echo "Usage: $0 isolate|restore" >&2; exit 2 ;;
esac
systemctl daemon-reload
systemctl restart bluetooth
