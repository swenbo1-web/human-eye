"""Read, select, review and retain or withdraw one authorized colour-only draft."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack
from time import perf_counter_ns

from baseline094 import ROOT, TOOL, ensure, host, lee_lane, pin, put, read, run
from native_state094 import capture, without_appearance


PRODUCT = ROOT / "product_B/PRODUCT.json"
PUBLIC = ROOT / "fixture/release_004/PUBLIC.json"
CAMERA_FIELDS = ("world_camera", "scale", "full_resolution")
BOX_FIELDS = ("x1", "y1", "x2", "y2")
ROLES = ("front_before", "front_preview", "target_angle_before", "target_angle_preview",
         "portrait_before", "portrait_preview")
ASSESS = "assess_skin_appearance"
PREVIEW = "preview_skin_colour"


def source_pin(row):
    observed = pin(row["path"])
    ensure(observed["sha256"] == row["sha256"], "Registered input changed")
    return {key: observed[key] for key in ("path", "sha256")}


def arm(lane, source, reference):
    eyes = lane["automatic"]["automatic"]
    photos = {key: {"file": source_pin(source["views"][key]["file"]),
                    "camera": {field: source["views"][key][field] for field in CAMERA_FIELDS}}
              for key in ("front", "oblique")}
    visual = deepcopy(lane["visual"])
    for role, camera in (("front", "front"), ("target_angle", "oblique")):
        box = source["coarse_boxes"][camera]
        size = source["views"][camera]["full_resolution"][0]
        visual["views"][role]["crop"] = [max(0, box[k] - 192) if k.endswith("1") else min(size, box[k] + 192)
                                          for k in BOX_FIELDS]
    return {
        "registration": {},
        "visual": visual,
        "skin_appearance": {"object_name": source["object_name"], "material_slot": source["material_slot"],
                            "uv_map": source["uv_map"], "frame": eyes["frame"], "units_m": eyes["units_m"],
                            "current_native": source_pin(source["native"]),
                            "current_texture_sha256": source["colour_source"]["current"]["packed_sha256"],
                            "photos": photos, "reference": reference,
                            "writable_polygons": source["writable_faces"]},
    }


def visible_reference(source, ref_id):
    return {"id": ref_id, "native": source_pin(source["native"]),
            "texture": source_pin(source["colour_source"]["current"]["image"]),
            "owner_blend_sha256": source["blend"]["sha256"], "trusted_for_restoration": True}


def ordinary(rpc, folder, label, op=None, *, arguments=None):
    args = {**({"op": op} if op is not None else {}), "session_id": host.SESSION, **(arguments or {})}
    start = perf_counter_ns()
    reply = rpc.rpc("tools/call", {"name": TOOL, "arguments": args})
    elapsed = perf_counter_ns() - start
    contents = reply["content"]
    body = reply.get("structuredContent") or json.loads(next(row["text"] for row in contents if row["type"] == "text"))
    images = []
    for index, row in enumerate(contents):
        if row["type"] != "image":
            continue
        pixels = b64decode(row["data"], validate=True)
        ensure(row["mimeType"] == "image/png" and pixels[:8] == b"\x89PNG\r\n\x1a\n" and len(pixels) >= 24,
               "Invalid ordinary PNG content")
        images.append({"content_index": index, "sha256": sha256(pixels).hexdigest(), "bytes": len(pixels),
                       "size": list(unpack(">II", pixels[16:24]))})
    evidence = {"request": args, "arrived_op": args["op"], "value": body, "is_error": bool(reply.get("isError")),
                "images": images, "wall_ns": elapsed, "rpc_id": rpc.sequence}
    put(folder / (label + ".json"), evidence)
    return evidence


def action(row):
    source = row.get("arguments", row)
    ensure(type(source) is dict and "op" in source and row.get("tool", TOOL) == TOOL,
           "Ordinary continuation was not an executable local-refine action")
    return source


def allowed(assessment):
    return assessment["value"].get("next_requests", {}).get("try_colour")


def guard(assessment):
    body = assessment["value"]
    ensure(not allowed(assessment) and not body.get("writes")
           and body.get("status") not in {"previewed", "saved", "verified"},
           "Ineligible request received an edit path")


def photo_set(response, ref):
    body = response["value"]
    ensure(not response["is_error"] and body["preview_ref"] == ref, "Same-draft pictures not received")
    rows = body["originals_delivery"]["files"]
    roles = set(ROLES)
    by_sha = Counter((row["sha256"], row["bytes"]) for row in response["images"])
    output = {}
    for row in rows:
        if row["role"] not in roles:
            continue
        file = pin(row["path"])
        ensure(file["sha256"] == row["sha256"] and by_sha[file["sha256"], file["bytes"]] > 0,
               "The advertised photo does not match a real MCP image")
        by_sha[file["sha256"], file["bytes"]] -= 1
        output[row["role"]] = file
    core = {"target_angle_before", "target_angle_preview", "portrait_before", "portrait_preview"}
    ensure(core <= output.keys(), "Before/after oblique and whole face are required")
    return output


def external_light(owner, folder, restore=False):
    if restore:
        program = """import bpy
