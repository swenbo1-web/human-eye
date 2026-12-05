"""Wire contract for selecting skin in an actual registered gallery image."""
from base64 import b64encode
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path


GALLERY = "reference_gallery"
COMPARE = "compare_reference"
FEATURES = ("horizontal_relief", "cheekward_slope")
PROTECTION = ("lower_lid", "contralateral_eye", "other_skin")
BOX_EDGES = ("x1", "y1", "x2", "y2")
BOX_MIN_SPAN = 8
BOX_MAX_SPAN = 511


def is_regional(args):
    return any("box" in args[role] for role in ("target", "reference"))


def checked_bytes(pin, limit):
    if set(pin) != {"path", "sha256", "bytes"} or type(pin["bytes"]) is not int or not 0 < pin["bytes"] <= limit:
        raise ValueError("guided_reference_blob_bound_invalid")
    with Path(pin["path"]).open("rb") as stream:
        data = stream.read(pin["bytes"] + 1)
    if len(data) != pin["bytes"] or sha256(data).hexdigest() != pin["sha256"]:
        raise ValueError("guided_reference_source_changed")
    return data


def configuration(raw, digest, workspace):
    if (type(raw) is not dict or set(raw) != {"manifest", "case", "allow_selection"}
            or raw["case"] not in ("artec", "wind") or type(raw["allow_selection"]) is not bool
            or not Path(raw["manifest"]["path"]).resolve(strict=True).is_relative_to(workspace)):
        raise ValueError("guided_reference_private_manifest_required")
    bundle = json.loads(checked_bytes(raw["manifest"], 128*1024))
    case = bundle["cases"][raw["case"]]
    if case["sources"]["current"]["source"]["sha256"] != digest:
        raise ValueError("guided_reference_current_file_changed")
    return case["sources"], {"manifest": raw["manifest"], "case": raw["case"],
                             "allow_selection": raw["allow_selection"]}


def describe(tool, selection):
    schema = tool["inputSchema"]
    op = schema["properties"]["op"]
    if "const" in op:
        op["enum"] = [op.pop("const")]
    op["enum"].append(GALLERY)
    schema["properties"]["image_refs"] = {"type":"array","maxItems":3,
        "items":{"type":"string"}, "description":"When omitted, list registered view metadata. Request up to three original images by their exact references."}
    tool["description"] += (" Use reference_gallery to find actual registered current and historical views "
        "and request their original PNGs. Image coordinates are original pixels from the upper left, x right and y down. "
        "In Code Mode send the original PNG blocks with image(block).")
    if selection:
        op["enum"].append(COMPARE)
        position = {"type":"object","additionalProperties":False,"required":["image_ref"],
                    "oneOf":[{"required":["pixel"]},{"required":["box"]}],"properties":{
            "image_ref":{"type":"string"},"pixel":{"type":"array","minItems":2,"maxItems":2,
                                                  "items":{"type":"number"}},
            "box":{"type":"object","additionalProperties":False,"required":list(BOX_EDGES),
                   "properties":{edge:{"type":"integer","minimum":0,"maximum":1439} for edge in BOX_EDGES},
                   "description":"Original image pixels, x1,y1 to x2,y2 inclusive; width and height 9 to 512 pixels."}}}
        schema["properties"].update(target=position,reference=position,feature={"enum":list(FEATURES)},
            preserve={"type":"array","items":{"enum":list(PROTECTION)},"minItems":3,"maxItems":3,"uniqueItems":True})
        schema["properties"].setdefault("protect",{"type":"array","items":{"type":"string"}})
        schema["properties"].setdefault("measurement_detail",{"enum":["summary","points"]})
        if "preview" in op["enum"]:
            schema["properties"]["relation_ref"] = {"type":"string","description":
                "On diagnose_coarse_eye, assess_eye_damage or preview, use the exact current token from compare_reference."}
        tool["description"] += (" Use compare_reference with a target and a reference, each with its own received "
            "image_ref and either pixel [x,y] or box {x1,y1,x2,y2}. Choose horizontal_relief or cheekward_slope. "
            "When either selection is a box, read both regions independently, including same-location draft change "
            "where material correspondence is verified. Boxes include their endpoints and only read evidence. "
            "For a specific choice, explicitly send a point-to-point comparison with a current target pixel. "
            "On compare_reference, "
            "use preserve (or the legacy protect) with exactly lower_lid, contralateral_eye and other_skin. "
            "Set measurement_detail=points for numeric sample details. You may compare after an observation or bind. "
            "Follow the returned next_actions for the selected reference. An assessment never moves points. "
            "If trial_readiness says can_start_reversible_preview, explicitly send its preview request to try; "
            "review the actual draft before deciding.")
    return tool


