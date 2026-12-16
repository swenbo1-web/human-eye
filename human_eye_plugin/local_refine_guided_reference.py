"""Wire contract for selecting skin in an actual registered gallery image."""
from base64 import b64encode
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re


GALLERY = "reference_gallery"
COMPARE = "compare_reference"
PREPARE = "prepare_reference_trial"
FEATURES = ("horizontal_relief", "cheekward_slope")
PROTECTION = ("lower_lid", "contralateral_eye", "other_skin")
BOX_EDGES = ("x1", "y1", "x2", "y2")
BOX_MIN_SPAN = 8
BOX_MAX_SPAN = 511
VIEW_ROLES = ("front", "oblique", "left_near", "right_near")
SOURCE_VERSIONS = ("current", "historical")
IMAGE_LIMIT = 5 * 1024**2
PACKET_IMAGE_LIMIT = 12 * 1024**2


class GuidedImageChoice(ValueError):
    def __init__(self, role, choices):
        self.role = role
        self.choices = choices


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
    required = {"manifest", "case", "allow_selection"}
    options = {"continuation_actions", "observation_to_trial", "reviewed_draft_decision"}
    if (type(raw) is not dict or not required <= raw.keys() or raw.keys() - required - options
            or type(raw["case"]) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", raw["case"])
            or type(raw["allow_selection"]) is not bool
            or any(type(raw.get(key, False)) is not bool or raw.get(key) and not raw["allow_selection"]
                   for key in options)
            or not Path(raw["manifest"]["path"]).resolve(strict=True).is_relative_to(workspace)):
        raise ValueError("guided_reference_private_manifest_required")
    bundle = json.loads(checked_bytes(raw["manifest"], 128*1024))
    cases = bundle.get("cases") if type(bundle) is dict else None
    if type(cases) is not dict or raw["case"] not in cases:
        raise ValueError("guided_reference_registered_case_not_found")
    case = cases[raw["case"]]
    if case["sources"]["current"]["source"]["sha256"] != digest:
        raise ValueError("guided_reference_current_file_changed")
    return case["sources"], {"manifest": raw["manifest"], "case": raw["case"],
                             "allow_selection": raw["allow_selection"],
                             **{key: True for key in ("observation_to_trial", "reviewed_draft_decision") if raw.get(key)}}


