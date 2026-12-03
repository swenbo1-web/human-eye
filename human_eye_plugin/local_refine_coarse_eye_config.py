"""Validate a licensed rough region and expose only the ordinary read-only operation."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from math import isfinite
from pathlib import Path
import re
from struct import unpack

from .local_refine_originals import deliver


OP = "diagnose_coarse_eye"
SEAM_OP = "diagnose_visible_seam"
VIEWS = ("none", "overview", "detail")
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_MAX_IMAGE = 5 * 1024**2


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _sequence(value, count, pred):
    return type(value) is list and len(value) == count and all(pred(item) for item in value)


def _camera(camera):
    if (type(camera) is not dict or set(camera) != {"world_camera", "scale", "full_resolution"}
            or not _number(camera["scale"]) or not .001 <= camera["scale"] <= 20.):
        return False
    matrix = camera["world_camera"]
    resolution = camera["full_resolution"]
    if (not _sequence(resolution, 2, lambda i: type(i) is int and 256 <= i <= 1440)
            or resolution[0] != resolution[1]
            or not _sequence(matrix, 4, lambda row: _sequence(row, 4, _number))
            or matrix[3] != [0, 0, 0, 1]
            or any(abs(row[3]) > 1000 for row in matrix[:3])):
        return False
    a, b, c = [[row[axis] for row in matrix[:3]] for axis in range(3)]
    dot = lambda first, second: sum(x*y for x,y in zip(first, second, strict=True))
    cross = (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
    return (all(abs(dot(v, v)-1.) < .002 for v in (a,b,c))
            and abs(dot(a,b)) < .002 and abs(dot(a,c)) < .002 and abs(dot(b,c)) < .002
            and dot(cross, c) > .998)


def validate(settings):
    required = {"object_name", "skin_material_slots", "frame", "units_m", "eyes", "cameras", "arm"}
    if (type(settings) is not dict or not required <= settings.keys()
            or settings.keys() - required - {"weights", "visible_seam"}):
        raise ValueError("coarse_eye_registration_required")
    name, frame, scale = settings["object_name"], settings["frame"], settings["units_m"]
    mats, cameras, eyes = (settings[k] for k in ("skin_material_slots", "cameras", "eyes"))
    if (type(name) is not str or not 0 < len(name) <= 192
            or not _sequence(frame, 2, _number) or type(frame[0]) is not int or not 0 <= frame[1] < 1
            or not _number(scale) or not 1e-7 <= scale <= 100
            or type(mats) is not list or not 1 <= len(mats) <= 8
            or not all(type(slot) is int and 0 <= slot < 1024 for slot in mats)
            or len(set(mats)) != len(mats)
            or type(cameras) is not dict or set(cameras) != {"front", "oblique"}
            or not all(_camera(camera) for camera in cameras.values())
            or cameras["front"]["full_resolution"] != cameras["oblique"]["full_resolution"]
            or type(eyes) is not dict or set(eyes) != {"screen_left", "screen_right"}
            or settings["arm"] not in ("rules", "learned")):
        raise ValueError("coarse_eye_registration_invalid")
    size = cameras["front"]["full_resolution"][0]
    for points in eyes.values():
        if not _sequence(points, 2, lambda v: _sequence(v, 2, lambda x: _number(x) and 0 <= x < size)):
            raise ValueError("coarse_eye_canthus_registration_required")
        width = abs(points[1][0] - points[0][0])
        if not .045*size <= width <= .35*size or abs(points[1][1]-points[0][1]) > .35*width:
            raise ValueError("coarse_eye_canthus_registration_invalid")
    if (sum(point[0] for point in eyes["screen_left"]) >= sum(point[0] for point in eyes["screen_right"])):
        raise ValueError("coarse_eye_screen_side_invalid")
    if settings["arm"] == "learned" and "weights" not in settings:
        raise ValueError("coarse_eye_frozen_learned_weights_required")
    if "visible_seam" in settings and settings["visible_seam"] is not True:
        raise ValueError("visible_seam_registration_invalid")
    return deepcopy(settings)


def schema(tool, session, *, visible_seam=False):
    tool["description"] = (
        "Read the two registered under-eye areas in this Blender scene from their rough eye corners. Call "
        "diagnose_coarse_eye to get at most three regions worth a closer look, visibility and source faces, evidence "
        "for geometry or shading, and what remains unknown. No draft or shape change is made. Use pictures=overview "
        "for the current full face and the same oblique view, or request the returned close view of one candidate. "
        "Report supported causes and holes in coverage. The rough localization does not establish a target skin shape."
    )
    tool["inputSchema"] = {
        "type": "object", "additionalProperties": False, "required": ["op", "session_id"],
        "properties": {"op": {"const": OP}, "session_id": {"const": session},
                       "pictures": {"enum": list(VIEWS), "default": "none"},
                       "observation_ref": {"type": "string", "description": "Use the preceding result for a close view."},
                       "candidate_index": {"type": "integer", "minimum": 1, "maximum": 3}},
    }
    if visible_seam:
        tool["description"] = (
            "For an uneven looking area under either eye, use diagnose_visible_seam. It compares the current "
            "full-face image with same-scene render controls and checks the actual native surfaces on both sides "
            "of a visible edge. For the original face and angled pictures select pictures=overview. To examine a "
            "pixel in that original front picture, send its picture_ref and pixel=[x,y], using zero-based x right "
            "and y down. For a ranked location use pictures=detail with its picture_ref and candidate_index. "
            "A rendering response is not a diagnosis or permission to change skin. diagnose_coarse_eye remains "
            "available for geometry-first observations. All these requests are read-only."
        )
        fields = tool["inputSchema"]["properties"]
        fields.update(op={"enum":[SEAM_OP,OP]},picture_ref={"type":"string"},
                      pixel={"type":"array","minItems":2,"maxItems":2,
                             "items":{"type":"integer","minimum":0,"maximum":1439}})
    return tool


def arguments(raw, default_session, session, *, visible_seam=False):
    if visible_seam and type(raw) is dict and raw.get("op") == SEAM_OP:
        if (raw.keys() - {"op","session_id","pictures","picture_ref","pixel","candidate_index"}
                or raw.get("session_id",default_session) != session):
            raise ValueError("visible_seam_read_only_operation_required")
        pictures = raw.get("pictures","none")
        ref, point, index = (raw.get(key) for key in ("picture_ref","pixel","candidate_index"))
        has_ref = type(ref) is str and ref.startswith("visible-seam:") and _SHA.fullmatch(ref[13:])
        if (pictures not in VIEWS or ("pixel" in raw and not _sequence(point,2,lambda i:type(i) is int and 0 <= i < 1440))
                or ("candidate_index" in raw and not (type(index) is int and 1 <= index <= 3))
                or (point is not None and not has_ref) or (index is not None and (not has_ref or pictures != "detail"))
                or (pictures == "detail" and (point is None) == (index is None))
                or ("picture_ref" in raw and not has_ref)):
            raise ValueError("visible_seam_pixel_or_detail_needs_current_picture")
        return {**raw, "pictures":pictures}
    if (type(raw) is not dict or raw.keys() - {"op", "session_id", "pictures", "observation_ref", "candidate_index"}
            or raw.get("op") != OP or raw.get("session_id", default_session) != session):
        raise ValueError("coarse_eye_read_only_operation_required")
    pictures = raw.get("pictures", "none")
    if pictures not in VIEWS:
        raise ValueError("coarse_eye_picture_view_invalid")
    if pictures == "detail":
        ref, index = raw.get("observation_ref"), raw.get("candidate_index")
        if type(ref) is not str or not ref.startswith("coarse-eye:") or len(ref) != 75 or type(index) is not int or not 1 <= index <= 3:
            raise ValueError("coarse_eye_detail_requires_current_candidate_reference")
    elif "candidate_index" in raw or "observation_ref" in raw:
        raise ValueError("coarse_eye_detail_fields_require_detail")
    return {**raw, "pictures": pictures}


def response_images(value, root):
    visuals = value.pop("_coarse_eye_images", [])
    if not visuals:
        return value, []
    expected = value["observation_ref"].split(":", 1)[1]
    if not _SHA.fullmatch(expected):
        raise ValueError("coarse_eye_image_observation_identity_invalid")
    root = root.resolve(strict=True)
    public_root = root / "open_coarse_eye_images"
    public_root.mkdir(exist_ok=True)
    images, blocks, originals = [], [], []
    for image in visuals:
        if image["view"] not in ("portrait", "target_angle") or image["role"] != image["view"] or image["observation_sha256"] != expected:
            raise ValueError("coarse_eye_image_roles_unverified")
        path = Path(image["path"]).resolve(strict=True)
        if not path.is_file() or not path.is_relative_to(root) or path.suffix != ".png":
            raise ValueError("coarse_eye_image_scope_unverified")
        with path.open("rb") as stream:
            data = stream.read(_MAX_IMAGE+1)
        if (len(data) > _MAX_IMAGE or len(data) != image["bytes"] or sha256(data).hexdigest() != image["sha256"]
                or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") or len(data) < 24
                or unpack(">II", data[16:24]) != (image["width"], image["height"])):
            raise ValueError("coarse_eye_original_image_unverified")
        blocks.append({"type":"image", "mimeType":"image/png", "data": b64encode(data).decode("ascii")})
        originals.append((image, path))
        images.append({k: image[k] for k in ("role", "width", "height", "sha256", "camera", "original_crop")})
    saved = {"preview_sha256": expected, "before_sha256": value["armed_source_file_sha256"]}
    return {**value, "images": images, "originals_delivery": deliver(public_root, saved, originals)}, blocks
