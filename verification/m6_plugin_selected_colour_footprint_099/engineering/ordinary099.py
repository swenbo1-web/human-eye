"""Exercise ordinary skin-colour selection in a private real Blender and stdio."""
from argparse import ArgumentParser
from copy import deepcopy
from functools import partial
from pathlib import Path
from shutil import copyfileobj
import json
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(VERIFY / "m6_plugin_skin_appearance_layer_094/engineering"),
                str(VERIFY / "m6_plugin_same_side_transition_dose_093/engineering")]
import baseline094 as host
import candidate094 as colour
from stage093 import export


CYCLE = "M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099"
ROOT = host.ROOT.with_name(CYCLE)
PRIOR = host.ROOT
FORMAL = PRIOR / "consumer/formal_001/s01"
SOURCE = PRIOR / "fixture/release_004/PUBLIC.json"
PUBLIC = ROOT / "fixture/reused_001/PUBLIC.json"
A = "ad1e0e6a54daf445b47cab1a63bf747e4e4ca280"
HOLDOUT = ROOT / "fixture/holdout_001_corrected/PUBLIC.json"
ROLES = ("front_before", "front_preview", "target_angle_before", "target_angle_preview")
ensure, pin, put, read = host.ensure, host.pin, host.put, host.read


def copy_pin(source, target):
    source_path = Path(source["path"])
    ensure(pin(source_path) == source, "Prior native or photo bytes changed")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with source_path.open("rb") as inp, target.open("xb") as out:
            copyfileobj(inp, out)
    result = pin(target)
    ensure((result["bytes"], result["sha256"]) == (source["bytes"], source["sha256"]), "An isolated copy differs")
    return result


def copy_registration(case, root):
    result = deepcopy(case)
    for k, leaf in (("blend", "INPUT.blend"), ("native", "NATIVE.npz")):
        result[k] = copy_pin(case[k], root / leaf)
    for view in ("front", "oblique"):
        result["views"][view]["file"] = copy_pin(case["views"][view]["file"], root / f"{view}.png")
    current = result["colour_source"]["current"]
    current["image"] = copy_pin(current["image"], root / "TEXTURE.png")
    return result


def previous_request():
    witnesses = []
    for path in (FORMAL / "service_wire").glob("*/IN.jsonl"):
        with path.open("rb") as rows:
            for raw in rows:
                event = json.loads(raw)
                args = event.get("params", {}).get("arguments") or {}
                if event.get("method") == "tools/call" and args.get("op") == colour.ASSESS and "box" in args:
                    witnesses.append((pin(path), args))
    ((wire, selection),) = witnesses
    attachments = read(FORMAL / "ACTUAL_MODEL_USER_IMAGES.json")
    return {"original_wire": wire, "request": selection, "attached_photos_actually_seen": attachments}


def stage():
    frozen = read(SOURCE)
    if not PUBLIC.exists():
        cases = {label: copy_registration(source, PUBLIC.parent / label)
                 for label, source in frozen["cases"].items()}
        packet = {"cases": cases, "original_actual_selection": previous_request(), "original_registration": pin(SOURCE)}
        expected = packet["original_actual_selection"]["attached_photos_actually_seen"]["attachments"]
        actual = [cases["texture"]["views"][view]["file"] for view in ("front", "oblique")]
        ensure([(item["bytes"], item["sha256"]) for item in actual] ==
               [(item["bytes"], item["sha256"]) for item in expected], "Old actual model received other pictures")
        put(PUBLIC, packet)
    packet = read(PUBLIC)
    ensure(packet["original_registration"] == pin(SOURCE), "Old actual source identity changed")
    return packet


def catalogue(folder, client, result):
    tools = client.rpc("tools/list", {})["tools"]
    result["tools"] = put(folder / "TOOLS.json", tools)
    ensure(len(tools) == 7 and any(tool["name"] == host.TOOL for tool in tools),
           "Actual ordinary scene catalogue changed")
    return tools


