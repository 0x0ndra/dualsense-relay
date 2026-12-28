"""Transient statistics for the selected controller. No input recording."""

import socket
import struct
import threading
import time
import zlib
from collections import deque

from padstream import Inputs


def battery(packet, handle):
    if (
        len(packet) != 88
        or packet[0] != 2
        or packet[9:11] != b"\xa1\x31"
        or int.from_bytes(packet[1:3], "little") & 4095 != handle
        or zlib.crc32(packet[9:84]) != int.from_bytes(packet[84:], "little")
    ):
        return None
    status, level = divmod(packet[64], 16)
    return (100 if status == 2 else min(level * 10, 100), status == 1)


class Calibration:
    """Short, opt-in measurement. Retain aggregates only, never raw samples."""

    def __init__(self):
        self.done = threading.Event()
        self.start = self.last = None
        self.count = 0
        self.totals = [0] * 7
        self.low = self.high = None
        self.result = None

    def add(self, packet, stamp):
        if self.done.is_set():
            return
        if self.start is None:
            self.start = self.last = stamp
        if (
            not 0 <= stamp - self.last <= 150000
            or packet[19] != 8
            or packet[20]
            or packet[21] & 7
            or max(packet[16:18]) > 8
        ):
            self.done.set()
            return
        self.last = stamp
        x, y, z, ax, ay, az = struct.unpack_from("<6h", packet, 27)
        # Match ds_decode's axis order, sign and truncation toward zero.
        sample = [
            *packet[12:16],
            *[int(n * 13371 / (16 * 936)) for n in (-z, -x, y)],
            ax,
            ay,
            az,
        ]
        if self.low is None:
            self.low, self.high = sample.copy(), sample.copy()
        for i, n in enumerate(sample):
            self.low[i] = min(self.low[i], n)
            self.high[i] = max(self.high[i], n)
            span = 8 if i < 4 else 22 if i < 7 else 500
            if (
                self.high[i] - self.low[i] > span
                or (i < 4 and abs(n - 128) > 32)
                or (4 <= i < 7 and abs(n) > 48)
            ):
                self.done.set()
                return
            if i < 7:
                self.totals[i] += n
        self.count += 1
        if stamp - self.start >= 1500000:
            if self.count >= 100:
                self.result = [
                    round(total / self.count) + (128 if i >= 4 else 0)
                    for i, total in enumerate(self.totals)
                ]
            self.done.set()


class Meter:
    def __init__(self, index=0):
        self.index = index
        self.target = None
        self.samples = deque(maxlen=80)
        self.thread = None
        self.power = None
        self.capture = None
        self.latest = 0
        self.inputs = Inputs()
        self.preview = Inputs(preview=True)

    def snapshot(self, handle):
        now = time.monotonic()
        if handle != self.target or now - self.latest > 4:
            self.inputs.reset()
            self.preview.reset()
            self.samples.clear()
            self.power = None
        self.target = handle
        self.latest = now
        if handle is not None and not (self.thread and self.thread.is_alive()):
            self.thread = threading.Thread(target=self.measure, daemon=True)
            self.thread.start()
        if self.power and now - self.power[0] < 2:
            return dict(
                battery=self.power[1], charging=self.power[2], gaps=list(self.samples)
            )
        return dict(battery=None, charging=False, gaps=[])

    def calibrate(self, handle):
        if handle is None or self.target != handle:
            return None
        capture = self.capture = Calibration()
        try:
            if capture.done.wait(2.4) and self.target == handle:
                return capture.result
            return None
        finally:
            self.capture = None

    def measure(self):
        with socket.socket(
            socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI
        ) as sock:
            sock.bind((self.index,))
            sock.setsockopt(
                socket.SOL_HCI, socket.HCI_FILTER, struct.pack("=IIIHxx", 4, 0, 0, 0)
            )
            sock.setsockopt(socket.SOL_HCI, 1, 1)
            sock.setsockopt(socket.SOL_HCI, 3, 1)
            sock.settimeout(0.5)
            first, count = 0, 0
            target = self.target
            while (
                self.target == target
                and target is not None
                and time.monotonic() - self.latest < 4
            ):
                try:
                    packet, anc, *_ = sock.recvmsg(96, 128)
                except TimeoutError:
                    continue
                meta = {
                    kind: data for level, kind, data in anc if level == socket.SOL_HCI
                }
                if int.from_bytes(meta.get(1, b""), "little") != 1 or 2 not in meta:
                    continue
                power = battery(packet, target)
                if power is None or self.target != target:
                    continue
                sec, us = struct.unpack("@ll", meta[2])
                stamp = sec * 1000000 + us
                capture = self.capture
                if capture is not None:
                    capture.add(packet, stamp)
                self.inputs.publish(packet)
                if self.preview.viewers:
                    self.preview.publish(packet, stamp)
                self.power = (time.monotonic(), *power)
                if stamp < first or stamp - first > 1000000:
                    first, count = stamp, 0
                else:
                    count += 1
                    if stamp - first >= 250000:
                        self.samples.append(round((stamp - first) / count / 1000, 2))
                        first, count = stamp, 0


def button_delays(path="/run/switch-pad-metrics/buttons"):
    """Read the current session's last 64 successful button sends, oldest first."""
    layout = struct.Struct("=65I")
    try:
        with open(path, "rb", buffering=0) as source:
            for _ in range(3):
                source.seek(0)
                data = source.read(layout.size)
                if len(data) != layout.size:
                    return None
                seq, *values = layout.unpack(data)
                if seq & 1:
                    continue
                source.seek(0)
                if data == source.read(layout.size):
                    count = seq // 2
                    if count <= 64:
                        return values[:count]
                    first = count % 64
                    return values[first:] + values[:first]
    except OSError:
        pass
    return None
