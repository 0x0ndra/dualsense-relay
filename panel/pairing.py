"""Bluetooth pairing policy. All inputs are local BlueZ records or bridge events."""

import configparser
import re
from contextlib import ExitStack

MAC = r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}"
NAMES = {
    "Wireless Controller",
    "DualSense Wireless Controller",
    "DualSense Edge Wireless Controller",
}


def valid_bond(path):
    """Match the backend's key format before trusting or selecting a pad."""
    info = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    info.optionxform = str
    try:
        if path.is_symlink() or path.parent.is_symlink():
            return False
        with path.open(encoding="utf-8") as file:
            info.read_file(file)
        device, link = info["DeviceID"], info["LinkKey"]
        return (
            not info.defaults()
            and device["Vendor"] == "1356"
            and device["Product"] in {"3302", "3570"}
            and re.fullmatch(r"[a-fA-F0-9]{32}", link["Key"]) is not None
            and link["Type"] in {"4", "5", "7", "8"}
            and re.fullmatch(r"(?:[0-9]|1[0-6])", link["PINLength"]) is not None
        )
    except (OSError, configparser.Error, ValueError, KeyError):
        return False


def candidates(objects, hci="hci0"):
    found = {}
    for path, obj in objects.items():
        props = obj.get("org.bluez.Device1", {})
        mac = str(props.get("Address", ""))
        if (
            re.fullmatch(MAC, mac)
            and path == f"/org/bluez/{hci}/dev_" + mac.replace(":", "_")
            and "Paired" in props
            and not props["Paired"]
            and "RSSI" in props
            and str(props.get("Name", "")) in NAMES
        ):
            found[mac] = str(path)
    return found


class ConsoleSession:
    """Never carry initialization or confirmation across a link change."""

    def __init__(self):
        self.peer = self.saved = None
        self.initialized = False

    def observe(self, line):
        match = re.search(
            r"\] (pairing_key_saved|l2cap_connected) peer=(" + MAC + r")(?=\s|$)", line
        )
        if match:
            event, mac = match.groups()
            if event == "pairing_key_saved":
                self.saved = mac
            elif self.peer != mac:
                self.peer = mac
                self.initialized = False
        elif "] link_closed " in line:
            self.peer = self.saved = None
            self.initialized = False
        elif self.peer and "] initialization_observed " in line:
            self.initialized = True


def close_window(command, unconfirmed, hci, check):
    """Attempt both radio settings and every deletion even if one fails."""
    with ExitStack() as cleanup:
        for path in unconfirmed:
            cleanup.callback(path.unlink, missing_ok=True)
        check()
        for prop in ("Discoverable", "Pairable"):
            cleanup.callback(
                command,
                "busctl",
                "set-property",
                "org.bluez",
                f"/org/bluez/{hci}",
                "org.bluez.Adapter1",
                prop,
                "b",
                "false",
            )
