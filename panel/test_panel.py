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
        for mod, changes in (
            (
                admin,
                dict(
                    ETC=root,
                    ENV=root / "config",
                    PAUSE=root / "pause",
                    BLUEZ=root,
                    KEYS=root,
                    LOCAL="AA:BB:CC:DD:EE:FF",
                    command=Mock(return_value="BD Address: AA:BB:CC:DD:EE:FF"),
                    jobs=admin.Jobs(),
                ),
            ),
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
        admin.ENV.write_text(
            f"# test\nADAPTER=hci0\nGAMEPAD_MAC={DS}\nSWITCH_MAC={NS}\n"
        )
        admin.update(SETTINGS)
        admin.console_key(NS).touch()
        (root / DS).mkdir()
        (root / DS / "info").write_text("Vendor=1356\nProduct=3302\n[LinkKey]\n")

    def test_first_boot(self):
        admin.update({"GAMEPAD_MAC": "", "SWITCH_MAC": ""})
        with patch.object(admin, "BLUEZ", admin.ETC / "missing"):
            data = admin.status()
        self.assertEqual(data["pads"], [])
        self.assertEqual(data["consoles"], [])
        self.assertFalse(admin.ready(admin.config()))

    def test_wrong_adapter(self):
        admin.command.return_value = "BD Address: 01:02:03:04:05:06"
        admin.jobs.worker("forgetConsole", NS)
        self.assertTrue(admin.jobs.info["error"])
        self.assertTrue(admin.console_key(NS).exists())

    def test_live_gain(self):
        before = admin.config()
        for value in (0, 100, 27):
            reply = admin.dispatch({"action": "rumble", "value": value})
            self.assertEqual(reply["value"], value)
            self.assertEqual(admin.config(), {**before, "DS_RUMBLE": str(value)})
        for bad in (-1, 101, False, "99", 0.1, None):
            with self.assertRaises(ValueError):
                admin.dispatch({"action": "rumble", "value": bad})
        self.assertEqual(admin.config()["DS_RUMBLE"], "27")
        admin.command.assert_not_called()

    def test_delay_ring(self):
        path = admin.ETC / "samples"
        self.assertIsNone(meter.button_delays(path))
        for seq, expected in [(0, []), (1, None), (6, [0, 1, 2]), (128, list(range(64))),
                              (132, list(range(2, 64)) + [0, 1])]:
            path.write_bytes(struct.pack("=65I", seq, *range(64)))
            self.assertEqual(meter.button_delays(path), expected)

    def test_controls_upgrade(self):
        admin.command.return_value = ""
        expected = dict(DS_PAD_LEFT=1, DS_PAD_RIGHT=2, DS_TRIGGER_POINT=0, DS_FAST_BUTTONS=1)
        old = "".join(
            line for line in admin.ENV.read_text().splitlines(True)
            if line.partition("=")[0] not in expected
        )
        admin.ENV.write_text(old)
        settings = admin.status()["settings"]
        self.assertEqual(settings, {**SETTINGS, **expected})
        self.assertEqual(admin.ENV.read_text(), old)
        settings.update(DS_PAD_RIGHT=14, DS_TRIGGER_POINT=36, DS_FAST_BUTTONS=0)
        admin.update(admin.checked_settings(settings))
        self.assertEqual(admin.status()["settings"], settings)
        self.assertEqual(admin.config()["GAMEPAD_MAC"], DS)
        self.assertEqual(admin.config()["SWITCH_MAC"], NS)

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
                admin.dispatch({"action": "save", "settings": {**SETTINGS, **changes}})
        admin.command.assert_not_called()
        admin.jobs.worker("save", {**SETTINGS, "DS_RUMBLE": 72})
        self.assertEqual(admin.config()["DS_RUMBLE"], "72")
        self.assertEqual(admin.ENV.stat().st_mode & 0o777, 0o600)
        self.assertTrue(admin.ready(admin.config()))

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
                    admin.dispatch({"action": action, "mac": value})
        admin.command.assert_not_called()

    def test_persistent_pause_and_missing_key(self):
        admin.jobs.worker("pause", None)
        self.assertFalse(admin.ready(admin.config()))
        admin.jobs.worker("save", SETTINGS)
        self.assertTrue(admin.PAUSE.exists())
        admin.jobs.worker("resume", None)
        self.assertTrue(admin.ready(admin.config()))
        admin.console_key(NS).unlink()
        self.assertFalse(admin.ready(admin.config()))

    def test_switch_and_forget_console(self):
        admin.console_key(OTHER).touch()
        admin.choose_console(OTHER)
        self.assertEqual(admin.consoles(admin.config()), [NS, OTHER])
        with patch.object(admin.Jobs, "remove") as remove:
            admin.jobs.worker("forgetConsole", NS)
            remove.assert_called_once_with(NS)
        self.assertEqual(admin.config()["SWITCH_MAC"], OTHER)
        self.assertTrue(admin.ready(admin.config()))
        self.assertFalse(admin.console_key(NS).exists())

    def test_second_pad_and_forget(self):
        (admin.BLUEZ / OTHER).mkdir()
        (admin.BLUEZ / OTHER / "info").write_text(
            (admin.BLUEZ / DS / "info").read_text()
        )
        admin.jobs.worker("select", OTHER)
        self.assertEqual(admin.config()["GAMEPAD_MAC"], OTHER)
        with patch.object(
            admin.Jobs,
            "remove",
            side_effect=lambda mac: (admin.BLUEZ / mac / "info").unlink(),
        ):
            admin.jobs.worker("forgetPad", OTHER)
        self.assertFalse(admin.ready(admin.config()))
        self.assertTrue(admin.pad(DS))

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
        with patch.object(admin.jobs, "busy", return_value=True):
            admin.jobs.info = dict(step="choose", found=[OTHER])
            with self.assertRaises(ValueError):
                admin.dispatch(dict(action="choose", mac=DS))
            admin.dispatch(dict(action="choose", mac=OTHER))
            self.assertEqual(admin.jobs.choice, OTHER)
            with self.assertRaises(ValueError):
                admin.dispatch(dict(action="cancel"))
            admin.jobs.choice = None
            admin.dispatch(dict(action="cancel"))
            self.assertTrue(admin.jobs.cancel.is_set())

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
                    admin.console_key(OTHER).touch()
                    out.write(
                        (
                            f"[x] pairing_key_saved peer={OTHER} persistent=true\n"
                            f"[x] l2cap_connected peer={OTHER} psm=19\n"
                            "[x] initialization_observed done\n"
                        ).encode()
                    )
                    out.flush()
                    admin.jobs.choice = OTHER
                    started.set()

                thread = threading.Timer(0.05, feed)
                thread.start()
                admin.jobs.console()
                thread.join()
                self.assertTrue(started.is_set())
                self.assertEqual(admin.config()["SWITCH_MAC"], OTHER)
                self.assertTrue(admin.console_key(NS).exists())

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
