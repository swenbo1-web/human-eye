"""Trusted configuration and tool arguments for the local appearance editor."""
from copy import deepcopy
from math import isfinite
from pathlib import Path

from .local_refine_shading_config import SHA, TOKEN


FIELDS = {
    "assess_skin_appearance": set(),
    "preview_skin_colour": {"assessment_ref", "reference_id"},
    "view_preview": {"preview_ref", "view_set"},
    "review": {"preview_ref"},
    "commit": {"preview_ref", "review_ref", "operation_id", "delivery"},
    "revert": {"preview_ref"},
    "verify_delivery": {"operation_id"},
}
PHOTO_VIEWS = ("front", "oblique")
PHOTO_ROLES = ("front_before", "front_preview", "target_angle_before", "target_angle_preview")
CHECKS = {"independent_blender_process", "same_registered_pose", "same_editable_mesh_and_keys",
          "same_selected_material_and_images", "only_permitted_material_assignments",
          "paint_off_reads_original_image", "paint_restored_exact"}


def pin(row, suffix, workspace, output):
    if (type(row) is not dict or set(row) != {"path", "sha256"}
            or type(row["path"]) is not str or type(row["sha256"]) is not str
            or not SHA.fullmatch(row["sha256"])):
        raise ValueError("local_refine_colour_source_pin_required")
    path = Path(row["path"]).resolve(strict=True)
    if not path.is_file() or not path.is_relative_to(workspace) or path.is_relative_to(output) or path.suffix != suffix:
        raise ValueError("local_refine_colour_source_outside_owned_input")
    return {"path": str(path), "sha256": row["sha256"]}


def number(value):
    return type(value) in (float, int) and isfinite(value)


def camera(row):
    if type(row) is not dict or set(row) != {"world_camera", "scale", "full_resolution"}:
        raise ValueError("local_refine_colour_requires_pinned_orthographic_camera")
    matrix, size = row["world_camera"], row["full_resolution"]
    if (type(matrix) is not list or len(matrix) != 4
            or any(type(line) is not list or len(line) != 4 or not all(map(number, line)) for line in matrix)
            or matrix[3] != [0, 0, 0, 1] or not number(row["scale"]) or not 0 < row["scale"] <= 10
            or type(size) is not list or len(size) != 2 or size[0] != size[1]
            or type(size[0]) is not int or not 32 <= size[0] <= 1440):
        raise ValueError("local_refine_colour_requires_pinned_orthographic_camera")
    return deepcopy(row)


def configuration(settings, workspace, output):
    fields = {"object_name", "material_slot", "uv_map", "frame", "units_m", "current_native",
              "current_texture_sha256", "photos", "reference", "writable_polygons"}
    if type(settings) is not dict or set(settings) != fields:
        raise ValueError("local_refine_colour_trusted_registration_required")
    for key in ("object_name", "uv_map"):
        if type(settings[key]) is not str or not 0 < len(settings[key]) <= 128:
            raise ValueError("local_refine_colour_trusted_registration_required")
    frame, scope, mat = settings["frame"], settings["writable_polygons"], settings["material_slot"]
    if (type(frame) is not list or len(frame) != 2 or type(frame[0]) is not int
            or not number(frame[1]) or not 0 <= frame[1] < 1
            or not number(settings["units_m"]) or settings["units_m"] <= 0
            or type(mat) is not int or not 0 <= mat < 256 or type(settings["current_texture_sha256"]) is not str
            or not SHA.fullmatch(settings["current_texture_sha256"]) or type(scope) is not list
            or len(scope) > 256 or any(type(i) is not int or not 0 <= i < 300_000 for i in scope)
            or len(set(scope)) != len(scope)):
        raise ValueError("local_refine_colour_trusted_scope_required")
    photos = settings["photos"]
    if type(photos) is not dict or set(photos) != set(PHOTO_VIEWS):
        raise ValueError("local_refine_colour_two_registered_photos_required")
    views = {key: {"file": pin(photos[key]["file"], ".png", workspace, output),
                   "camera": camera(photos[key]["camera"])} for key in PHOTO_VIEWS}
    ref = settings["reference"]
    if type(ref) is dict and "photos" in ref:
        if (set(ref) != {"id", "native", "photos", "registration", "trusted_for_restoration", "restoration_requested"}
                or type(ref["id"]) is not str or not TOKEN.fullmatch(ref["id"])
                or type(ref["trusted_for_restoration"]) is not bool or type(ref["restoration_requested"]) is not bool
                or type(ref["photos"]) is not dict or set(ref["photos"]) != set(PHOTO_VIEWS)):
            raise ValueError("local_refine_colour_photo_registration_invalid")
        ref = {**ref, "native": pin(ref["native"], ".npz", workspace, output),
               "registration": pin(ref["registration"], ".json", workspace, output),
               "photos": {role: {"file": pin(record["file"], ".png", workspace, output),
                                 "camera": camera(record["camera"])} for role, record in ref["photos"].items()}}
    elif ref is not None:
        if (type(ref) is not dict or set(ref) != {"id", "native", "texture", "owner_blend_sha256", "trusted_for_restoration"}
                or type(ref["id"]) is not str or not TOKEN.fullmatch(ref["id"])
                or type(ref["owner_blend_sha256"]) is not str or not SHA.fullmatch(ref["owner_blend_sha256"])
                or type(ref["trusted_for_restoration"]) is not bool):
            raise ValueError("local_refine_colour_reference_registration_invalid")
        ref = {**ref, "native": pin(ref["native"], ".npz", workspace, output),
               "texture": pin(ref["texture"], ".png", workspace, output)}
    return {**deepcopy(settings), "photos": views, "reference": ref,
            "current_native": pin(settings["current_native"], ".npz", workspace, output)}


