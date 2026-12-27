"""Deployment invariants. Also run systemd-analyze verify on the target host."""

import configparser
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def unit(directory, name, section):
    parser = configparser.ConfigParser(interpolation=None)
    with (ROOT / directory / ("switch-pad" + name)).open() as stream:
        parser.read_file(stream)
    return parser[section]


class Services(unittest.TestCase):
    def test_isolation(self):
        for directory, suffix, bluetooth in (
            ("panel", "-admin", True),
            ("panel", "-web", False),
            ("deploy", "", True),
            ("deploy", "-bluez", False),
        ):
            with self.subTest(service=suffix):
                settings = unit(directory, suffix + ".service", "Service")
                families = {"AF_UNIX"}
                if bluetooth:
                    families.add("AF_BLUETOOTH")
                self.assertEqual(
                    set(settings["RestrictAddressFamilies"].split()), families
                )
                self.assertEqual(settings["IPAddressDeny"], "any")
                self.assertEqual(settings["ProtectSystem"], "strict")
                self.assertEqual(settings["LimitCORE"], "0")
                self.assertEqual(settings["SystemCallFilter"], "@system-service")
                for name in (
                    "NoNewPrivileges",
                    "PrivateDevices",
                    "PrivateTmp",
                    "ProtectHome",
                    "ProtectKernelModules",
                    "MemoryDenyWriteExecute",
                ):
                    self.assertTrue(settings.getboolean(name))
                caps = set(settings["CapabilityBoundingSet"].split())
                self.assertEqual(
                    caps,
                    {"CAP_NET_ADMIN", "CAP_NET_RAW", "CAP_NET_BIND_SERVICE"}
                    if bluetooth
                    else set(),
                )

    def test_local_control_sockets(self):
        web = unit("panel", "-web.service", "Service")
        self.assertEqual(web["User"], "switch-pad-web")
        for role, user in (("web", "root"), ("admin", web["User"])):
            settings = unit("panel", f"-{role}.socket", "Socket")
            self.assertEqual(settings["ListenStream"], f"/run/switch-pad-{role}.sock")
            self.assertEqual(settings["SocketMode"], "0600")
            self.assertEqual(settings["SocketUser"], user)

    def test_standby_is_reconnect_only(self):
        command = unit("deploy", ".service", "Service")["ExecStart"]
        self.assertIn("--reconnect ${SWITCH_MAC}", command)
        self.assertIn("--source-gamepad ${GAMEPAD_MAC}", command)
        self.assertNotIn("--verbose", command)
