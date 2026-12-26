#!/usr/bin/env python3
"""Read Linux HCI timing metadata directly, including multi-handle completions."""

import argparse
import socket
import struct
import time


def events(packet, direction, timestamp):
    if len(packet) >= 5 and packet[0] == 2 and direction in (0, 1):
        handle = int.from_bytes(packet[1:3], "little") & 0x0FFF
        prefix = "> ACL Data RX" if direction else "< ACL Data TX"
        yield f"{prefix}: Handle {handle} {timestamp:.6f}"
    elif (
        len(packet) >= 4
        and packet[:2] == b"\x04\x13"
        and len(packet) == packet[2] + 3 == 4 + 4 * packet[3]
    ):
        yield f"> HCI Event: Number of Completed Packets {timestamp:.6f}"
        for handle, count in struct.iter_unpack("<HH", packet[4:]):
            yield f"  Handle: {handle}"
            yield f"  Count: {count}"
    elif len(packet) == 7 and packet[:2] == b"\x04\x05" and packet[3] == 0:
        yield f"> HCI Event: Disconnect Complete {timestamp:.6f}"
        yield f"  Handle: {int.from_bytes(packet[4:6], 'little')}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("seconds", type=int)
    parser.add_argument("index", type=int, default=0, nargs="?")
    args = parser.parse_args()
    with socket.socket(
        socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI
    ) as sock:
        sock.bind((args.index,))
        mask = struct.pack("=IIIHxx", (1 << 4) | (1 << 2), (1 << 19) | (1 << 5), 0, 0)
        sock.setsockopt(socket.SOL_HCI, socket.HCI_FILTER, mask)
        sock.setsockopt(socket.SOL_HCI, 1, 1)  # HCI_DATA_DIR
        sock.setsockopt(socket.SOL_HCI, 3, 1)  # HCI_TIME_STAMP
        sock.settimeout(0.5)
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            try:
                packet, ancillary, _, _ = sock.recvmsg(260, 128)
            except socket.timeout:
                continue
            stamp = time.time()
            direction = None
            for level, kind, value in ancillary:
                if level != socket.SOL_HCI:
                    continue
                if kind == 1:
                    direction = int.from_bytes(value, "little")
                elif kind == 2 and len(value) == struct.calcsize("@ll"):
                    sec, us = struct.unpack("@ll", value)
                    stamp = sec + us / 1e6
            for line in events(packet, direction, stamp):
                print(line)


if __name__ == "__main__":
    main()
