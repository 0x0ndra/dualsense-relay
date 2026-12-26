"""Narrow local administration interface for the dedicated hci0 bridge."""

import json
import os
import re
import select
import socketserver
import subprocess as sp
import sys
import tempfile
import threading
import time
from pathlib import Path

from meter import Meter, button_delays
from web import run

ETC = Path("/etc/switch-pad")
ENV = ETC / "bridge.env"
PAUSE = ETC / "paused"
INSTALL = "/opt/switch-pad/"
UNIT = "switch-pad.service"
MAC = r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}"
LOCAL = os.environ.get("PAD_RADIO", "")
BLUEZ = Path("/var/lib/bluetooth") / LOCAL
KEYS = Path("/var/lib/pcble2gamepad/pairings/0")
LIMITS = dict(
    DS_TRIGGER_MODE=(0, 3),
    DS_TRIGGER_FORCE=(0, 8),
    DS_MOTION=(0, 1),
    DS_RUMBLE=(0, 100),
    DS_CONFIRM=(0, 1),
    DS_DEADZONE=(1, 64),
    DS_IDLE_MINUTES=(1, 120),
)
LIMITS.update(
    DS_PAD_LEFT=(0, 14),
    DS_PAD_RIGHT=(0, 14),
    DS_TRIGGER_POINT=(0, 100),
    DS_FAST_BUTTONS=(0, 1),
)
EXTRA_DEFAULTS = dict(
    DS_PAD_LEFT=1, DS_PAD_RIGHT=2, DS_TRIGGER_POINT=0, DS_FAST_BUTTONS=1
)
PROFILES = ["off", "resistance", "reactive", "click"]
meter = Meter()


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


def config():
    return dict(
        line.split("=", 1)
        for line in ENV.read_text().splitlines()
        if line and not line.startswith("#") and "=" in line
    )


def update(values):
    lines = ENV.read_text().splitlines()
    result = [line for line in lines if line.partition("=")[0] not in values]
    result.extend(f"{k}={v}" for k, v in values.items())
    with tempfile.NamedTemporaryFile(dir=ETC, delete=False, mode="w") as tmp:
        tmp.write("\n".join(result) + "\n")
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, ENV)


def checked_settings(values):
    if not isinstance(values, dict) or values.keys() != LIMITS.keys():
        raise ValueError()
    for name, (lo, hi) in LIMITS.items():
        if type(values[name]) is not int or not lo <= values[name] <= hi:
            raise ValueError()
    return values


def pad(mac):
    if not re.fullmatch(MAC, mac):
        return False
    try:
        sections = (BLUEZ / mac / "info").read_text().splitlines()
    except FileNotFoundError:
        return False
    return (
        "[LinkKey]" in sections
        and "Vendor=1356" in sections
        and ("Product=3302" in sections or "Product=3570" in sections)
    )


def console_key(mac):
    if not re.fullmatch(MAC, mac):
        raise ValueError()
    return KEYS / (LOCAL.replace(":", "_") + "__" + mac.replace(":", "_") + ".ini")


def consoles(cfg):
    known = {cfg["SWITCH_MAC"], *cfg.get("SAVED_SWITCHES", "").split(",")}
    return sorted(mac for mac in known if mac and console_key(mac).is_file())


def choose_console(mac, forget=None):
    others = set(consoles(config())) - {mac, forget}
    update({"SWITCH_MAC": mac, "SAVED_SWITCHES": ",".join(sorted(others))})


def ready(cfg):
    return (
        cfg.get("ADAPTER") == "hci0"
        and not PAUSE.exists()
        and pad(cfg["GAMEPAD_MAC"])
        and bool(cfg["SWITCH_MAC"])
        and console_key(cfg["SWITCH_MAC"]).is_file()
    )


def check_radio():
    # USB discovery can change adapter numbering between boots.
    adapter = command("hciconfig", "hci0")
    if not re.search(r"BD Address: " + re.escape(LOCAL) + r"\b", adapter):
        raise RuntimeError(
            "The hci0 adapter changed. Check Bluetooth before reconnecting."
        )