def describe(tool, selection, strengths=(), *, observation_to_trial=False):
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
        position = {"type":"object","additionalProperties":False,
                    "allOf":[{"oneOf":[{"required":["image_ref"]},{"required":["source"]}]},
                             {"oneOf":[{"required":["pixel"]},{"required":["box"]}]}],"properties":{
            "image_ref":{"type":"string"},"pixel":{"type":"array","minItems":2,"maxItems":2,
                                                  "items":{"type":"number"}},
            "source":{"enum":list(SOURCE_VERSIONS)},
            "view":{"enum":list(VIEW_ROLES),"description":"View of source when using a version instead of image_ref."},
            "box":{"type":"object","additionalProperties":False,"required":list(BOX_EDGES),
                   "properties":{edge:{"type":"integer","minimum":0,"maximum":1439} for edge in BOX_EDGES},
                   "description":"Original image pixels, x1,y1 to x2,y2 inclusive; width and height 9 to 512 pixels."}}}
        schema["properties"].update(target=position,reference=position,feature={"enum":list(FEATURES)},
            preserve={"type":"array","items":{"enum":list(PROTECTION)},"minItems":3,"maxItems":3,"uniqueItems":True})
        schema["properties"].setdefault("protect",{"type":"array","items":{"type":"string"}})
        schema["properties"].setdefault("measurement_detail",{"enum":["summary","points"]})
        schema["properties"]["include_originals"] = {"type":"boolean","description":
            "For a box comparison, omit to attach missing originals, true to resend them, false for text only."}
        if "preview" in op["enum"]:
            schema["properties"]["relation_ref"] = {"type":"string","description":
                "On diagnose_coarse_eye, assess_eye_damage or preview, use the exact current token from compare_reference."}
        choose = (
            "For a point already verified in observation_to_trial, use its returned request after choosing it and a strength. "
            "Compare again if you choose a different point or the current evidence expired. "
            if observation_to_trial else
            "If you explicitly choose a material point, follow its point comparison and returned actions; "
            "after binding use the fresh returned comparison before assessment and any authorized preview. "
        )
        tool["description"] = (
            "For two original image regions, start with one compare_reference. Give target and reference each a "
            "box {x1,y1,x2,y2} and either source/current or historical with view/front or oblique, or an exact "
            "image_ref. For example a position uses keys source, view and box. Choose feature horizontal_relief "
            "or cheekward_slope. One call delivers the concise observations, unknowns, and missing original PNGs; "
            "listing or fetching them first is optional. Send the returned images to the model with image(block), "
            "and use measurement_detail=points only if you need individual samples. Comparisons read without moving "
            "points. " + choose + "Review "
            "the actual draft photos before deciding. Point pairs use exact image_refs, pixel [x,y], and preserve "
            "(or protect) lower_lid, contralateral_eye and other_skin. "
        ) + tool["description"]
        if strengths:
            op["enum"].append(PREPARE)
            arguments = (
                "Send the verified observation_ref and your explicit strength, or send the exact target and reference "
                "image_ref and pixel [x,y], feature, preserve, and strength "
                if observation_to_trial else
                "Give target and reference as exact image_ref and pixel [x,y], feature, preserve, and strength "
            )
            tool["description"] = (
                "After reading the originals and explicitly choosing a skin point, a same-material historical point, "
                "the feature, protection and a permitted strength, use prepare_reference_trial to prepare a reversible "
                "stroke. " + arguments + f"({', '.join(strengths)}). A successful preparation moves zero points; use the separately returned "
                "preview request if authorized to try, then inspect the actual draft. "
            ) + tool["description"]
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
            or set(args)-base-compare_fields-{"preserve","protect","measurement_detail","include_originals"}
            or args["feature"] not in FEATURES):
        raise ValueError("guided_reference_comparison_arguments_invalid")
    if args.get("measurement_detail","summary") not in ("summary","points"):
        raise ValueError("guided_reference_measurement_detail_use_summary_or_points")
    for key in ("target","reference"):
        point = args[key]
        if type(point) is not dict or ("pixel" in point)==("box" in point):
            raise ValueError("guided_reference_pixel_arguments_invalid")
        coordinates = "box" if "box" in point else "pixel"
        identity = set(point)-{coordinates}
        if identity=={"image_ref"}:
            if type(point["image_ref"]) is not str or len(point["image_ref"])>96:
                raise ValueError("guided_reference_pixel_arguments_invalid")
        elif (identity not in ({"source"},{"source","view"}) or point["source"] not in SOURCE_VERSIONS
              or "view" in point and point["view"] not in VIEW_ROLES):
            raise ValueError("guided_reference_use_image_ref_or_registered_source_and_view")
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
              or any(type(x) not in (float,int) or not 0<=x<1440 or not isfinite(x) for x in point["pixel"])):
            raise ValueError("guided_reference_pixel_arguments_invalid")
    regional = is_regional(args)
    if "include_originals" in args and (not regional or type(args["include_originals"]) is not bool):
        raise ValueError("guided_reference_include_originals_requires_box_comparison_and_boolean")
    if not regional and any("image_ref" not in args[key] for key in ("target","reference")):
        raise ValueError("guided_reference_point_pair_requires_exact_image_refs")
    guards = [args[k] for k in ("preserve","protect") if k in args]
    if len(guards)==2 and all(type(row) is list and all(type(x) is str for x in row) for row in guards):
        if sorted(guards[0])!=sorted(guards[1]):
            raise ValueError("guided_reference_protection_conflict_use_one_complete_preserve_or_protect")
    if ((not guards and not regional) or any(type(row) is not list or any(type(x) is not str for x in row)
                                             or sorted(row)!=sorted(PROTECTION) for row in guards)):
        raise ValueError("guided_reference_preserve_requires_lower_lid_contralateral_eye_and_other_skin")
    return {**{k:v for k,v in args.items() if k!="protect"},"preserve":list(PROTECTION)}, []


