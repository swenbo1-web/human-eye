"""Fetch only the six pinned open GLB files from the Smithsonian 3D API.

Optional. No scripts, links, materials, textures or external buffers are opened
from the downloaded content. A failed checksum leaves no local asset.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import json
import sys
import time


def entries():
    raw = Path(__file__).with_name('sources.json').read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != "a9317c860d5d0a922861cfe959173ec1622a681ab6b2991deeebd3837dc12efc":
        raise ValueError("source list changed")
    return {entry["name"]: entry for entry in json.loads(raw)}


def check(data, row):
    if len(data) != row["bytes"] or sha256(data).hexdigest() != row["sha256"]:
        raise ValueError("GLB source mismatch: "+row["name"])
    return data


def obtain(root):
    root.mkdir(exist_ok=True)

    def fetch(row):
        out = root/(row["name"]+".glb")
        if out.exists():
            check(out.read_bytes(), row)
            return row["name"], "already verified"
        errors = []
        for attempt in range(3):
            try:
                with urlopen(row["url"], timeout=65) as res:
                    data = check(res.read(row["bytes"]+1), row)
            except (TimeoutError, OSError) as e:
                errors.append(type(e).__name__ + " " + str(e))
                time.sleep(attempt+1)
            else:
                with out.open("xb") as f:
                    f.write(data)
                check(out.read_bytes(), row)
                return row["name"], "verified", errors
        raise RuntimeError((row['name'], errors))

    with ThreadPoolExecutor(3) as pool:
        for result in pool.map(fetch, entries().values()):
            print(result, flush=True)


if __name__ == "__main__":
    obtain(Path(sys.argv[1]).resolve())
