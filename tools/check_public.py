"""Check tracked and non-ignored untracked files for accidental deployment data before publishing."""

import re
import subprocess
import sys
from pathlib import Path

RULES = {
    "Bluetooth address": rb"(?i)(?:[0-9a-f]{2}[:_]){5}[0-9a-f]{2}",
    "private IPv4": rb"(?<![\d.])(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))(?:\.\d{1,3}){2,3}\b",
    "tailnet DNS name": rb"(?i)[a-z0-9-]+\.[a-z0-9-]+\.ts\.net\b",
    "local path": rb"/(?:home|Users)/[a-zA-Z0-9_-]+/",
    "key material": rb"(?i)-----BEG[I]N .*PRIVATE KEY|^Key=[0-9a-f]{32}|tskey-[a-z]+-",
}
# All fixtures below are synthetic. New identifiers require explicit review.
FAKE = {
    b"01:02:03:04:05:06",
    b"01_02_03_04_05_06",
    b"10:11:12:13:14:15",
    b"22:23:24:25:26:27",
    b"AA:BB:CC:DD:EE:FF",
    b"100.64.1.1",
    b"100.64.1.2",
    b"100.100.40.2",
}
TESTS = {
    "panel/test_panel.py",
    "panel/check_agent.py",
    "backend/test-dualsense.c",
    "backend/test-pro2-pacing.c",
    "tools/check_public.py",
}


def main():
    errors = 0
    tracked = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
        )
        .decode()
        .split("\0")
    )
    for name in filter(None, tracked):
        path = Path(name)
        if not path.exists() and not path.is_symlink():
            continue  # locally deleted
        if path.is_symlink() or path.suffix in {
            ".env",
            ".ini",
            ".key",
            ".pem",
            ".webloc",
            ".pcap",
            ".log",
        }:
            print(f"{name}: unexpected local file")
            errors += 1
            continue
        if name in {"docs/dashboard.png", "docs/button-map.png"} or name.endswith(
            ".woff2"
        ):
            continue
        for line_num, line in enumerate(path.read_bytes().splitlines(), 1):
            for rule, pattern in RULES.items():
                for match in re.finditer(pattern, line):
                    if name in TESTS and match[0] in FAKE:
                        continue
                    if match[0] == b"100.64.0.0" and b"100.64.0.0/10" in line:
                        continue
                    print(f"{name}:{line_num}: review {rule}")
                    errors += 1
    for key in ["GAMEPAD_MAC", "SWITCH_MAC"]:
        template = Path("deploy/switch-pad.env.example").read_text().splitlines()
        if [line for line in template if line.startswith(key + "=")] != [key + "="]:
            print(f"Leave {key} empty")
            errors += 1
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