def links():
    output = command("hcitool", "-i", "hci0", "con", check=False)
    return {
        mac: int(handle)
        for mac, handle in re.findall(r"ACL (" + MAC + r") handle (\d+)", output)
    }


def performance():
    logs = command(
        "journalctl",
        "-u",
        UNIT,
        "-b",
        "-n",
        "25",
        "-o",
        "cat",
        "--no-pager",
        check=False,
    )
    return parse_stats(logs)


def parse_stats(logs):
    profile = wait = None
    for line in reversed(logs.splitlines()):
        if (
            " source_connected " in line
            or " source_listening " in line
            or " source_closed " in line
        ):
            break
        if wait is None:
            match = re.search(
                r" button_wait edges=(\d+) avg_us=(\d+) max_us=(\d+) discarded=(\d+)",
                line,
            )
            if match:
                wait = dict(
                    zip(("edges", "avg", "max", "discarded"), map(int, match.groups()))
                )
        if profile is None:
            if " source_trigger " in line and line.split()[-1] in PROFILES:
                profile = PROFILES.index(line.split()[-1])
            match = re.search(r" dualsense reports=.* trigger=([0-3])\b", line)
            if match:
                profile = int(match[1])
        if profile is not None and wait is not None:
            break
    return profile, wait


class Jobs:
    def __init__(self):
        self.info = {}
        self.thread = None
        self.cancel = threading.Event()
        self.choice = None

    def busy(self):
        return self.thread and self.thread.is_alive()

    def start(self, action, arg):
        self.cancel.clear()
        self.choice = None
        self.info = dict(action=action, step="start")
        self.thread = threading.Thread(target=self.worker, args=(action, arg))
        self.thread.start()

    def worker(self, action, arg):
        message = ""
        stopped = False
        try:
            if action != "pause":
                check_radio()
            if action == "pause":
                PAUSE.touch()
            command("systemctl", "stop", UNIT, timeout=20)
            stopped = True
            if action in ("scan", "console"):
                command("systemctl", "start", "switch-pad-bluez.service", timeout=20)
                if action == "scan":
                    self.scan()
                else:
                    self.console()
            elif action == "resume":
                PAUSE.unlink(missing_ok=True)
            elif action == "select":
                update({"GAMEPAD_MAC": arg})
            elif action == "selectConsole":
                choose_console(arg)
            elif action == "forgetPad":
                self.remove(arg)
                if pad(arg):
                    raise RuntimeError("The Pi could not remove this controller.")
                if config()["GAMEPAD_MAC"] == arg:
                    update({"GAMEPAD_MAC": ""})
            elif action == "forgetConsole":
                self.remove(arg)
                console_key(arg).unlink()
                current = config()["SWITCH_MAC"]
                choose_console("" if current == arg else current, forget=arg)
            elif action == "save":
                update(arg)
        except RuntimeError as err:
            message = str(err)
        except Exception as err:
            print("action failed", action, type(err).__name__, flush=True)
            message = "Operation failed. Check the connection and try again."
        finally:
            self.info = dict(action=action, step="finish")
            try:
                if stopped and ready(config()):
                    command("systemctl", "start", UNIT, timeout=20)
            except Exception:
                message = "The bridge failed to start. Try enabling it again."
            self.info = dict(action=action, step="done", error=message)

    @staticmethod
    def remove(mac):
        import dbus

        bus = dbus.SystemBus(private=True)
        adapter = bus.get_object("org.bluez", "/org/bluez/hci0")
        try:
            adapter.RemoveDevice(
                dbus.ObjectPath("/org/bluez/hci0/dev_" + mac.replace(":", "_")),
                dbus_interface="org.bluez.Adapter1",
                timeout=8,
            )
        except dbus.DBusException as err:
            if err.get_dbus_name() != "org.bluez.Error.DoesNotExist":
                raise
        finally:
            bus.close()

    def scan(self):
        import dbus

        bus = dbus.SystemBus(private=True)
        adapter = dbus.Interface(
            bus.get_object("org.bluez", "/org/bluez/hci0"), "org.bluez.Adapter1"
        )
        objects = dbus.Interface(
            bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager"
        )
        try:
            adapter.SetDiscoveryFilter(
                dbus.Dictionary({"Transport": "bredr"}, signature="sv")
            )
            adapter.StartDiscovery()
            end = time.monotonic() + 60
            found = {}
            while time.monotonic() < end and not self.cancel.is_set():
                if self.choice:
                    break
                nearby = {}
                for path, obj in objects.GetManagedObjects().items():
                    props = obj.get("org.bluez.Device1", {})
                    mac = str(props.get("Address", ""))
                    if (
                        path.startswith("/org/bluez/hci0/dev_")
                        and re.fullmatch(MAC, mac)
                        and not props.get("Paired")
                        and "RSSI" in props
                        and str(props.get("Name", ""))
                        in (
                            "Wireless Controller",
                            "DualSense Wireless Controller",
                            "DualSense Edge Wireless Controller",
                        )
                    ):
                        nearby[mac] = str(path)
                if self.choice:
                    break
                found = nearby
                self.info = dict(action="scan", step="choose", found=sorted(found))
                self.cancel.wait(0.6)
            if self.cancel.is_set():
                return
            if not self.choice or self.choice not in found:
                raise RuntimeError(
                    "Scan timed out. Hold Create and PS until the light flashes rapidly and retry."
                )
            mac = self.choice
            self.info = dict(action="scan", step="pair")
            device = bus.get_object("org.bluez", found[mac])
            adapter.StopDiscovery()
            try:
                from pair_agent import pair

                pair(found[mac])
                for _ in range(20):
                    if pad(mac):
                        break
                    time.sleep(0.2)
                if not pad(mac):
                    raise RuntimeError("The device did not identify as a DualSense.")
                device.Set(
                    "org.bluez.Device1",
                    "Trusted",
                    dbus.Boolean(True),
                    dbus_interface="org.freedesktop.DBus.Properties",
                )
                update({"GAMEPAD_MAC": mac})
            except Exception:
                self.remove(mac)
                raise
            try:
                device.Disconnect(dbus_interface="org.bluez.Device1", timeout=5)
            except dbus.DBusException:
                pass
        finally:
            bus.close()  # BlueZ releases discovery when this unique client leaves.

    def console(self):
        self.info = dict(action="console", step="wait")
        prefix = LOCAL.replace(":", "_") + "__"
        before = set(KEYS.glob(prefix + "*.ini"))
        accepted = None
        peer = saved = None
        initialized = False
        proc = sp.Popen(
            [
                INSTALL + "pcble2gamepad-pro-poc",
                "hci0",
                INSTALL + "pro-controller.xml",
                "--type",
                "pro",
            ],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            bufsize=0,
        )
        try:
            end = time.monotonic() + 90
            pending = b""
            while time.monotonic() < end and not self.cancel.is_set():
                if not select.select([proc.stdout], [], [], 0.25)[0]:
                    continue
                chunk = os.read(proc.stdout.fileno(), 8192)
                if not chunk:
                    break
                *lines, pending = (pending + chunk).split(b"\n")
                for raw in lines:
                    line = raw.decode(errors="replace")
                    match = re.search(
                        r"\] (pairing_key_saved|l2cap_connected) peer=(" + MAC + ")",
                        line,
                    )
                    if match:
                        if match[1] == "pairing_key_saved":
                            saved = match[2]
                        else:
                            peer = match[2]
                    if "] initialization_observed " in line:
                        initialized = True
                if (
                    initialized
                    and peer
                    and console_key(peer).is_file()
                    and (saved == peer or peer in consoles(config()))
                ):
                    self.info = dict(action="console", step="confirm", peer=peer)
                    while time.monotonic() < end and not self.cancel.wait(0.15):
                        if self.choice == peer:
                            choose_console(peer)
                            accepted = peer
                            if proc.poll() is None:
                                try:
                                    proc.stdin.write(b"buttons 08 00 00\n")
                                    time.sleep(0.6)
                                except BrokenPipeError:
                                    pass
                            return
                    break
            if not self.cancel.is_set():
                raise RuntimeError(
                    "Pairing timed out. Open Change Grip/Order on the console and try again."
                )
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(6)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            for key in set(KEYS.glob(prefix + "*.ini")) - before:
                if not accepted or key != console_key(accepted):
                    key.unlink(missing_ok=True)
            for prop in ("Discoverable", "Pairable"):
                command(
                    "busctl",
                    "set-property",
                    "org.bluez",
                    "/org/bluez/hci0",
                    "org.bluez.Adapter1",
                    prop,
                    "b",
                    "false",
                    check=False,
                )


