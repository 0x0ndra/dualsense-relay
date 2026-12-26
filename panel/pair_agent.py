"""One BlueZ client, one outgoing pairing. Never register as the default agent."""

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

AGENT = "org.bluez.Agent1"
PATH = "/org/switchpad/PairAgent"
HID = "00001124-0000-1000-8000-00805f9b34fb"


class Agent(dbus.service.Object):
    def __init__(self, bus, target):
        self.target = target
        super().__init__(bus, PATH)

    def verify(self, path):
        if str(path) != self.target:
            raise dbus.DBusException(
                "Unexpected device", name="org.bluez.Error.Rejected"
            )

    @dbus.service.method(AGENT, in_signature="o", out_signature="")
    def RequestAuthorization(self, path):
        self.verify(path)

    @dbus.service.method(AGENT, in_signature="ou", out_signature="")
    def RequestConfirmation(self, path, code):
        self.verify(path)

    @dbus.service.method(AGENT, in_signature="os", out_signature="")
    def AuthorizeService(self, path, uuid):
        self.verify(path)
        if str(uuid).lower() != HID:
            raise dbus.DBusException(
                "Unexpected service", name="org.bluez.Error.Rejected"
            )

    @dbus.service.method(AGENT, in_signature="", out_signature="")
    def Cancel(self):
        pass

    @dbus.service.method(AGENT, in_signature="", out_signature="")
    def Release(self):
        pass


def pair(target):
    bus = dbus.SystemBus(private=True, mainloop=DBusGMainLoop())
    try:
        _agent = Agent(bus, target)  # Keep the exported object alive until bus.close().
        manager = dbus.Interface(
            bus.get_object("org.bluez", "/org/bluez"), "org.bluez.AgentManager1"
        )
        manager.RegisterAgent(PATH, "NoInputNoOutput")
        device = dbus.Interface(
            bus.get_object("org.bluez", target), "org.bluez.Device1"
        )
        loop = GLib.MainLoop()
        errors = []

        def error(exc):
            errors.append(exc)
            loop.quit()

        device.Pair(reply_handler=loop.quit, error_handler=error, timeout=22)
        loop.run()
        if errors:
            raise errors[0]
    finally:
        bus.close()  # BlueZ unregisters all agents owned by the vanished client.