def request(args, session, default, selection):
    if args.get("session_id", default) != session:
        raise ValueError("guided_reference_session_mismatch")
    base = {"op", "session_id"}
    if args["op"] == GALLERY:
        refs = args.get("image_refs", [])
        if (set(args)-base-{"image_refs"} or type(refs) is not list or len(refs)>3
                or any(type(ref) is not str or len(ref)>96 for ref in refs) or len(set(refs))!=len(refs)):
            raise ValueError("guided_reference_gallery_arguments_invalid")
        return args, refs
    compare_fields = {"op","target","reference","feature"}
    if (not selection or not compare_fields <= args.keys()
            or set(args)-base-compare_fields-{"preserve","protect","measurement_detail"}
            or args["feature"] not in FEATURES):
        raise ValueError("guided_reference_comparison_arguments_invalid")
    if args.get("measurement_detail","summary") not in ("summary","points"):
        raise ValueError("guided_reference_measurement_detail_use_summary_or_points")
    guards = [args[k] for k in ("preserve","protect") if k in args]
    if len(guards)==2 and all(type(row) is list and all(type(x) is str for x in row) for row in guards):
        if sorted(guards[0])!=sorted(guards[1]):
            raise ValueError("guided_reference_protection_conflict_use_one_complete_preserve_or_protect")
    if not guards or any(type(row) is not list or any(type(x) is not str for x in row)
                         or sorted(row)!=sorted(PROTECTION) for row in guards):
        raise ValueError("guided_reference_preserve_requires_lower_lid_contralateral_eye_and_other_skin")
    for key in ("target","reference"):
        point = args[key]
        if (type(point) is not dict or set(point) not in ({"image_ref","pixel"},{"image_ref","box"})
                or type(point["image_ref"]) is not str or len(point["image_ref"])>96):
            raise ValueError("guided_reference_pixel_arguments_invalid")
        if "box" in point:
            box = point["box"]
            if (type(box) is not dict or set(box)!=set(BOX_EDGES)
                    or any(type(box[edge]) is not int or not 0<=box[edge]<1440 for edge in BOX_EDGES)):
                raise ValueError("guided_reference_box_requires_original_image_integer_pixels")
            width, height = box["x2"]-box["x1"], box["y2"]-box["y1"]
            if min(width,height)<0:
                raise ValueError("guided_reference_box_corners_reversed")
            if not all(BOX_MIN_SPAN<=span<=BOX_MAX_SPAN for span in (width,height)):
                raise ValueError("guided_reference_box_requires_9_to_512_inclusive_pixels_per_side")
        elif (type(point["pixel"]) is not list or len(point["pixel"])!=2
              or any(type(x) not in (float,int) or not isfinite(x) or not 0<=x<1440 for x in point["pixel"])):
            raise ValueError("guided_reference_pixel_arguments_invalid")
    return {**{k:v for k,v in args.items() if k!="protect"},"preserve":list(PROTECTION)}, []


def catalogue(sources):
    rows = {}
    for key, source in sources.items():
        for role, view in source["views"].items():
            image = view["file"]
            rows[view["image_ref"]] = {"image_ref":view["image_ref"],"source":key,"role":role,
                "size":view["full_resolution"],"crop":view["crop"],"sha256":image["sha256"],
                "original_link":Path(image["path"]).as_posix(),
                "description":("current evaluated pose; either side available for read-only comparison" if key=="current"
                               else "archived same side; check pose, correspondence and boundaries before using"),
                "source_file_sha256":source["source"]["sha256"]}
    return rows


def gallery_images(value, refs, sources):
    rows = catalogue(sources)
    pins = {view["image_ref"]:view["file"] for src in sources.values() for view in src["views"].values()}
    if any(ref not in rows for ref in refs):
        raise ValueError("guided_reference_unknown_or_expired_image")
    blocks, selected, total = [], [], 0
    for ref in refs:
        data = checked_bytes(pins[ref], 5*1024**2)
        total += len(data)
        if total > 12*1024**2:
            raise ValueError("guided_reference_gallery_image_budget")
        selected.append({**rows[ref], "content_index":len(blocks)+1})
        blocks.append({"type":"image","mimeType":"image/png","data":b64encode(data).decode("ascii")})
    return {**value,"images":selected if refs else list(rows.values()),
            "coordinate_system":{"origin":"upper_left","x":"right","y":"down","units":"original_image_pixels"},
            "image_bytes":total}, blocks
