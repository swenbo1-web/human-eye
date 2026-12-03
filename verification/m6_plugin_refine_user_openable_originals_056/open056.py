"""Independently open exact local PNG bytes in a fresh process using this user's token."""
from __future__ import annotations

import ctypes
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import os
from time import perf_counter_ns
from PIL import Image


def main(request, output):
    began = perf_counter_ns()
    buffer = ctypes.create_unicode_buffer(512)
    size = ctypes.c_ulong(len(buffer))
    if not ctypes.windll.advapi32.GetUserNameW(buffer, ctypes.byref(size)):
        raise OSError("Could not identify same-account open")
    results = {}
    for role, row in json.loads(request.read_bytes()).items():
        source = Path(row["path"])
        with source.open("rb") as stream:
            raw = stream.read()
        sha = sha256(raw).hexdigest()
        if len(raw) != row["bytes"] or sha != row["sha256"]:
            raise ValueError(f"{role} original PNG bytes changed")
        with Image.open(BytesIO(raw)) as opened:
            opened.load()
            if opened.format != "PNG" or opened.size != (row["width"], row["height"]):
                raise ValueError(f"{role} original dimensions changed")
            results[role] = {"sha256": sha, "bytes": len(raw), "width": opened.width, "height": opened.height,
                             "raster_sha256": sha256(opened.tobytes()).hexdigest(), "mode": opened.mode}
    with output.open("x", encoding="utf8") as out:
        json.dump({"status": "pass", "pngs": results, "pid": os.getpid(),
                   "interactive_account_hash": sha256(buffer.value.encode("utf8")).hexdigest(),
                   "opened_and_decoded_at_ns": perf_counter_ns(), "begin_ns": began,
                   "display_observed": False, "actual_user_click_observed": False}, out, indent=2)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

