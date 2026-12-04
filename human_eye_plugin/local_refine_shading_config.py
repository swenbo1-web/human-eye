"""Trusted skin-shading registration and its ordinary public operations."""
from copy import deepcopy
from math import isfinite
import re


FIELDS = {
    "assess_shading": set(),
    "preview_shading": {"assessment_ref", "reference_id"},
    "view_preview": {"preview_ref"},
    "review": {"preview_ref"},
    "revert": {"preview_ref"},
    "commit": {"preview_ref", "review_ref", "operation_id", "delivery"},
    "verify_delivery": {"operation_id"},
}
VIEWS = ("detail", "portrait", "complete", "closeup")
DECISION_PICTURES = (("closeup", "before"), ("closeup", "preview"),
                     ("target_angle", "preview"), ("portrait", "preview"))
AMOUNTS = {"half": .5, "full": 1.}
CHORD_RESOLUTION_MM = .008
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
SHA = re.compile(r"[a-f0-9]{64}\Z")


def vector(value):
    return (type(value) is list and len(value) == 3
            and all(type(v) in (int, float) and isfinite(v) for v in value))


def indices(values, size):
    return (type(values) is list and 0 < len(values) <= size
            and all(type(v) is int and 0 <= v < 1_000_000 for v in values)
            and len(set(values)) == len(values))


def chord_reading(shape):
    """Keep the signed metric and make the limited measurement readable independently."""
    covered = len(shape.get("samples", ()))
    depth = shape.get("center_recess_mm")
    if shape["status"] != "measured" or covered != 3 or depth is None or not isfinite(depth):
        direction, magnitude = "unknown", None
    else:
        magnitude = abs(depth)
        if magnitude <= CHORD_RESOLUTION_MM:
            direction = "within_resolution"
        else:
            direction = "inward" if depth > 0 else "outward"
    return {**shape, "chord_comparison": {
        "direction": direction, "magnitude_mm": magnitude, "resolution_mm": CHORD_RESOLUTION_MM,
        "reference": "straight line joining this section's two observed endpoints",
        "coverage": {"verified_samples": covered, "required_samples": 3, "interval_between_samples": "unknown"},
        "limit": "This local shape measurement does not identify the cause of the visible shading or a desired target depth.",
    }}


def validate(settings):
    if type(settings) is dict and set(settings) == {"automatic", "writable"}:
        from .local_refine_coarse_eye_config import validate as coarse_settings

        automatic = coarse_settings(settings["automatic"])
        if type(settings["writable"]) is not bool or automatic["arm"] != "rules" or "weights" in automatic:
            raise ValueError("local_refine_shading_automatic_scope_invalid")
        return {"automatic": automatic, "writable": settings["writable"]}
    if (type(settings) is not dict or set(settings) != {"patches"}
            or type(settings["patches"]) is not list or not 1 <= len(settings["patches"]) <= 4):
        raise ValueError("local_refine_shading_registered_patches_required")
    source_ids = set()
    keys = {"triangle", "polygon", "corners", "anchor_loops", "barycentric", "material_slot",
            "geometry_axis", "geometry_halfspan_mm", "reference", "permission"}
    for patch in settings["patches"]:
        if (type(patch) is not dict or set(patch) != keys
                or any(type(patch[key]) is not int or patch[key] < 0 for key in ("triangle", "polygon", "material_slot"))
                or patch["triangle"] in source_ids
                or any(not indices(patch[key], 3) or len(patch[key]) != 3 for key in ("corners", "anchor_loops"))
                or not vector(patch["barycentric"]) or min(patch["barycentric"]) < 0
                or abs(sum(patch["barycentric"]) - 1.) > 1e-5 or not vector(patch["geometry_axis"])
                or type(patch["geometry_halfspan_mm"]) not in (int, float)
                or not .5 <= patch["geometry_halfspan_mm"] <= 5.):
            raise ValueError("local_refine_shading_native_patch_invalid")
        source_ids.add(patch["triangle"])
        reference, permission = patch["reference"], patch["permission"]
        if reference is not None:
            if (type(reference) is not dict or set(reference) != {"id", "source_sha256", "kind", "directions"}
                    or type(reference["id"]) is not str or not TOKEN.fullmatch(reference["id"])
                    or type(reference["source_sha256"]) is not str or not SHA.fullmatch(reference["source_sha256"])
                    or reference["kind"] not in ("historical_same_skin", "approved_same_pose")
                    or type(reference["directions"]) is not list or len(reference["directions"]) > 32
                    or not all(type(row) is dict and set(row) == {"loop", "normal"}
                               and type(row["loop"]) is int and 0 <= row["loop"] < 1_000_000
                               and vector(row["normal"]) and .98 <= sum(v*v for v in row["normal"]) <= 1.02
                               for row in reference["directions"])
                    or len({row["loop"] for row in reference["directions"]}) != len(reference["directions"])):
                raise ValueError("local_refine_shading_reference_invalid")
        if permission is not None:
            if (type(permission) is not dict or set(permission) != {"id", "loops"}
                    or type(permission["id"]) is not str or not TOKEN.fullmatch(permission["id"])
                    or not indices(permission["loops"], 32)):
                raise ValueError("local_refine_shading_permission_invalid")
            if reference is not None and not {row["loop"] for row in reference["directions"]} <= set(permission["loops"]):
                raise ValueError("local_refine_shading_reference_scope_mismatch")
    return deepcopy(settings)


