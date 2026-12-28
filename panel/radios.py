"""Resolve dedicated Bluetooth radios by identity, never by enumeration order."""

import os
import re
import subprocess as sp
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pairing import MAC, valid_bond

ETC = Path("/etc/switch-pad")
RUN = Path("/run")
BLUEZ = Path("/var/lib/bluetooth")
KEYS = Path("/var/lib/pcble2gamepad/pairings/0")
SYS = Path("/sys/class/bluetooth")
INSTALL = "/opt/switch-pad/"
USB = ("usb1", "usb2")


def command(*args, check=True, timeout=6):
    return sp.run(
        args,
        timeout=timeout,
        check=check,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
        text=True,
        errors="replace",
    ).stdout


def config(path):
    return dict(
        line.split("=", 1)
        for line in path.read_text().splitlines()
        if line and not line.startswith("#") and "=" in line
    )


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def bt500(hci):
    device = SYS / hci / "device" / ".."
    try:
        return (device / "idVendor").read_text().strip() == "0b05" and (
            device / "idProduct"
        ).read_text().strip() == "190e"
    except OSError:
        return False


def inventory():
    import dbus

    bus = dbus.SystemBus(private=True)
    try:
        manager = dbus.Interface(
            bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager"
        )
        return adapters(manager.GetManagedObjects(timeout=4))
    finally:
        bus.close()


def adapters(objects):
    result = {}
    for path, obj in objects.items():
        match = re.fullmatch(r"/org/bluez/(hci[0-9]{1,5})", str(path))
        address = str(obj.get("org.bluez.Adapter1", {}).get("Address", ""))
        if (
            match
            and re.fullmatch(MAC, address)
            and address not in (":".join([s] * 6) for s in ("00", "FF"))
        ):
            result[match[1]] = address
    return result


@dataclass(frozen=True)
class Radio:
    slot: str
    local: str
    hci: str | None

    @property
    def directory(self):
        return ETC if self.slot == "pi" else ETC / self.slot

    @property
    def env(self):
        return self.directory / "bridge.env"

    @property
    def pause(self):
        return self.directory / "paused"

    @property
    def bluez(self):
        return BLUEZ / self.local

    @property
    def unit(self):
        return (
            "switch-pad.service"
            if self.slot == "pi"
            else f"switch-pad@{self.slot}.service"
        )

    @property
    def metrics(self):
        suffix = "" if self.slot == "pi" else "-" + self.slot
        return RUN / ("switch-pad-metrics" + suffix)

    @property
    def binary(self):
        return INSTALL + ("pcble2gamepad-pro-poc" if self.slot == "pi" else "relay-usb")

    def config(self):
        return config(self.env)

    def update(self, values):
        result = [
            line
            for line in self.env.read_text().splitlines()
            if line.partition("=")[0] not in values
        ]
        result.extend(f"{k}={v}" for k, v in values.items())
        atomic_write(self.env, "\n".join(result) + "\n")

    def pad(self, mac):
        return bool(re.fullmatch(MAC, mac)) and valid_bond(self.bluez / mac / "info")

    def console_key(self, mac):
        if not re.fullmatch(MAC, mac):
            raise ValueError()
        return KEYS / (
            self.local.replace(":", "_") + "__" + mac.replace(":", "_") + ".ini"
        )

    def consoles(self, cfg):
        known = {cfg["SWITCH_MAC"], *cfg.get("SAVED_SWITCHES", "").split(",")}
        return sorted(mac for mac in known if mac and self.console_key(mac).is_file())

    def choose_console(self, mac, forget=None):
        others = set(self.consoles(self.config())) - {mac, forget}
        self.update({"SWITCH_MAC": mac, "SAVED_SWITCHES": ",".join(sorted(others))})

    def blocked(self):
        if self.slot not in USB or not self.hci:
            return False
        return any(
            (rf / flag).read_text().strip() == "1"
            for rf in (SYS / self.hci).glob("rfkill[0-9]*")
            for flag in ("hard", "soft")
        )

    def ready(self):
        cfg = self.config()
        return bool(
            self.hci
            and not self.blocked()
            and not self.pause.exists()
            and self.pad(cfg["GAMEPAD_MAC"])
            and cfg["SWITCH_MAC"]
            and self.console_key(cfg["SWITCH_MAC"]).is_file()
        )

    def check(self):
        if not self.hci or (self.slot in USB and not bt500(self.hci)):
            raise RuntimeError("Bluetooth adapter disconnected.")
        adapter = command("hciconfig", self.hci)
        if not re.search(r"BD Address: " + re.escape(self.local) + r"\b", adapter):
            raise RuntimeError("Bluetooth adapter disconnected.")

    def reserved(self):
        if self.slot not in USB:
            return set()
        return {
            config(ETC / slot / "bridge.env")["GAMEPAD_MAC"]
            for slot in USB
            if slot != self.slot and (ETC / slot / "radio").exists()
        }

    def links(self, strict=False):
        if not self.hci:
            return {}
        output = command("hcitool", "-i", self.hci, "con", check=strict)
        return {
            mac: int(handle)
            for mac, handle in re.findall(r"ACL (" + MAC + r") handle (\d+)", output)
        }

    def active(self):
        return (
            command("systemctl", "is-active", self.unit, check=False).strip()
            == "active"
        )


