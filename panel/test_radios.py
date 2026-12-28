"""Simulate hardware changes without reading host state or opening HCI sockets."""

import os
import struct
import subprocess as sp
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import admin
import input_test
import native
import radios
import router
from pairing import candidates
from test_panel import DS, NS, OTHER, SETTINGS

PI = ":".join(["A1"] * 6)
BT1 = ":".join(["B1"] * 6)
BT2 = ":".join(["B2"] * 6)
FOUND = {"hci0": PI, "hci1": BT1, "hci2": BT2}


class Radios(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.dict(os.environ, PAD_RADIO=PI))
        stack.enter_context(
            patch.multiple(radios, ETC=root, KEYS=root, BLUEZ=root, SYS=root, RUN=root)
        )
        self.run = Mock(return_value="")
        for mod in (admin, router):
            stack.enter_context(patch.multiple(mod, ETC=root, command=self.run))
        stack.enter_context(
            patch.multiple(admin, sessions={}, inventory=Mock(return_value=FOUND))
        )
        for mod in (radios, native, input_test):
            stack.enter_context(patch.object(mod, "command", self.run))
        for hci in ("hci1", "hci2", "hci4"):
            parent = root / hci
            (parent / "device").mkdir(parents=True)
            (parent / "idVendor").write_text("0b05\n")
            (parent / "idProduct").write_text("190e\n")
        self.pi = radios.profiles(FOUND)["pi"]
        self.pi.env.touch()
        self.pi.update(
            {
                **SETTINGS,
                "REPORT_INTERVAL_US": 15000,
                "GAMEPAD_MAC": DS,
                "SWITCH_MAC": NS,
                "SWITCH_PRIORITY": 1,
            }
        )
        self.bond(self.pi, DS)
        with patch("builtins.print"):
            radios.enroll(FOUND)
        self.all = radios.profiles(FOUND)
        self.first = self.all["usb1"]
        self.second = self.all["usb2"]

    def bond(self, radio, pad):
        directory = radio.bluez / pad
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "info").write_text(
            "[DeviceID]\nVendor=1356\nProduct=3302\n[LinkKey]\nKey="
            + "AB" * 16
            + "\nType=4\nPINLength=0\n"
        )
        radio.console_key(NS).touch()
        radio.update({"GAMEPAD_MAC": pad, "SWITCH_MAC": NS})

    def test_controller_only_actions(self):
        radio = self.first
        jobs = admin.Jobs(radio)
        self.run.side_effect = lambda *args, **kw: (
            "BD Address: " + BT1 if args[0] == "hciconfig" else ""
        )
        with (
            patch.multiple(input_test, HELPER=self.pi.env, command=self.run),
            patch.object(admin.pro2, "LIBRARY", self.pi.env),
        ):
            with self.assertRaises(ValueError):
                input_test.control(radio, "testStart")
            self.bond(radio, DS)
            with self.assertRaises(ValueError):
                input_test.control(radio, "testStart")
            radio.update({"SWITCH_MAC": "", "DS_RUMBLE": 75})
            self.second.update({"GAMEPAD_MAC": DS})
            with self.assertRaises(ValueError):
                input_test.control(radio, "testStart")
            self.second.update({"GAMEPAD_MAC": ""})
            radio.pause.touch()
            with self.assertRaises(ValueError):
                input_test.control(radio, "testStart")
            radio.pause.unlink()
            with self.assertRaises(ValueError):
                admin.dispatch({"action": "testStart", "args": "x"}, jobs, self.all)
            admin.dispatch({"action": "testStart"}, jobs, self.all)
            unit = "switch-pad-input@usb1.service"
            self.run.assert_called_with("systemctl", "start", unit, timeout=7)
            path = input_test.directory(radio.slot)
            path.mkdir()
            (path / "ready").touch()
            input_test.launch("wait", "usb1")
            with self.assertRaises(ValueError):
                input_test.control(radio, "testPulse")
            with patch.object(radios.Radio, "links", return_value={DS: 7}):
                jobs.meter.snapshot = Mock(return_value={})
                data = admin.dispatch({"action": "status"}, jobs, self.all)
                jobs.meter.snapshot.assert_called_once_with(7)
                self.assertFalse(data["active"])
                self.assertTrue(data["pro2"]["testRunning"])
                self.assertFalse(data["radios"]["usb2"]["testing"])
                admin.dispatch({"action": "testPulse"}, jobs, self.all)
                self.run.assert_called_with("systemctl", "reload", unit)
                radio.update({"DS_RUMBLE": 0})
                with self.assertRaises(ValueError):
                    input_test.control(radio, "testPulse")
            admin.dispatch({"action": "testStop"}, jobs, self.all)
            self.run.assert_called_with("systemctl", "stop", unit)
            with self.assertRaises(ValueError):
                input_test.launch("run", "../pi")

    def test_input_service_restores_only_owned_adapter(self):
        self.bond(self.first, DS)
        self.first.update({"SWITCH_MAC": ""})
        self.run.side_effect = lambda *args, **kw: (
            "BD Address: " + BT1 if args[0] == "hciconfig" else ""
        )
        props = Mock()
        dbus = Mock()
        dbus.Interface.return_value = props
        fields = dict(
            Address=BT1,
            Powered=True,
            Pairable=False,
            Discoverable=False,
            Discovering=False,
        )
        props.GetAll.return_value = fields
        with (
            patch.multiple(input_test, inventory=Mock(return_value=FOUND)),
            patch.dict("sys.modules", dbus=dbus),
            patch.object(os, "execve") as run,
        ):
            path = input_test.directory("usb1")
            path.mkdir()
            with self.assertRaises(ValueError):
                input_test.launch("run", "usb1")
            props.Set.assert_not_called()
            fields["Powered"] = False
            input_test.launch("run", "usb1")
            props.Set.assert_called_once_with(
                input_test.ADAPTER, "Powered", True, timeout=3
            )
            args = run.call_args.args
            self.assertEqual(args[1][1:], ["hci1", BT1, DS])
            self.assertEqual(args[2]["RELAY_SLOT"], "usb1")
            self.assertNotIn("PAD_RADIO", args[2])
            fields.update(Address=BT2, Powered=True)
            with self.assertRaises(ValueError):
                input_test.launch("restore", "usb1")
            fields.update(Address=BT1)
            input_test.launch("restore", "usb1")
            input_test.launch("restore", "usb1")
            self.assertEqual(props.Set.call_count, 2)
            props.Set.assert_called_with(
                input_test.ADAPTER, "Powered", False, timeout=3
            )
            self.assertFalse((path / "restore").exists())

    def test_blocked_radio_and_legacy_index(self):
        self.bond(self.first, DS)
        path = self.root / "hci1" / "rfkill7"
        path.mkdir()
        (path / "soft").write_text("1")
        (path / "hard").write_text("0")
        self.assertTrue(self.first.blocked())
        self.assertFalse(self.first.ready())
        (path / "soft").write_text("0")
        self.assertTrue(self.first.ready())
        self.pi.update({"ADAPTER": "hci0"})
        with patch.object(radios, "inventory", return_value={"hci3": PI}):
            self.assertEqual(radios.launch("fixed", "pi"), 1)

    def test_inventory(self):
        dbus = Mock()
        dbus.Interface.return_value.GetManagedObjects.return_value = {
            "/org/bluez/hci4": {"org.bluez.Adapter1": {"Address": BT1}},
            "/org/bluez/hci4/dev_x": {"org.bluez.Device1": {"Address": DS}},
            "/org/bluez/hci2": {"org.bluez.Adapter1": {"Address": "x"}},
        }
        with patch.dict("sys.modules", {"dbus": dbus}):
            self.assertEqual(radios.inventory(), {"hci4": BT1})
        dbus.SystemBus.return_value.close.assert_called_once()
        self.assertFalse(radios.bt500("hci0"))

    def test_stable_slots_and_no_bond_copy(self):
        initial = self.pi.env.read_bytes()
        self.assertFalse(self.first.ready())
        self.assertEqual(self.first.config()["SWITCH_PRIORITY"], "0")
        self.assertEqual(self.first.config()["GAMEPAD_MAC"], "")
        self.assertEqual(self.second.config()["SWITCH_MAC"], "")
        self.assertNotEqual(self.first.metrics, self.second.metrics)
        self.assertNotEqual(self.first.unit, self.second.unit)
        self.assertNotEqual(self.first.console_key(NS), self.second.console_key(NS))
        self.assertEqual(self.first.env.stat().st_mode & 0o777, 0o600)
        self.bond(self.first, DS)
        swapped = {"hci3": PI, "hci4": BT1, "hci1": BT2}
        radios.enroll(swapped)
        new = radios.profiles(swapped)
        self.assertEqual(new["pi"].hci, "hci3")
        self.assertEqual(new["usb2"].hci, "hci1")
        self.assertEqual(new["usb1"].hci, "hci4")
        self.assertTrue(new["usb1"].ready())
        self.assertEqual(self.pi.env.read_bytes(), initial)
        self.assertFalse(radios.profiles({"hci0": BT1})["usb1"].hci)
        self.assertIsNone(radios.profiles(dict(FOUND, hci4=BT1))["usb1"].hci)
        (self.second.directory / "radio").write_text(BT1)
        with self.assertRaises(ValueError):
            radios.profiles(FOUND)

    def test_reconnect_arguments_and_listener_guard(self):
        self.bond(self.first, DS)
        self.run.return_value = "BD Address: " + BT1
        with (
            patch.object(radios, "inventory", return_value=FOUND),
            patch.object(radios.os, "execve") as launch,
        ):
            self.assertEqual(radios.launch("check", "usb2"), 1)
            self.assertEqual(radios.launch("check", "usb1"), 0)
            radios.launch("run", "usb1")
            args = launch.call_args.args[1]
            self.assertEqual(args[1], "hci1")
            self.assertEqual(args[args.index("--source-gamepad") + 1], DS)
            self.assertEqual(args[args.index("--reconnect") + 1], NS)
            self.assertEqual(launch.call_args.args[2]["RELAY_ADDRESS"], BT1)
            self.assertEqual(launch.call_args.args[2]["SWITCH_PRIORITY"], "0")
            with (
                patch.object(radios.Radio, "metrics", self.root),
                patch.object(radios.time, "sleep"),
            ):
                self.assertEqual(radios.launch("wait", "usb1"), 1)
                (self.root / "ready").touch()
                self.assertEqual(radios.launch("wait", "usb1"), 0)

    def test_onboard_switch_and_back(self):
        self.bond(self.first, DS)
        self.bond(self.second, OTHER)
        files = [r.env for r in self.all.values()]
        before = [f.read_bytes() for f in files]
        active = {self.first.unit, self.second.unit}
        self.pi.pause.touch()

        def system(cmd, action, unit=None, *args, **kwargs):
            if cmd == "hciconfig":
                return "BD Address: " + PI
            if cmd == "hcitool":
                return ""
            if action == "stop":
                self.assertIn(self.pi.unit, active)
                active.discard(unit)
            if action == "start":
                active.add(unit)
            return "active" if unit in active else "inactive"

        self.run.side_effect = system
        with patch.object(router, "inventory", return_value=FOUND):
            jobs, radios_by_slot = admin.session("usb1")
            with self.assertRaises(ValueError):
                admin.dispatch(
                    {"action": "onboard", "unit": "other"}, jobs, radios_by_slot
                )
            admin.dispatch({"action": "onboard"}, jobs, radios_by_slot)
            jobs.thread.join(2)
            self.assertFalse(jobs.info["error"])
            self.assertEqual(active, {self.pi.unit})
            self.assertFalse(self.pi.pause.exists())
            self.assertEqual(
                admin.dispatch({"action": "status"}, jobs, radios_by_slot)["route"],
                "onboard",
            )
            with patch.object(radios, "inventory", return_value=FOUND):
                self.assertEqual(radios.launch("check", "usb1"), 1)
            router.reconcile(self.all)
            self.assertEqual(active, {self.pi.unit})
            router.choose_route("automatic")
            self.assertEqual(active, {self.first.unit, self.second.unit})
            self.assertFalse(radios.onboard_only())
        self.assertEqual(before, [f.read_bytes() for f in files])

    def test_native_views_are_independent(self):
        self.bond(self.pi, OTHER)
        native.marker().touch()
        native.state("usb2").parent.mkdir()
        native.state("usb2").touch()
        jobs, registered = admin.session("pi")
        jobs.meter.snapshot = Mock(
            return_value=dict(gaps=[2.5], battery=65, charging=True)
        )
        jobs.other.snapshot = Mock(
            return_value=dict(gaps=[4], battery=95, charging=False)
        )
        with (
            patch.object(native, "active", return_value=True),
            patch.object(radios.Radio, "links", return_value={DS: 11, OTHER: 12}),
        ):
            state = admin.dispatch({"action": "status"}, jobs, registered)
        self.assertEqual(self.pi.config()["GAMEPAD_MAC"], OTHER)
        jobs.meter.snapshot.assert_called_once_with(12)
        jobs.other.snapshot.assert_called_once_with(11)
        self.assertEqual([p["battery"] for p in state["players"]], [65, 95])
        self.assertEqual(state["consoleLinks"], {"usb1": False, "usb2": True})
        self.assertIsNone(state["buttonDelays"])
        with (
            patch.object(native, "active", return_value=True),
            patch.object(radios.Radio, "links", return_value={DS: 11}),
        ):
            state = admin.dispatch({"action": "status"}, jobs, registered)
        self.assertEqual([p["connected"] for p in state["players"]], [False, True])
        self.assertEqual(state["battery"], 95)
        native.marker().unlink()
        state = admin.dispatch({"action": "status"}, jobs, registered)
        self.assertNotIn("players", state)
        jobs.other.snapshot.assert_called_with(None)

    def test_native_layout_follows_pad_not_slot(self):
        self.bond(self.pi, OTHER)
        native.marker().touch()
        jobs, registered = admin.session("pi")
        jobs.meter.snapshot = jobs.other.snapshot = Mock(
            return_value=dict(gaps=[], battery=None, charging=False)
        )
        classic = self.pi.env.read_bytes()
        shared = admin.pro2.DEFAULT.copy()
        shared[10] = 30
        admin.pro2.save(self.pi, {"mapping": shared, "base": admin.pro2.DEFAULT})
        layout = shared.copy()
        layout[10] = 29
        req = dict(action="pro2Map", mapping=layout, base=shared)

        def dispatch(**payload):
            return admin.dispatch(payload, jobs, registered)

        with (
            patch.object(admin.pro2, "LIBRARY", self.pi.env),
            patch.object(native, "active", return_value=True),
            patch.object(radios.Radio, "links", return_value={DS: 11, OTHER: 12}),
        ):
            for mac in (NS, None, "../bridge.env", False):
                with self.assertRaises(ValueError):
                    dispatch(**req, mac=mac)
            with self.assertRaises(ValueError):
                dispatch(**req)
            self.assertEqual(dispatch(**req, mac=DS)["mapping"], layout)
            self.assertIn("error", dispatch(**req, mac=DS))
            self.assertEqual(self.pi.env.read_bytes(), classic)
            ack = native.state("usb1").with_name("profile")
            ack.parent.mkdir()
            ack.write_bytes(DS.encode() + bytes(layout))
            trigger = ack.with_name("trigger")
            trigger.write_bytes(DS.encode() + bytes([3]))
            native.state("usb1").touch()
            ack.with_name("buttons").write_bytes(
                struct.pack("=65I", 4, 1500, 2050, *([0] * 62))
            )
            status = dispatch(action="status")
            self.assertEqual(
                [p["buttonDelays"] for p in status["players"]], [None, [1500, 2050]]
            )
            native.state("usb1").unlink()
            self.assertEqual([p["consoleUp"] for p in status["players"]], [False, True])
            self.assertEqual([p["profile"] for p in status["players"]], [None, 3])
            for record in (b"", DS.encode() + bytes([4]), OTHER.encode() + bytes([2])):
                trigger.write_bytes(record)
                disconnected = dispatch(action="status")["players"][1]
                self.assertIsNone(disconnected["buttonDelays"])
                self.assertIsNone(disconnected["profile"])
                self.assertFalse(disconnected["consoleUp"])
            native.state("usb1").touch()
            self.assertEqual(
                [p["mapping"] for p in status["players"]], [shared, layout]
            )
            self.assertEqual([p["applied"] for p in status["players"]], [False, True])
            self.assertEqual(jobs.meter.preview.options[0], shared)
            self.assertEqual(jobs.other.preview.options[0], layout)
            self.pi.update({"GAMEPAD_MAC": DS})
            self.assertEqual(dispatch(action="status")["players"][0]["mapping"], layout)
            dispatch(action="pro2Map", base=layout, mapping=admin.pro2.DEFAULT, mac=DS)
            status = dispatch(action="status")
            self.assertFalse(status["players"][0]["applied"])
            self.assertTrue(status["players"][0]["consoleUp"])
            self.assertEqual(status["players"][0]["mapping"], admin.pro2.DEFAULT)
            self.assertEqual(status["players"][1]["mapping"], shared)
            self.assertEqual(admin.pro2.mapping(self.pi), shared)
            native.marker().unlink()
            with self.assertRaises(ValueError):
                dispatch(**req, mac=DS)

    def test_native_route_and_back(self):
        self.bond(self.first, DS)
        active = {self.pi.unit, self.first.unit}

        def system(cmd, action, unit=None, *args, **kwargs):
            if action == "stop":
                active.discard(unit)
            if action == "start":
                active.add(unit)
            return "active" if unit in active else "inactive"

        self.run.side_effect = system
        with (
            patch.object(router, "inventory", return_value=FOUND),
            patch.object(native, "command", self.run),
            patch.object(native.os, "access", return_value=True),
        ):
            router.choose_route("native")
            self.assertEqual(active, {native.unit("usb1")})
            self.assertTrue(radios.native_route())
            with patch.object(radios, "inventory", return_value=FOUND):
                self.assertEqual(radios.launch("check", "pi"), 1)
            jobs, radios_by_slot = admin.session("usb1")
            status = admin.dispatch({"action": "status"}, jobs, radios_by_slot)
            self.assertEqual(status["route"], "native")
            router.reconcile(self.all, lost={"hci1"})
            self.assertEqual(active, {native.unit("usb1")})
            jobs, radios_by_slot = admin.session("pi")
            status = admin.dispatch({"action": "status"}, jobs, radios_by_slot)
            self.assertTrue(status["active"])
            self.assertFalse(status["consoleUp"])
            native.state("usb1").parent.mkdir()
            native.state("usb1").touch()
            status = admin.dispatch({"action": "status"}, jobs, radios_by_slot)
            self.assertTrue(status["consoleUp"])
            self.bond(self.pi, OTHER)
            self.assertCountEqual(native.pads(self.pi), [DS, OTHER])
            router.reconcile(self.all)
            self.assertEqual(active, {native.unit("usb1"), native.unit("usb2")})
            with (
                patch.multiple(input_test, HELPER=self.pi.env, command=self.run),
                patch.object(radios.Radio, "check"),
                patch.object(radios.Radio, "links", return_value={DS: 1}),
            ):
                with self.assertRaises(ValueError):
                    input_test.control(self.pi, "testStart")
                native.state("usb1").unlink()
                input_test.control(self.pi, "testStart")
            self.assertEqual(active, {"switch-pad-input@pi.service"})
            active.clear()
            router.reconcile(self.all)
            self.assertEqual(active, {native.unit("usb1"), native.unit("usb2")})
            (self.root / "switch-pad-input-pi").mkdir()
            (self.root / "switch-pad-input-pi" / "ready").touch()
            router.reconcile(self.all)
            self.assertEqual(active, set())
            (self.root / "switch-pad-input-pi" / "ready").unlink()
            router.choose_route("automatic")
            self.assertFalse(native.active())
            self.assertFalse(radios.native_route())

    def test_native_pause_survives_reload_hotplug_and_resume(self):
        self.bond(self.pi, OTHER)
        active = set()

        def system(cmd, action, unit=None, *args, **kwargs):
            if action == "start":
                active.add(unit)
            if action == "stop":
                active.discard(unit)
            return "active" if unit in active else "inactive"

        self.run.side_effect = system
        native.marker().touch()
        jobs = admin.Jobs(self.pi)
        with patch.object(radios.Radio, "check"):
            router.reconcile(self.all)
            self.assertEqual(active, {native.unit("usb1"), native.unit("usb2")})
            jobs.execute("pause", None)
            router.reconcile(self.all)
            router.reconcile(self.all, lost={"hci1"})
            self.assertTrue(self.pi.pause.exists())
            self.assertFalse(active)
            jobs.execute("resume", None)
            router.reconcile(self.all)
            self.assertEqual(active, {native.unit("usb1"), native.unit("usb2")})
            with patch.object(native, "pads", return_value=[]):
                router.reconcile(self.all)
                self.assertFalse(active)

    def test_native_route_needs_backend_and_pad(self):
        with patch.object(router, "inventory", return_value=FOUND):
            with (
                patch.object(native.os, "access", return_value=False),
                self.assertRaises(ValueError),
            ):
                router.choose_route("native")
            with (
                patch.object(native, "pads", return_value=[]),
                patch.object(native.os, "access", return_value=True),
                self.assertRaises(RuntimeError),
            ):
                router.choose_route("native")
        self.assertFalse(radios.native_route())

    def test_onboard_failure_keeps_usb(self):
        self.pi.pause.touch()
        with (
            patch.object(router, "inventory", return_value=FOUND),
            patch.object(radios.Radio, "check"),
            patch.object(router, "stop") as stop,
            patch.object(router, "start"),
            self.assertRaises(RuntimeError),
        ):
            router.choose_route("onboard")
        self.assertTrue(self.pi.pause.exists())
        self.assertFalse(radios.onboard_only())
        stop.assert_not_called()

    def test_native_test_closes_restored_pairing_window(self):
        props = Mock()
        defaults = dict(
            Address=PI,
            Powered=False,
            Pairable=True,
            Discoverable=True,
            Discovering=False,
        )
        private = dict(defaults, Pairable=False, Discoverable=False)
        props.GetAll.side_effect = [defaults, private, dict(private, Powered=True)]
        with (
            patch.object(radios.Radio, "check"),
        ):
            path = input_test.directory("pi")
            path.mkdir()
            input_test.power(self.pi, props, False)
            self.assertEqual(
                [call.args[1:] for call in props.Set.call_args_list],
                [("Discoverable", False), ("Pairable", False), ("Powered", True)],
            )
            input_test.power(self.pi, props, True)
            props.Set.assert_called_with(
                input_test.ADAPTER, "Powered", False, timeout=3
            )
            self.assertFalse((path / "restore").exists())
            props.GetAll.side_effect = [defaults, defaults]
            with self.assertRaises(ValueError):
                input_test.power(self.pi, props, False)
            self.assertFalse((path / "restore").exists())
            props.GetAll.side_effect = [dict(private, Powered=True)] * 2
            with patch.object(radios.Radio, "links", return_value={}):
                input_test.power(self.pi, props, False)
            self.assertFalse((path / "restore").exists())

    def test_native_test_handoff(self):
        with (
            patch.multiple(input_test, HELPER=self.pi.env, command=self.run),
            patch.object(radios.Radio, "check"),
            patch.object(radios.Radio, "active", return_value=True) as active,
            patch.object(radios.Radio, "links", return_value={DS: 1}) as links,
        ):
            with self.assertRaises(ValueError):
                input_test.control(self.pi, "testStart")
            self.run.assert_not_called()
            links.return_value = {}
            input_test.control(self.pi, "testStart")
            self.run.assert_any_call("systemctl", "stop", self.pi.unit)
            self.run.assert_called_with(
                "systemctl", "start", "switch-pad-input@pi.service", timeout=7
            )
            active.return_value = False
            path = input_test.directory("pi")
            path.mkdir()
            (path / "ready").touch()
            self.assertEqual(input_test.eligible(self.pi), DS)
            with patch.object(router, "start") as start:
                router.reconcile(self.all)
                start.assert_not_called()
                (path / "ready").unlink()
                router.reconcile(self.all)
                start.assert_called_once_with(self.pi)
            active.return_value = True
            self.run.side_effect = [None, None, sp.CalledProcessError(1, "start"), None]
            with self.assertRaises(sp.CalledProcessError):
                input_test.control(self.pi, "testStart")
            self.run.assert_called_with(
                "systemctl", "--no-block", "reload", "switch-pad-router.service"
            )

    def test_route_lifecycle(self):
        active = {self.pi.unit}

        def system(cmd, action, unit, *args, **kwargs):
            if cmd == "hcitool":
                return ""
            if action == "stop":
                active.discard(unit)
            if action == "start":
                active.add(unit)
            return "active" if unit in active else "inactive"

        self.run.side_effect = system
        router.reconcile(self.all)
        self.assertEqual(active, {self.pi.unit})
        self.bond(self.first, DS)
        with patch.object(radios.Radio, "links", return_value={DS: 7}):
            router.reconcile(self.all)
            self.assertIn(self.pi.unit, active)
        router.reconcile(self.all)
        self.assertEqual(active, {self.first.unit})
        self.bond(self.second, OTHER)
        router.reconcile(self.all)
        self.assertEqual(active, {self.first.unit, self.second.unit})
        router.reconcile(radios.profiles({"hci0": PI, "hci2": BT2}), {"hci1"})
        self.assertEqual(active, {self.second.unit})
        router.reconcile(radios.profiles({"hci0": PI}))
        self.assertEqual(active, {self.pi.unit})
        self.pi.pause.touch()
        active.clear()
        router.reconcile(radios.profiles({"hci0": PI}))
        self.assertFalse(active)
        router.reconcile(self.all, {"hci2"})
        self.assertEqual(active, {self.first.unit, self.second.unit})
        self.bond(self.second, DS)
        router.reconcile(self.all)
        self.assertEqual(active, {self.first.unit})

    def test_failed_listener_preserves_native(self):
        self.bond(self.first, DS)
        with (
            patch.object(
                router, "start", side_effect=sp.CalledProcessError(1, "start")
            ) as start,
            patch.object(router, "stop") as stop,
            patch.object(radios.Radio, "active", lambda r: r.slot == "pi"),
        ):
            router.reconcile(self.all)
            start.assert_called_once_with(self.first)
            stop.assert_not_called()

    def test_session_isolation(self):
        first, inventory = admin.session("usb1")
        second, _ = admin.session("usb2")
        self.assertEqual(first.meter.index, 1)
        self.assertEqual(second.meter.index, 2)
        admin.dispatch({"action": "rumble", "value": 33}, first, inventory)
        self.assertEqual(self.first.config()["DS_RUMBLE"], "33")
        self.assertNotEqual(self.second.config()["DS_RUMBLE"], "33")
        self.assertIs(admin.session("usb1")[0], first)
        with self.assertRaises(ValueError):
            admin.session("../pi")
        self.bond(self.second, OTHER)
        self.assertIn(OTHER, self.first.reserved())
        with (
            patch.object(first, "busy", return_value=True),
            self.assertRaises(ValueError),
        ):
            admin.dispatch({"action": "scan"}, second, inventory)
        admin.inventory.return_value = {"hci0": PI}
        offline, inventory = admin.session("usb1")
        self.assertIsNot(offline, first)
        self.assertFalse(
            admin.dispatch({"action": "status"}, offline, inventory)["radios"]["usb1"][
                "present"
            ]
        )
        with self.assertRaises(ValueError):
            admin.dispatch({"action": "resume"}, offline, inventory)
        with router.locked():
            second.worker("pause", None)
        self.assertTrue(second.info["error"])
        self.assertFalse(self.second.pause.exists())

    def test_scoped_pairing_and_pause(self):
        path = "/org/bluez/hci2/dev_" + DS.replace(":", "_")
        devices = {
            path: {
                "org.bluez.Device1": {
                    "Address": DS,
                    "Paired": False,
                    "RSSI": -55,
                    "Name": "Wireless Controller",
                }
            }
        }
        self.assertEqual(candidates(devices, "hci2"), {DS: path})
        self.assertEqual(candidates(devices, "hci1"), {})
        jobs, _ = admin.session("usb2")
        self.run.return_value = "BD Address: " + BT2
        jobs.worker("pause", None)
        self.assertTrue(self.second.pause.exists())
        self.assertFalse(self.pi.pause.exists())
        self.run.assert_called_with(
            "systemctl", "--no-block", "reload", "switch-pad-router.service"
        )
        dbus = Mock(Boolean=bool, DBusException=LookupError)
        dbus.Interface.return_value.Get.return_value = True
        with patch.dict("sys.modules", {"dbus": dbus}):
            jobs.cancel.set()
            jobs.worker("scan", None)
        self.assertFalse(jobs.info["error"])
        self.assertEqual(dbus.Interface.return_value.Set.call_count, 2)
        dbus.SystemBus.return_value.get_object.assert_any_call(
            "org.bluez", "/org/bluez/hci2"
        )

    def test_watch_signals(self):
        bus = Mock()
        glib = Mock()
        receivers = {}

        def register(callback, name, *args, **kw):
            receivers[name] = callback

        bus.add_signal_receiver.side_effect = register
        glib.timeout_add.side_effect = lambda delay, cb: cb()
        with (
            patch.dict(
                "sys.modules",
                {
                    "dbus": Mock(SystemBus=lambda: bus),
                    "dbus.mainloop.glib": Mock(),
                    "gi.repository": Mock(GLib=glib),
                },
            ),
            patch.object(router, "inventory", return_value=FOUND),
            patch.object(router, "reconcile") as route,
        ):
            router.watch()
            route.assert_called_once()
            receivers["InterfacesRemoved"]("/org/bluez/hci1", ["org.bluez.Adapter1"])
            receivers["InterfacesAdded"]("/org/bluez/hci2", {"org.bluez.Adapter1": {}})
            receivers["PropertiesChanged"](
                "org.bluez.Device1", {"Connected": False}, []
            )
            receivers["PropertiesChanged"]("org.bluez.Device1", {"RSSI": 1}, [])
            glib.unix_signal_add.call_args.args[-1]()
            self.assertEqual(route.call_count, 5)