def tool_schema(tool, *, automatic=False):
    properties = tool["inputSchema"]["properties"]
    keys = {field for names in FIELDS.values() for field in names} | {"op", "session_id", "view_set", "region_ref", "amount"}
    for key in set(properties) - keys:
        del properties[key]
    properties["op"]["enum"] = list(FIELDS)
    properties["view_set"] = {"enum": list(VIEWS)}
    properties["assessment_ref"] = {"type": "string", "description": "Use the current assess_shading receipt."}
    properties["reference_id"] = {"type": "string", "description": "Use the reference explicitly approved for this skin."}
    properties["amount"] = {"type": "string", "enum": list(AMOUNTS), "default": "full",
                            "description": "On preview_shading only, select half or full angular movement toward the registered reference."}
    tool["description"] = (
        "Inspect or preview a skin shading adjustment in this editable Blender copy. Call assess_shading without "
        "a region to inspect the current draft or locate the registered patch. Use the returned scene_observe request to obtain "
        "the current full region_ref, then assess_shading to distinguish remaining geometry depth, material and "
        "visibility limits, and a supported difference in surface shading direction. An assessment never edits. "
        "Only if this task permits a shading preview, follow the returned preview_shading request. It preserves "
        "eye shape. View the exact draft, review, and select commit or revert. Protected or occluded skin stays fixed."
    )
    if automatic:
        properties["op"]["enum"] += ["diagnose_visible_seam"]
        properties["view_set"]["enum"].append("decision")
        properties["pictures"] = {"enum": ["none", "overview", "detail"]}
        properties["picture_ref"] = {"type": "string"}
        properties["pixel"] = {"type": "array", "minItems": 2, "maxItems": 2,
                               "items": {"type": "integer", "minimum": 0, "maximum": 1439}}
        properties["candidate_index"] = {"type": "integer", "minimum": 1, "maximum": 3}
        tool["description"] = (
            "For a possible local shading defect, start assess_shading without a region. Follow its native scene_observe "
            "request once, then give the returned current region_ref directly to assess_shading. Only its try_shading "
            "action supports trying a shading preview, if explicitly allowed. For an optical overview use "
            "diagnose_visible_seam with pictures=overview. On the exact draft follow look_for_decision for the original "
            "local before/current, current oblique and whole-face images. In a tool script display every image content "
            "block with image(block) and print only the text block; printing the whole reply or image metadata does not "
            "display the pictures. Compare the images, then follow review and explicitly choose save_if_selected or revert. "
            "Use originals_delivery.files markdown_link values in the reply. The center reading is relative to the line "
            "through two same-layer skin samples; use its explicit inward/outward direction and treat ideal depth as unknown."
        )
    return tool


def request(args, default_session, session, *, automatic=False):
    if automatic and type(args) is dict and args.get("op") == "diagnose_visible_seam":
        from .local_refine_coarse_eye_config import arguments

        return arguments(args,default_session,session,visible_seam=True)
    if type(args) is not dict or type(args.get("op")) is not str or args["op"] not in FIELDS:
        raise ValueError("local_refine_choose_registered_shading_operation")
    if args.get("session_id", default_session) != session:
        raise ValueError("local_refine_session_is_not_editable")
    op = args["op"]
    names = set(args) - {"op", "session_id"}
    optional = {"view_preview": {"view_set"}, "assess_shading": {"region_ref"},
                "preview_shading": {"amount"}}.get(op, set())
    if not FIELDS[op] <= names or names - FIELDS[op] - optional:
        raise ValueError("local_refine_operation_arguments_invalid")
    for key in names - {"region_ref", "view_set"}:
        if type(args[key]) is not str or not args[key].strip() or len(args[key].encode("utf8")) > 256:
            raise ValueError("local_refine_shading_argument_invalid")
    if op == "assess_shading" and "region_ref" in args and type(args["region_ref"]) is not dict:
        raise ValueError("local_refine_current_region_reference_required")
    views = (*VIEWS, "decision") if automatic else VIEWS
    if op == "view_preview" and args.get("view_set", "complete") not in views:
        raise ValueError("local_refine_registered_visual_review_or_view_set_unavailable")
    if op == "preview_shading" and args.get("amount", "full") not in AMOUNTS:
        raise ValueError("local_refine_shading_amount_invalid")
    if ("operation_id" in args and not TOKEN.fullmatch(args["operation_id"])
            or op == "commit" and args["delivery"] != "save_copy_and_reopen"):
        raise ValueError("local_refine_commit_requires_operation_identity_and_delivery")
    return {**args, **({"view_set": args.get("view_set", "complete")} if op == "view_preview" else {})}
