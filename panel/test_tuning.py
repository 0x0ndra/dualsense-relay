"""Offline checks for calibration, game presets and per-pad storage."""

import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import admin
import meter
import native
import pro2
import radios
from test_panel import DS, NS, OTHER


def sample():
    packet = bytearray(88)
    packet[12:16] = bytes([133, 126, 128, 127])
    packet[19] = 8
    struct.pack_into("<6h", packet, 27, -10, 5, 6, 0, 0, 8192)
    return packet


class Calibration(unittest.TestCase):
    def test_idle_only(self):
        capture = meter.Calibration()
        packet = sample()
        for i in range(501):
            capture.add(packet, i * 3000)
        self.assertTrue(capture.done.is_set())
        self.assertEqual(capture.result, [133, 126, 128, 127, 123, 136, 132])

    def test_motion_gap_and_held_input_rejected(self):
        for offset, value in (
            (12, 150),
            (12, 90),
            (16, 25),
            (19, 40),
            (20, 1),
            (21, 4),
            (27, 128),
            (34, 5),
        ):
            capture = meter.Calibration()
            packet = sample()
            capture.add(packet, 0)
            packet[offset] = value
            capture.add(packet, 3000)
            self.assertTrue(capture.done.is_set(), offset)
            self.assertIsNone(capture.result)
        for stamps in ([50, 35], [0, 155000], range(0, 1600000, 50000)):
            capture = meter.Calibration()
            for stamp in stamps:
                capture.add(sample(), stamp)
            self.assertTrue(capture.done.is_set())
            self.assertIsNone(capture.result)

    def test_temporary_capture(self):
        device = meter.Meter()
        self.assertIsNone(device.calibrate(20))
        device.target = 20

        def supply(_):
            for i in range(301):
                device.capture.add(sample(), i * 5000)
            return True

        with patch("threading.Event.wait", side_effect=supply):
            self.assertEqual(device.calibrate(20)[0], 133)
        self.assertIsNone(device.capture)
        with patch("threading.Event.wait", return_value=False):
            self.assertIsNone(device.calibrate(20))
        self.assertIsNone(device.capture)


