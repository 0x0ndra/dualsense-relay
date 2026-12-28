"""Reconcile services on BlueZ hotplug events. Never scan or initiate pairing."""

import fcntl
import signal
import subprocess as sp
from contextlib import contextmanager, suppress

import native
from input_test import running
from radios import ETC, USB, command, inventory, onboard_only, profiles


@contextmanager
def locked():
    with (ETC / "routing.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def stop(radio):
    command("systemctl", "stop", radio.unit, timeout=20)


def start(radio):
    command("systemctl", "start", radio.unit, timeout=20)


def activate_onboard(pi):
    if pi.ready() and not pi.active() and not running(pi):
        start(pi)


def choose_route(mode):
    """Called under the routing lock. Only commit the override after Pi startup."""
    radios = profiles(inventory())
    marker = ETC / "onboard-only"
    pi = radios["pi"]
    if mode == "native":
        if not native.available() or not pi.hci or running(pi):
            raise ValueError()
        if not native.pads(pi):
            raise RuntimeError("Pair a DualSense with the Pi Bluetooth first.")
        marker.unlink(missing_ok=True)
        native.marker().touch(mode=0o600)
        reconcile(radios)
        return
    native.marker().unlink(missing_ok=True)
    native.stop()
    if mode == "onboard":
        if not pi.hci or running(pi):
            raise ValueError()
        pi.check()
        paused = pi.pause.is_file()
        try:
            pi.pause.unlink(missing_ok=True)
            activate_onboard(pi)
            if not pi.ready() or not pi.active():
                raise RuntimeError("The bridge failed to start. Try enabling it again.")
            marker.touch(mode=0o600)
        except Exception:
            if paused:
                pi.pause.touch()
            raise
    elif mode == "automatic":
        marker.unlink(missing_ok=True)
    else:
        raise ValueError()
    reconcile(radios)


def reconcile(radios, lost=(), previous=None):
    if native.marker().is_file():
        # The backends own the BT500 adapters, so BlueZ no longer lists them.
        for radio in radios.values():
            if radio.active():
                stop(radio)
        if running(radios["pi"]):
            native.stop()  # The controller test needs the Pi radio.
            return
        with suppress(sp.CalledProcessError):
            native.sync(radios["pi"])
        return
    if onboard_only():
        activate_onboard(radios["pi"])
        for slot in USB:
            if slot in radios:
                stop(radios[slot])
        return

    # Start USB first. Keep native available if neither listener came up.
    # A running game on the Pi can finish before handing over to USB.
    sources = set()
    for slot in USB:
        if slot not in radios:
            continue
        radio = radios[slot]
        old = previous.get(slot) if previous else None
        if (
            not radio.hci
            or radio.blocked()
            or radio.hci in lost
            or (old and old.hci and old.hci != radio.hci)
        ):
            stop(radio)
        if not radio.ready():
            continue
        pad = radio.config()["GAMEPAD_MAC"]
        if pad in sources:
            stop(radio)
            continue
        if not radio.active():
            with suppress(sp.CalledProcessError):
                start(radio)
        if radio.active():
            sources.add(pad)
    pi = radios["pi"]
    if not pi.hci:
        return
    if sources:
        if pi.active() and not pi.links(strict=True):
            stop(pi)
    else:
        activate_onboard(pi)


def watch():
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    previous = {}
    lost = set()
    pending = False

    def apply():
        nonlocal pending
        try:
            with locked():
                current = profiles(inventory())
                reconcile(current, lost, previous)
                previous.update(current)
        except BlockingIOError:
            return True  # Panel is pairing. Re-evaluate after it releases the lock.
        except (dbus.DBusException, OSError, sp.SubprocessError) as err:
            print("Route unavailable", type(err).__name__, flush=True)
            GLib.timeout_add_seconds(8, schedule)
        lost.clear()
        pending = False
        return False

    def schedule(*args):
        nonlocal pending
        if not pending:
            pending = True
            GLib.timeout_add(800, apply)
        return False

    def changed(path, interfaces, removed=False):
        if "org.bluez.Adapter1" in interfaces:
            if removed:
                lost.add(str(path).split("/")[-1])
            schedule()

    def properties(interface, values, invalidated):
        if interface == "org.bluez.Adapter1" and "Powered" in values:
            schedule()
        if (
            interface == "org.bluez.Device1"
            and "Connected" in values
            and not values["Connected"]
        ):
            schedule()

    for name, callback in (
        ("InterfacesAdded", changed),
        ("InterfacesRemoved", lambda path, interfaces: changed(path, interfaces, True)),
    ):
        bus.add_signal_receiver(
            callback, name, "org.freedesktop.DBus.ObjectManager", bus_name="org.bluez"
        )
    bus.add_signal_receiver(
        properties,
        "PropertiesChanged",
        "org.freedesktop.DBus.Properties",
        bus_name="org.bluez",
    )

    def reload_routes():
        schedule()
        return True

    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, reload_routes)
    schedule()
    GLib.MainLoop().run()


if __name__ == "__main__":
    watch()
