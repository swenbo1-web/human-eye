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
        point = {"type":"object","additionalProperties":False,"required":["image_ref","pixel"],"properties":{
            "image_ref":{"type":"string"},"pixel":{"type":"array","minItems":2,"maxItems":2,
                                                  "items":{"type":"number"}}}}
        schema["properties"].update(target=point,reference=point,feature={"enum":list(FEATURES)},
            preserve={"type":"array","items":{"enum":list(PROTECTION)},"minItems":3,"maxItems":3,"uniqueItems":True})
        tool["description"] += (" Use compare_reference to indicate a current target pixel, a reference pixel "
            "on a received original image, the relative height or cheekward slope to compare, and protect "
            "lower_lid, contralateral_eye and other_skin. The plugin can quantify only matching visible layers. "
            "If it offers a next action, use its normal bind and preview to inspect before deciding. "
            "Choosing a reference grants no editing permission.")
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
    if (not selection or set(args)-{"session_id"} != {"op","target","reference","feature","preserve"}
            or args["feature"] not in FEATURES or type(args["preserve"]) is not list
            or any(type(item) is not str for item in args["preserve"])
            or sorted(args["preserve"]) != sorted(PROTECTION)):
        raise ValueError("guided_reference_comparison_arguments_invalid")
    for key in ("target","reference"):
        point = args[key]
        if (type(point) is not dict or set(point)!={"image_ref","pixel"} or type(point["image_ref"]) is not str
                or len(point["image_ref"])>96 or type(point["pixel"]) is not list or len(point["pixel"])!=2
                or any(type(x) not in (float,int) or not isfinite(x) or not 0<=x<1440 for x in point["pixel"])):
            raise ValueError("guided_reference_pixel_arguments_invalid")
    return args, []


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
