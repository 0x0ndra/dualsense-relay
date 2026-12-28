"""One transient DualSense snapshot. Only the authenticated panel can subscribe."""

import json
import socket
import threading
import time

# Keep normal HTTP and privileged control requests serialized. Transfer only
# validated, read-only streams to bounded workers, never socketserver's whole loop.
_slots = threading.BoundedSemaphore(6)


def handoff(request, worker, *args):
    if not _slots.acquire(blocking=False):
        return False
    # The handler's shutdown_request cannot half-close the transferred fd.
    client = socket.socket(fileno=request.detach())

    def serve():
        try:
            with client:
                client.settimeout(2)
                worker(client, *args)
        except OSError:
            pass  # closed tab or disconnected peer
        finally:
            _slots.release()

    try:
        threading.Thread(target=serve, daemon=True).start()
    except RuntimeError:
        client.close()
        _slots.release()
    return True


def relay(client, rpc, allowed, slot="pi", preview=False, player=1):
    with socket.socket(socket.AF_UNIX) as upstream:
        upstream.settimeout(2)
        upstream.connect(rpc)
        upstream.sendall(
            json.dumps(
                {"action": "inputs", "slot": slot, "preview": preview, "player": player}
            ).encode()
            + b"\n"
        )
        client.sendall(
            b"HTTP/1.0 200 OK\r\nContent-Type: text/event-stream\r\n"
            b"Cache-Control: private, no-store, no-transform\r\n"
            b"X-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n"
        )
        check = 0
        while True:
            data = upstream.recv(4096)
            if not data:
                return
            now = time.monotonic()
            if now >= check:
                if not allowed():
                    return
                check = now + 0.5
            client.sendall(data)


def touch_zone(packet):
    # Same contact rules as ds_decode. Never send finger coordinates.
    a, b = packet[44:48], packet[48:52]
    if (a[0] ^ b[0]) & 128:
        p = b if a[0] & 128 else a
        x, y = p[1] | (p[2] & 15) << 8, (p[2] >> 4) | p[3] << 4
        if x < 1920 and y < 1080:
            return x // 640 - 1
    return 0


class Inputs:
    def __init__(self, preview=False):
        self.preview = preview
        self.options = None
        self.encoder = None
        self.condition = threading.Condition()
        self.viewers = 0
        self.reset()

    def configure(self, options):
        with self.condition:
            if self.options != options:
                self.options = options
                self.reset()

    def reset(self):
        with self.condition:
            self.encoder = None
            self.value = None
            self.zone = None
            self.stamp = 0
            self.condition.notify_all()

    def publish(self, packet, stamp=None):
        # Called by the panel's passive HCI meter, never by the bridge.
        if not self.viewers:
            return
        with self.condition:
            if not self.viewers:
                return
            if packet[21] & 2:
                if self.zone is None:
                    self.zone = touch_zone(packet)
            else:
                self.zone = None
            # 4 axes, 2 triggers, hat/face, shoulders/system, PS/touch/mute, zone.
            value = (
                *packet[12:18],
                packet[19],
                packet[20],
                packet[21] & 7,
                self.zone or 0,
            )
            if self.preview:
                from pro2 import Encoder

                if not self.options:
                    return
                try:
                    if not self.encoder:
                        self.encoder = Encoder(*self.options)
                    native = self.encoder.frame(packet[9:], stamp)
                except (ValueError, OSError, AttributeError):
                    self.reset()
                    return
                value += tuple(native)
            self.stamp = time.monotonic()
            if self.value != value:
                self.value = value
                self.condition.notify_all()

    def stream(self, client):
        with self.condition:
            self.viewers += 1
        try:
            start = time.monotonic()
            previous = None
            sent = 0
            while True:
                with self.condition:
                    now = time.monotonic()
                    if self.value is None:
                        if previous is not None or now - start > 1:
                            return
                        self.condition.wait(0.1)
                        continue
                    if now - self.stamp > 0.35:
                        return
                    value = self.value
                    if previous is not None:
                        # Forward button edges immediately. Coalesce only stick
                        # and trigger motion, and keep a quiet connection alive.
                        wait = 0.16 if value == previous else 1 / 60
                        if value[6:13] == previous[6:13] and now - sent < wait:
                            self.condition.wait(wait - (now - sent))
                            continue
                client.sendall(b"data: " + json.dumps(value).encode("ascii") + b"\n\n")
                previous, sent = value, time.monotonic()
        finally:
            with self.condition:
                self.viewers -= 1
                if not self.viewers:
                    self.reset()
