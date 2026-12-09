"""Bind a read-only garment contact observation to one private source and schedule."""
from copy import deepcopy
import re

from .local_refine_appearance_config import SHA, camera, number, pin


KEY = "posed_garment_contact"
INSPECT = "inspect_garment_contact"
VIEW = "view_garment_contact"


def _name(item):
    return type(item) is str and 0 < len(item.encode("utf8")) <= 160


def config(settings, workspace, output):
    required = {"scene", "objects", "rig", "action", "fps", "units_m", "schedule", "registration", "photos"}
    if type(settings) is not dict or set(settings) != required:
        raise ValueError("posed_contact_trusted_registration_required")
    objects, schedule = settings["objects"], settings["schedule"]
    if (not _name(settings["scene"]) or type(objects) is not dict or set(objects) != {"sleeve", "arm"}
            or not all(map(_name, objects.values())) or (settings["rig"] is None) != (settings["action"] is None)
            or settings["rig"] is not None and not all(_name(settings[k]) for k in ("rig", "action"))
            or not number(settings["units_m"]) or not 0 < settings["units_m"] <= 100
            or not number(settings["fps"]) or not 0 < settings["fps"] <= 480
            or type(schedule) is not list or not 1 <= len(schedule) <= 12
            or any(not number(v) or abs(v) > 100_000 or v * 128 != int(v * 128) for v in schedule)
            or schedule != sorted(set(schedule))):
        raise ValueError("posed_contact_source_scope_or_schedule_unverified")
    photos = settings["photos"]
    if type(photos) is not list or len(photos) > 18:
        raise ValueError("posed_contact_registered_photo_limit")
    listed = set()
    views = []
    for row in photos:
        keys = {"frame", "role", "camera", "file", "pose_sha256"}
        if (type(row) is not dict or set(row) != keys or not number(row["frame"]) or row["frame"] not in schedule
                or row["role"] not in ("front", "oblique") or (row["frame"], row["role"]) in listed
                or type(row["pose_sha256"]) is not str or not SHA.fullmatch(row["pose_sha256"])):
            raise ValueError("posed_contact_photo_registration_unverified")
        listed.add((row["frame"], row["role"]))
        views.append({**row, "file": pin(row["file"], ".png", workspace, output), "camera": camera(row["camera"])})
    return {**deepcopy(settings), "photos": views,
            "registration": pin(settings["registration"], ".npz", workspace, output)}


def tool_schema(tool):
    schema = tool["inputSchema"]
    schema["required"] = ["op", "session_id"]
    session = schema["properties"]["session_id"]
    schema["properties"] = {
        "session_id": session, "op": {"enum": [INSPECT, VIEW]},
        "start_frame": {"type": "number", "description": "Start of the requested frame range."},
        "end_frame": {"type": "number", "description": "End of the requested frame range."},
        "include_originals": {"type": "boolean", "description": "Return same-view original photos for this observation."},
        "observation_ref": {"type": "string", "description": "For view_garment_contact, use the current signed observation."},
    }
    tool["description"] = (
        "Check a registered sleeve and bare arm in an animation. Use inspect_garment_contact with the requested "
        "start_frame and end_frame and include_originals=true when the user wants pictures. The tool samples "
        "only registered real poses and names every tested or unobserved part of the timeline. For each witnessed "
        "transverse crossing, boundary touch, or small positive gap, use the two original surface faces and their "
        "geometry evidence. Report what the actual samples show, including covered or ambiguous images and the "
        "unknown interval between samples. The surfaces give no cloth thickness or solid penetration depth. "
        "Display the returned image blocks and use originals_delivery.files for links the user can open. "
        "Use view_garment_contact to reopen this exact observation's photos. All operations are read-only."
    )
    return tool


def request(args, default, session):
    if type(args) is not dict or args.get("op") not in (INSPECT, VIEW) or args.get("session_id", default) != session:
        raise ValueError("posed_contact_operation_or_session_invalid")
    extra = set(args) - {"op", "session_id"}
    if args["op"] == VIEW:
        ref = args.get("observation_ref")
        if (extra != {"observation_ref"} or type(ref) is not str
                or re.fullmatch(r"local-refine-posed-contact:[0-9a-f]{32}", ref) is None):
            raise ValueError("posed_contact_observation_reference_invalid")
        return dict(args)
    fields = {"start_frame", "end_frame"}
    if extra - fields - {"include_originals"} or type(args.get("include_originals", False)) is not bool:
        raise ValueError("posed_contact_arguments_invalid")
    if extra & fields and (not fields <= extra or not all(number(args[k]) for k in fields)
                           or not -100_000 <= args["start_frame"] <= args["end_frame"] <= 100_000):
        raise ValueError("posed_contact_requested_range_invalid")
    return dict(args)
