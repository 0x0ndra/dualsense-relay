#!/bin/bash
# Stream only timing statistics. No packet payloads are written to disk.
set -euo pipefail
seconds=${1:-30}
index=${2:-0}
[[ $seconds =~ ^[1-9][0-9]{0,2}$ && $index =~ ^[0-9]+$ ]] || {
    echo "Usage: $0 [seconds 1..999] [hci index]" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "$0")" && pwd)
echo "Measuring hci$index for $seconds s"
hcitool -i "hci$index" con | sed -E 's/([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}/[peer]/g'
python3 -B "$here/hci_timing.py" "$seconds" "$index" | python3 -B "$here/acl_delay.py"