jobs = Jobs()


def status():
    cfg = config()
    ds, ns = cfg["GAMEPAD_MAC"], cfg["SWITCH_MAC"]
    devices = sorted(p.name for p in BLUEZ.glob("*") if pad(p.name))
    connected = links()
    active = command("systemctl", "is-active", UNIT, check=False).strip() == "active"
    profile, wait = performance() if ds in connected and active else (None, None)
    data = meter.snapshot(connected.get(ds) if active else None)
    data["buttonDelays"] = button_delays() if active else None
    return dict(
        pads=devices,
        consoles=consoles(cfg),
        pad=ds if ds in devices else "",
        console=ns if ns and console_key(ns).is_file() else "",
        padUp=ds in connected,
        consoleUp=ns in connected,
        active=active,
        paused=PAUSE.exists(),
        job=jobs.info,
        settings={k: int(cfg.get(k, EXTRA_DEFAULTS.get(k))) for k in LIMITS},
        profile=profile,
        buttonWait=wait,
        **data,
    )


def dispatch(req):
    action = req["action"]
    arg = req.get("mac")
    if action == "status":
        return status()
    if jobs.busy():
        info = jobs.info
        if (
            action == "cancel"
            and info["step"] in ("choose", "wait", "confirm")
            and not jobs.choice
        ):
            jobs.cancel.set()
        elif (
            action == "choose"
            and not jobs.choice
            and not jobs.cancel.is_set()
            and isinstance(arg, str)
            and (
                (info["step"] == "choose" and arg in info["found"])
                or (info["step"] == "confirm" and arg == info["peer"])
            )
        ):
            jobs.choice = arg
        else:
            raise ValueError()
        return {"ok": True}
    if action == "rumble":
        value = req.get("value")
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError()
        if config().get("DS_RUMBLE") != str(value):
            update({"DS_RUMBLE": value})
        return {"value": value}
    if action in ("select", "forgetPad"):
        if type(arg) is not str or not pad(arg):
            raise ValueError()
    elif action in ("forgetConsole", "selectConsole"):
        if type(arg) is not str or arg not in consoles(config()):
            raise ValueError()
    elif action == "save":
        arg = checked_settings(req["settings"])
    elif action not in ("scan", "console", "pause", "resume", "restart"):
        raise ValueError()
    jobs.start(action, arg)
    return {"ok": True}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(4)
        try:
            reply = dispatch(json.loads(self.rfile.readline(4096)))
        except (ValueError, KeyError, TypeError, RecursionError):
            reply = {"error": "Invalid selection or another operation is running."}
        except Exception as err:
            print("request failed", type(err).__name__, flush=True)
            reply = {"error": "Could not read Bluetooth status."}
        self.wfile.write(json.dumps(reply).encode() + b"\n")


if __name__ == "__main__":
    if not re.fullmatch(MAC, LOCAL):
        sys.exit(2)
    if "--check" in sys.argv:
        try:
            check_radio()
        except (RuntimeError, sp.SubprocessError):
            sys.exit(1)
        sys.exit(0 if ready(config()) else 1)
    run(Handler, jobs.busy)