def profiles(found):
    pinned = {"pi": os.environ["PAD_RADIO"]}
    for slot in USB:
        path = ETC / slot / "radio"
        if path.exists():
            pinned[slot] = path.read_text().strip()
    if any(not re.fullmatch(MAC, a) for a in pinned.values()) or len(
        set(pinned.values())
    ) != len(pinned):
        raise ValueError("Invalid radio registry")
    counts = Counter(found.values())
    unique = {a: name for name, a in found.items() if counts[a] == 1}
    radios = {}
    for slot, addr in pinned.items():
        hci = unique.get(addr)
        if hci and slot in USB and not bt500(hci):
            hci = None
        radios[slot] = Radio(slot, addr, hci)
    return radios


def enroll(found):
    """Installer only. Never copy bonds or replace an existing assignment."""
    pinned = {r.local for r in profiles(found).values()}
    for hci, address in sorted(found.items(), key=lambda item: int(item[0][3:])):
        if (
            not bt500(hci)
            or address in pinned
            or list(found.values()).count(address) != 1
        ):
            continue
        slot = next((name for name in USB if not (ETC / name / "radio").exists()), None)
        if not slot:
            break
        radio = Radio(slot, address, hci)
        radio.directory.mkdir(mode=0o700, exist_ok=True)
        if radio.env.exists():
            raise ValueError("Unregistered profile already exists")
        base = config(ETC / "bridge.env")
        settings = {
            k: v
            for k, v in base.items()
            if k.startswith("DS_")
            or k in ("REPORT_INTERVAL_US", "CHANGE_INTERVAL_US", "SOURCE_SNIFF_SLOTS")
        }
        # Broadcom's vendor-specific priority command does not belong on Realtek.
        settings.update(
            GAMEPAD_MAC="",
            SWITCH_MAC="",
            SWITCH_PRIORITY="0",
            SWITCH_FLUSH_SLOTS="0",
            SWITCH_TX_WINDOW="2",
        )
        atomic_write(radio.env, "".join(f"{k}={v}\n" for k, v in settings.items()))
        atomic_write(radio.directory / "radio", address + "\n")
        print(f"Assigned {hci} to {slot}")


def input_directory(slot):
    if slot not in ("pi", *USB):
        raise ValueError()
    return RUN / f"switch-pad-input-{slot}"


def onboard_only():
    return (ETC / "onboard-only").is_file()


def native_route():
    return (ETC / "native").is_file()


def launch(mode, slot):
    radio = profiles(inventory())[slot]
    if mode == "wait":
        for _ in range(80):
            if (radio.metrics / "ready").is_file():
                return 0
            time.sleep(0.05)
        return 1
    if mode == "fixed" and radio.hci != radio.config().get("ADAPTER"):
        return 1
    if native_route() or (slot in USB and onboard_only()):
        return 1
    if (input_directory(slot) / "ready").is_file():
        return 1
    if not radio.ready():
        return 1
    radio.check()
    if mode in ("fixed", "check"):
        return 0
    if mode != "run":
        raise ValueError()
    cfg = radio.config()
    env = os.environ.copy()
    for key in ("PAD_HOST", "PAD_ADMIN", "PAD_RADIO"):
        env.pop(key, None)
    env.update(RELAY_SLOT=slot, RELAY_ADDRESS=radio.local)
    if slot in USB:
        env["SWITCH_PRIORITY"] = "0"
    os.execve(
        radio.binary,
        [
            radio.binary,
            radio.hci,
            INSTALL + "pro-controller.xml",
            "--type",
            "pro",
            "--reconnect",
            cfg["SWITCH_MAC"],
            "--source-gamepad",
            cfg["GAMEPAD_MAC"],
            "--report-interval-us",
            cfg["REPORT_INTERVAL_US"],
        ],
        env,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["enroll"]:
        enroll(inventory())
    else:
        sys.exit(launch(*sys.argv[1:]))
