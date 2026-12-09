"""Trusted registration for the same-side trial and read-only review."""
from copy import deepcopy
from math import hypot, isfinite
from pathlib import Path

from .local_refine_coarse_eye_config import _SHA, validate as validate_observation


OP = "measure_same_side_surface"
DETAILS = ("summary", "horizontal", "vertical")
PICTURES = ("none", "overview")
REFERENCES = ("same-side:", "same-side-review:")


def _digest(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def bounds(data, config):
    fields = {"held", "repeat_mm", "historical_blend_sha256"}
    if (type(data) is not dict or not fields <= data.keys() or data.keys() - fields - {"material_continuity", "transition_dose"}
            or ("material_continuity" in data and
                data["material_continuity"] != "reindexed_intact_faces_or_interior_fans")):
        raise ValueError("same_side_native_reference_required")
    held = data["held"]
    err = data["repeat_mm"]
    sha = data["historical_blend_sha256"]
    if (type(held) is not list or not 8 <= len(held) <= 2048 or len(set(held)) != len(held)
            or any(type(item) is not int or item < 0 for item in held)
            or bool(set(held) & (set(config["support"]) | set(config["licensed"])))
            or bool(set(config["support"]) & set(config["licensed"]))
            or type(err) not in (float, int) or not isfinite(err) or not .001 <= err <= .10
            or not _digest(sha)):
        raise ValueError("same_side_invalid_independent_pose_or_bound")
    if "transition_dose" in data:
        dose = data["transition_dose"]
        if ("material_continuity" in data or config["method"] != "same_side_continuous"
                or type(dose) is not dict or set(dose) != {"total_mm", "peak_mm"}
                or any(type(dose[key]) not in (float, int) or not 0 < dose[key] <= config[key]
                       for key in ("total_mm", "peak_mm"))):
            raise ValueError("same_side_transition_dose_outside_existing_permit")
    return data


def _checked_file(path, maximum):
    if type(path) is not str or not Path(path).is_absolute():
        raise ValueError("same_side_review_trusted_file_required")
    source = Path(path).resolve(strict=True)
    if not source.is_file() or not 0 < source.stat().st_size <= maximum:
        raise ValueError("same_side_review_trusted_file_size_invalid")
    return str(source)


def _point(value):
    return type(value) is list and len(value) == 3 and all(
        type(x) in (int, float) and isfinite(x) for x in value)


def validate(raw):
    if type(raw) is not dict or "observation" not in raw or "history" not in raw:
        raise ValueError("same_side_review_trusted_registration_required")
    config = deepcopy(raw)
    config["observation"] = validate_observation(raw["observation"])
    history = config["history"]
    if config.get("mode") == "same_topology":
        if (set(config) != {"observation", "history", "mode", "fit", "held", "evaluate", "repeat_mm", "pose_hint"}
                or config["pose_hint"] not in ("same_pose", "changed_expression")
                or type(config["repeat_mm"]) not in (int, float) or not 0 < config["repeat_mm"] <= 2
                or type(history) is not dict or set(history) != {"path", "sha256", "bytes"}
                or not _digest(history["sha256"]) or type(history["bytes"]) is not int):
            raise ValueError("same_side_review_same_topology_registration_invalid")
        history["path"] = _checked_file(history["path"], 32 * 1024**2)
        if history["bytes"] != Path(history["path"]).stat().st_size:
            raise ValueError("same_side_history_size_changed")
        rows = [config[key] for key in ("fit", "held", "evaluate")]
        if any(type(group) is not list or len(group) > 2048
               or any(type(i) is not int or not 0 <= i < 160_000 for i in group) for group in rows):
            raise ValueError("same_side_review_invalid_native_points")
        indices = [index for group in rows for index in group]
        if len(indices) != len(set(indices)):
            raise ValueError("same_side_review_fit_and_held_points_must_be_disjoint")
        return config

    if (set(config) != {"observation", "centre_world", "horizontal_world", "cheekward_world",
                       "line_length_mm", "history", "current_lineage"}
            or not _point(config["centre_world"])
            or not all(_point(config[axis]) and abs(hypot(*config[axis]) - 1.) <= 1e-6
                       for axis in ("horizontal_world", "cheekward_world"))
            or type(config["line_length_mm"]) not in (int, float) or not 0 < config["line_length_mm"] <= 50
            or type(history) is not dict or set(history) != {"arrays_path", "arrays_sha256", "archive_path",
                "archive_sha256", "archive_has_face_material_ids", "origin_key"}
            or type(history["archive_has_face_material_ids"]) is not bool
            or type(history["origin_key"]) is not str or not 0 < len(history["origin_key"]) <= 160
            or not all(_digest(history[key]) for key in ("arrays_sha256", "archive_sha256"))):
        raise ValueError("same_side_review_historical_topology_registration_invalid")
    lineage = config["current_lineage"]
    if type(lineage) is not dict or set(lineage) != {"path", "sha256"} or not _digest(lineage["sha256"]):
        raise ValueError("same_side_review_current_lineage_required")
    history["arrays_path"] = _checked_file(history["arrays_path"], 32 * 1024**2)
    history["archive_path"] = _checked_file(history["archive_path"], 32 * 1024**2)
    lineage["path"] = _checked_file(lineage["path"], 32 * 1024**2)
    return config


def tool_schema(tool, session):
    tool["description"] = (
        "Read the eye-underlay surface of the current registered draft against the older same-side source. "
        "Read the summary for current and historical evidence, shape or pose differences, coverage and unknowns. "
        "Request horizontal or vertical detail for individual observations, or pictures=overview for original "
        "front and oblique images. In Code Mode forward actual PNG blocks with image(block) and share the "
        "returned original links. This review has no editing permission."
    )
    tool["inputSchema"] = {"type": "object", "additionalProperties": False,
        "required": ["op", "session_id"], "properties": {
            "op": {"const": OP}, "session_id": {"const": session},
            "pictures": {"enum": list(PICTURES), "default": "none"},
            "detail": {"enum": list(DETAILS), "default": "summary"},
            "assessment_ref": {"type": "string", "description": "Optional exact previous assessment reference."},
        }}
    return tool


def arguments(raw, default_session, session):
    if (type(raw) is not dict or set(raw) - {"op", "session_id", "pictures", "detail", "assessment_ref"}
            or raw.get("op") != OP or raw.get("session_id", default_session) != session
            or raw.get("pictures", "none") not in PICTURES or raw.get("detail", "summary") not in DETAILS):
        raise ValueError("same_side_review_read_only_arguments_required")
    if "assessment_ref" in raw:
        ref = raw["assessment_ref"]
        if type(ref) is not str or not any(ref.startswith(prefix) and _digest(ref[len(prefix):])
                                           for prefix in REFERENCES):
            raise ValueError("same_side_review_assessment_reference_invalid")
    return {**raw, "session_id": session, "pictures": raw.get("pictures", "none"),
            "detail": raw.get("detail", "summary")}
