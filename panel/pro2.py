"""Switch 2 Pro button profiles and passive input preview."""

import ctypes as ct
import json
import re
import struct
import time
from functools import lru_cache
from pathlib import Path

from pairing import MAC
from radios import atomic_write

LIBRARY = Path("/opt/switch-pad-panel/relay-pro2.so")
DEFAULT = [28, *range(1, 14), 19, 15, 16, 17, 18, 29, 30, *range(20, 28)]


def validate(values):
    if (
        type(values) is not list
        or len(values) != len(DEFAULT)
        or any(type(n) is not int or not 0 <= n <= 30 for n in values)
    ):
        raise ValueError()
    return values


def mapping(radio):
    path = radio.directory / "pro2-map.json"
    try:
        return (
            validate(json.loads(path.read_text())) if path.exists() else DEFAULT.copy()
        )
    except (OSError, ValueError):
        return DEFAULT.copy()


def profile_path(radio, mac):
    if radio.slot != "pi" or type(mac) is not str or not re.fullmatch(MAC, mac):
        raise ValueError()
    return radio.directory / f"pro2-map-{mac}.csv"


def colors_path(radio, mac):
    return profile_path(radio, mac).with_suffix(".color")


def edition_path(radio, mac):
    return profile_path(radio, mac).with_suffix(".edition")


@lru_cache(maxsize=1)
def editions():
    return sorted(json.loads(Path(__file__).with_name("gallery.json").read_text()))


@lru_cache(maxsize=1)
def photos():
    public = Path(__file__).parent / "public"
    return [
        key
        for key in editions()
        if (
            public / ("dualsense.png" if key == "white" else f"edition-{key}.png")
        ).is_file()
    ]


def edition(radio, mac):
    path = edition_path(radio, mac)
    try:
        key = path.read_text(encoding="ascii")
        if key == "white" or key in editions():
            return key
    except (OSError, UnicodeError):
        pass
    return None


def colors(radio, mac):
    path = colors_path(radio, mac)
    try:
        row = path.read_text(encoding="ascii")
        if re.fullmatch("[0-9a-f]{6},(?:auto|[0-9a-f]{6})", row):
            return row.split(",")
    except (OSError, UnicodeError):
        pass
    return ["ffffff", "auto"]


def set_color(radio, mac, req):
    # Change one channel without overwriting the other from a stale browser.
    field, value = req.get("field"), req.get("value")
    if field == "edition":
        if type(value) is not str or (value != "white" and value not in editions()):
            raise ValueError()
        if "base" not in req or req["base"] != edition(radio, mac):
            return {"error": "Color changed in another tab."}
        atomic_write(edition_path(radio, mac), value)
        return {"ok": True, "edition": value}
    if field not in ("shell", "light") or type(value) is not str:
        raise ValueError()
    if not re.fullmatch("[0-9a-f]{6}", value) and not (
        field == "light" and value == "auto"
    ):
        raise ValueError()
    pair = colors(radio, mac)
    index = int(field == "light")
    if pair[index] != req.get("base"):
        return {"error": "Color changed in another tab."}
    pair[index] = value
    atomic_write(colors_path(radio, mac), ",".join(pair))
    return {"ok": True, "colors": pair}


# Physical stick centers and signed gyro corrections (+128), followed by
# output dead zones (0 inherits the global value) and response curves.
NEUTRAL = [128] * 7 + [0] * 4
LIMITS = [(96, 160)] * 4 + [(64, 192)] * 3 + [(0, 48)] * 2 + [(0, 2)] * 2
CONFLICT = {"error": "Mapping changed in another tab. Reload the current layout."}


def checked_tuning(values):
    if type(values) is not list or len(values) != len(LIMITS):
        raise ValueError()
    for n, (low, high) in zip(values, LIMITS, strict=True):
        if type(n) is not int or not low <= n <= high:
            raise ValueError()
    return values


def read_profile(radio, mac, fallback):
    path = profile_path(radio, mac)
    try:
        first, separator, last = path.read_text().partition("\n")
        layout = validate(parse_row(first))
        tuning = checked_tuning(parse_row(last)) if separator else NEUTRAL.copy()
        return layout, tuning
    except (OSError, ValueError):
        return fallback, NEUTRAL.copy()


def parse_row(row):
    fields = row.split(",")
    if any(not re.fullmatch("[0-9]{1,3}", n) for n in fields):
        raise ValueError()
    return [int(n) for n in fields]


def write_profile(radio, mac, layout, tuning):
    data = ",".join(map(str, validate(layout)))
    if checked_tuning(tuning) != NEUTRAL:
        data += "\n" + ",".join(map(str, tuning))
    atomic_write(profile_path(radio, mac), data)


