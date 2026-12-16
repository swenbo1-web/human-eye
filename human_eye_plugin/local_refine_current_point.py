"""Current-only point measurements in an owner-registered, read-only session."""

from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from math import isfinite
from pathlib import Path
from re import fullmatch
from secrets import token_hex
from struct import unpack

OP = "measure_current_reference_point"
PHOTO_LIMIT = 4 * 1024 * 1024
VIEWS = ("front", "oblique")


def _number(value):
    return type(value) in (int, float) and -1e12 < value < 1e12 and isfinite(value)


def _digest(value):
    return type(value) is str and fullmatch("[0-9a-f]{64}", value) is not None


def in_region(pixel, region):
    x0, y0, x1, y1 = region
    return (type(pixel) is list and len(pixel) == 2 and all(map(_number, pixel))
            and x0 <= pixel[0] < x1 and y0 <= pixel[1] < y1)


def _photo(pin, size):
    try:
        path = Path(pin["path"])
        # The configured canonical path must remain unchanged, including its parents.
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError
        with path.open("rb") as stream:
            raw = stream.read(PHOTO_LIMIT + 1)
        if (len(raw) == pin["bytes"] and sha256(raw).hexdigest() == pin["sha256"]
                and raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                and list(unpack(">II", raw[16:24])) == size):
            return raw
    except (OSError, RuntimeError, ValueError):
        pass
    raise ValueError("current_point_registered_photo_changed")


def _configure(config, workspace, output):
    """Consume only two registered views of the current, unchanged source."""
    from .local_refine import _inside

    reg = deepcopy(config)
    fields = {"object_name", "frame", "geometry_sha256", "appearance_sha256", "units_m",
              "skin_material_slots", "region_xyxy_px", "views"}
    invalid = "current_point_invalid_registration"
    if type(reg) is not dict or reg.keys() != fields:
        raise ValueError(invalid)
    frame, slots = reg["frame"], reg["skin_material_slots"]
    region, views = reg["region_xyxy_px"], reg["views"]
    if not (type(reg["object_name"]) is str and 0 < len(reg["object_name"]) <= 256
            and _digest(reg["geometry_sha256"]) and _digest(reg["appearance_sha256"])
            and _number(reg["units_m"]) and reg["units_m"] > 0
            and type(frame) is list and len(frame) == 2 and type(frame[0]) is int
            and _number(frame[1]) and 0 <= frame[1] < 1
            and type(slots) is list and 1 <= len(slots) <= 64
            and all(type(i) is int and 0 <= i < 64 for i in slots) and len(set(slots)) == len(slots)
            and type(region) is list and len(region) == 4 and all(type(n) is int for n in region)
            and type(views) is dict and set(views) == set(VIEWS)):
        raise ValueError(invalid)
    for role in VIEWS:
        view = views[role]
        if type(view) is not dict or view.keys() != {"file", "full_resolution", "world_camera", "scale"}:
            raise ValueError(invalid)
        size, mat, pin = view["full_resolution"], view["world_camera"], view["file"]
        if not (type(size) is list and len(size) == 2 and size[0] == size[1]
                and all(type(n) is int and 1 <= n <= 4096 for n in size)
                and _number(view["scale"]) and view["scale"] > 0
                and type(mat) is list and len(mat) == 4 and all(
                    type(row) is list and len(row) == 4 and all(map(_number, row)) for row in mat)
                and type(pin) is dict and pin.keys() == {"path", "bytes", "sha256"}
                and type(pin["path"]) is str and _digest(pin["sha256"])
                and type(pin["bytes"]) is int and 24 <= pin["bytes"] <= PHOTO_LIMIT):
            raise ValueError(invalid)
        path = _inside(pin["path"], workspace)
        if path.is_relative_to(output) or path.suffix.lower() != ".png":
            raise ValueError(invalid)
        pin["path"] = str(path)
        _photo(pin, size)
    front, side = views["front"], views["oblique"]
    size = front["full_resolution"]
    if (size != side["full_resolution"] or front["world_camera"] == side["world_camera"]
            or front["file"]["path"] == side["file"]["path"]
            or not (0 <= region[0] < region[2] <= size[0] and 0 <= region[1] < region[3] <= size[1])):
        raise ValueError(invalid)
    return reg


