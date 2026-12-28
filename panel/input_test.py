"""Bounded local controller check on an idle Pi bridge or unused BT500."""

import os
import sys
import time
from pathlib import Path

import native
from radios import USB, command, inventory, native_route, profiles
from radios import input_directory as directory

HELPER = Path("/opt/switch-pad/relay-input-test")
ADAPTER = "org.bluez.Adapter1"


def running(radio):
    return radio.slot in ("pi", *USB) and (directory(radio.slot) / "ready").is_file()


def control(radio, action):
    slot = radio.slot
    if slot not in ("pi", *USB) or not HELPER.is_file():
        raise ValueError()
    unit = f"switch-pad-input@{slot}.service"
    if action == "testStop":
        command("systemctl", "stop", unit)
        return
    radio.check()
    if action == "testStart" and slot == "pi":
        if (
            running(radio)
            or not radio.ready()
            or not (native_route() or radio.active())
            or (native.console_up() if native_route() else radio.links(strict=True))
        ):
            raise ValueError()
        command("systemctl", "is-active", "--quiet", "switch-pad-router.service")
        try:
            command("systemctl", "stop", radio.unit)
            if native_route():
                native.stop()
            command("systemctl", "start", unit, timeout=7)
        except Exception:
            command("systemctl", "--no-block", "reload", "switch-pad-router.service")
            raise
        return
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
        radio.slot not in ("pi", *USB)
        or not radio.hci
        or radio.pause.exists()
        or radio.blocked()
        or (radio.slot in USB and cfg["SWITCH_MAC"])
        or (radio.slot == "pi" and not radio.ready())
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
    # Classic restores the adapter's pre-bridge BlueZ defaults at shutdown.
    # Close any restored pairing window before accepting the bonded pad.
    if radio.slot == "pi" and not info["Discovering"]:
        for flag in ("Discoverable", "Pairable"):
            if info[flag]:
                radio.check()
                props.Set(ADAPTER, flag, False, timeout=2)
        info = props.GetAll(ADAPTER, timeout=2)
    if info["Address"] != radio.local or any(
        info[k] for k in ("Pairable", "Discoverable", "Discovering")
    ):
        raise ValueError()
    if info["Powered"]:
        if radio.slot != "pi" or radio.links(strict=True):
            raise ValueError()
        return  # The native bridge owns this adapter. Leave its power alone.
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
    env.update({k: v for k, v in radio.config().items() if k.startswith("DS_")})
    env.update(RELAY_SLOT=slot, RELAY_INPUT_TEST="1")
    os.execve(HELPER, [str(HELPER), radio.hci, radio.local, pad], env)


if __name__ == "__main__":
    launch(*sys.argv[1:])
