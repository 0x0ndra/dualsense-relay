"""Private, synthetic stream tests. No Bluetooth access."""

import json
import socket
import socketserver
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import admin
import padstream
import radios
import web


def sample():
    p = bytearray(88)
    p[12:18] = bytes([0, 60, 127, 255, 74, 128])
    p[19:22] = bytes([33, 75, 0xFE])
    p[48] = 128
    return p


class Preview(unittest.TestCase):
    def test_scoped_contact(self):
        p = sample()
        feed = padstream.Inputs()
        feed.publish(p)
        self.assertIsNone(feed.value)
        feed.viewers = 1
        feed.publish(p)
        self.assertEqual(feed.value, (0, 60, 127, 255, 74, 128, 33, 75, 6, -1))
        p[46] = 6
        feed.publish(p)
        self.assertEqual(feed.value[-1], -1)
        p[21] = 0
        feed.publish(p)
        p[21] = 2
        feed.publish(p)
        self.assertEqual(feed.value[-1], 1)
        p[48] = 0
        self.assertEqual(padstream.touch_zone(p), 0)
        feed.reset()
        self.assertIsNone(feed.value)

    def test_authenticated_stream_and_shutdown(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.multiple(web, HOST="test.invalid", ADMIN="local", RPC=d + "/admin"),
            patch.object(web, "clients", return_value=set()),
            patch.object(
                admin,
                "session",
                return_value=(admin.Jobs(radios.Radio("pi", "", "hci0")), {}),
            ) as session,
        ):
            servers = []
            for name, handler in (("admin", admin.Handler), ("web", web.Handler)):
                srv = socketserver.UnixStreamServer(d + "/" + name, handler)
                servers.append(srv)
                threading.Thread(
                    target=srv.serve_forever, args=(0.02,), daemon=True
                ).start()

            def request(origin, **options):
                sock = socket.socket(socket.AF_UNIX)
                sock.settimeout(2)
                sock.connect(d + "/web")
                body = json.dumps({"action": "inputs", **options}).encode()
                sock.sendall(
                    (
                        "POST /api HTTP/1.0\r\nX-Forwarded-Host: test.invalid\r\n"
                        "X-Forwarded-For: local\r\nX-Relay: 1\r\nOrigin: "
                        + origin
                        + "\r\nContent-Type: application/json\r\nContent-Length: "
                        + str(len(body))
                        + "\r\n\r\n"
                    ).encode()
                    + body
                )
                return sock

            try:
                feed = session.return_value[0].meter.inputs
                with (
                    request("https://test.invalid") as client,
                    client.makefile("rb") as stream,
                ):
                    self.assertIn(b"200", stream.readline())
                    headers = b""
                    for _ in range(20):
                        line = stream.readline()
                        if line in (b"\r\n", b""):
                            break
                        headers += line
                    self.assertIn(b"text/event-stream", headers)
                    self.assertIn(b"no-store", headers)
                    # Normal requests still work, and the same origin checks apply.
                    with (
                        request("https://other.invalid") as other,
                        other.makefile("rb") as denied,
                    ):
                        self.assertIn(b"403", denied.read())
                    for _ in range(100):
                        if feed.viewers:
                            break
                        time.sleep(0.005)
                    self.assertEqual(feed.viewers, 1)
                    feed.publish(sample())
                    self.assertEqual(
                        json.loads(stream.readline()[6:]), list(feed.value)
                    )
                    feed.reset()
                    self.assertEqual(stream.read().strip(), b"")
                    self.assertEqual(feed.viewers, 0)
                for invalid in [True, -1, 0, 3, "2", None]:
                    with request(
                        "https://test.invalid", player=invalid
                    ) as invalid_client:
                        self.assertIn(b"400", invalid_client.recv(80))
                with request(
                    "https://test.invalid", slot="usb1", player=2
                ) as invalid_client:
                    self.assertIn(b"400", invalid_client.recv(80))
                second = session.return_value[0].other.inputs
                with (
                    patch.object(admin.native, "marker") as marker,
                    request("https://test.invalid", player=2) as client,
                    client.makefile("rb") as stream,
                ):
                    self.assertIn(b"200", stream.readline())
                    while stream.readline().strip():
                        pass
                    for _ in range(100):
                        if second.viewers:
                            break
                        time.sleep(0.005)
                    self.assertEqual(second.viewers, 1)
                    self.assertEqual(feed.viewers, 0)
                    marker.assert_called()
                    second.publish(sample())
                    self.assertEqual(
                        json.loads(stream.readline()[6:]), list(second.value)
                    )
                    second.reset()
                    self.assertEqual(stream.read().strip(), b"")
            finally:
                for srv in servers:
                    srv.shutdown()
                    srv.server_close()