class CurrentPoint:
    def __init__(self, config, workspace, output):
        self.registration = _configure(config, workspace, output)
        self._active = None

    @staticmethod
    def schema(name, session_id):
        return {
            "name": name,
            "description": (
                "Read a point on the registered current surface. First supply op and session_id alone "
                "to receive the original front PNG. Then add its photo_ref and an exact pixel [x,y] "
                "in the half-open region, continuous from top left. No rounding or transfer of tickets "
                "from other viewers. A confirmed point establishes only current two-view visibility. "
                "No historical match, defect, repair direction or edit permission is inferred."
            ),
            "inputSchema": {
                "type": "object", "additionalProperties": False, "required": ["op", "session_id"],
                "properties": {
                    "op": {"type": "string", "const": OP},
                    "session_id": {"type": "string", "const": session_id},
                    "photo_ref": {"type": "string", "pattern": "^m6-current:[0-9a-f]{32}$"},
                    "pixel": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number"}},
                },
                "dependentRequired": {"photo_ref": ["pixel"], "pixel": ["photo_ref"]},
            },
        }

    def execute(self, editor, args):
        if (type(args) is not dict or args.get("op") != OP
                or args.get("session_id") != editor.session_id):
            raise ValueError("current_point_operation_or_session_invalid")
        extra = args.keys() - {"op", "session_id"}
        region = self.registration["region_xyxy_px"]
        if extra and (extra != {"pixel", "photo_ref"} or not in_region(args["pixel"], region)
                      or type(args["photo_ref"]) is not str):
            raise ValueError("current_point_requires_photo_and_exact_region_pixel")
        service = editor.service
        if service.host is None or service._read_source_identity()[0] is not None:
            raise ValueError("current_point_source_unavailable")
        with service.host.transaction():
            if extra and (self._active is None or self._active[0] != args["photo_ref"]):
                raise ValueError("current_point_photo_expired")
            # Consume the old credential before doing any I/O. A failed source check
            # cannot be undone by restoring a file and presenting the same ticket.
            previous, self._active = self._active, None
            service._check_request_budget("before_current_point")
            views = self.registration["views"]
            raw = _photo(views["front"]["file"], views["front"]["full_resolution"])
            _photo(views["oblique"]["file"], views["oblique"]["full_resolution"])
            spec = {**editor.spec, "op": OP, "pixel": args.get("pixel"),
                    "current_reference": self.registration, "deadline_ns": editor._deadline()}
            result = service.host.local_refine(spec)
            status = result.get("status")
            if status not in (("observed", "unknown") if extra else ("photo_ready", "unknown")):
                raise ValueError("current_point_source_unavailable")
            binding = result.get("binding_sha256")
            common = dict(read_only=True, writes=0, geometry_edit_authorized=False,
                          historical_correspondence="unknown", repair_direction="unknown")
            if not _digest(binding):
                return {**common, "status": "unknown", "reason": result.get("reason", "current_scene_unverified")}
            if extra and previous[1] != binding:
                return {**common, "status": "unknown", "reason": "current_point_photo_expired"}
            if extra and result.get("pixel") != args["pixel"]:
                raise ValueError("current_point_position_mismatch")
            if not extra:
                if status != "photo_ready":
                    raise ValueError("current_point_source_unavailable")
                ticket = "m6-current:" + token_hex(16)
                self._active = (ticket, binding)
                result.update(photo_ref=ticket, _original=b64encode(raw).decode("ascii"))
            else:
                self._active = previous
            return {**result, **common, "region_xyxy_px": list(region),
                    "full_resolution": views["front"]["full_resolution"],
                    "image_sha256": views["front"]["file"]["sha256"],
                    "oblique_sha256": views["oblique"]["file"]["sha256"]}

    @staticmethod
    def images(value):
        original = value.pop("_original", None)
        if original is None:
            return []
        return [{"type": "image", "mimeType": "image/png", "data": original}]