def stock(case, folder, owner, client, lane, result):
    catalogue(folder, client, result)
    subject = lane["source"]["object_name"]
    before = colour.capture(owner, folder, "NATIVE_STOCK_BEFORE", subject)
    gallery = colour.ordinary(client, folder, "GALLERY", colour.ASSESS)
    ensure(not gallery["is_error"] and gallery["value"]["status"] == "appearance_gallery", "Actual current gallery failed")
    result["gallery"] = pin(folder / "GALLERY.json")
    original = read(PUBLIC)["original_actual_selection"]["request"]
    args = {**original, "session_id": host.host.SESSION,
            "picture_ref": gallery["value"]["photos"]["front"]["picture_ref"]}
    selection = colour.ordinary(client, folder, "ORIGINAL_NATURAL_SELECTION", arguments=args)
    result["assessment"] = pin(folder / "ORIGINAL_NATURAL_SELECTION.json")
    body = selection["value"]
    colour.guard(selection)
    ensure(body["classification"] == "base_colour" and body["reason"] == "no_qualified_colour_edit"
           and body["layers"]["base_colour"]["proposed_texels"] == 0
           and before == colour.capture(owner, folder, "NATIVE_STOCK_AFTER", subject),
           "A did not reproduce the actual ordinary selection stop")
    result.update(status="actual_A_original_frame_and_selection", original_request=original,
                  replayed_request=args, base_colour=body["layers"]["base_colour"], two_view=body["coverage"],
                  actual_gallery_picture_hashes=[row["sha256"] for row in gallery["images"]],
                  native_unchanged=True, actual_stop=body["reason"])


def run(generation, case, product, revision, drive, *, manifest=None,
        reference_case="healthy"):
    if manifest is None:
        cases = stage()["cases"]
    else:
        frozen = read(manifest)
        cases = {key: copy_registration(data, ROOT / "fixture/owned_holdout" / key)
                 for key, data in frozen["cases"].items()}
    source = cases[case]
    lane = host.lee_lane(source)
    reference = None if reference_case is None else colour.visible_reference(cases[reference_case], "same-side-source")
    config = colour.arm(lane, source, reference)
    package = ROOT / product / "PRODUCT.json"
    export(revision, package)
    host.ROOT = ROOT
    return host.run(generation, case, package, lane, drive, candidate=config, product_commit=revision)


def photos_checked(reply):
    result = reply["value"]
    files = result["originals_delivery"]["files"]
    ensure(not reply["is_error"] and [row["role"] for row in files] == list(ROLES)
           and len(reply["images"]) == 4, "Real same-draft four photographs missing")
    for row, wire in zip(files, reply["images"], strict=True):
        on_disk = pin(row["path"])
        ensure(row["sha256"] == wire["sha256"] == on_disk["sha256"] and
               row["bytes"] == wire["bytes"] == on_disk["bytes"] and wire["size"] == [1440, 1440],
               "Ordinary reply did not send same-resolution, directly openable media")
    return files


def qa_owned_readback(folder, owner, subject, ref):
    qa = folder / "qa_independent_preview"
    qa.mkdir()
    path = qa / "ACTIVE.blend"
    before = colour.capture(owner, folder, "NATIVE_BEFORE_QA_COPY", subject)
    host.host.base.gui_qa(owner, "PLAIN_READBACK_COPY", f"""
import bpy, json
from pathlib import Path
out=Path({str(path)!r})
assert not out.exists()
source=bpy.data.filepath
assert bpy.ops.wm.save_as_mainfile(filepath=str(out),copy=True,check_existing=False,relative_remap=False) == {{'FINISHED'}}
assert bpy.data.filepath == source
print(json.dumps({{'path': str(out), 'unchanged_live_input': source}}))
""", qa)
    ensure(before == colour.capture(owner, folder, "NATIVE_AFTER_QA_COPY", subject), "Readback copy changed live state")
    return put(qa / "CLONE_BINDING.json", {"kind": "qa_only_reviewed_live_preview", "preview_ref": ref,
                                           "copy": pin(path), "native_frame": before})


