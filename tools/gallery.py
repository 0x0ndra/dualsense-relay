"""Prepare optional PlayStation photos as a regular user. Installation stays offline."""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

PANEL = Path(__file__).resolve().parents[1] / "panel"
CATALOG = json.loads((PANEL / "gallery.json").read_text())
LIMIT = 2 * 1024 * 1024


def filename(key):
    return "dualsense.png" if key == "white" else f"edition-{key}.png"


def verified(path, spec):
    if path.is_file() and not path.is_symlink() and path.stat().st_size <= LIMIT:
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == spec["sha256"]:
            return data
    return None


def fetch(folder, key):
    spec = CATALOG[key]
    target = folder / filename(key)
    try:
        if verified(target, spec):
            return True
        with urlopen(spec["url"], timeout=8) as response:
            data = response.read(LIMIT + 1)
        if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError("unexpected image")
        with NamedTemporaryFile(dir=folder, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(target)
        return True
    except (OSError, HTTPException, ValueError) as exc:
        print(f"Using illustration for {key} ({exc})", file=sys.stderr)
        return False


def prepare(folder):
    folder.mkdir(parents=True, exist_ok=True)
    keys = [key for key, spec in CATALOG.items() if spec]
    with ThreadPoolExecutor(max_workers=6) as pool:
        count = sum(pool.map(lambda key: fetch(folder, key), keys))
    print(f"Gallery: {count}/{len(keys)} product photos. All designs work offline.")


def install(folder, public):
    # Recheck the exact bytes being installed. Never copy arbitrary build files.
    for key, spec in CATALOG.items():
        if spec and (data := verified(folder / filename(key), spec)):
            target = public / filename(key)
            target.write_bytes(data)
            target.chmod(0o644)
    # Choose the matching input projection on both fresh installs and upgrades.
    if (public / "dualsense.png").is_file():
        for name in ("index.html", "map.css"):
            path = public / name
            path.write_text(
                path.read_text().replace("/controller.svg", "/dualsense.png")
            )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        prepare(Path(sys.argv[1]))
    elif len(sys.argv) == 4 and sys.argv[1] == "--install":
        install(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        sys.exit("Usage: gallery.py [--install] CACHE [PUBLIC]")