def tool_schema(tool):
    props = tool["inputSchema"]["properties"]
    for name in set(props) - {"op", "session_id", "preview_ref", "review_ref", "operation_id", "delivery"}:
        del props[name]
    props["op"]["enum"] = list(FIELDS)
    props.update(picture_ref={"type": "string", "description": "The actual image from the current appearance gallery."},
                 box={"type": "object", "required": ["x1", "y1", "x2", "y2"], "additionalProperties": False,
                      "properties": {k: {"type": "integer", "minimum": 0} for k in ("x1", "y1", "x2", "y2")}},
                 reference_id={"type": "string", "description": "A registered same-surface source from this gallery."},
                 compare_surround_reference={"type": "boolean", "description":
                     "Use true with picture_ref, box and reference_id to measure both protection options before choosing. Read only."},
                 protection={"enum": ["material_and_improvement", "exact_photo"], "description":
                     "Only for preview_skin_colour after comparison. material_and_improvement keeps the surrounding materials intact and accepts verified optical improvement. exact_photo requires every off-box pixel to stay identical."},
                 preserve_outside_photo_pixels={"type": "boolean", "description":
                     "Legacy early lock for an explicit pixel-identical requirement. Omit for a neutral comparison. Once set true, it cannot be relaxed."},
                 assessment_ref={"type": "string"}, view_set={"enum": ["decision"]})
    tool["description"] = (
        "Inspect skin changes. Start assess_skin_appearance without a box for original photos and references. "
        "Measure first with assess_skin_appearance(picture_ref, box, reference_id, compare_surround_reference=true). "
        "Leave protection undecided until you see the two same-light predictions. Protecting surrounding skin "
        "material differs from keeping every off-box photo pixel identical, since light can bounce. "
        "After inspection use the user's requirement to choose a returned preview_skin_colour request or stop. "
        "If intent is unclear, ask before editing. An explicit exact-photo lock cannot be undone. "
        "The assessment is read-only. Blender can still offer one authorized reversible colour trial. View the "
        "exact draft with view_preview (decision). Forward each returned image as an image to see the original, "
        "then review. Explicitly preserve it with the returned commit request or revert. For a verified save, "
        "give the user the five user_delivery.links. Original photos come from registration, never the before "
        "renders. Unknown causes, healthy tissue and lighting or geometric changes "
        "do not authorize a colour edit."
    )
    return tool


def request(args, default, session):
    if type(args) is not dict or type(args.get("op")) is not str or args["op"] not in FIELDS:
        raise ValueError("local_refine_choose_registered_appearance_operation")
    if args.get("session_id", default) != session:
        raise ValueError("local_refine_session_is_not_editable")
    op = args["op"]
    fields = set(args) - {"op", "session_id"}
    booleans = {"preserve_outside_photo_pixels", "compare_surround_reference"}
    optional = {"picture_ref", "box", "reference_id"} | booleans if op == "assess_skin_appearance" else set()
    if op == "preview_skin_colour":
        optional = {"protection"}
    if not FIELDS[op] <= fields or fields - FIELDS[op] - optional:
        raise ValueError("local_refine_appearance_arguments_invalid")
    if op == "assess_skin_appearance" and fields:
        box = args.get("box")
        if ("picture_ref" not in fields or type(box) is not dict or set(box) != {"x1", "y1", "x2", "y2"}
                or any(type(v) is not int for v in box.values())
                or not (0 <= box["x1"] < box["x2"] <= 1440 and 0 <= box["y1"] < box["y2"] <= 1440)):
            raise ValueError("local_refine_appearance_box_and_photo_required")
    if (any(type(args[k]) is not bool for k in fields & booleans)
            or ("protection" in args and args["protection"] not in ("material_and_improvement", "exact_photo"))
            or args.get("compare_surround_reference") is True and "reference_id" not in fields
            or any(type(args[k]) is not str or not 0 < len(args[k]) <= 160 for k in fields - {"box"} - booleans)):
        raise ValueError("local_refine_appearance_arguments_invalid")
    if (op == "commit" and args["delivery"] != "save_copy_and_reopen"
            or "operation_id" in args and not TOKEN.fullmatch(args["operation_id"])
            or op == "view_preview" and args["view_set"] != "decision"):
        raise ValueError("local_refine_appearance_arguments_invalid")
    return dict(args)
