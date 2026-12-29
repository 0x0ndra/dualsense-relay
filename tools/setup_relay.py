"""Guided first installation. Existing deployments use the dedicated update steps."""

import argparse
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess as sp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
PORT = "8443"
TARGET = "unix:/run/switch-pad-web.sock"
PACKAGES = [
    "git",
    "build-essential",
    "meson",
    "ninja-build",
    "pkg-config",
    "libglib2.0-dev",
    "libbluetooth-dev",
    "libjson-glib-dev",
    "bluez",
    "python3-dbus",
    "python3-gi",
    "dbus-daemon",
    "ca-certificates",
]


def read(*args):
    return sp.check_output(args, text=True, timeout=15)


def run(*args):
    sp.run(args, check=True, cwd=ROOT)


def host_name(status):
    name = status.get("Self", {}).get("DNSName", "").rstrip(".")
    if status.get("BackendState") != "Running" or not re.fullmatch(
        r"[a-z0-9.-]+\.ts\.net", name
    ):
        raise ValueError("Join the Pi to Tailscale with MagicDNS before setup.")
    if name not in (status.get("CertDomains") or []):
        raise ValueError("Enable HTTPS certificates in Tailscale and retry.")
    return name


def validate_admin(address, status):
    ip = ipaddress.IPv4Address(address)
    if (
        ip not in ipaddress.IPv4Network("100.64.0.0/10")
        or str(ip) in status["Self"]["TailscaleIPs"]
    ):
        raise ValueError("Use the Tailscale IPv4 of your admin device, not this Pi.")
    return str(ip)


def port_used(config):
    if not isinstance(config, dict):
        raise ValueError("Cannot verify the current Tailscale Serve configuration.")
    if PORT in (config.get("TCP") or {}):
        return True
    for field in ("Web", "AllowFunnel"):
        if any(key.endswith(":" + PORT) for key in (config.get(field) or {})):
            return True
    return any(port_used(child) for child in (config.get("Foreground") or {}).values())


def check_port():
    if (
        port_used(json.loads(read("tailscale", "serve", "status", "--json")))
        or read("ss", "-H", "-ltn", "sport", "=", ":" + PORT).strip()
    ):
        raise ValueError(
            "Port 8443 is already in use. Existing routes will be left alone."
        )


def check():
    if os.geteuid() == 0:
        raise ValueError(
            "Run ./setup.sh as your normal account. It calls sudo when necessary."
        )
    model = Path("/sys/firmware/devicetree/base/model")
    if (
        platform.machine() != "aarch64"
        or not model.is_file()
        or not model.read_text().startswith("Raspberry Pi 5")
    ):
        raise ValueError("This installer targets a Raspberry Pi 5 with a 64-bit OS.")
    for tool in ("sudo", "apt-get", "tailscale", "systemctl", "ss"):
        if not shutil.which(tool):
            raise ValueError(f"Missing {tool}. See docs/setup.md for prerequisites.")
    if any(
        os.path.lexists(p)
        for p in (
            "/etc/switch-pad",
            "/etc/switch-pad.env",
            "/opt/switch-pad",
            "/opt/switch-pad-panel",
            "/etc/systemd/system/switch-pad.service",
        )
    ):
        raise ValueError(
            "Relay is already installed. No changes made. See docs/setup.md."
        )
    if os.path.lexists(BUILD):
        raise ValueError(
            "The build directory exists. Use a fresh checkout for guided setup."
        )
    hci = Path("/sys/class/bluetooth/hci0")
    if not hci.exists() or (hci / "device/../idVendor").exists():
        raise ValueError(
            "Enable onboard Bluetooth as hci0 and unplug USB radios during setup."
        )
    status = json.loads(read("tailscale", "status", "--json"))
    name = host_name(status)
    check_port()
    return name, status


def install(name, admin):
    run("sudo", "apt-get", "update")
    run("sudo", "apt-get", "install", "-y", *PACKAGES)
    if read(
        "systemctl", "is-active", "bluetooth"
    ).strip() != "active" or "UP RUNNING" not in read("hciconfig", "hci0"):
        raise ValueError("Enable the onboard Bluetooth adapter and retry.")
    run("./deploy/build.sh", str(BUILD))
    # Compilation can take several minutes. Recheck before writing services.
    if host_name(json.loads(read("tailscale", "status", "--json"))) != name:
        raise ValueError("The Tailscale hostname changed during the build.")
    check_port()
    endpoint = name + ":" + PORT
    run("sudo", "./deploy/install.sh", str(BUILD))
    run("sudo", "./panel/install.sh", endpoint, admin, str(BUILD))
    check_port()
    run("sudo", "tailscale", "serve", "--bg", "--https=" + PORT, TARGET)
    print(
        f"Open https://{endpoint}/ on the trusted device. Pair your controller and console in Devices."
    )
    print("After testing, enable startup with sudo systemctl enable switch-pad.service")
    print("For BT500 setup after pairing, see docs/setup.md.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="check prerequisites without changing the Pi",
    )
    args = parser.parse_args()
    name, status = check()
    print("Pi, onboard radio, Tailscale and port checks passed.")
    if args.check:
        return
    print(
        "This installs Debian packages, builds Relay and adds systemd services and a private Tailscale route."
    )
    print(
        "Pairing or starting Relay changes Bluetooth for the whole Pi and can disconnect other devices."
    )
    admin = validate_admin(
        input("Trusted admin device Tailscale IPv4: ").strip(), status
    )
    if input(
        f"Give {admin} full panel access and install on {name}? [y/N] "
    ).strip().lower() not in ("y", "yes"):
        print("Cancelled. No changes made.")
        return
    install(name, admin)


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        sp.SubprocessError,
        EOFError,
        KeyboardInterrupt,
    ) as error:
        sys.exit(
            f"Setup stopped. {error} See docs/setup.md for manual setup and recovery."
        )