class Games(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.multiple(radios, ETC=self.root, RUN=self.root, BLUEZ=self.root)
        env.start()
        self.addCleanup(env.stop)
        self.pi = radios.Radio("pi", "", "hci0")
        self.custom = [133, 126, 128, 127, 123, 136, 132, 9, 13, 1, 2]

    def read(self, mac=DS):
        return pro2.read_profile(self.pi, mac, pro2.DEFAULT)

    def update(self, op, **kw):
        layout, tuning = self.read()
        return pro2.tune(
            self.pi, DS, dict(operation=op, mapping=layout, base=tuning, **kw)
        )

    def test_apply_remap_load_and_delete(self):
        self.assertTrue(self.update("apply", tuning=self.custom)["ok"])
        self.assertEqual(self.read(OTHER), (pro2.DEFAULT, pro2.NEUTRAL))
        self.assertTrue(self.update("remember", name="Příběh")["ok"])
        stored = pro2.presets(self.pi, DS)["Příběh"]
        self.assertEqual(stored, pro2.DEFAULT + [9, 13, 1, 2])
        self.assertFalse(pro2.presets(self.pi, OTHER))
        new = pro2.DEFAULT.copy()
        new[9] = 29
        pro2.save(self.pi, dict(base=pro2.DEFAULT, mapping=new), DS)
        self.assertEqual(self.read(), (new, self.custom))
        self.update("apply", tuning=pro2.NEUTRAL)
        self.assertNotIn("\n", pro2.profile_path(self.pi, DS).read_text())
        self.assertIn("error", self.update("load", name="Příběh", values=[]))
        self.update("load", name="Příběh", values=stored)
        self.assertEqual(self.read(), (pro2.DEFAULT, pro2.NEUTRAL[:7] + [9, 13, 1, 2]))
        self.update("delete", name="Příběh", values=stored)
        self.assertEqual(pro2.presets(self.pi, DS), {})
        self.assertEqual(self.read()[1][7:], [9, 13, 1, 2])

    def test_limits_and_conflicts(self):
        for n in (False, 256, -4, "5"):
            with self.assertRaises(ValueError):
                self.update("apply", tuning=self.custom[:-1] + [n])
        for bad in ("", "  ", "<script>", "a" * 29, "../file", None):
            with self.assertRaises(ValueError):
                self.update("remember", name=bad)
        for i in range(8):
            self.update("remember", name=str(i))
        self.assertIn("error", self.update("remember", name="extra"))
        bad = dict(
            base=self.custom,
            mapping=pro2.DEFAULT,
            operation="apply",
            tuning=self.custom,
        )
        self.assertIn("error", pro2.tune(self.pi, DS, bad))
        self.assertEqual(self.read()[1], pro2.NEUTRAL)
        for data in ("1,2", ",".join(map(str, pro2.DEFAULT)) + "\n0,0"):
            pro2.profile_path(self.pi, DS).write_text(data)
            self.assertEqual(self.read(), (pro2.DEFAULT, pro2.NEUTRAL))

    def test_colors_are_per_pad_and_independent_of_profiles(self):
        req = dict(field="light", value="18ceff", base="auto")
        self.assertTrue(pro2.set_color(self.pi, DS, req)["ok"])
        self.assertIn("error", pro2.set_color(self.pi, DS, req))
        shell = dict(field="shell", value="393b43", base="ffffff")
        self.assertTrue(pro2.set_color(self.pi, DS, shell)["ok"])
        self.update("apply", tuning=self.custom)
        self.assertEqual(pro2.colors(self.pi, DS), ["393b43", "18ceff"])
        self.assertEqual(pro2.colors(self.pi, OTHER), ["ffffff", "auto"])
        for bad in ("auto", None, 123456, "abcdef,auto", "ff00ff\n", "aa00gg"):
            with self.assertRaises(ValueError):
                pro2.set_color(self.pi, DS, {**shell, "value": bad})
        pro2.colors_path(self.pi, DS).write_text("bad")
        self.assertEqual(pro2.colors(self.pi, DS), ["ffffff", "auto"])

    def test_local_edition_validation_and_conflict(self):
        with patch.object(pro2, "editions", return_value=["edge"]):
            req = dict(field="edition", value="edge", base=None)
            self.assertTrue(pro2.set_color(self.pi, DS, req)["ok"])
            self.assertIn("error", pro2.set_color(self.pi, DS, req))
            self.assertIsNone(pro2.edition(self.pi, OTHER))
            self.assertEqual(pro2.edition(self.pi, DS), "edge")
            self.assertEqual(pro2.colors(self.pi, DS), ["ffffff", "auto"])
            for value in ("../edge", "https://example.org", "missing", None):
                with self.assertRaises(ValueError):
                    pro2.set_color(self.pi, DS, dict(req, value=value))
            pro2.set_color(self.pi, DS, dict(req, value="white", base="edge"))
            self.assertEqual(pro2.edition(self.pi, DS), "white")

    def test_identify_only_active_bond_and_current_slot(self):
        jobs = admin.Jobs(self.pi)
        req = dict(action="identify", mac=DS)
        native.marker().touch()
        for slot, mac in [("usb1", OTHER), ("usb2", DS)]:
            path = native.state(slot).with_name("profile")
            path.parent.mkdir()
            path.write_bytes(mac.encode() + bytes(pro2.DEFAULT))
        with (
            patch.object(admin, "busy", return_value=False),
            patch.object(pro2, "LIBRARY", native.marker()),
            patch.object(
                radios.Radio, "pad", side_effect=lambda mac: mac in (DS, OTHER)
            ),
            patch.object(radios.Radio, "links", return_value={DS: 9}),
            patch("native.socket.socket") as socket,
        ):
            for bad in (
                dict(mac=OTHER),
                dict(mac=NS),
                dict(mac="../x"),
                dict(duration=999),
            ):
                with self.assertRaises(ValueError):
                    admin.dispatch({**req, **bad}, jobs, {})
            socket.assert_not_called()
            client = socket.return_value.__enter__.return_value
            client.recv.return_value = b"1"
            self.assertTrue(admin.dispatch(req, jobs, {})["ok"])
            client.connect.assert_called_once_with(
                str(native.state("usb2").with_name("identify"))
            )
            client.send.assert_called_once_with(DS.encode())
            client.recv.side_effect = TimeoutError()
            self.assertFalse(admin.dispatch(req, jobs, {})["ok"])
            native.marker().unlink()
            with self.assertRaises(ValueError):
                admin.dispatch(req, jobs, {})

    def test_only_selected_bond_can_supply_measurement(self):
        jobs = admin.Jobs(self.pi)
        jobs.other.target = 9
        req = dict(action="pro2Calibrate", mac=DS)
        native.marker().touch()
        with (
            patch.object(admin, "busy", return_value=False),
            patch.object(pro2, "LIBRARY", native.marker()),
            patch.object(
                radios.Radio, "pad", side_effect=lambda mac: mac in (DS, OTHER)
            ),
            patch.object(radios.Radio, "links", return_value={DS: 9}),
            patch.object(
                jobs.other, "calibrate", return_value=self.custom[:7]
            ) as capture,
        ):
            self.assertEqual(
                admin.dispatch(req, jobs, {})["calibration"], self.custom[:7]
            )
            capture.assert_called_once_with(9)
            capture.return_value = None
            self.assertTrue(admin.dispatch(req, jobs, {})["unstable"])
            for mac in (OTHER, NS, "../x"):
                with self.assertRaises(ValueError):
                    admin.dispatch({**req, "mac": mac}, jobs, {})
            self.assertFalse(pro2.profile_path(self.pi, DS).exists())
            color = dict(action="pro2Color", field="light", value="000000", base="auto")
            with self.assertRaises(ValueError):
                admin.dispatch(dict(color, mac=NS), jobs, {})
            self.assertTrue(admin.dispatch(dict(color, mac=DS), jobs, {})["ok"])
            self.assertEqual(pro2.colors(self.pi, DS), ["ffffff", "000000"])
            response = admin.dispatch(
                dict(
                    action="pro2Tune",
                    mac=DS,
                    operation="apply",
                    mapping=pro2.DEFAULT,
                    base=pro2.NEUTRAL,
                    tuning=self.custom,
                ),
                jobs,
                {},
            )
            self.assertTrue(response["ok"])
