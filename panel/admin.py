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
from contextlib import suppress
from pathlib import Path

from meter import Meter, button_delays
from padstream import handoff
from pairing import MAC, ConsoleSession, candidates, close_window, valid_bond
from web import run

ETC = Path("/etc/switch-pad")
ENV = ETC / "bridge.env"
PAUSE = ETC / "paused"
INSTALL = "/opt/switch-pad/"
UNIT = "switch-pad.service"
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


# ds-wire.c uses a fixed numeric vocabulary. Never accept names, paths,
# shell syntax or partial edits from a client.
DEFAULT_MAP = [*range(14), 19, 15, 16, 17, 18, 1, 2, *range(20, 28)]


def checked_map(value):
    if (
        type(value) is not list
        or len(value) != len(DEFAULT_MAP)
        or any(type(n) is not int or not 0 <= n < 28 for n in value)
    ):
        raise ValueError()
    return value


def mapping(cfg):
    raw = cfg.get("DS_MAP", "")
    if re.fullmatch(r"[0-9]{1,2}(?:,[0-9]{1,2}){28}", raw):
        parsed = [int(n) for n in raw.split(",")]
        if max(parsed) < 28:
            return parsed
    result = DEFAULT_MAP.copy()
    result[19] = int(cfg.get("DS_PAD_LEFT", 1))
    result[20] = int(cfg.get("DS_PAD_RIGHT", 2))
    return result


def checked_settings(values):
    if not isinstance(values, dict) or values.keys() != LIMITS.keys():
        raise ValueError()
    for name, (lo, hi) in LIMITS.items():
        if type(values[name]) is not int or not lo <= values[name] <= hi:
            raise ValueError()
    return values


def pad(mac):
    return bool(re.fullmatch(MAC, mac)) and valid_bond(BLUEZ / mac / "info")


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
                edges, avg, maximum, discarded = map(int, match.groups())
                wait = {
                    "edges": edges,
                    "avg": avg,
                    "max": maximum,
                    "discarded": discarded,
                }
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
            except (OSError, ValueError, KeyError, sp.SubprocessError):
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
        restore_off = False
        try:
            radio = bus.get_object("org.bluez", "/org/bluez/hci0")
            adapter = dbus.Interface(radio, "org.bluez.Adapter1")
            props_api = dbus.Interface(radio, "org.freedesktop.DBus.Properties")
            objects = dbus.Interface(
                bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager"
            )
            # Stopping the bridge can restore a powered-off radio. Even
            # SetDiscoveryFilter requires power on BlueZ 5.66.
            if not props_api.Get("org.bluez.Adapter1", "Powered"):
                props_api.Set(
                    "org.bluez.Adapter1", "Powered", dbus.Boolean(True), timeout=8
                )
                restore_off = True
            adapter.SetDiscoveryFilter(
                dbus.Dictionary({"Transport": "bredr"}, signature="sv")
            )
            adapter.StartDiscovery()
            end = time.monotonic() + 60
            found = {}
            while time.monotonic() < end and not self.cancel.is_set():
                if self.choice:
                    break
                nearby = candidates(objects.GetManagedObjects())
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
            with suppress(dbus.DBusException):
                device.Disconnect(dbus_interface="org.bluez.Device1", timeout=5)
        except dbus.DBusException as err:
            print("scan", self.info.get("step"), err.get_dbus_name(), flush=True)
            raise
        finally:
            try:
                if restore_off:
                    props_api.Set(
                        "org.bluez.Adapter1", "Powered", dbus.Boolean(False), timeout=8
                    )
            finally:
                bus.close()  # BlueZ releases discovery when this unique client leaves.

    def console(self):
        self.info = dict(action="console", step="wait")
        prefix = LOCAL.replace(":", "_") + "__"
        before = set(KEYS.glob(prefix + "*.ini"))
        accepted = None
        session = ConsoleSession()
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
            accepted = self.confirm_console(proc, session)
        finally:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(6)
                    except sp.TimeoutExpired:
                        proc.kill()
                        proc.wait()
            finally:
                pending_keys = set(KEYS.glob(prefix + "*.ini")) - before
                if accepted:
                    pending_keys.discard(console_key(accepted))
                close_window(command, pending_keys)

    def confirm_console(self, proc, session):
        end = time.monotonic() + 90
        pending = b""
        confirming = None
        while time.monotonic() < end and not self.cancel.is_set():
            if select.select([proc.stdout], [], [], 0.15)[0]:
                chunk = os.read(proc.stdout.fileno(), 8192)
                if not chunk:
                    break
                *lines, pending = (pending + chunk).split(b"\n")
                if len(pending) > 16384:
                    raise RuntimeError("Invalid pairing response.")
                for raw in lines:
                    session.observe(raw.decode(errors="replace"))
                    if confirming and (
                        session.peer != confirming or not session.initialized
                    ):
                        raise RuntimeError("The console disconnected. Pair again.")
            peer = session.peer
            if not session.initialized or not peer:
                continue
            if not confirming:
                if not console_key(peer).is_file() or (
                    session.saved != peer and peer not in consoles(config())
                ):
                    continue
                confirming = peer
                self.info = dict(action="console", step="confirm", peer=peer)
            if self.choice == confirming and not self.cancel.is_set():
                if proc.poll() is not None or not console_key(peer).is_file():
                    break
                choose_console(peer)
                with suppress(BrokenPipeError):
                    proc.stdin.write(b"buttons 08 00 00\n")
                    time.sleep(0.6)
                return peer
        if not self.cancel.is_set():
            raise RuntimeError(
                "Pairing timed out. Open Change Grip/Order on the console and try again."
            )
        return None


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
        mapping=mapping(cfg),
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
    if action == "remap":
        layout = checked_map(req.get("mapping"))
        current = mapping(config())
        if checked_map(req.get("base")) != current:
            return {
                "error": "Mapping changed in another tab. Reload the current layout."
            }
        if layout != current:
            update({"DS_MAP": ",".join(map(str, layout))})
        return {"mapping": layout}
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
            line = self.rfile.readline(4096)
            if not line.endswith(b"\n"):
                raise ValueError()
            req = json.loads(line)
            if not isinstance(req, dict) or type(req.get("action")) is not str:
                raise ValueError()
            if req == {"action": "inputs"}:
                handoff(self.request, meter.inputs.stream)
                return
            reply = dispatch(req)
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