scene=bpy.context.scene
name, before = bpy.app.driver_namespace.pop('_094_before_light')
light=scene.objects[name]
light.data.energy=before
bpy.context.view_layer.update()
print((light.name, light.data.energy))
"""
    else:
        program = """import bpy
scene=bpy.context.scene
light=next(o for o in scene.objects if o.type == 'LIGHT')
bpy.app.driver_namespace['_094_before_light']=(light.name,light.data.energy)
light.data.energy=light.data.energy*1.125+1.
bpy.context.view_layer.update()
print((light.name, light.data.energy))
"""
    return host.base.gui_qa(owner, "RESTORED_PRIVATE_LIGHT" if restore else "ACTUAL_PRIVATE_LIGHT_CHANGE", program, folder)


def drive(mode, rpc, owner, folder, lane, result):
    source = lane["source"]
    subject = source["object_name"]
    listing = rpc.rpc("tools/list", {})["tools"]
    result["catalogue"] = put(folder / "TOOLS.json", listing)
    schema = next(row["inputSchema"] for row in listing if row["name"] == TOOL)
    ensure(len(listing) == 7 and {ASSESS, PREVIEW, "view_preview", "commit", "revert"} <= set(
        schema["properties"]["op"]["enum"]), "Actual ordinary colour operations absent")

    native = capture(owner, folder, "ACTUAL_NATIVE_BASELINE", subject)
    gallery = ordinary(rpc, folder, "ACTUAL_CURRENT_GALLERY", ASSESS)
    result["gallery"] = pin(folder / "ACTUAL_CURRENT_GALLERY.json")
    ensure(not gallery["value"].get("writes"), "Gallery request did not stay read-only")
    if gallery["is_error"] or gallery["value"].get("status") != "appearance_gallery":
        ensure(mode == "guard", "Expected usable gallery did not open")
        guard(gallery)
        ensure(native == capture(owner, folder, "ACTUAL_UNCHANGED_AFTER_REFUSAL", subject)
               and not list((folder / "delivery").glob("*.blend")), "Preselection refusal changed scene")
        result.update(status="gallery_refused_no_colour_write", native_unchanged=True,
                      classification=gallery["value"].get("classification"))
        return
    selected = gallery["value"]["photos"]["front"]["picture_ref"]
    reference = gallery["value"].get("reference") or {}
    args = {"picture_ref": selected, "box": source["coarse_boxes"]["front"]}
    genuine = ordinary(rpc, folder, "ACTUAL_READ_SELECTION", ASSESS,
                       arguments={**args, **({"reference_id": reference["id"]} if reference and mode != "missing"
                                             else {})})
    result["assessment"] = pin(folder / "ACTUAL_READ_SELECTION.json")
    result["classification"] = genuine["value"].get("classification")
    result["selection_is_error"] = genuine["is_error"]
    ensure(not genuine["value"].get("writes"), "Assessment wrote to live scene")
    if mode == "shared" and allowed(genuine):
        mode = "keep"
    if mode in ("keep", "revert", "external", "stale", "conflicts"):
        ensure(not genuine["is_error"] and allowed(genuine), "Licensed genuine colour case did not yield a trial")
    else:
        guard(genuine)
        ensure(not list((folder / "delivery").glob("*.blend"))
               and native == capture(owner, folder, "ACTUAL_UNCHANGED_AFTER_REFUSAL", subject),
               "Refused operation altered the native editor")
        result.update(status="no_colour_write", native_unchanged=True)
        return

    trial = action(allowed(genuine))
    if mode == "stale":
        external_light(owner, folder)
        try:
            refused = ordinary(rpc, folder, "REAL_STALE_PHOTO_READ", ASSESS,
                               arguments={**args, "reference_id": reference["id"]})
            guard(refused)
            refused = ordinary(rpc, folder, "REAL_STALE_ASSESSMENT_PREVIEW", arguments=trial)
            guard(refused)
        finally:
            external_light(owner, folder, restore=True)
        ensure(native == capture(owner, folder, "ACTUAL_UNCHANGED_AFTER_STALE", subject)
               and not list((folder / "delivery").glob("*.blend")), "Stale preview wrote or staged colour")
        result.update(status="stale_picture_and_assessment_refused", native_unchanged=True)
        return

    if mode == "conflicts":
        for tag, fields in (("WRONG_PHOTO", {"picture_ref": "wrong-picture"}),
                            ("WRONG_REFERENCE", {"reference_id": "wrong-reference"})):
            refused = ordinary(rpc, folder, tag, ASSESS,
                               arguments={**args, "reference_id": reference["id"], **fields})
            guard(refused)
        refused = ordinary(rpc, folder, "FOREIGN_SESSION", arguments={**trial, "session_id": "foreign-session"})
        guard(refused)
        live = capture(owner, folder, "UNCHANGED_AFTER_INVALID_IDENTITIES", subject)
        ensure(live == native, "Prior invalid identities changed original")
        result.update(status="invalid_identities_refused", native_unchanged=True)
        return

    preview = ordinary(rpc, folder, "ACTUAL_COLOUR_PREVIEW", arguments=trial)
    result["preview"] = pin(folder / "ACTUAL_COLOUR_PREVIEW.json")
    ensure(not preview["is_error"] and preview["value"]["status"] == "previewed", preview["value"])
    ref = preview["value"]["preview_ref"]
    active = capture(owner, folder, "ACTUAL_NATIVE_COLOUR_PREVIEW", subject)
    ensure(without_appearance(active) == without_appearance(native)
           and all(active["meshes"][key] == value for key, value in native["meshes"].items() if key != subject)
           and active["meshes"][subject]["materials"] != native["meshes"][subject]["materials"],
           "Colour preview affected geometry, normals, other owners or did not actually change material")

    photos = ordinary(rpc, folder, "ACTUAL_DRAFT_ORIGINALS", "view_preview",
                      arguments={"preview_ref": ref, "view_set": "decision"})
    result["images"] = photo_set(photos, ref)
    review = ordinary(rpc, folder, "ACTUAL_OWNED_REVIEW", "review", arguments={"preview_ref": ref})
    result["review"] = pin(folder / "ACTUAL_OWNED_REVIEW.json")
    ensure(not review["is_error"] and review["value"]["preview_ref"] == ref and "review_ref" in review["value"],
           "Edited draft could not be formally reviewed")

    decision = action(review["value"]["next_requests"]["save"])
    if mode == "external":
        external_light(owner, folder)
        edited = capture(owner, folder, "ACTUAL_NATIVE_WITH_EXTERNAL_LIGHT", subject)
        blocked = ordinary(rpc, folder, "EXTERNAL_EDIT_COMMIT_REFUSED", "commit", arguments=decision)
        guard(blocked)
        ensure(blocked["is_error"] and edited == capture(owner, folder, "EXTERNAL_EDIT_STILL_PRESENT", subject)
               and not list((folder / "delivery").glob("*.blend")),
               "Review refusal did not preserve the exact active and external edit")
        result.update(status="reviewed_stale_commit_refused", committed=False)
        return
    if mode == "revert":
        reply = ordinary(rpc, folder, "ACTUAL_EXACT_REVERT", "revert", arguments={"preview_ref": ref})
        ensure(not reply["is_error"] and reply["value"]["status"] == "reverted"
               and native == capture(owner, folder, "ACTUAL_NATIVE_AFTER_REVERT", subject)
               and not list((folder / "delivery").glob("*.blend")), "Actual draft rollback failed")
        result.update(status="trial_reverted", exact_native_revert=True)
        return

    blocked = ordinary(rpc, folder, "OUTDATED_DRAFT_REFUSED", arguments={**decision, "review_ref": "wrong-draft"})
    ensure(blocked["is_error"] and not list((folder / "delivery").glob("*.blend")), "Wrong review was allowed to save")
    saved = ordinary(rpc, folder, "ACTUAL_SAVE_COPY_AND_REOPEN", arguments=decision)
    files = list((folder / "delivery").glob("*.blend"))
    result["save"] = pin(folder / "ACTUAL_SAVE_COPY_AND_REOPEN.json")
    ensure(not saved["is_error"] and len(files) == 1, "Ordinary commit did not produce an owned .blend")
    result["delivery"] = pin(files[0])
    verification = ordinary(rpc, folder, "ORDINARY_VERIFY_DELIVERY", "verify_delivery",
                            arguments={"operation_id": decision["operation_id"]})
    result["verification"] = pin(folder / "ORDINARY_VERIFY_DELIVERY.json")
    result["ordinary_verified"] = not verification["is_error"] and verification["value"].get("verified") is True
    ensure(len(list((folder / "delivery").glob("*.blend"))) == 1, "Read-only verification wrote a second file")
    result["status"] = "trial_saved_verified" if result["ordinary_verified"] else "trial_saved_unverified"


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--product", type=Path, default=PRODUCT)
    cli.add_argument("--commit", required=True)
    cli.add_argument("--public", type=Path, default=PUBLIC)
    cli.add_argument("--mode", choices=("guard", "keep", "revert", "external", "stale", "conflicts", "missing", "shared"),
                     default="guard")
    cli.add_argument("--reference-case", default="healthy")
    cli.add_argument("cases", nargs="+")
    opts = cli.parse_args()
    public = read(opts.public)["cases"]
    reference = visible_reference(public[opts.reference_case], "same-side-source")
    results = []
    for case in opts.cases:
        row = public[case]
        lane = lee_lane(row)
        arming = arm(lane, row, deepcopy(reference))
        results.append(run(opts.generation, case, opts.product, lane,
                           lambda name, folder, owner, rpc, lane, result: drive(opts.mode, rpc, owner, folder, lane, result),
                           candidate=arming, product_commit=opts.commit))
    return all(result["status"] != "driver_failure" for result in results)


if __name__ == "__main__":
    raise SystemExit(int(not main()))
