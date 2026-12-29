"""Unprivileged Tailscale Serve endpoint. Only tailscaled can reach fd 3."""

import http.server
import ipaddress
import json
import mimetypes
import os
import socket
import socketserver
import time
from contextlib import suppress
from pathlib import Path

from padstream import handoff, relay

PUBLIC = Path(__file__).parent / "public"
HOST = os.environ.get("PAD_HOST")
ADMIN = os.environ.get("PAD_ADMIN")
CLIENTS = Path("/var/lib/switch-pad-web/clients")
RPC = "/run/switch-pad-admin.sock"


def clients():
    return set(CLIENTS.read_text().split()) if CLIENTS.exists() else set()


def access(req, peer):
    if peer != ADMIN or type(req.get("ip")) is not str:
        raise ValueError()
    address = str(ipaddress.IPv4Address(req.get("ip")))
    if (
        ipaddress.IPv4Address(address) not in ipaddress.ip_network("100.64.0.0/10")
        or address == ADMIN
    ):
        raise ValueError()
    allowed = clients()
    if req["action"] == "allow":
        if len(allowed) >= 8:
            raise ValueError()
        allowed.add(address)
    else:
        allowed.discard(address)
    tmp = CLIENTS.with_suffix(".tmp")
    tmp.write_text("\n".join(sorted(allowed)))
    tmp.replace(CLIENTS)
    return {"ok": True}


def bridge(req):
    with socket.socket(socket.AF_UNIX) as upstream:
        upstream.settimeout(8)
        upstream.connect(RPC)
        upstream.sendall(json.dumps(req).encode() + b"\n")
        return json.loads(upstream.makefile("rb").readline(32768))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def address_string(self):
        return "local"

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def reply(self, status, data, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Cache-Control",
            "private, no-store" if mime == "application/json" else "private, no-cache",
        )
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        with suppress(BrokenPipeError, ConnectionResetError):
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

    def serve(self):
        h = self.headers
        forwarded = h.get_all("X-Forwarded-For", [])
        if (
            not HOST
            or h.get_all("X-Forwarded-Host") != [HOST]
            or len(forwarded) != 1
            or "," in forwarded[0]
            or not ADMIN
        ):
            return self.reply(403, {})
        peer = forwarded[0].strip()
        if peer != ADMIN and peer not in clients():
            return self.reply(
                403,
                b"Allow this Tailscale IP in Settings on the admin device.",
                "text/plain; charset=utf-8",
            )
        try:
            if self.command == "POST":
                if (
                    self.path != "/api"
                    or h.get_all("Origin") != ["https://" + HOST]
                    or h.get_all("X-Relay") != ["1"]
                    or len(h.get_all("Content-Type", [])) != 1
                    or h.get_content_type() != "application/json"
                    or "Transfer-Encoding" in h
                    or len(h.get_all("Content-Length", [])) != 1
                ):
                    return self.reply(403, {})
                length = h["Content-Length"]
                if not length.isascii() or not length.isdecimal():
                    raise ValueError()
                n = int(length)
                if not 0 < n <= 2048:
                    return self.reply(413, {})
                body = self.rfile.read(n)
                if len(body) != n:
                    raise ValueError()
                req = json.loads(body)
                if not isinstance(req, dict) or type(req.get("action")) is not str:
                    raise ValueError()
                if req["action"] == "inputs":
                    slot = req.get("slot", "pi")
                    preview = req.get("preview", False)
                    player = req.get("player", 1)
                    if (
                        type(player) is not int
                        or player not in (1, 2)
                        or (player == 2 and slot != "pi")
                    ):
                        raise ValueError()
                    if type(preview) is not bool:
                        raise ValueError()
                    if slot not in ("pi", "usb1", "usb2") or req.keys() - {
                        "action",
                        "slot",
                        "preview",
                        "player",
                    }:
                        raise ValueError()
                    if not handoff(
                        self.request,
                        relay,
                        RPC,
                        lambda: peer == ADMIN or peer in clients(),
                        slot,
                        preview,
                        player,
                    ):
                        return self.reply(503, {})
                    return
                result = (
                    access(req, peer)
                    if req["action"] in ("allow", "deny")
                    else bridge(req)
                )
                if req["action"] == "status" and peer == ADMIN:
                    result["clients"] = sorted(clients())
                return self.reply(400 if "error" in result else 200, result)
            # A language link may include ?lang=cs or ?lang=en. API paths stay exact.
            path = self.path.partition("?")[0]
            name = "index.html" if path == "/" else path[1:]
            if not name or Path(name).name != name or not (PUBLIC / name).is_file():
                return self.reply(404, {})
            mime = (
                "application/manifest+json"
                if name == "relay.webmanifest"
                else mimetypes.guess_type(name)[0]
            )
            return self.reply(200, (PUBLIC / name).read_bytes(), mime)
        except (ValueError, TypeError, RecursionError):
            return self.reply(400, {"error": "Check the supplied values."})
        except OSError:
            return self.reply(503, {"error": "The bridge manager is unavailable."})

    do_GET = do_POST = serve
    do_HEAD = serve


def run(handler, busy=lambda: False):
    # Socket activation keeps the Python processes out of idle gameplay.
    server = socketserver.UnixStreamServer("", handler, bind_and_activate=False)
    server.socket.close()
    server.socket = socket.socket(fileno=3)
    server.timeout = 45
    while True:
        before = time.monotonic()
        server.handle_request()
        if time.monotonic() - before >= 45 and not busy():
            break


if __name__ == "__main__":
    run(Handler)
