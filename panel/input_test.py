"""Bounded local controller check on an enrolled, unused USB-BT500."""

import os
import sys
import time
from pathlib import Path

from radios import USB, command, inventory, profiles

HELPER = Path("/opt/switch-pad/relay-input-test")
RUN = Path("/run")
ADAPTER = "org.bluez.Adapter1"


def directory(slot):
    if slot not in USB:
        raise ValueError()
    return RUN / f"switch-pad-input-{slot}"


def running(radio):
    return radio.slot in USB and (directory(radio.slot) / "ready").is_file()


def control(radio, action):
    slot = radio.slot
    if slot not in USB or not HELPER.is_file():
        raise ValueError()
    unit = f"switch-pad-input@{slot}.service"
    if action == "testStop":
        command("systemctl", "stop", unit)
        return
    radio.check()
    pad = eligible(radio)
    if action == "testStart" and not running(radio):
        command("systemctl", "start", unit, timeout=7)
    elif (
        action == "testPulse"
        and running(radio)
        and pad in radio.links(strict=True)
        and int(radio.config()["DS_RUMBLE"]) > 0
    ):
        command("systemctl", "reload", unit)
    else:
        raise ValueError()


def eligible(radio):
    cfg = radio.config()
    pad = cfg["GAMEPAD_MAC"]
    if (
        radio.slot not in USB
        or not radio.hci
        or radio.pause.exists()
        or radio.blocked()
        or cfg["SWITCH_MAC"]
        or radio.active()
        or not radio.pad(pad)
        or pad in radio.reserved()
    ):
        raise ValueError()
    return pad


def power(radio, props, restore):
    marker = directory(radio.slot) / "restore"
    info = props.GetAll(ADAPTER, timeout=2)
    if info["Address"] != radio.local:
        raise ValueError()
    if restore:
        if marker.is_file() and marker.read_text() == radio.local:
            if info["Powered"]:
                radio.check()
                props.Set(ADAPTER, "Powered", False, timeout=3)
            marker.unlink()
        return
    # Never take ownership of an already powered adapter or start discovery.
    if any(info[k] for k in ("Powered", "Pairable", "Discoverable", "Discovering")):
        raise ValueError()
    radio.check()
    marker.write_text(radio.local)
    props.Set(ADAPTER, "Powered", True, timeout=3)


def launch(mode, slot):
    path = directory(slot)
    if mode == "wait":
        for _ in range(60):
            if (path / "ready").is_file():
                return
            time.sleep(0.05)
        raise TimeoutError()
    if mode not in ("run", "restore"):
        raise ValueError()
    restore = mode == "restore"
    if restore:
        (path / "ready").unlink(missing_ok=True)
        if not (path / "restore").is_file():
            return

    import dbus

    radio = profiles(inventory())[slot]
    if restore and not radio.hci:
        return
    if not restore:
        pad = eligible(radio)
    bus = dbus.SystemBus(private=True)
    try:
        obj = bus.get_object("org.bluez", f"/org/bluez/{radio.hci}")
        props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
        power(radio, props, restore)
    finally:
        bus.close()
    if restore:
        return
    radio.check()
    env = {k: v for k, v in os.environ.items() if not k.startswith("PAD_")}
    env["RELAY_SLOT"] = slot
    os.execve(HELPER, [str(HELPER), radio.hci, radio.local, pad], env)


if __name__ == "__main__":
    launch(*sys.argv[1:])