def candidate(case, folder, owner, client, lane, result, *, box, mode):
    catalogue(folder, client, result)
    source = lane["source"]
    subject = source["object_name"]
    before = colour.capture(owner, folder, "NATIVE_BEFORE", subject)
    gallery = colour.ordinary(client, folder, "GALLERY", colour.ASSESS)
    result["gallery"] = pin(folder / "GALLERY.json")
    valid_gallery = not gallery["is_error"] and gallery["value"].get("status") == "appearance_gallery"
    if not valid_gallery:
        colour.guard(gallery)
        ensure(before == colour.capture(owner, folder, "NATIVE_REFUSED_GALLERY", subject),
               "Refusal unexpectedly changed the original state")
        result.update(status="guard_no_colour_write" if mode == "no_write" else "candidate_gallery_stopped",
                      measured_reason=gallery["value"].get("reason"), native_unchanged=True)
        return
    gal = gallery["value"]
    reference = gal.get("reference")
    selected = {"picture_ref": gal["photos"]["front"]["picture_ref"], "box": box,
                **({"reference_id": reference["id"]} if reference else {})}
    if mode == "strict":
        selected["preserve_outside_photo_pixels"] = True
    assessment = colour.ordinary(client, folder, "SELECTION", colour.ASSESS, arguments=selected)
    result.update(assessment=pin(folder / "SELECTION.json"), current_photo=gal["photos"]["front"]["sha256"],
                  actual_box=box, assessment_reason=assessment["value"].get("reason"),
                  formation=assessment["value"].get("footprint"), colour=assessment["value"].get("layers", {}).get("base_colour"))
    ensure(not assessment["value"].get("writes"), "Selected interpretation made an unrequested edit")
    offered = colour.allowed(assessment)
    if mode == "inspect":
        ensure(before == colour.capture(owner, folder, "AFTER_EQUIVALENT_ASSESSMENT", subject),
               "Final candidate assessment changed the source")
        result.update(status="candidate_assessed_only", native_unchanged=True, trial_offered=bool(offered))
        return
    if mode == "no_write":
        colour.guard(assessment)
        ensure(before == colour.capture(owner, folder, "NATIVE_GUARD_AFTER", subject)
               and not list((folder / "delivery").glob("*.blend")), "Guard changed active or saved material")
        result.update(status="guard_no_colour_write", native_unchanged=True)
        return
    if assessment["is_error"] or not offered:
        colour.guard(assessment)
        ensure(before == colour.capture(owner, folder, "NATIVE_NO_TRIAL_AFTER", subject),
               "Ineligible candidate changed live material")
        result.update(status="candidate_selection_stopped", native_unchanged=True)
        return
    trial = colour.action(offered)
    if mode == "stale":
        colour.external_light(owner, folder)
        changed = colour.capture(owner, folder, "NATIVE_EXTERNAL_CHANGE", subject)
        try:
            stale_read = colour.ordinary(client, folder, "STALE_PHOTO_READ", colour.ASSESS, arguments=selected)
            stale_write = colour.ordinary(client, folder, "STALE_ASSESSMENT_WRITE", arguments=trial)
            colour.guard(stale_read)
            colour.guard(stale_write)
            ensure(changed == colour.capture(owner, folder, "EXTERNAL_CHANGE_PRESERVED", subject),
                   "Stale request removed the external change")
        finally:
            colour.external_light(owner, folder, restore=True)
        ensure(before == colour.capture(owner, folder, "NATIVE_AFTER_STALE", subject),
               "Stale control failed to preserve original state")
        result.update(status="stale_controls_held", native_unchanged=True)
        return
    preview = colour.ordinary(client, folder, "PREVIEW", arguments=trial)
    result["preview"] = pin(folder / "PREVIEW.json")
    live = preview["value"]
    if mode == "strict" or preview["is_error"] or live.get("status") != "previewed":
        colour.guard(preview)
        if mode == "strict":
            ensure(live["status"] == "colour_preview_refused" and
                   live["reason"] == "original_light_pixels_changed_outside_box" and live.get("rendered_fit"),
                   "Strict mode lacks actual optical comparison and explicit refusal")
        ensure(before == colour.capture(owner, folder, "NATIVE_AFTER_REFUSED_PREVIEW", subject)
               and not list((folder / "delivery").glob("*.blend")), "Refused preview left active or saved changes")
        result.update(status="strict_optics_refused" if mode == "strict" else "candidate_preview_stopped",
                      rendered_fit=live.get("rendered_fit"), native_unchanged=True)
        return
    preview_ref = live["preview_ref"]
    active = colour.capture(owner, folder, "NATIVE_ACTIVE_PREVIEW", subject)
    ensure(colour.without_appearance(active) == colour.without_appearance(before)
           and active["meshes"][subject]["materials"] != before["meshes"][subject]["materials"]
           and all(active["meshes"][key] == value for key, value in before["meshes"].items() if key != subject),
           "Colour draft changed native noncolour or other meshes")
    view = colour.ordinary(client, folder, "DRAFT_ORIGINALS", "view_preview",
                           arguments={"preview_ref": preview_ref, "view_set": "decision"})
    result["view"] = pin(folder / "DRAFT_ORIGINALS.json")
    ensure(view["value"].get("preview_ref") == preview_ref, "Ordinary photos belong to another draft")
    files = photos_checked(view)
    result["review_originals"] = files
    result["rendered_fit"] = view["value"].get("rendered_fit")
    review = colour.ordinary(client, folder, "REVIEW", "review", arguments={"preview_ref": preview_ref})
    result["review"] = pin(folder / "REVIEW.json")
    ensure(not review["is_error"] and review["value"]["preview_ref"] == preview_ref,
           "Ordinary review did not preserve draft identity")
    if mode == "external":
        request = colour.action(review["value"]["next_requests"]["save"])
        colour.external_light(owner, folder)
        edited = colour.capture(owner, folder, "NATIVE_WITH_EXTERNAL_LIGHT", subject)
        try:
            refused = colour.ordinary(client, folder, "REVIEWED_EXTERNAL_EDIT_REFUSED", arguments=request)
            ensure(refused["is_error"] and edited == colour.capture(owner, folder, "EXTERNAL_LIGHT_PRESERVED", subject)
                   and not list((folder / "delivery").glob("*.blend")), "External edit stale draft saved unexpectedly")
        finally:
            colour.external_light(owner, folder, restore=True)
    if mode in ("revert", "external"):
        result["active_QA_readback"] = qa_owned_readback(folder, owner, subject, preview_ref)
        restored = colour.ordinary(client, folder, "REVERT", "revert", arguments={"preview_ref": preview_ref})
        ensure(not restored["is_error"] and restored["value"]["status"] == "reverted"
               and before == colour.capture(owner, folder, "NATIVE_AFTER_REVERT", subject)
               and not list((folder / "delivery").glob("*.blend")), "Exact restore or no delivery failed")
        result.update(status="trial_reverted", native_unchanged=True, revert=pin(folder / "REVERT.json"))
        return
    save = colour.action(review["value"]["next_requests"]["save"])
    wrong = colour.ordinary(client, folder, "WRONG_REVIEW_REFUSED", arguments={**save, "review_ref": "wrong-preview"})
    ensure(wrong["is_error"] and not list((folder / "delivery").glob("*.blend")), "Wrong draft was allowed to save")
    written = colour.ordinary(client, folder, "SAVE_COPY_AND_REOPEN", arguments=save)
    delivered = list((folder / "delivery").glob("*.blend"))
    ensure(not written["is_error"] and len(delivered) == 1, "Ordinary real file not saved")
    verified = colour.ordinary(client, folder, "VERIFY_DELIVERY", "verify_delivery",
                               arguments={"operation_id": save["operation_id"]})
    ensure(len(list((folder / "delivery").glob("*.blend"))) == 1, "Repeat checking produced another file")
    exact = not verified["is_error"] and verified["value"].get("verified") is True
    result.update(status="trial_saved_verified" if exact else "trial_saved_unverified",
                  delivery=pin(delivered[0]), save=pin(folder / "SAVE_COPY_AND_REOPEN.json"),
                  verification=pin(folder / "VERIFY_DELIVERY.json"), ordinary_verified=exact)


