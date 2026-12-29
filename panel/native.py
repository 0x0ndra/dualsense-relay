"""Native Switch 2 Pro Controller route.

DualSense pads stay on the Pi radio. Each BT500 is handed to one backend as a
raw controller, so BlueZ stops listing it while this route runs. The backends
take turns listening on the Pi radio and serve whichever bonded pad arrives.
"""

import os
import socket
import sys

import pro2
import radios
from radios import INSTALL, USB, command, inventory, native_route, profiles

BINARY = INSTALL + "relay-pro2"


def marker():
    return radios.ETC / "native"


def unit(slot):
    return f"switch-pad-native@{slot}.service"


def state(slot):
    return radios.RUN / f"switch-pad-native-{slot}" / "console"


def identify(mac):
    """Send only to the current owner. The backend checks the address again."""
    identity = mac.encode("ascii")
    for slot in USB:
        path = state(slot)
        try:
            if path.with_name("profile").read_bytes()[:17] != identity:
                continue
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
                client.settimeout(0.25)
                client.bind("")  # Linux autobind, no writable directory needed
                client.connect(str(path.with_name("identify")))
                client.send(identity)
                return client.recv(1) == b"1"
        except OSError:
            continue
    return False


def available():
    return os.access(BINARY, os.X_OK) and (radios.ETC / "usb1" / "radio").is_file()


def pads(pi):
    """Bonded DualSense pads, the selected one first."""
    first = pi.config().get("GAMEPAD_MAC", "")
    bonded = sorted(p.name for p in pi.bluez.glob("*") if pi.pad(p.name))
    return sorted(bonded, key=lambda mac: mac != first)


def slots(pi):
    """One backend per bonded pad, limited by the registered BT500 adapters."""
    present = [s for s in USB if (radios.ETC / s / "radio").is_file()]
    return present[: len(pads(pi))]


def active(slot=None):
    return any(
        command("systemctl", "is-active", unit(s), check=False).strip() == "active"
        for s in ([slot] if slot else USB)
    )


def console_up():
    return any(state(slot).is_file() for slot in USB)


def stop():
    for slot in USB:
        if active(slot):
            command("systemctl", "stop", unit(slot), timeout=20)


def sync(pi):
    # A hotplug, a router reload or a reboot must not undo an explicit pause.
    wanted = [] if pi.pause.exists() else slots(pi)
    for slot in USB:
        if slot not in wanted and active(slot):
            command("systemctl", "stop", unit(slot), timeout=20)
    for slot in wanted:
        if not active(slot):
            command("systemctl", "start", unit(slot), timeout=20)


def run(slot):
    pi = profiles(inventory())["pi"]
    allowed = pads(pi)
    if not (
        native_route() and available() and pi.hci and allowed and slot in slots(pi)
    ):
        return 1
    command("hciconfig", pi.hci, "up")
    env = os.environ.copy()
    for key in ("PAD_HOST", "PAD_ADMIN", "PAD_RADIO"):
        env.pop(key, None)
    env["PRO2_MAP"] = ",".join(map(str, pro2.mapping(pi)))
    env["RELAY_CONSOLE_FILE"] = str(state(slot))
    os.execve(
        BINARY,
        [
            BINARY,
            (radios.ETC / slot / "radio").read_text().strip(),
            "--side",
            "pro",
            "--source-gamepad",
            ",".join(allowed),
            "--source-adapter",
            pi.hci,
            "--reconnect",
        ],
        env,
    )


if __name__ == "__main__":
    sys.exit(run(sys.argv[2]) if sys.argv[1:2] == ["run"] and len(sys.argv) == 3 else 2)
