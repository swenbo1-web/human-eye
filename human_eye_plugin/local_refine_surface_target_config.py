"""The ordinary, read-only target assessment has no caller-supplied chart or pose."""
from copy import deepcopy
from hashlib import sha256
import json
from math import hypot, isfinite

from .local_refine_coarse_eye_config import _SHA, _camera, validate as validate_observation


OP = "assess_surface_target"
REF_PREFIX = "skin-target:"


def _number(value):
    return type(value) in (float, int) and isfinite(value)


def _row(value, length):
    return type(value) is list and len(value) == length and all(_number(x) for x in value)


def validate(raw):
    fields = {"observation", "target", "peers", "peer_oblique", "span_world", "repeat_u", "calibration", "calibration_sha256"}
    if type(raw) is not dict or set(raw) != fields:
        raise ValueError("surface_target_trusted_chart_required")
    obs = validate_observation(raw["observation"])
    size = obs["cameras"]["front"]["full_resolution"][0]
    if (type(raw["peers"]) is not list or not 1 <= len(raw["peers"]) <= 7
            or not _camera(raw["peer_oblique"])
            or raw["peer_oblique"]["full_resolution"] != obs["cameras"]["front"]["full_resolution"]
            or not _number(raw["span_world"]) or not 1e-5 <= raw["span_world"] <= 20.
            or not _number(raw["repeat_u"]) or not 1e-6 <= raw["repeat_u"] <= .02):
        raise ValueError("surface_target_scale_or_pair_count_invalid")
    for item in [raw["target"], *raw["peers"]]:
        if (type(item) is not dict or set(item) != {"origin_px", "u_px", "v_px"}
                or not all(_row(row, 2) for row in item.values())
                or not all(0 <= coord < size for coord in item["origin_px"])
                or not all(20. <= hypot(*row) <= 1.5 * size for row in (item["u_px"], item["v_px"]))
                or item["v_px"][1] <= 0.
                or abs(item["u_px"][0]*item["v_px"][1] - item["u_px"][1]*item["v_px"][0]) < 100.):
            raise ValueError("surface_target_chart_axes_invalid")
    splits = [item["origin_px"][0] for item in (raw["target"], *raw["peers"])]
    if any((x - splits[0]) * raw["target"]["u_px"][0] >= 0. for x in splits[1:]):
        raise ValueError("surface_target_opposite_anatomical_side_required")
    c = raw["calibration"]
    if (type(c) is not dict or set(c) - {"half_band_u", "prior"}
            or type(c.get("half_band_u")) is not dict or set(c["half_band_u"]) != {"ring", "paired", "modes"}
            or not all(_number(v) and 0 < v <= 1. for v in c["half_band_u"].values())
            or type(raw["calibration_sha256"]) is not str or not _SHA.fullmatch(raw["calibration_sha256"])):
        raise ValueError("surface_target_calibration_invalid")
    if sha256(json.dumps(c, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest() != raw["calibration_sha256"]:
        raise ValueError("surface_target_calibration_digest_changed")
    prior = c.get("prior")
    if prior is not None and (type(prior) is not dict or set(prior) != {"mean", "modes"}
            or not _row(prior["mean"], 10) or type(prior["modes"]) is not list
            or len(prior["modes"]) != 2 or not all(_row(mode, 10) for mode in prior["modes"])):
        raise ValueError("surface_target_shape_prior_invalid")
    return deepcopy(raw)


def tool_schema(tool, session):
    tool["description"] = (
        "Assess a registered under-eye patch on the actual current skin, using the visible surroundings "
        "and the same-pose opposite eye when they agree. This is read-only. The summary gives a conditional "
        "outward height range and support, including what cannot be determined. Use detail=sections to "
        "inspect the unfit horizontal and cheekward transects, and pictures=overview for original full "
        "and oblique views. Forward the real PNG content blocks in Code Mode with image(block), not base64 "
        "or text. Share the returned original links. A conditional range does not grant write permission."
    )
    tool["inputSchema"] = {"type": "object", "additionalProperties": False,
        "required": ["op", "session_id"], "properties": {
            "op": {"const": OP}, "session_id": {"const": session},
            "pictures": {"enum": ["none", "overview"], "default": "none"},
            "detail": {"enum": ["summary", "sections"], "default": "summary"},
            "assessment_ref": {"type": "string", "description": "Optional exact previously read draft reference."},
        }}
    return tool


def arguments(raw, default_session, session):
    if (type(raw) is not dict or set(raw) - {"op", "session_id", "pictures", "detail", "assessment_ref"}
            or raw.get("op") != OP or raw.get("session_id", default_session) != session
            or raw.get("pictures", "none") not in ("none", "overview")
            or raw.get("detail", "summary") not in ("summary", "sections")):
        raise ValueError("surface_target_read_only_arguments_required")
    if "assessment_ref" in raw:
        ref = raw["assessment_ref"]
        if type(ref) is not str or not ref.startswith(REF_PREFIX) or not _SHA.fullmatch(ref[len(REF_PREFIX):]):
            raise ValueError("surface_target_assessment_reference_invalid")
    return {**raw, "session_id": session, "pictures": raw.get("pictures", "none"),
            "detail": raw.get("detail", "summary")}
