#!/usr/bin/env python3
"""Summarize a single adapter's btmon -t text. HCI completion includes batching."""

import math
import re
import statistics
import sys
from collections import defaultdict, deque

STAMP = re.compile(r"(?:(\d+):(\d+):)?(\d+\.\d+)\s*$")
ACL = re.compile(r"^[<>] ACL Data (TX|RX): Handle (\d+)")
DONE = re.compile(r"^> HCI Event: Number of Completed Packets")
DISCONNECT = re.compile(r"^> HCI Event: Disconnect Complete")
HANDLE = re.compile(r"^\s+Handle: (\d+)")
COUNT = re.compile(r"^\s+Count: (\d+)")


def seconds(line):
    match = STAMP.search(line)
    if not match:
        return None
    hours, minutes, rest = match.groups()
    return int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(rest)


def summarize(label, values):
    if not values:
        return
    ordered = sorted(values)
    p95 = ordered[math.ceil(len(ordered) * 0.95) - 1]
    print(
        f"{label}: n={len(values)} avg={statistics.mean(values):.1f} p95={p95:.1f} max={ordered[-1]:.1f} ms"
    )


def main():
    pending = defaultdict(deque)
    delays = defaultdict(list)
    depth = defaultdict(list)
    gaps = defaultdict(list)
    last = {}
    seen = set()
    event_time, handle = None, None
    disconnect = False
    day, previous = 0, 0

    for line in sys.stdin:
        if line.startswith(("<", ">", "@", "=")):
            event_time, handle = None, None
            disconnect = bool(DISCONNECT.match(line))
            stamp = seconds(line)
            if stamp is None:
                continue
            if stamp < previous - 43200:
                day += 86400
            previous = stamp
            now = day + stamp
            if match := ACL.match(line):
                direction, key = match.groups()
                seen.add(key)
                if direction == "TX":
                    pending[key].append(now)
                    depth[key].append(len(pending[key]))
                if (direction, key) in last:
                    gaps[direction, key].append((now - last[direction, key]) * 1000)
                last[direction, key] = now
            elif DONE.match(line):
                event_time = now
        elif match := HANDLE.match(line):
            handle = match.group(1)
            if disconnect:
                pending[handle].clear()
                for direction in ("TX", "RX"):
                    last.pop((direction, handle), None)
                disconnect = False
        elif event_time is not None and handle and (match := COUNT.match(line)):
            for _ in range(min(int(match.group(1)), len(pending[handle]))):
                sent = pending[handle].popleft()
                if event_time >= sent:
                    delays[handle].append((event_time - sent) * 1000)
            handle = None

    for key in sorted(seen, key=int):
        summarize(f"handle {key} tx gap", gaps["TX", key])
        summarize(f"handle {key} HCI completion", delays[key])
        summarize(f"handle {key} rx gap", gaps["RX", key])
        if depth[key]:
            counts = sorted(depth[key])
            p95 = counts[math.ceil(0.95 * len(counts)) - 1]
            print(
                f"handle {key} outstanding after TX: p95={p95} max={counts[-1]} packets"
            )
        print(f"handle {key} unconfirmed at end: {len(pending[key])}")


if __name__ == "__main__":
    main()
