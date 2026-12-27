"""On the Pi run dbus-run-session -- python3 -B panel/check_agent.py."""

import os
import subprocess
import sys
import time

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

TARGET = "/org/bluez/hci0/dev_01_02_03_04_05_06"


class Manager(dbus.service.Object):
    @dbus.service.method(
        "org.bluez.AgentManager1",
        in_signature="os",
        out_signature="",
        sender_keyword="sender",
    )
    def RegisterAgent(self, path, mode, sender):
        assert mode == "NoInputNoOutput"
        self.owner = sender
        self.path = path


class Device(dbus.service.Object):
    @dbus.service.method(
        "org.bluez.Device1", in_signature="", out_signature="", sender_keyword="sender"
    )
    def Pair(self, sender):
        assert sender == manager.owner
        agent = dbus.Interface(
            bus.get_object(sender, manager.path, introspect=False), "org.bluez.Agent1"
        )
        try:
            agent.RequestAuthorization(dbus.ObjectPath("/unrelated"))
        except dbus.DBusException as error:
            assert error.get_dbus_name() == "org.bluez.Error.Rejected"
        else:
            raise AssertionError("Unexpected device accepted")
        agent.AuthorizeService(
            dbus.ObjectPath(TARGET), "00001124-0000-1000-8000-00805f9b34fb"
        )
        try:
            agent.AuthorizeService(dbus.ObjectPath(TARGET), "unrelated")
        except dbus.DBusException as error:
            assert error.get_dbus_name() == "org.bluez.Error.Rejected"
        else:
            raise AssertionError("Unexpected service accepted")
        agent.RequestAuthorization(dbus.ObjectPath(TARGET))
        agent.RequestConfirmation(dbus.ObjectPath(TARGET), dbus.UInt32(0))


if __name__ == "__main__":
    # This test uses a private session bus only. Never call Pair on the real BlueZ.
    assert os.environ["DBUS_SESSION_BUS_ADDRESS"].startswith("unix:path=/tmp/")
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = os.environ["DBUS_SESSION_BUS_ADDRESS"]
    bus = dbus.SessionBus(private=True, mainloop=DBusGMainLoop())
    if "--fake" in sys.argv:
        manager = Manager(bus, "/org/bluez")
        device = Device(bus, TARGET)
        name = dbus.service.BusName("org.bluez", bus=bus, do_not_queue=True)
        GLib.MainLoop().run()
    else:
        import pair_agent

        with subprocess.Popen([sys.executable, "-B", __file__, "--fake"]) as fake:
            try:
                for _ in range(50):
                    if bus.name_has_owner("org.bluez"):
                        break
                    time.sleep(0.05)
                assert fake.poll() is None
                pair_agent.pair(TARGET)
                print("Scoped pairing agent passed")
            finally:
                fake.terminate()
