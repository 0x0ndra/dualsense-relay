"""Optional, passive Switch 2 Pro input preview. No radio writes or pairing."""

import ctypes as ct
import json
from functools import lru_cache
from pathlib import Path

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


def save(radio, req):
    layout = validate(req["mapping"])
    current = mapping(radio)
    if validate(req["base"]) != current:
        return {"error": "Mapping changed in another tab. Reload the current layout."}
    if layout != current:
        atomic_write(radio.directory / "pro2-map.json", json.dumps(layout) + "\n")
    return {"mapping": layout}


@lru_cache(maxsize=1)
def library():
    lib = ct.CDLL(str(LIBRARY))
    lib.pro2_size.argtypes = []
    lib.pro2_size.restype = ct.c_size_t
    size, ptr, u = ct.c_size_t, ct.c_void_p, ct.c_uint
    lib.pro2_configure.argtypes = [ptr, ptr, size, u, u]
    lib.pro2_preview.argtypes = [ptr, ptr, size, ptr, size]
    lib.pro2_example.argtypes = [ptr, u, ptr, size]
    for fn in (lib.pro2_configure, lib.pro2_preview, lib.pro2_example):
        fn.restype = ct.c_bool
    return lib


class Encoder:
    """One encoder per adapter. Only mapped buttons and axes leave the Pi."""

    def __init__(self, values, deadzone, threshold):
        self.lib = library()
        self.state = ct.create_string_buffer(self.lib.pro2_size())
        self.report = ct.create_string_buffer(63)
        layout = bytes(validate(values))
        if not self.lib.pro2_configure(
            self.state, layout, len(layout), deadzone, threshold
        ):
            raise ValueError()

    def frame(self, packet):
        if not self.lib.pro2_preview(
            self.state, bytes(packet), len(packet), self.report, 63
        ):
            raise ValueError()
        return self.report.raw[2:11]

    def example(self, source):
        if type(source) is not int or not 0 <= source < len(DEFAULT):
            raise ValueError()
        if not self.lib.pro2_example(self.state, source, self.report, 63):
            raise ValueError()
        return list(self.report.raw[2:11])