def save(radio, req, mac=None):
    layout = validate(req["mapping"])
    current = mapping(radio)
    if mac is not None:
        current, tuning = read_profile(radio, mac, current)
    if validate(req["base"]) != current:
        return CONFLICT
    if layout != current:
        if mac is None:
            atomic_write(radio.directory / "pro2-map.json", json.dumps(layout) + "\n")
        else:
            write_profile(radio, mac, layout, tuning)
    return {"mapping": layout}


def presets_path(radio, mac):
    return profile_path(radio, mac).with_suffix(".games.json")


def checked_name(name):
    if (
        type(name) is not str
        or not re.fullmatch(r"[\w .+&'()!–-]{1,28}", name)
        or not name.strip()
    ):
        raise ValueError()
    return name.strip()


def presets(radio, mac):
    path = presets_path(radio, mac)
    if not path.exists():
        return {}
    saved = json.loads(path.read_text())
    if type(saved) is not dict or len(saved) > 8:
        raise ValueError()
    for name, values in saved.items():
        checked_name(name)
        if type(values) is not list:
            raise ValueError()
        validate(values[:29])
        checked_tuning(NEUTRAL[:7] + values[29:])
    return saved


def tune(radio, mac, req):
    layout, tuning = read_profile(radio, mac, mapping(radio))
    if validate(req["mapping"]) != layout or checked_tuning(req["base"]) != tuning:
        return CONFLICT
    op = req["operation"]
    if op == "apply":
        write_profile(radio, mac, layout, checked_tuning(req["tuning"]))
        return {"ok": True}
    games = presets(radio, mac)
    name = checked_name(req["name"])
    if op == "remember":
        if name in games or len(games) >= 8:
            return CONFLICT
        games[name] = layout + tuning[7:]
    elif op in ("load", "delete"):
        if name not in games or games[name] != req["values"]:
            return CONFLICT
        values = games.pop(name)
        if op == "load":
            # Never carry a physical calibration in a game preset.
            write_profile(radio, mac, values[:29], tuning[:7] + values[29:])
            return {"ok": True}
    else:
        raise ValueError()
    atomic_write(presets_path(radio, mac), json.dumps(games) + "\n")
    return {"ok": True}


@lru_cache(maxsize=1)
def library():
    lib = ct.CDLL(str(LIBRARY))
    lib.pro2_size.argtypes = []
    lib.pro2_size.restype = ct.c_size_t
    size, ptr, u = ct.c_size_t, ct.c_void_p, ct.c_uint
    lib.pro2_configure.argtypes = [ptr, ptr, size, u, u]
    lib.pro2_tune.argtypes = [ptr, ptr, size]
    lib.pro2_frame.argtypes = [ptr, ptr, size, ct.c_uint32, ptr, size]
    lib.pro2_example.argtypes = [ptr, u, ptr, size]
    for fn in (lib.pro2_configure, lib.pro2_tune, lib.pro2_frame, lib.pro2_example):
        fn.restype = ct.c_bool
    return lib


class Encoder:
    """One encoder per adapter. Only expose controls and aggregate gyro activity."""

    def __init__(self, values, deadzone, threshold, motion=True, tuning=None):
        self.motion = motion
        self.lib = library()
        self.state = ct.create_string_buffer(self.lib.pro2_size())
        self.report = ct.create_string_buffer(63)
        layout = bytes(validate(values))
        if not self.lib.pro2_configure(
            self.state, layout, len(layout), deadzone, threshold
        ):
            raise ValueError()

        self.tuning = checked_tuning(tuning) if tuning is not None else NEUTRAL
        if not self.lib.pro2_tune(self.state, bytes(self.tuning), len(self.tuning)):
            raise ValueError()

    def frame(self, packet, stamp=None):
        if stamp is None:
            stamp = time.monotonic_ns() // 1000
        if not self.lib.pro2_frame(
            self.state, bytes(packet), len(packet), stamp, self.report, 63
        ):
            raise ValueError()
        # Strongest axis, normalized to 180 deg/s. Never send raw IMU samples.
        activity = 0
        if self.motion and self.report.raw[14] == 30:
            x, y, z = struct.unpack_from("<hhh", packet, 18)
            peak = max(
                abs(n - (self.tuning[i + 4] - 128) * 16 * 936 / 13371)
                for i, n in enumerate((-z, -x, y))
            )
            activity = min(100, int(peak * 100 / (16 * 180)))
        return self.report.raw[2:11] + bytes([activity])

    def example(self, source):
        if type(source) is not int or not 0 <= source < len(DEFAULT):
            raise ValueError()
        if not self.lib.pro2_example(self.state, source, self.report, 63):
            raise ValueError()
        return list(self.report.raw[2:11])
