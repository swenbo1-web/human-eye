"""Independently compare closed PNG bytes against a separately supplied reference."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def decoded(raw, *, expected_mode=None, expected_size=None, opaque=False):
    # Pillow's output mode alone cannot distinguish all original PNG sample formats.
    # Check the original IHDR, then CRCs and decoded channels independently.
    need(len(raw) >= 33 and raw[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
         "PNG signature or IHDR is invalid")
    width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", raw[16:29])
    mode = {2: "RGB", 6: "RGBA"}.get(color)
    need(mode is not None and depth == 8 and compression == filtering == 0 and interlace in (0, 1)
         and 2 <= width <= 2048 and 2 <= height <= 2048 and width * height <= 1048576
         and (expected_mode is None or mode == expected_mode)
         and (expected_size is None or (width, height) == tuple(expected_size)),
         "original PNG depth, color type or image domain differs")
    with Image.open(BytesIO(raw)) as probe:
        need(probe.format == "PNG" and probe.mode == mode and probe.size == (width, height)
             and not getattr(probe, "is_animated", False), "decoder disagrees with original PNG domain")
        probe.verify()
    with Image.open(BytesIO(raw)) as pixels:
        image = np.array(pixels, dtype=np.uint8)
    expected_channels = 4 if mode == "RGBA" else 3
    need(image.shape == (height, width, expected_channels), "decoded channel count or image shape differs")
    full = int(np.count_nonzero(image[:, :, 3] == 255)) if mode == "RGBA" else None
    need(not opaque or mode == "RGBA" and full == width * height, "RGBA image contains unknown alpha")
    return image, {"mode": mode, "size": [width, height], "bit_depth": depth, "color_type": color,
                   "fully_opaque_alpha_pixels": full, "pixel_count": width * height,
                   "bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def compare(left, right, *, require_rgba=False):
    a, a_receipt = decoded(left, expected_mode="RGBA" if require_rgba else None, opaque=require_rgba)
    b, b_receipt = decoded(right, expected_mode="RGBA" if require_rgba else None, opaque=require_rgba)
    need(a.shape[:2] == b.shape[:2], "actual reference dimensions differ")
    rgb_delta = np.abs(a[:, :, :3].astype(np.int16) - b[:, :, :3].astype(np.int16))
    rgb_changed = int(np.count_nonzero(np.max(rgb_delta, axis=2)))
    rgba_exact = bool(a.shape[2] == b.shape[2] == 4 and np.array_equal(a, b))
    return {"passed": rgb_changed == 0 and (not require_rgba or rgba_exact),
            "same_original_bytes": left == right, "same_rgb_pixels": rgb_changed == 0,
            "same_rgba_pixels": rgba_exact, "different_rgb_pixels": rgb_changed,
            "max_rgb_channel_abs": int(rgb_delta.max()), "original": a_receipt, "reference": b_receipt}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actual", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--require-rgba", action="store_true")
    args = parser.parse_args()
    result = compare(args.actual.read_bytes(), args.reference.read_bytes(), require_rgba=args.require_rgba)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