def preparation_request(args, session, default, strengths):
    if "strength" not in args or args["strength"] not in strengths:
        raise ValueError("guided_reference_preparation_requires_explicit_authorized_strength")
    selection, _ = request({**{k:v for k,v in args.items() if k!="strength"},"op":COMPARE},session,default,True)
    if is_regional(selection):
        raise ValueError("guided_reference_preparation_requires_two_exact_selected_pixels")
    return {**selection,"op":PREPARE,"session_id":session,"strength":args["strength"]}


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
        data = checked_bytes(pins[ref], IMAGE_LIMIT)
        total += len(data)
        if total > PACKET_IMAGE_LIMIT:
            raise ValueError("guided_reference_gallery_image_budget")
        selected.append({**rows[ref], "content_index":len(blocks)+1})
        blocks.append({"type":"image","mimeType":"image/png","data":b64encode(data).decode("ascii")})
    return {**value,"images":selected if refs else list(rows.values()),
            "coordinate_system":{"origin":"upper_left","x":"right","y":"down","units":"original_image_pixels"},
            "image_bytes":total}, blocks


def resolve_regions(args, sources):
    rows = catalogue(sources)
    resolved = {}
    for role in ("target","reference"):
        position = args[role]
        if "image_ref" in position:
            ref = position["image_ref"]
            if ref not in rows:
                raise ValueError("guided_reference_unknown_or_expired_image")
            resolved[role] = position
            continue
        aliases = [row for row in rows.values() if row["source"]==position["source"] and row["crop"] is None]
        matches = [row for row in aliases if position.get("view",row["role"])==row["role"]]
        if len(matches)!=1:
            raise GuidedImageChoice(role,[{key:row[key] for key in ("source","role","image_ref")} for row in aliases])
        resolved[role] = {k:v for k,v in position.items() if k in ("box","pixel")}
        resolved[role]["image_ref"] = matches[0]["image_ref"]
    selected = [position["image_ref"] for position in resolved.values()]
    related = []
    for ref in selected:
        image = rows[ref]
        opposite = "historical" if image["source"]=="current" else "current"
        mate = sources[opposite]["views"].get(image["role"])
        if mate is not None:
            related.append(mate["image_ref"])
    return {**args,**resolved}, list(dict.fromkeys(selected+related))


def regional_originals(value, refs, sources, issued, include):
    rows = catalogue(sources)
    pins = {view["image_ref"]:view["file"] for src in sources.values() for view in src["views"].values()}
    records, blocks, indexes = [], [], {}
    total = 0
    for ref in refs:
        row = rows[ref]
        data = checked_bytes(pins[ref],IMAGE_LIMIT)
        png_size = [int.from_bytes(data[i:i+4],"big") for i in (16,20)]
        if (not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") or png_size!=row["size"]
                or row["crop"] is not None):
            raise ValueError("guided_reference_original_png_shape_mismatch")
        digest = row["sha256"]
        idx = None
        if include is True or include is None and ref not in issued:
            if digest not in indexes:
                total += len(data)
                if total>PACKET_IMAGE_LIMIT:
                    raise ValueError("guided_reference_gallery_image_budget")
                blocks.append({"type":"image","mimeType":"image/png","data":b64encode(data).decode("ascii")})
                indexes[digest] = len(blocks)
            idx = indexes[digest]
        records.append({k:row[k] for k in ("image_ref","source","role","size","sha256","original_link","source_file_sha256")}
                       | {"content_index":idx})
    return {**value,"originals":records,"image_bytes":total}, blocks
