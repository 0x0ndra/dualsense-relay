"""Run with python3 -B -m unittest discover -s panel. No hardware writes."""

import struct
import unittest
import zlib
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import admin
import meter
import radios
import router
import web

DS = "01:02:03:04:05:06"
NS = "10:11:12:13:14:15"
OTHER = "22:23:24:25:26:27"
SETTINGS = {key: minimum for key, (minimum, _) in admin.LIMITS.items()}


class Panel(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.radio = radios.Radio("pi", "AA:BB:CC:DD:EE:FF", "hci0")
        self.jobs = admin.Jobs(self.radio)
        run = Mock(return_value="BD Address: AA:BB:CC:DD:EE:FF")
        for mod, changes in (
            (admin, dict(ETC=root, KEYS=root, command=run, sessions={"pi": self.jobs})),
            (router, dict(ETC=root)),
            (radios, dict(ETC=root, BLUEZ=root, KEYS=root, RUN=root, command=run)),
            (
                web,
                dict(
                    CLIENTS=root / "users",
                    HOST="pi:8443",
                    ADMIN="100.64.1.1",
                    bridge=Mock(return_value={}),
                ),
            ),
        ):
            context = patch.multiple(mod, **changes)
            context.start()
            self.addCleanup(context.stop)
        self.radio.env.write_text(
            f"# test\nADAPTER=hci0\nGAMEPAD_MAC={DS}\nSWITCH_MAC={NS}\n"
        )
        self.radio.update(SETTINGS)
        self.radio.console_key(NS).touch()
        (self.radio.bluez / DS).mkdir(parents=True)
        (self.radio.bluez / DS / "info").write_text(
            "[DeviceID]\nVendor=1356\nProduct=3302\n[LinkKey]\nKey="
            + "AB" * 16
            + "\nType=4\nPINLength=0\n"
        )

    def dispatch(self, req):
        return admin.dispatch(req, self.jobs, {"pi": self.radio})

    def test_first_boot(self):
        self.radio.update({"GAMEPAD_MAC": "", "SWITCH_MAC": ""})
        with patch.object(radios, "BLUEZ", admin.ETC / "missing"):
            data = admin.status(self.jobs)
        self.assertEqual(data["pads"], [])
        self.assertEqual(data["consoles"], [])
        self.assertFalse(self.radio.ready())

    def test_wrong_adapter(self):
        admin.command.return_value = "BD Address: 01:02:03:04:05:06"
        self.jobs.worker("forgetConsole", NS)
        self.assertTrue(self.jobs.info["error"])
        self.assertTrue(self.radio.console_key(NS).exists())

    def test_scan_radio_lifecycle(self):
        for powered, fail in ((False, False), (True, False), (False, True)):
            with self.subTest(powered=powered, fail=fail):
                dbus = Mock(Boolean=bool, DBusException=LookupError)
                bus = dbus.SystemBus.return_value
                radio = dbus.Interface.return_value
                radio.Get.return_value = powered
                events = []
                radio.Set.side_effect = lambda iface, key, value, events=events, **kw: (
                    events.append(value)
                )
                radio.SetDiscoveryFilter.side_effect = lambda *args, events=events: (
                    events.append("filter")
                )
                radio.StartDiscovery.side_effect = lambda events=events: events.append(
                    "start"
                )
                bus.close.side_effect = lambda events=events: events.append("close")
                job = admin.Jobs(self.radio)
                job.cancel.set()
                if fail:
                    radio.StartDiscovery.side_effect = RuntimeError("scan failed")
                with patch.dict("sys.modules", {"dbus": dbus}):
                    if fail:
                        with self.assertRaisesRegex(RuntimeError, "scan failed"):
                            job.scan()
                    else:
                        job.scan()
                expected = ["filter"] if fail else ["filter", "start"]
                if not powered:
                    expected = [True, *expected, False]
                self.assertEqual(events, [*expected, "close"])

    def test_scan_selects_second_pad_without_losing_first(self):
        path = "/org/bluez/hci0/dev_" + OTHER.replace(":", "_")
        dbus = Mock(Boolean=bool, DBusException=LookupError)
        radio = dbus.Interface.return_value
        radio.Get.return_value = False
        radio.GetManagedObjects.return_value = {
            path: {
                "org.bluez.Device1": {
                    "Address": OTHER,
                    "Name": "DualSense Wireless Controller",
                    "Paired": False,
                    "RSSI": -50,
                }
            }
        }
        job = self.jobs

        def choose(_):
            self.assertEqual(job.info["found"], [OTHER])
            job.choice = OTHER

        def pair(target):
            self.assertEqual(target, path)
            radio.StopDiscovery.assert_called_once()
            self.assertEqual(radio.Set.call_count, 1)
            (self.radio.bluez / OTHER).mkdir()
            (self.radio.bluez / OTHER / "info").write_bytes(
                (self.radio.bluez / DS / "info").read_bytes()
            )

        agent = Mock(pair=pair)
        with (
            patch.dict("sys.modules", {"dbus": dbus, "pair_agent": agent}),
            patch.object(job.cancel, "wait", side_effect=choose),
        ):
            job.scan()
        self.assertTrue(self.radio.pad(DS))
        self.assertTrue(self.radio.pad(OTHER))
        self.assertEqual(self.radio.config()["GAMEPAD_MAC"], OTHER)
        self.assertEqual(self.radio.config()["SWITCH_MAC"], NS)
        radio.Set.assert_called_with("org.bluez.Adapter1", "Powered", False, timeout=8)

    def test_live_gain(self):
        before = self.radio.config()
        for value in (0, 100, 27):
            reply = self.dispatch({"action": "rumble", "value": value})
            self.assertEqual(reply["value"], value)
            self.assertEqual(self.radio.config(), {**before, "DS_RUMBLE": str(value)})
        for bad in (-1, 101, False, "99", 0.1, None):
            with self.assertRaises(ValueError):
                self.dispatch({"action": "rumble", "value": bad})
        self.assertEqual(self.radio.config()["DS_RUMBLE"], "27")
        admin.command.assert_not_called()

    def test_delay_ring(self):
        path = admin.ETC / "samples"
        self.assertIsNone(meter.button_delays(path))
        for seq, expected in [
            (0, []),
            (1, None),
            (6, [0, 1, 2]),
            (128, list(range(64))),
            (132, list(range(2, 64)) + [0, 1]),
        ]:
            path.write_bytes(struct.pack("=65I", seq, *range(64)))
            self.assertEqual(meter.button_delays(path), expected)

    def test_remap(self):
        self.radio.update({"DS_PAD_LEFT": 9, "DS_PAD_RIGHT": 11})
        base = admin.mapping(self.radio.config())
        self.assertEqual(len(base), 29)
        self.assertEqual(base[19:21], [9, 11])
        saved = base.copy()
        saved[0], saved[9], saved[10], saved[19], saved[-1] = 14, 10, 9, 27, 21
        before = self.radio.config()
        req = dict(action="remap", base=base, mapping=saved)
        for bad in [
            saved[:-1],
            saved + [0],
            "1,2",
            [True] * 29,
            [-1] * 29,
            [28] * 29,
            ["0\nx=1"] * 29,
        ]:
            with self.assertRaises(ValueError):
                self.dispatch({**req, "mapping": bad})
        self.assertEqual(self.radio.config(), before)
        self.assertEqual(self.dispatch(req)["mapping"], saved)
        self.assertEqual(admin.mapping(self.radio.config()), saved)
        self.assertIn("error", self.dispatch({**req, "mapping": base}))
        self.assertEqual(admin.mapping(self.radio.config()), saved)
        self.assertEqual(self.radio.config().pop("DS_MAP"), ",".join(map(str, saved)))
        self.assertEqual(
            {k: v for k, v in self.radio.config().items() if k != "DS_MAP"}, before
        )
        admin.command.assert_not_called()

    def test_controls_upgrade(self):
        admin.command.return_value = ""
        expected = dict(
            DS_PAD_LEFT=1, DS_PAD_RIGHT=2, DS_TRIGGER_POINT=0, DS_FAST_BUTTONS=1
        )
        old = "".join(
            line
            for line in self.radio.env.read_text().splitlines(True)
            if line.partition("=")[0] not in expected
        )
        self.radio.env.write_text(old)
        settings = admin.status(self.jobs)["settings"]
        self.assertEqual(settings, {**SETTINGS, **expected})
        self.assertEqual(self.radio.env.read_text(), old)
        settings.update(DS_PAD_RIGHT=14, DS_TRIGGER_POINT=36, DS_FAST_BUTTONS=0)
        self.radio.update(admin.checked_settings(settings))
        self.assertEqual(admin.status(self.jobs)["settings"], settings)
        self.assertEqual(self.radio.config()["GAMEPAD_MAC"], DS)
        self.assertEqual(self.radio.config()["SWITCH_MAC"], NS)

    def test_controls_limits(self):
        for name, value in [
            ("DS_PAD_LEFT", 15),
            ("DS_PAD_RIGHT", -1),
            ("DS_TRIGGER_POINT", 101),
            ("DS_FAST_BUTTONS", 2),
        ]:
            with self.assertRaises(ValueError):
                admin.checked_settings({**SETTINGS, name: value})

    def test_performance(self):
        logs = "t dualsense reports=1 trigger=2\nt button_wait edges=5 avg_us=1456 max_us=3220 discarded=0\nt source_trigger click"
        self.assertEqual(
            admin.parse_stats(logs), (3, dict(edges=5, avg=1456, max=3220, discarded=0))
        )
        self.assertEqual(
            admin.parse_stats(logs + "\nt source_connected new"), (None, None)
        )
        self.assertEqual(
            admin.parse_stats(
                logs + "\nt button_wait edges=0 avg_us=0 max_us=0 discarded=0"
            )[1]["edges"],
            0,
        )

    def test_strict_settings(self):
        for changes in (
            {"DS_RUMBLE": 101},
            {"DS_TRIGGER_MODE": -1},
            {"DS_MOTION": True},
            {"DS_RUMBLE": "1\nx=2"},
            {"EXTRA": 1},
        ):
            with self.assertRaises(ValueError):
                self.dispatch({"action": "save", "settings": {**SETTINGS, **changes}})
        admin.command.assert_not_called()
        self.jobs.worker("save", {**SETTINGS, "DS_RUMBLE": 72})
        self.assertEqual(self.radio.config()["DS_RUMBLE"], "72")
        self.assertEqual(self.radio.env.stat().st_mode & 0o777, 0o600)
        self.assertTrue(self.radio.ready())

    def test_only_known_devices(self):
        for action in (
            "forgetConsole",
            "selectConsole",
            "forgetPad",
            "select",
            "choose",
            "other",
        ):
            for value in (OTHER, "../config", DS + "\n", None, ["x"]):
                with self.assertRaises(ValueError):
                    self.dispatch({"action": action, "mac": value})
        admin.command.assert_not_called()

    def test_persistent_pause_and_missing_key(self):
        self.jobs.worker("pause", None)
        self.assertFalse(self.radio.ready())
        self.jobs.worker("save", SETTINGS)
        self.assertTrue(self.radio.pause.exists())
        self.jobs.worker("resume", None)
        self.assertTrue(self.radio.ready())
        self.radio.console_key(NS).unlink()
        self.assertFalse(self.radio.ready())

    def test_switch_and_forget_console(self):
        self.radio.console_key(OTHER).touch()
        self.radio.choose_console(OTHER)
        self.assertEqual(self.radio.consoles(self.radio.config()), [NS, OTHER])
        with patch.object(admin.Jobs, "remove") as remove:
            self.jobs.worker("forgetConsole", NS)
            remove.assert_called_once_with(NS)
        self.assertEqual(self.radio.config()["SWITCH_MAC"], OTHER)
        self.assertTrue(self.radio.ready())
        self.assertFalse(self.radio.console_key(NS).exists())

    def test_second_pad_and_forget(self):
        (self.radio.bluez / OTHER).mkdir()
        (self.radio.bluez / OTHER / "info").write_text(
            (self.radio.bluez / DS / "info").read_text()
        )
        self.jobs.worker("select", OTHER)
        self.assertEqual(self.radio.config()["GAMEPAD_MAC"], OTHER)
        with patch.object(
            admin.Jobs,
            "remove",
            side_effect=lambda mac: (self.radio.bluez / mac / "info").unlink(),
        ):
            self.jobs.worker("forgetPad", OTHER)
        self.assertFalse(self.radio.ready())
        self.assertTrue(self.radio.pad(DS))

    def test_controller_data(self):
        packet = bytearray(88)
        packet[:3] = bytes([2, 11, 0])
        packet[9:11] = b"\xa1\x31"
        packet[64] = 0x17
        packet[84:] = zlib.crc32(packet[9:84]).to_bytes(4, "little")
        self.assertEqual(meter.battery(packet, 11), (70, True))
        self.assertIsNone(meter.battery(packet, 10))
        packet[64] ^= 1
        self.assertIsNone(meter.battery(packet, 11))

    def test_discovery_choice(self):
        with patch.object(self.jobs, "busy", return_value=True):
            self.jobs.info = dict(step="choose", found=[OTHER])
            with self.assertRaises(ValueError):
                self.dispatch(dict(action="choose", mac=DS))
            self.dispatch(dict(action="choose", mac=OTHER))
            self.assertEqual(self.jobs.choice, OTHER)
            with self.assertRaises(ValueError):
                self.dispatch(dict(action="cancel"))
            self.jobs.choice = None
            self.dispatch(dict(action="cancel"))
            self.assertTrue(self.jobs.cancel.is_set())

    def test_console_protocol(self):
        # Feed the exact log events consumed by the pairing dialog via a local pipe.
        import io
        import os
        import threading

        reader, writer = os.pipe()
        with os.fdopen(reader, "rb") as stream, os.fdopen(writer, "wb") as out:
            proc = Mock(stdout=stream, stdin=io.BytesIO())
            proc.poll.return_value = None
            with patch.object(admin.sp, "Popen", return_value=proc):
                started = threading.Event()
                proc.stdout.fileno()

                def feed():
                    self.radio.console_key(OTHER).touch()
                    out.write(
                        (
                            f"[x] pairing_key_saved peer={OTHER} persistent=true\n"
                            f"[x] l2cap_connected peer={OTHER} psm=19\n"
                            "[x] initialization_observed done\n"
                        ).encode()
                    )
                    out.flush()
                    self.jobs.choice = OTHER
                    started.set()

                thread = threading.Timer(0.05, feed)
                thread.start()
                self.jobs.console()
                thread.join()
                self.assertTrue(started.is_set())
                self.assertEqual(self.radio.config()["SWITCH_MAC"], OTHER)
                self.assertTrue(self.radio.console_key(NS).exists())

    def test_access(self):
        ip = "100.100.40.2"
        web.access({"action": "allow", "ip": ip}, web.ADMIN)
        self.assertEqual(web.clients(), {ip})
        with self.assertRaises(ValueError):
            web.access({"action": "deny", "ip": ip}, ip)
        with self.assertRaises(ValueError):
            web.access({"action": "allow", "ip": "192.0.2.1"}, web.ADMIN)
        web.access({"action": "deny", "ip": ip}, web.ADMIN)
        self.assertEqual(web.clients(), set())

    def test_request_boundaries(self):
        import io

        valid = {
            "X-Forwarded-Host": web.HOST,
            "X-Forwarded-For": web.ADMIN,
            "Origin": "https://" + web.HOST,
            "X-Relay": "1",
            "Content-Type": "application/json",
            "Content-Length": "19",
        }
        for change in (
            {"X-Forwarded-Host": "other"},
            {"X-Forwarded-For": "100.64.1.2"},
            {"Origin": "https://other"},
            {"X-Relay": ""},
            {"Content-Type": "text/plain"},
            {},
        ):
            h = Mock(
                command="POST",
                path="/api",
                headers=Message(),
                rfile=io.BytesIO(b'{"action":"status"}'),
            )
            for k, v in {**valid, **change}.items():
                h.headers[k] = v
            web.Handler.serve(h)
            self.assertEqual(h.reply.call_args[0][0], 403 if change else 200)
        web.bridge.assert_called_once()

    def test_bond_validation(self):
        path = self.radio.bluez / DS / "info"
        valid = path.read_text()
        for field, invalid in [
            ("Product=3302", "Product=0"),
            ("Vendor=1356", "Vendor=1"),
            ("Type=4", "Type=3"),
            ("PINLength=0", "PINLength=17"),
            ("[DeviceID]", "[Other]"),
            ("[LinkKey]", "[Other]"),
            ("AB" * 16, "AB" * 15),
            ("AB" * 16, "X" * 32),
            ("Type=4", "Type=4\nType=5"),
        ]:
            with self.subTest(field=field):
                path.write_text(valid.replace(field, invalid))
                self.assertFalse(self.radio.ready())
        path.write_text(valid.replace("3302", "3570"))
        self.assertTrue(self.radio.pad(DS))
        path.rename(path.with_suffix(".old"))
        path.symlink_to(path.with_suffix(".old"))
        self.assertFalse(self.radio.pad(DS))

    def test_discovery_identity(self):
        path = "/org/bluez/hci0/dev_" + DS.replace(":", "_")
        fields = {
            "Address": DS,
            "Name": "Wireless Controller",
            "Paired": False,
            "RSSI": -42,
        }
        for change in ({"Address": OTHER}, {"Name": "Unknown"}, {"Paired": True}, {}):
            found = admin.candidates(
                {path: {"org.bluez.Device1": {**fields, **change}}}
            )
            self.assertEqual(found, {} if change else {DS: path})
        for missing in ("RSSI", "Paired"):
            props = fields.copy()
            del props[missing]
            self.assertFalse(admin.candidates({path: {"org.bluez.Device1": props}}))

    def test_console_disconnect_resets_handshake(self):
        session = admin.ConsoleSession()
        session.observe("[x] initialization_observed done")
        self.assertFalse(session.initialized)
        session.observe(f"[x] l2cap_connected peer={NS} psm=19")
        session.observe("[x] initialization_observed done")
        self.assertTrue(session.initialized)
        session.observe(f"[x] l2cap_connected peer={OTHER} psm=17")
        self.assertFalse(session.initialized)
        session.observe(f"[x] pairing_key_saved peer={OTHER} persistent=true")
        session.observe("[x] link_closed done")
        self.assertIsNone(session.peer)
        self.assertIsNone(session.saved)

    def test_cancel_console_reaps_keys_and_closes_radio_on_failure(self):
        staged = self.radio.console_key(OTHER)
        proc = Mock()
        proc.poll.return_value = None
        proc.wait.side_effect = [admin.sp.TimeoutExpired("test", 6), 0]
        proc.terminate.side_effect = staged.touch
        self.jobs.cancel.set()
        admin.command.side_effect = [
            "BD Address: " + self.radio.local,
            TimeoutError(),
            "",
        ]
        with (
            patch.object(admin.sp, "Popen", return_value=proc),
            self.assertRaises(TimeoutError),
        ):
            self.jobs.console()
        proc.kill.assert_called_once()
        self.assertEqual(
            [call.args[-3:] for call in admin.command.call_args_list[1:]],
            [("Pairable", "b", "false"), ("Discoverable", "b", "false")],
        )
        self.assertFalse(staged.exists())
        self.assertTrue(self.radio.console_key(NS).exists())

    def test_reject_ambiguous_headers_and_incomplete_body(self):
        import io

        for key, value, duplicate, expected in [
            ("Origin", "other", True, 403),
            ("X-Forwarded-Host", web.HOST, True, 403),
            ("X-Forwarded-For", web.ADMIN, True, 403),
            ("X-Forwarded-For", web.ADMIN + ", other", False, 403),
            ("X-Relay", "1", True, 403),
            ("Content-Type", "application/json", True, 403),
            ("Content-Length", "19", True, 403),
            ("Content-Length", "+19", False, 400),
            ("Content-Length", "20", False, 400),
            ("Content-Length", "2049", False, 413),
            ("Transfer-Encoding", "", False, 403),
        ]:
            headers = Message()
            for name, val in {
                "X-Forwarded-Host": web.HOST,
                "X-Forwarded-For": web.ADMIN,
                "Origin": "https://" + web.HOST,
                "X-Relay": "1",
                "Content-Type": "application/json",
                "Content-Length": "19",
            }.items():
                headers[name] = val
            if not duplicate:
                del headers[key]
            headers[key] = value
            handler = Mock(
                command="POST",
                path="/api",
                headers=headers,
                rfile=io.BytesIO(b'{"action":"status"}'),
            )
            web.Handler.serve(handler)
            self.assertEqual(handler.reply.call_args.args[0], expected, key)
        web.bridge.assert_not_called()

    def test_private_rpc_rejects_partial_messages(self):
        import io

        for line in (b'{"action":"pause"}', b"[]\n", b"{}\n", b" " * 4096 + b"\n"):
            handler = Mock(rfile=io.BytesIO(line), wfile=io.BytesIO())
            with patch.object(admin, "dispatch") as dispatch:
                admin.Handler.handle(handler)
            dispatch.assert_not_called()
            self.assertIn(b'"error"', handler.wfile.getvalue())

    def test_meter_filters_and_expires_samples(self):
        sampler = meter.Meter()
        sampler.target = 11
        sampler.latest = 10
        sampler.thread = Mock()
        packet = bytearray(88)
        packet[:3] = bytes([2, 11, 0])
        packet[9:11] = b"\xa1\x31"
        packet[64] = 0x17
        packet[84:] = zlib.crc32(packet[9:84]).to_bytes(4, "little")
        sock = Mock()

        def frame(us):
            return packet, [(0, 1, b"\x01"), (0, 2, struct.pack("@ll", 10, us))]

        def end():
            sampler.latest = 0
            return packet, []

        data = iter([(packet, []), (b"", frame(0)[1]), frame(0), frame(250000)])
        sock.recvmsg.side_effect = lambda *args: next(data, None) or end()
        fake = Mock(SOL_HCI=0)
        fake.socket.return_value.__enter__ = Mock(return_value=sock)
        fake.socket.return_value.__exit__ = Mock(return_value=False)
        with patch.object(meter, "socket", fake), patch.object(meter, "time") as clock:
            clock.monotonic.return_value = 10
            sampler.measure()
            sampler.latest = 10
            result = sampler.snapshot(11)
        self.assertEqual(result, {"battery": 70, "charging": True, "gaps": [250.0]})
        self.assertEqual(sampler.snapshot(None)["gaps"], [])
        self.assertIsNone(sampler.power)

    def test_unconfirmed_console_cannot_survive_disconnect(self):
        proc = Mock()
        proc.stdout.fileno.return_value = 7
        lines = [
            f"[x] l2cap_connected peer={NS} psm=19\n[x] initialization_observed done\n".encode(),
            b"[x] link_closed done\n",
        ]
        with (
            patch.object(admin.select, "select", return_value=([7], [], [])),
            patch.object(admin.os, "read", side_effect=lines),
            self.assertRaises(RuntimeError),
        ):
            self.jobs.confirm_console(proc, admin.ConsoleSession())
        proc.stdin.write.assert_not_called()
        self.assertEqual(self.radio.config()["SWITCH_MAC"], NS)

    def test_status_and_worker_dispatch(self):
        admin.command.side_effect = [
            f"ACL {DS} handle 9 state 1 lm MASTER AUTH ENCRYPT",
            "active",
            "t dualsense reports=1 trigger=2",
        ]
        with (
            patch.object(self.jobs.meter, "snapshot", return_value={}) as meter_read,
            patch.object(admin, "button_delays", return_value=[]),
        ):
            reply = self.dispatch({"action": "status"})
        meter_read.assert_called_once_with(9)
        self.assertTrue(reply["padUp"])
        self.assertFalse(reply["consoleUp"])
        self.assertEqual(reply["profile"], 2)
        admin.command.side_effect = None
        self.dispatch({"action": "pause"})
        self.jobs.thread.join(1)
        self.assertFalse(self.jobs.busy())
        self.assertTrue(self.radio.pause.exists())
        self.assertFalse(self.jobs.info["error"])

    def test_failed_pairing_removes_only_the_new_device(self):
        path = "/org/bluez/hci0/dev_" + OTHER.replace(":", "_")
        dbus = Mock(Boolean=bool, DBusException=LookupError)
        radio = dbus.Interface.return_value
        radio.GetManagedObjects.return_value = {
            path: {
                "org.bluez.Device1": {
                    "Address": OTHER,
                    "Paired": False,
                    "RSSI": -42,
                    "Name": "Wireless Controller",
                }
            }
        }
        job = self.jobs
        with (
            patch.dict("sys.modules", {"dbus": dbus, "pair_agent": Mock()}),
            patch.object(
                job.cancel, "wait", side_effect=lambda _: setattr(job, "choice", OTHER)
            ),
            patch.object(admin.time, "sleep"),
            self.assertRaises(RuntimeError),
        ):
            job.scan()
        device = dbus.SystemBus.return_value.get_object.return_value
        device.RemoveDevice.assert_called_once()
        dbus.ObjectPath.assert_called_once_with(path)
        device.Set.assert_not_called()
        self.assertEqual(self.radio.config()["GAMEPAD_MAC"], DS)
        self.assertTrue(self.radio.pad(DS))

    def test_language_links_only_affect_the_page(self):
        for path, code in [
            ("/?lang=cs", 200),
            ("/?lang=en", 200),
            ("/locale.js", 200),
            ("/../admin.py?lang=cs", 404),
            ("/api?lang=en", 403),
        ]:
            headers = Message()
            headers["X-Forwarded-For"] = web.ADMIN
            headers["X-Forwarded-Host"] = web.HOST
            handler = Mock(
                command="POST" if path.startswith("/api") else "GET",
                headers=headers,
                path=path,
            )
            web.Handler.serve(handler)
            self.assertEqual(handler.reply.call_args.args[0], code, path)
        web.bridge.assert_not_called()
