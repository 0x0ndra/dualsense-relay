"""Cross-check the panel against the compiled input encoder, without Bluetooth."""

import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import admin
import pro2
import radios
from padstream import Inputs
from test_panel import SETTINGS


class Pro2Preview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        backend = Path(__file__).resolve().parents[1] / "backend"
        target = cls.root / "relay-pro2.so"
        subprocess.run(
            [
                "cc",
                "-dynamiclib" if sys.platform == "darwin" else "-shared",
                "-fPIC",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(backend / "ds-wire.c"),
                str(backend / "pro2.c"),
                "-o",
                str(target),
            ],
            check=True,
        )
        cls.addClassCleanup(pro2.library.cache_clear)
        pro2.library.cache_clear()
        p = patch.object(pro2, "LIBRARY", target)
        p.start()
        cls.addClassCleanup(p.stop)

    def test_examples(self):
        enc = pro2.Encoder(pro2.DEFAULT, 8, 0)
        self.assertEqual([enc.example(i)[2] for i in (0, 19, 20)], [16, 8, 4])
        for i in range(29):
            self.assertEqual(len(enc.example(i)), 9)
        for i in (-1, True, 29, "0", None, 2**32):
            with self.assertRaises(ValueError):
                enc.example(i)
        for values in ([], [False] * 29, [31] * 29, [0] * 28, [28] * 30):
            with self.assertRaises(ValueError):
                pro2.Encoder(values, 8, 0)
        with self.assertRaises(ValueError):
            pro2.Encoder(pro2.DEFAULT, 65, 0)

    def test_passive_live_and_reconfigure(self):
        classic, preview = Inputs(), Inputs(preview=True)
        packet = bytearray(88)
        packet[9:11] = bytes([161, 49])
        packet[12:16] = bytes([128] * 4)
        packet[19] = 8
        packet[21] = 2
        packet[48] = 128
        packet[84:] = zlib.crc32(packet[9:84]).to_bytes(4, "little")
        preview.configure((pro2.DEFAULT, 8, 0))
        preview.publish(packet)
        self.assertIsNone(preview.encoder)
        classic.viewers = preview.viewers = 1
        classic.publish(packet)
        preview.publish(packet)
        self.assertEqual(preview.value[:10], classic.value)
        self.assertEqual(preview.value[10:19], (0, 0, 8, 0, 8, 128, 0, 8, 128))
        self.assertEqual(preview.value[19], 0)
        packet[27:29] = (-1440).to_bytes(2, "little", signed=True)
        packet[84:] = zlib.crc32(packet[9:84]).to_bytes(4, "little")
        preview.publish(packet, 2**32 + 4199)
        self.assertEqual(preview.value[19], 50)
        preview.configure((pro2.DEFAULT, 8, 0, False))
        preview.publish(packet)
        self.assertEqual(preview.value[19], 0)
        layout = pro2.DEFAULT.copy()
        layout[19] = 30
        preview.configure((layout, 8, 0))
        self.assertIsNone(preview.value)
        preview.publish(packet)
        self.assertEqual(preview.value[12], 4)
        packet[84] ^= 1
        preview.publish(packet)
        self.assertIsNone(preview.value)
        self.assertIsNone(preview.encoder)

    def test_calibrated_preview_and_trigger_presets(self):
        packet = bytearray(79)
        packet[:2] = bytes([161, 49])
        packet[3:7] = bytes([133, 126, 128, 127])
        packet[10] = 8
        packet[18:24] = bytes([246, 255, 5, 0, 6, 0])
        packet[75:] = zlib.crc32(packet[:75]).to_bytes(4, "little")
        options = [133, 126, 128, 127, 123, 136, 132, 5, 11, 1, 2]
        encoder = pro2.Encoder(pro2.DEFAULT, 8, 0, True, options)
        self.assertEqual(
            list(encoder.frame(packet)), [0, 0, 0, 0, 8, 128, 0, 8, 128, 0]
        )
        self.assertEqual(encoder.example(10), [1, 0, 0, 0, 8, 128, 0, 8, 128])
        packet[3] = 194
        packet[5] = 198
        packet[75:] = zlib.crc32(packet[:75]).to_bytes(4, "little")
        report = encoder.frame(packet)
        left = report[3] | (report[4] & 15) << 8
        right = report[6] | (report[7] & 15) << 8
        self.assertLess(left, 2650)
        self.assertGreater(right, 3350)
        with self.assertRaises(ValueError):
            pro2.Encoder(pro2.DEFAULT, 8, 0, True, options[:9])

    def test_profiles_cannot_change_classic(self):
        with patch.multiple(radios, ETC=self.root, RUN=self.root):
            pi = radios.Radio("pi", "", "hci0")
            usb = radios.Radio("usb1", "", "hci1")
            usb.directory.mkdir()
            pi.env.write_text("DS_DEADZONE=8\n")
            usb.env.write_text("DS_DEADZONE=8\n")
            job = admin.Jobs(usb)
            before = usb.env.read_bytes()
            new = pro2.DEFAULT.copy()
            new[9] = 29
            request = {"action": "pro2Map", "mapping": new, "base": pro2.DEFAULT}
            with patch.object(admin, "command") as run:
                self.assertEqual(admin.dispatch(request, job, {})["mapping"], new)
                self.assertIn("error", admin.dispatch(request, job, {}))
                sample = admin.dispatch(
                    {"action": "pro2Sample", "source": 9, "mapping": new}, job, {}
                )
                self.assertEqual(sample["input"][2], 8)
                run.assert_not_called()
            self.assertEqual(pro2.mapping(pi), pro2.DEFAULT)
            self.assertEqual(pro2.mapping(usb), new)
            self.assertEqual(usb.env.read_bytes(), before)
            with self.assertRaises(ValueError):
                admin.checked_map(new)
            usb.update({**SETTINGS, "GAMEPAD_MAC": "", "SWITCH_MAC": ""})
            with patch.object(radios, "command", return_value=""):
                status = admin.dispatch({"action": "status"}, job, {"usb1": usb})
            self.assertEqual(status["pro2"]["mode"], "preview")
            self.assertEqual(status["pro2"]["mapping"], new)
            self.assertNotEqual(status["mapping"], new)
