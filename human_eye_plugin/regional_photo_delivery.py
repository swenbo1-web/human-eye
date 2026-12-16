"""Validate and emit original PNG bytes from a registered and independently bound camera."""

import base64
from hashlib import sha256
from math import isfinite
from struct import unpack

from .local_refine import _inside


VIEW_KEYS = ("front", "oblique_a", "oblique_b", "neutral")
ORIGINAL_PNG_MAX_BYTES = 3_000_000


def _picture(row, workspace):
    if type(row) is not dict or row.keys() != {"path", "sha256", "width", "height"}:
        raise ValueError("regional_invalid_original_photo_registration")
    path = _inside(row["path"], workspace)
    if path.suffix.lower() != ".png" or not path.is_file() or not 24 < path.stat().st_size <= ORIGINAL_PNG_MAX_BYTES:
        raise ValueError("regional_original_photo_not_in_bounded_png_scope")
    data = path.read_bytes()
    if (data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            or unpack(">II", data[16:24]) != (row["width"], row["height"])
            or not all(type(row[key]) is int and 512 <= row[key] <= 1600 for key in ("width", "height"))
            or sha256(data).hexdigest() != row["sha256"]):
        raise ValueError("regional_original_photo_bytes_changed")
    return data


def validate_photos(settings, workspace):
    photos = settings.get("photos")
    if type(photos) is not dict or set(photos) != set(VIEW_KEYS):
        raise ValueError("regional_missing_registered_photo_views")
    if any((row["width"], row["height"]) != tuple(settings["resolution"]) for row in photos.values()):
        raise ValueError("regional_photo_camera_size_mismatch")
    for row in photos.values():
        _picture(row, workspace)


def parse_observation(query):
    query = {"view": "front"} if query is None else query
    if (type(query) is not dict or query.get("view") not in ("front", "evidence")
            or query.keys() - {"view", "points"}):
        raise ValueError("regional_invalid_observation")
    points = query.get("points", [])
    if (type(points) is not list or len(points) > 2 or ("points" in query and query["view"] == "front")
            or any(type(pair) is not list or len(pair) != 2
                   or any(type(u) not in (float, int) or not isfinite(u) or not 0 <= u < 1 for u in pair)
                   for pair in points)):
        raise ValueError("regional_invalid_front_image_points")
    return {"view": query["view"], "points": points}


def build_delivery(photos, workspace, query):
    roles = ("front",) if query["view"] == "front" else VIEW_KEYS[1:]
    registered = []
    blocks = []
    for role in roles:
        row = photos[role]
        data = _picture(row, workspace)
        registered.append({"view": role, "sha256": row["sha256"], "width": row["width"], "height": row["height"]})
        blocks.append({"type": "image", "mimeType": "image/png", "data": base64.b64encode(data).decode("ascii")})
    return {"photo_delivery": registered, "_native_photo_blocks": blocks}
