"""Narrow local administration interface for dedicated Bluetooth bridges."""

import json
import os
import re
import select
import socketserver
import subprocess as sp
import sys
import threading
import time
from contextlib import suppress

import input_test
import native
import pro2
from meter import Meter, button_delays
from padstream import handoff
from pairing import ConsoleSession, candidates, close_window
from radios import ETC, INSTALL, KEYS, USB, command, inventory, onboard_only, profiles
from router import choose_route, locked
from web import run

ROUTES = ("onboard", "automatic", "native")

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


def performance(radio):
    logs = command(
        "journalctl",
        "-u",
        radio.unit,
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
    def __init__(self, radio):
        self.radio = radio
        self.meter = Meter(int(radio.hci[3:]) if radio.hci else 0)
        self.other = Meter(self.meter.index)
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
        try:
            with locked():
                self.execute(action, arg)
        except BlockingIOError:
            self.info = dict(
                action=action,
                step="done",
                error="Invalid selection or another operation is running.",
            )

    def execute(self, action, arg):
        message = ""
        stopped = False
        try:
            if action in ROUTES:
                choose_route(action)
                return
            if action != "pause":
                self.radio.check()
            if action == "pause":
                self.radio.pause.touch()
            if input_test.running(self.radio):
                input_test.control(self.radio, "testStop")
            command("systemctl", "stop", self.radio.unit, timeout=20)
            if native.marker().is_file():
                native.stop()  # Bonded pads and settings are read at start.
            stopped = True
            if action in ("scan", "console"):
                command("systemctl", "start", "switch-pad-bluez.service", timeout=20)
                if action == "scan":
                    self.scan()
                else:
                    self.console()
            elif action == "resume":
                self.radio.pause.unlink(missing_ok=True)
            elif action == "select":
                self.radio.update({"GAMEPAD_MAC": arg})
            elif action == "selectConsole":
                self.radio.choose_console(arg)
            elif action == "forgetPad":
                self.remove(arg)
                if self.radio.pad(arg):
                    raise RuntimeError("The Pi could not remove this controller.")
                if self.radio.slot == "pi":
                    pro2.profile_path(self.radio, arg).unlink(missing_ok=True)
                    pro2.presets_path(self.radio, arg).unlink(missing_ok=True)
                    pro2.colors_path(self.radio, arg).unlink(missing_ok=True)
                    pro2.edition_path(self.radio, arg).unlink(missing_ok=True)
                if self.radio.config()["GAMEPAD_MAC"] == arg:
                    self.radio.update({"GAMEPAD_MAC": ""})
            elif action == "forgetConsole":
                self.remove(arg)
                self.radio.console_key(arg).unlink()
                current = self.radio.config()["SWITCH_MAC"]
                self.radio.choose_console("" if current == arg else current, forget=arg)
            elif action == "save":
                self.radio.update(arg)
        except RuntimeError as err:
            message = str(err)
        except Exception as err:
            print("action failed", action, type(err).__name__, flush=True)
            message = "Operation failed. Check the connection and try again."
        finally:
            self.info = dict(action=action, step="finish")
            try:
                if stopped:
                    if (ETC / "usb1/radio").exists():
                        command(
                            "systemctl",
                            "--no-block",
                            "reload",
                            "switch-pad-router.service",
                        )
                    elif self.radio.ready():
                        command("systemctl", "start", self.radio.unit, timeout=20)
            except (OSError, ValueError, KeyError, sp.SubprocessError):
                message = "The bridge failed to start. Try enabling it again."
            self.info = dict(action=action, step="done", error=message)

    def remove(self, mac):
        import dbus

        self.radio.check()

        bus = dbus.SystemBus(private=True)
        adapter = bus.get_object("org.bluez", f"/org/bluez/{self.radio.hci}")
        try:
            adapter.RemoveDevice(
                dbus.ObjectPath(
                    f"/org/bluez/{self.radio.hci}/dev_" + mac.replace(":", "_")
                ),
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
            radio = bus.get_object("org.bluez", f"/org/bluez/{self.radio.hci}")
            adapter = dbus.Interface(radio, "org.bluez.Adapter1")
            props_api = dbus.Interface(radio, "org.freedesktop.DBus.Properties")
            objects = dbus.Interface(
                bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager"
            )
            if self.radio.slot in USB:
                for key in ("Discoverable", "Pairable"):
                    if props_api.Get("org.bluez.Adapter1", key):
                        props_api.Set(
                            "org.bluez.Adapter1", key, dbus.Boolean(False), timeout=8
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
            reserved = self.radio.reserved()
            found = {}
            while time.monotonic() < end and not self.cancel.is_set():
                if self.choice:
                    break
                nearby = candidates(objects.GetManagedObjects(), self.radio.hci)
                if self.choice:
                    break
                found = {
                    mac: path for mac, path in nearby.items() if mac not in reserved
                }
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

                self.radio.check()
                pair(found[mac])
                for _ in range(20):
                    if self.radio.pad(mac):
                        break
                    time.sleep(0.2)
                if not self.radio.pad(mac):
                    raise RuntimeError("The device did not identify as a DualSense.")
                device.Set(
                    "org.bluez.Device1",
                    "Trusted",
                    dbus.Boolean(True),
                    dbus_interface="org.freedesktop.DBus.Properties",
                )
                self.radio.update({"GAMEPAD_MAC": mac})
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
                    self.radio.check()
                    props_api.Set(
                        "org.bluez.Adapter1", "Powered", dbus.Boolean(False), timeout=8
                    )
            finally:
                bus.close()  # BlueZ releases discovery when this unique client leaves.

    def console(self):
        self.info = dict(action="console", step="wait")
        prefix = self.radio.local.replace(":", "_") + "__"
        before = set(KEYS.glob(prefix + "*.ini"))
        accepted = None
        session = ConsoleSession()
        proc = sp.Popen(
            [
                self.radio.binary,
                self.radio.hci,
                INSTALL + "pro-controller.xml",
                "--type",
                "pro",
            ],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            bufsize=0,
            env={**os.environ, "RELAY_ADDRESS": self.radio.local},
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
                    pending_keys.discard(self.radio.console_key(accepted))
                close_window(command, pending_keys, self.radio.hci, self.radio.check)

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
                if not self.radio.console_key(peer).is_file() or (
                    session.saved != peer
                    and peer not in self.radio.consoles(self.radio.config())
                ):
                    continue
                confirming = peer
                self.info = dict(action="console", step="confirm", peer=peer)
            if self.choice == confirming and not self.cancel.is_set():
                if (
                    proc.poll() is not None
                    or not self.radio.console_key(peer).is_file()
                ):
                    break
                self.radio.choose_console(peer)
                with suppress(BrokenPipeError):
                    proc.stdin.write(b"buttons 08 00 00\n")
                    time.sleep(0.6)
                return peer
        if not self.cancel.is_set():
            raise RuntimeError(
                "Pairing timed out. Open Change Grip/Order on the console and try again."
            )
        return None


sessions = {}


def busy():
    return any(job.busy() for job in sessions.values())


def session(slot):
    if slot not in ("pi", *USB):
        raise ValueError()
    radios = profiles(inventory())
    radio = radios[slot]
    jobs = sessions.get(slot)
    if not jobs or (not jobs.busy() and jobs.radio != radio):
        if jobs:
            jobs.meter.snapshot(None)
            jobs.other.snapshot(None)
        jobs = sessions[slot] = Jobs(radio)
    return jobs, radios


def status(jobs):
    radio = jobs.radio
    cfg = radio.config()
    ds, ns = cfg["GAMEPAD_MAC"], cfg["SWITCH_MAC"]
    devices = sorted(p.name for p in radio.bluez.glob("*") if radio.pad(p.name))
    connected = radio.links()
    native_pi = radio.slot == "pi" and native.marker().is_file()
    active = bool(radio.hci and (native.active() if native_pi else radio.active()))
    profile, wait = (
        performance(radio)
        if ds in connected and active and not native_pi
        else (None, None)
    )
    testing = input_test.running(radio)
    if native_pi and not testing:
        # View selection is local to the browser. Never reassign a controller
        # or infer its console player number from the order of the USB radios.
        players = []
        order = sorted(devices, key=lambda mac: (mac != ds, mac not in connected))[:2]
        for i, meter in enumerate((jobs.meter, jobs.other)):
            mac = order[i] if i < len(order) else None
            sample = meter.snapshot(connected.get(mac) if active else None)
            if mac:
                players.append(
                    dict(index=devices.index(mac), connected=mac in connected, **sample)
                )
        primary = next((p for p in players if p["connected"]), None)
        data = dict(
            players=players,
            consoleLinks={slot: native.state(slot).is_file() for slot in USB},
            battery=primary["battery"] if primary else None,
            charging=primary["charging"] if primary else False,
            gaps=primary["gaps"] if primary else [],
            buttonDelays=None,
        )
    else:
        jobs.other.snapshot(None)
        data = jobs.meter.snapshot(connected.get(ds) if active or testing else None)
        data["buttonDelays"] = (
            button_delays(radio.metrics / "buttons") if active else None
        )
    return dict(
        pads=devices,
        consoles=radio.consoles(cfg),
        pad=ds if ds in devices else "",
        console=ns if ns and radio.console_key(ns).is_file() else "",
        padUp=bool(set(devices) & set(connected)) if native_pi else ds in connected,
        consoleUp=native.console_up() if native_pi else ns in connected,
        active=active,
        paused=radio.pause.exists(),
        job=jobs.info,
        mapping=mapping(cfg),
        settings={k: int(cfg.get(k, EXTRA_DEFAULTS.get(k))) for k in LIMITS},
        profile=profile,
        buttonWait=wait,
        **data,
    )


def pro2_status(jobs, result):
    radio = jobs.radio
    shared = pro2.mapping(radio)
    settings = result["settings"]
    options = (
        settings["DS_DEADZONE"],
        settings["DS_TRIGGER_POINT"],
        settings["DS_MOTION"],
    )
    players = result.get("players", [])
    if players:
        # A layout edit must not lose the console link. Match the pad first,
        # then check the layout and the current trigger profile separately.
        owners = {}
        for slot in USB:
            path = native.state(slot)
            with suppress(OSError):
                ack = path.with_name("profile").read_bytes()
                if len(ack) in (17 + len(shared), 17 + len(shared) + len(pro2.NEUTRAL)):
                    owners[ack[:17]] = (slot, ack[17:])
        for player, meter in zip(players, (jobs.meter, jobs.other), strict=False):
            mac = result["pads"][player["index"]]
            layout, tuning = pro2.read_profile(radio, mac, shared)
            player["mapping"] = layout
            player["tuning"] = tuning
            player["games"] = pro2.presets(radio, mac)
            player["colors"] = pro2.colors(radio, mac)
            player["edition"] = pro2.edition(radio, mac)
            suffix = [] if tuning == pro2.NEUTRAL else tuning
            identity = mac.encode("ascii")
            slot, applied = owners.get(identity, (None, None))
            online = bool(slot and result["active"] and player["connected"])
            player["applied"] = online and applied == bytes(layout + suffix)
            player["consoleUp"] = online and result["consoleLinks"][slot]
            player["profile"] = None
            if online:
                with suppress(OSError):
                    trigger = native.state(slot).with_name("trigger").read_bytes()
                    if (
                        len(trigger) == 18
                        and trigger[:17] == identity
                        and trigger[17] < len(PROFILES)
                    ):
                        player["profile"] = trigger[17]
            player["buttonDelays"] = (
                button_delays(native.state(slot).with_name("buttons"))
                if player["consoleUp"] and player["applied"]
                else None
            )
            meter.preview.configure((layout, *options, tuning))
    else:
        jobs.meter.preview.configure((shared, *options))
    return {
        "mapping": shared,
        "mode": "preview",
        "editions": pro2.editions(),
        "photos": pro2.photos(),
        "testAvailable": "usb1" in result["radios"] and input_test.HELPER.is_file(),
        "testRunning": result["radios"][radio.slot]["testing"],
    }


def dispatch(req, jobs, radios):
    radio = jobs.radio
    action = req["action"]
    arg = req.get("mac")
    if action == "status":
        result = status(jobs)
        result["radios"] = {
            key: {
                "present": bool(r.hci),
                "active": result["active"]
                if key == radio.slot
                else bool(r.hci and r.active()),
                "paired": bool(r.ready()),
                "testing": input_test.running(r),
                "paused": r.pause.exists(),
                "blocked": r.blocked(),
            }
            for key, r in radios.items()
        }
        result["slot"] = radio.slot
        if "usb1" in radios:
            result["route"] = (
                "native"
                if native.marker().is_file()
                else "onboard"
                if onboard_only()
                else "automatic"
            )
            result["nativeAvailable"] = native.available()
        if pro2.LIBRARY.is_file():
            result["pro2"] = pro2_status(jobs, result)
        return result
    if action in ROUTES:
        if len(req) != 1 or "usb1" not in radios or busy() or jobs.busy():
            raise ValueError()
        jobs.start(action, None)
        return {"ok": True}
    if not jobs.busy() and (busy() or not radio.hci):
        raise ValueError()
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
    if action in ("testStart", "testStop", "testPulse"):
        if len(req) != 1 or not pro2.LIBRARY.is_file():
            raise ValueError()
        try:
            with locked():
                input_test.control(radio, action)
        except (BlockingIOError, sp.SubprocessError, RuntimeError) as err:
            raise ValueError() from err
        return {"ok": True}
    if action in ("pro2Tune", "pro2Calibrate", "pro2Color", "identify"):
        if (
            not pro2.LIBRARY.is_file()
            or radio.slot != "pi"
            or not native.marker().is_file()
            or type(arg) is not str
            or not radio.pad(arg)
        ):
            raise ValueError()
        if action == "identify":
            if set(req) != {"action", "mac"} or arg not in radio.links():
                raise ValueError()
            return {"ok": native.identify(arg)}
        if action == "pro2Color":
            return pro2.set_color(radio, arg, req)
        if action == "pro2Tune":
            return pro2.tune(radio, arg, req)
        handle = radio.links().get(arg)
        meter = next((m for m in (jobs.meter, jobs.other) if m.target == handle), None)
        if handle is None or meter is None:
            raise ValueError()
        result = meter.calibrate(handle)
        if result is None or radio.links().get(arg) != handle:
            return {"unstable": True}
        return {"calibration": result}
    if action in ("pro2Map", "pro2Sample"):
        if not pro2.LIBRARY.is_file():
            raise ValueError()
        if action == "pro2Map":
            if radio.slot == "pi" and native.marker().is_file():
                if type(arg) is not str or not radio.pad(arg):
                    raise ValueError()
                return pro2.save(radio, req, arg)
            if "mac" in req:
                raise ValueError()
            return pro2.save(radio, req)
        cfg = radio.config()
        encoder = pro2.Encoder(
            req["mapping"], int(cfg["DS_DEADZONE"]), int(cfg.get("DS_TRIGGER_POINT", 0))
        )
        return {"input": encoder.example(req["source"])}
    if action == "remap":
        layout = checked_map(req.get("mapping"))
        current = mapping(radio.config())
        if checked_map(req.get("base")) != current:
            return {
                "error": "Mapping changed in another tab. Reload the current layout."
            }
        if layout != current:
            radio.update({"DS_MAP": ",".join(map(str, layout))})
        return {"mapping": layout}
    if action == "rumble":
        value = req.get("value")
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError()
        if radio.config().get("DS_RUMBLE") != str(value):
            radio.update({"DS_RUMBLE": value})
        return {"value": value}
    if action in ("select", "forgetPad"):
        if (
            type(arg) is not str
            or not radio.pad(arg)
            or (action == "select" and arg in radio.reserved())
        ):
            raise ValueError()
    elif action in ("forgetConsole", "selectConsole"):
        if type(arg) is not str or arg not in radio.consoles(radio.config()):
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
            jobs, radios = session(req.pop("slot", "pi"))
            if req["action"] == "inputs":
                preview = req.pop("preview", False)
                player = req.pop("player", 1)
                if (
                    type(preview) is not bool
                    or len(req) != 1
                    or type(player) is not int
                    or player not in (1, 2)
                    or player == 2
                    and (jobs.radio.slot != "pi" or not native.marker().is_file())
                ):
                    raise ValueError()
                meter = jobs.meter if player == 1 else jobs.other
                feed = meter.preview if preview else meter.inputs
                handoff(self.request, feed.stream)
                return
            reply = dispatch(req, jobs, radios)
        except (ValueError, KeyError, TypeError, RecursionError):
            reply = {"error": "Invalid selection or another operation is running."}
        except Exception as err:
            print("request failed", type(err).__name__, flush=True)
            reply = {"error": "Could not read Bluetooth status."}
        self.wfile.write(json.dumps(reply).encode() + b"\n")


if __name__ == "__main__":
    if "--check" in sys.argv:
        from radios import launch

        sys.exit(launch("fixed", "pi"))
    run(Handler, busy)