def hidden_occluder(case, folder, owner, client, lane, result):
    catalogue(folder, client, result)
    name = lane["source"]["object_name"]
    before = colour.capture(owner, folder, "BEFORE_VISIBILITY_DRIFT", name)
    api = host.host.base.gui_qa
    api(owner, "REAL_RENDER_ONLY_FOREGROUND", f"""
import bpy
hidden = [o for o in bpy.context.scene.objects if o.type == 'MESH' and
          o.name != {name!r} and o.visible_get() and not o.hide_render]
assert len(hidden) == 1
fore, = hidden
bpy.app.driver_namespace['099_project_visibility_control'] = fore.name
fore.hide_set(True)
bpy.context.view_layer.update()
assert not fore.visible_get() and not fore.hide_render
print((fore.name,fore.visible_get(),fore.hide_render))
""", folder)
    external = colour.capture(owner, folder, "CAPTURED_RENDER_ONLY_FOREGROUND", name)
    try:
        gallery = colour.ordinary(client, folder, "GALLERY_WITH_RENDER_ONLY_FOREGROUND", colour.ASSESS)
        result["gallery"] = pin(folder / "GALLERY_WITH_RENDER_ONLY_FOREGROUND.json")
        body = gallery["value"]
        if body.get("status") == "appearance_gallery":
            box = read(PUBLIC)["original_actual_selection"]["request"]["box"]
            pick = colour.ordinary(client, folder, "ASSESS_WITH_RENDER_ONLY_FOREGROUND", colour.ASSESS,
                                   arguments={"box": box, "reference_id": body["reference"]["id"],
                                              "picture_ref": body["photos"]["front"]["picture_ref"]})
            colour.guard(pick)
            result["assessment"] = pin(folder / "ASSESS_WITH_RENDER_ONLY_FOREGROUND.json")
            body = pick["value"]
        else:
            colour.guard(gallery)
        api(owner, "VERIFY_RENDER_ONLY_FOREGROUND_RETAINED", """
import bpy
name = bpy.app.driver_namespace['099_project_visibility_control']
fore = bpy.context.scene.objects[name]
assert not fore.visible_get() and not fore.hide_render
print((fore.name,fore.visible_get(),fore.hide_render))
""", folder)
        ensure(external == colour.capture(owner, folder, "RENDER_ONLY_FOREGROUND_KEPT", name)
               and not list((folder / "delivery").glob("*.blend")), "Unsafe optical route changed live or saved assets")
        result["measured_reason"] = body.get("reason", body.get("error"))
    finally:
        api(owner, "EXACT_RESTORE_VISIBILITY", """
import bpy
name = bpy.app.driver_namespace.pop('099_project_visibility_control')
fore = bpy.context.scene.objects[name]
fore.hide_set(False)
bpy.context.view_layer.update()
assert fore.visible_get() and not fore.hide_render
print((fore.name,fore.visible_get(),fore.hide_render))
""", folder)
    ensure(before == colour.capture(owner, folder, "AFTER_VISIBILITY_DRIFT_REPAIRED", name),
           "Original visibility fixture failed to restore")
    result.update(status="render_only_foreground_refused", native_unchanged=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("phase", choices=("a", "full", "full_revert", "half", "holdout", "strict", "guard", "shared", "stale",
                                       "external", "no_reference", "wide", "visibility_mismatch"))
    cli.add_argument("--product")
    cli.add_argument("--revision")
    cli.add_argument("--case")
    cli.add_argument("--assessment-only", action="store_true")
    args = cli.parse_args()
    if args.phase == "a":
        row = run(args.generation, "texture", "product_A", A, stock)
        raise SystemExit(int(row["status"] != "actual_A_original_frame_and_selection"))
    ensure(args.product and args.revision, "Use the frozen actual B")
    if args.phase == "visibility_mismatch":
        row = run(args.generation, "foreground", args.product, args.revision, hidden_occluder)
        raise SystemExit(int(row["status"] == "driver_failure"))
    cases = stage()["cases"]
    selected, manifest = args.case or "texture", None
    box = read(PUBLIC)["original_actual_selection"]["request"]["box"]
    mode = {"full": "keep", "full_revert": "revert", "half": "revert", "holdout": "keep", "strict": "strict", "guard": "no_write",
            "shared": "keep", "stale": "stale", "external": "external", "no_reference": "no_write", "wide": "revert"}[args.phase]
    if args.phase == "half":
        box = {**box, "x1": (box["x1"] + box["x2"] + 1) // 2}
    if args.phase == "holdout":
        selected, manifest = "holdout", HOLDOUT
        box = read(HOLDOUT)["frozen_public_selection"]["box"]
    if args.phase == "shared":
        selected = "shared"
    if args.phase in ("guard", "wide", "shared"):
        box = cases[selected]["coarse_boxes"]["front"]
    if args.assessment_only:
        ensure(mode in {"keep", "revert"}, "Comparison is only for known eligible engineering scopes")
        mode = "inspect"
    row = run(args.generation, selected, args.product, args.revision, partial(candidate, box=box, mode=mode),
              manifest=manifest, reference_case=None if args.phase == "no_reference" else "healthy")
    raise SystemExit(int(row["status"] == "driver_failure"))
