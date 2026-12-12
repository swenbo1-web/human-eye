"""Run the 100 colour task through the ordinary service and owned native host."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path
import json
import sys

from PIL import Image

from memory100 import Window

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_selected_colour_footprint_099/engineering"))
import ordinary099 as old


CYCLE = "M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100"
ROOT = old.ROOT.with_name(CYCLE)
PRIOR = old.ROOT
PUBLIC = ROOT / "fixture/release_001/PUBLIC.json"
PRIOR_FORMAL = PRIOR / "consumer/formal004"
A = "a20664757b2740b70b387228abd7a1b0e401e943"
HOLDOUT = old.HOLDOUT
host, colour = old.host, old.colour
ensure, pin, put, read = old.ensure, old.pin, old.put, old.read


def official_selection(slot):
    original = PRIOR_FORMAL / slot
    found = []
    for path in (original / "service_wire").glob("*/IN.jsonl"):
        for line in path.read_bytes().splitlines():
            row = json.loads(line)
            entry = row.get("params", {}).get("arguments", {})
            if row.get("method") == "tools/call" and entry.get("op") == colour.ASSESS and "box" in entry:
                found.append({"request": entry, "service_rx": pin(path)})
    return {"first": found[0], "later": found[1:], "actual_model_user_images": pin(
            original / "ACTUAL_MODEL_USER_IMAGES.json")}


def stage():
    manifest = old.PUBLIC
    if not PUBLIC.exists():
        previous = read(manifest)
        sources = {label: old.copy_registration(row, PUBLIC.parent / label)
                   for label, row in previous["cases"].items()}
        legacy = {slot: official_selection(slot) for slot in ("s01", "s02")}
        for slot in legacy.values():
            photos = read(Path(slot["actual_model_user_images"]["path"]))["attachments"]
            current = [sources["texture"]["views"][view]["file"] for view in ("front", "oblique")]
            ensure([p["sha256"] for p in current] == [p["sha256"] for p in photos], "099 source photos differ")
        put(PUBLIC, {"cases": sources, "prior_selections": legacy, "prior_manifest": pin(manifest)})
    frozen = read(PUBLIC)
    ensure(frozen["prior_manifest"] == pin(manifest), "099 public source changed")
    return frozen


def run(generation, case, product, revision, driver, *, manifest=None, ref="healthy", old_photo=None):
    if manifest is None:
        entries = stage()["cases"]
    else:
        entries = {key: old.copy_registration(row, ROOT / "fixture/owned_cases" / manifest.parent.name / key)
                   for key, row in read(manifest)["cases"].items()}
    source = entries[case]
    lane = host.lee_lane(source)
    registered = None if ref is None else colour.visible_reference(entries[ref], "same-side-source")
    config = colour.arm(lane, source, registered)
    if old_photo:
        # Negative registration only. The physical material, world and all sampling
        # permissions remain those of this slot, not those of the older photograph.
        other = entries[old_photo]["views"]["oblique"]
        current = source["views"]["oblique"]
        ensure(other["world_camera"] == current["world_camera"]
               and other["file"]["sha256"] != current["file"]["sha256"],
               "Obsolete-photo control needs a different actual picture from the very same camera")
        config["skin_appearance"]["photos"]["oblique"]["file"] = colour.source_pin(other["file"])
    package = ROOT / product / "PRODUCT.json"
    old.export(revision, package)
    host.ROOT = ROOT
    return host.run(generation, case, package, lane, driver, candidate=config, product_commit=revision)


def stock_strict(case, folder, owner, client, lane, result, *, slot):
    old.catalogue(folder, client, result)
    scene_object = lane["source"]["object_name"]
    before = colour.capture(owner, folder, "NATIVE_BEFORE_STOCK", scene_object)
    gallery = colour.ordinary(client, folder, "GALLERY", colour.ASSESS)
    result["gallery"] = pin(folder / "GALLERY.json")
    ensure(not gallery["is_error"] and gallery["value"]["status"] == "appearance_gallery"
           and len(gallery["images"]) == 2, "Actual A gallery did not return native originals")
    exact = stage()["prior_selections"][slot]
    original = exact["first"]["request"]
    ensure(original["preserve_outside_photo_pixels"] is True, "099 first policy is not strict")
    box_args = {**original, "session_id": host.host.SESSION,
                "picture_ref": gallery["value"]["photos"]["front"]["picture_ref"]}
    observed = colour.ordinary(client, folder, "ASSESS_099_SELECTED_BOX", arguments=box_args)
    result["old_assessment"] = pin(folder / "ASSESS_099_SELECTED_BOX.json")
    args = colour.action(colour.allowed(observed))
    first = observed["value"]
    ensure("rendered_fit" not in first and not first["writes"] and first.get("footprint"),
           "Legacy ordering has already changed")
    trial = colour.ordinary(client, folder, "STRICT_TRIAL_099_SELECTED_BOX", arguments=args)
    body = trial["value"]
    result["preview"] = pin(folder / "STRICT_TRIAL_099_SELECTED_BOX.json")
    ensure(not trial["is_error"] and body["status"] == "colour_preview_refused"
           and body["reason"] == "original_light_pixels_changed_outside_box"
           and body["temporary_live_colour_write"] and body["temporary_colour_layer_restored_exactly"]
           and body["rendered_fit"]["views"]["front"]["outside_box"]["different_pixels"] > 0,
           "Actual A did not reproduce the old measured trial and rollback")
    again = colour.ordinary(client, folder, "AFTER_A_ONE_ATTEMPT", arguments=box_args)
    colour.guard(again)
    ensure(before == colour.capture(owner, folder, "NATIVE_AFTER_STOCK", scene_object)
           and not list((folder / "delivery").glob("*.blend")), "Strict guard didn't restore original")
    result.update(status="stock_strict_actual_rollback", original_old_selection=exact, replayed_request=box_args,
                  active_trial_attempt_consumed=True, prior_no_optical_effect=True,
                  original_gallery_hashes=[p["sha256"] for p in gallery["images"]],
                  measured_box=original["box"], render_time_effect=body["rendered_fit"])


def prediction_originals(reply, *, repeated=False):
    proof = reply["value"].get("surround_reference")
    if not proof or not proof.get("views") or not proof.get("originals_delivery", {}).get("files"):
        return None, []
    published = proof["originals_delivery"]["files"]
    ensure(len(published) == 6 and len(reply["images"]) in ({0, 3} if repeated else {3}),
           "Ordinary read must send three comparison pictures and offer six originals")
    for item in published:
        actual = pin(item["path"])
        ensure(actual["sha256"] == item["sha256"] and actual["bytes"] == item["bytes"],
               "Forecast original cannot be opened as the bytes receipted")
        with Image.open(actual["path"]) as image:
            image.load()
            ensure(image.format == "PNG" and list(image.size) == [1440, 1440], "Not a registered original-size image")
    ensure(all(any(file["sha256"] == block["sha256"] and file["bytes"] == block["bytes"]
                   for file in published) for block in reply["images"]), "Actual wire PNG is not among proved comparison originals")
    return proof, published


def measured_compare(folder, owner, client, tag, selection):
    with Window(owner.pid, client.process.pid) as meter:
        reply = colour.ordinary(client, folder, tag, colour.ASSESS, arguments=selection)
    resources = put(folder / f"{tag}_MEMORY.json", meter.readback())
    ensure(not reply["value"].get("writes"), "Read-only compare reported live scene writes")
    return reply, resources


def complete_draft(folder, owner, client, subject, before, result, observed, *, action, forecast):
    offered = colour.allowed(observed)
    ensure(bool(offered), "Before-trial assessment did not give an actual permitted request")
    trial = colour.ordinary(client, folder, "PREVIEW", arguments=colour.action(offered))
    result["preview"] = pin(folder / "PREVIEW.json")
    if trial["is_error"] or trial["value"].get("status") != "previewed":
        ensure(before == colour.capture(owner, folder, "AFTER_UNAPPROVED_PREVIEW", subject),
               "Failed or nonqualified draft did not preserve the actual original")
        result.update(status="explicit_preview_stopped", native_unchanged=True)
        return
    ref = trial["value"]["preview_ref"]
    active = colour.capture(owner, folder, "ACTUAL_ACTIVE", subject)
    ensure(colour.without_appearance(active) == colour.without_appearance(before)
           and all(active["meshes"][key] == record for key, record in before["meshes"].items() if key != subject)
           and active["meshes"][subject]["materials"] != before["meshes"][subject]["materials"],
           "Ordinary trial changed something outside the assigned colour material")
    images = colour.ordinary(client, folder, "DRAFT_ORIGINALS", "view_preview",
                             arguments={"preview_ref": ref, "view_set": "decision"})
    result["view"] = pin(folder / "DRAFT_ORIGINALS.json")
    if images["is_error"]:
        raise ValueError(images["value"].get("error") or "Ordinary view rejected")
    ensure(images["value"]["preview_ref"] == ref, "Different real draft linked")
    result["review_originals"] = old.photos_checked(images)
    forecast_candidate = {item["role"].removesuffix("_candidate"): item["sha256"]
                          for item in forecast if item["role"].endswith("_candidate")}
    observed_same = {item["role"].removesuffix("_preview"): item["sha256"]
                     for item in result["review_originals"] if item["role"].endswith("_preview")}
    if "oblique" in forecast_candidate:
        forecast_candidate["target_angle"] = forecast_candidate.pop("oblique")
    result["forecast_actual_candidate_byte_agreement"] = forecast_candidate == observed_same
    review = colour.ordinary(client, folder, "REVIEW", "review", arguments={"preview_ref": ref})
    body = review["value"]
    ensure(not review["is_error"] and body["preview_ref"] == ref, "Ordinary review is unverified")
    result["review"] = pin(folder / "REVIEW.json")
    if action == "revert":
        result["active_clone"] = old.qa_owned_readback(folder, owner, subject, ref)
        restored = colour.ordinary(client, folder, "REVERT", "revert", arguments={"preview_ref": ref})
        ensure(not restored["is_error"] and restored["value"]["status"] == "reverted" and
               before == colour.capture(owner, folder, "AFTER_ACTUAL_REVERT", subject) and
               not list((folder / "delivery").glob("*.blend")), "Actual revert did not reproduce original")
        result.update(status="trial_reverted", native_unchanged=True, revert=pin(folder / "REVERT.json"))
        return
    save = colour.action(body["next_requests"]["save"])
    written = colour.ordinary(client, folder, "SAVE", arguments=save)
    files = list((folder / "delivery").glob("*.blend"))
    ensure(not written["is_error"] and len(files) == 1, "No actual ordinary .blend")
    verified = colour.ordinary(client, folder, "VERIFY", "verify_delivery", arguments={"operation_id": save["operation_id"]})
    ensure(list((folder / "delivery").glob("*.blend")) == files, "Readback created another delivery")
    exact = not verified["is_error"] and verified["value"].get("verified") is True
    result.update(status="trial_saved_verified" if exact else "trial_saved_unverified",
                  save=pin(folder / "SAVE.json"), verification=pin(folder / "VERIFY.json"),
                  delivery=pin(files[0]), ordinary_verified=exact)


def set_front_shift(owner, folder, name, shift=None):
    """Externally change only the private orthographic camera, or inspect it."""
    command = "" if shift is None else f"camera.shift_x={shift!r}\nbpy.context.view_layer.update()"
    probe = host.host.base.gui_qa(owner, name, f"""
import bpy
camera=bpy.context.scene.objects['front'].data
{command}
print('100_SHIFT='+str(camera.shift_x))
""", folder)
    return float(next(s.removeprefix("100_SHIFT=") for s in probe.splitlines() if s.startswith("100_SHIFT=")))


def propose(case, folder, owner, client, lane, result, *, box, action):
    old.catalogue(folder, client, result)
    subject = lane["source"]["object_name"]
    before = colour.capture(owner, folder, "NATIVE_BEFORE", subject)
    gallery = colour.ordinary(client, folder, "GALLERY", colour.ASSESS)
    result["gallery"] = pin(folder / "GALLERY.json")
    info = gallery["value"]
    if gallery["is_error"] or info.get("status") != "appearance_gallery":
        colour.guard(gallery)
        ensure(before == colour.capture(owner, folder, "AFTER_GALLERY_REJECT", subject), "Gallery changed the active scene")
        result.update(status="guards_no_edit" if action == "guard" else "prediction_stopped",
                      refusal=info.get("reason", info.get("error")), native_unchanged=True)
        return
    selected = {"picture_ref": info["photos"]["front"]["picture_ref"], "box": box,
                **({"reference_id": info["reference"]["id"]} if info.get("reference") else {})}
    if action == "guard" and "reference_id" not in selected:
        unregistered = colour.ordinary(client, folder, "OLD_DIAGNOSIS_WITHOUT_REFERENCE", colour.ASSESS,
                                       arguments=selected)
        colour.guard(unregistered)
        ensure(not unregistered["is_error"] and unregistered["value"].get("reason") ==
               "trusted_reference_not_selected_or_available", "Unexpected unregistered diagnostic state")
        selected = {**selected, "reference_id": "same-side-source"}
    if action == "strict":
        loose = colour.ordinary(client, folder, "OLD_LOOSE_ASSESSMENT", colour.ASSESS, arguments=selected)
        previous = colour.allowed(loose)
        ensure(bool(previous), "Need actual old input credentials before stricter scope")
        stricter = {**selected, "preserve_outside_photo_pixels": True}
    else:
        stricter = selected
    check = {**stricter, "compare_surround_reference": True}
    observed, monitor = measured_compare(folder, owner, client, "FORECAST", check)
    result.update(assessment=pin(folder / "FORECAST.json"), forecast_memory=monitor, actual_box=box)
    proof, sources = prediction_originals(observed)
    ensure(before == colour.capture(owner, folder, "NATIVE_AFTER_FORECAST", subject),
           "Live texture, undo or pose changed during read-only forecast")
    result["forecast_originals"] = sources
    result["report"] = proof or observed["value"].get("surround_reference")
    if action == "guard" or not proof or observed["is_error"]:
        if action == "guard":
            colour.guard(observed)
        result.update(status="guards_no_edit" if action == "guard" else "prediction_stopped",
                      refusal=observed["value"].get("reason", observed["value"].get("error")), native_unchanged=True)
        return
    if action == "upgrade":
        ensure(colour.allowed(observed) and
               proof["views"]["front"]["regions"]["outside_box"]["changed_pixels"] > 0,
               "This control requires a known prediction with off-box differences")
        legacy = {**selected, "preserve_outside_photo_pixels": True}
        tightened = colour.ordinary(client, folder, "STRICT_WITHOUT_REPREDICTION", colour.ASSESS, arguments=legacy)
        omitted = colour.ordinary(client, folder, "OMITTED_AFTER_UPGRADE", colour.ASSESS, arguments=selected)
        explicit = colour.ordinary(client, folder, "FALSE_AFTER_UPGRADE", colour.ASSESS,
                                   arguments={**selected, "preserve_outside_photo_pixels": False})
        checks = [tightened, omitted, explicit]
        allowed = [bool(colour.allowed(item)) for item in checks]
        ensure(not any(item["value"].get("writes") for item in checks)
               and before == colour.capture(owner, folder, "AFTER_UPGRADE", subject)
               and not list((folder / "delivery").glob("*.blend")), "This control must remain read-only")
        result.update(status="upgrade_reoffered_preview" if any(allowed) else "upgrade_preserved_refusal",
                      offered_after_tightening=allowed, native_unchanged=True, preview_requested=False)
        return
    if action in ("stale", "camera"):
        offered = colour.allowed(observed)
        ensure(bool(offered), "Actual stale read control needs an initial candidate")
        camera = action == "camera"
        if camera:
            original = set_front_shift(owner, folder, "CAMERA_INITIAL")
            shifted = set_front_shift(owner, folder, "CAMERA_SHIFT", original + .03125)
            ensure(shifted != original, "Private camera negative control unchanged")
        else:
            colour.external_light(owner, folder)
        altered = colour.capture(owner, folder, "TRUE_CAMERA_CHANGE" if camera else "TRUE_LIGHT_CHANGE", subject)
        try:
            if camera:
                preview = colour.ordinary(client, folder, "CHANGE_INVALIDATES_TRIAL", arguments=colour.action(offered))
                colour.guard(preview)
            read_stale = colour.ordinary(client, folder, "CHANGE_INVALIDATES_PREDICTION", colour.ASSESS,
                                         arguments=check)
            colour.guard(read_stale)
            if camera:
                ensure(set_front_shift(owner, folder, "CAMERA_KEPT") == shifted, "Rejection affected external edit")
            else:
                preview = colour.ordinary(client, folder, "CHANGE_INVALIDATES_TRIAL", arguments=colour.action(offered))
                colour.guard(preview)
            ensure(altered == colour.capture(owner, folder, "EXTERNAL_CHANGE_KEPT", subject),
                   "Stale request rewrote real external change")
        finally:
            if camera:
                ensure(set_front_shift(owner, folder, "CAMERA_RESET", original) == original,
                       "Private camera not restored")
            else:
                colour.external_light(owner, folder, restore=True)
        ensure(before == colour.capture(owner, folder, "AFTER_EXTERNAL_TEST", subject),
               "Native external control did not restore")
        result.update(status="stale_predicted_inputs_refused", native_unchanged=True)
        return
    repeated, monitor = measured_compare(folder, owner, client, "FORECAST_REPEAT", check)
    replayed, _ = prediction_originals(repeated, repeated=True)
    ensure(replayed is not None and [row["sha256"] for row in replayed["originals_delivery"]["files"]] ==
           [row["sha256"] for row in sources], "Same-identity forecast output did not reproduce")
    result.update(repeat=pin(folder / "FORECAST_REPEAT.json"), repeated_memory=monitor)
    ensure(before == colour.capture(owner, folder, "NATIVE_AFTER_REPEAT", subject), "Repeat wrote to active material")
    if action == "strict":
        colour.guard(observed)
        colour.guard(repeated)
        denied_old = colour.ordinary(client, folder, "OLD_TRIAL_REFUSED", arguments=colour.action(previous))
        colour.guard(denied_old)
        for tag, fields in (("OMITTED_STRICT_STILL_REFUSED", selected),
                            ("FALSE_STRICT_STILL_REFUSED", {**selected, "preserve_outside_photo_pixels": False}),
                            ("STRICT_OTHER_BOX_REFUSED", {**selected, "box": {**box, "x2": box["x2"] + 1}}),
                            ("WRONG_REF_REFUSED", {**check, "reference_id": "unregistered-source"}),
                            ("WRONG_SESSION_REFUSED", {**check, "session_id": "foreign-100-colour"})):
            denied = colour.ordinary(client, folder, tag, colour.ASSESS, arguments=fields)
            colour.guard(denied)
        direct = {"preview_ref": "local-refine-colour-preview:" + "1" * 32,
                  "review_ref": "local-refine-colour-review:" + "2" * 32,
                  "operation_id": "100-strict-negative", "delivery": "save_copy_and_reopen"}
        refused = colour.ordinary(client, folder, "UNAUTHORIZED_DIRECT_COMMIT", "commit", arguments=direct)
        colour.guard(refused)
        ensure(before == colour.capture(owner, folder, "STRICT_NO_TRIAL_NATIVE", subject)
               and not list((folder / "delivery").glob("*.blend")), "Strict read or retry left an edit")
        result.update(status="strict_pretrial_refusal", native_unchanged=True)
        return
    if action == "read":
        result.update(status="readonly_forecast_qualified", native_unchanged=True)
        return
    complete_draft(folder, owner, client, subject, before, result, repeated, action=action, forecast=sources)


def active_conflict(case, folder, owner, client, lane, result, *, box):
    """Prove a real previously reviewed loose draft cannot bypass a later strict requirement."""
    old.catalogue(folder, client, result)
    subject = lane["source"]["object_name"]
    before = colour.capture(owner, folder, "BEFORE_LOOSE_LIVE_DRAFT", subject)
    gallery = colour.ordinary(client, folder, "GALLERY", colour.ASSESS)
    ensure(not gallery["is_error"] and gallery["value"]["status"] == "appearance_gallery",
           "Actual ordinary gallery missing")
    body = gallery["value"]
    args = {"picture_ref": body["photos"]["front"]["picture_ref"], "box": box, "reference_id": body["reference"]["id"]}
    initial = colour.ordinary(client, folder, "LEGACY_LOOSE_READ", colour.ASSESS, arguments=args)
    opened = colour.ordinary(client, folder, "LEGACY_LOOSE_PREVIEW", arguments=colour.action(colour.allowed(initial)))
    ensure(not opened["is_error"] and opened["value"]["status"] == "previewed", "Real baseline loose trial missing")
    ref = opened["value"]["preview_ref"]
    photo = colour.ordinary(client, folder, "ACTUAL_OLD_DRAFT_IMAGES", "view_preview",
                            arguments={"preview_ref": ref, "view_set": "decision"})
    result["review_originals"] = old.photos_checked(photo)
    checked_draft = colour.ordinary(client, folder, "ACTUAL_OLD_DRAFT_REVIEW", "review", arguments={"preview_ref": ref})
    save = colour.action(checked_draft["value"]["next_requests"]["save"])
    armed = colour.ordinary(client, folder, "NEW_STRICT_WHILE_OLD_DRAFT_EXISTS", colour.ASSESS,
                            arguments={**args, "preserve_outside_photo_pixels": True, "compare_surround_reference": True})
    colour.guard(armed)
    blocked = colour.ordinary(client, folder, "VALID_OLD_REVIEWED_COMMIT_REFUSED", arguments=save)
    colour.guard(blocked)
    reread = colour.ordinary(client, folder, "OLD_PREVIEW_REFETCH_AFTER_STRICT", "view_preview",
                             arguments={"preview_ref": ref, "view_set": "decision"})
    colour.guard(reread)
    after = colour.ordinary(client, folder, "OLD_REVIEW_AFTER_STRICT", "review", arguments={"preview_ref": ref})
    colour.guard(after)
    ensure(not after["value"].get("next_requests", {}).get("save"), "Repeated review issued a fresh save")
    retry = colour.ordinary(client, folder, "OLD_COMMIT_REPLAY_AFTER_STRICT", arguments=save)
    colour.guard(retry)
    ensure(not list((folder / "delivery").glob("*.blend")), "A real earlier reviewed draft leaked a new strict write")
    undo = colour.ordinary(client, folder, "EXPLICIT_AFTER_STRICT_ARM_REVERT", "revert",
                           arguments={"preview_ref": ref})
    ensure(not undo["is_error"] and undo["value"]["status"] == "reverted"
           and before == colour.capture(owner, folder, "RESTORED_AFTER_OLD_DRAFT", subject),
           "Active old strict conflict failed to restore original")
    result.update(status="active_old_review_strict_guard", native_unchanged=True,
                  actual_strict=pin(folder / "NEW_STRICT_WHILE_OLD_DRAFT_EXISTS.json"),
                  valid_prior_commit_refusal=pin(folder / "VALID_OLD_REVIEWED_COMMIT_REFUSED.json"),
                  actual_original_restore=pin(folder / "EXPLICIT_AFTER_STRICT_ARM_REVERT.json"))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("phase", choices=("a_s01", "a_s02", "a_default", "full", "half", "holdout",
                                       "strict", "guard", "wrong_colour", "shared", "stale", "active_conflict"))
    cli.add_argument("--commit")
    cli.add_argument("--product")
    cli.add_argument("--case")
    cli.add_argument("--natural-slot", default="s01", choices=("s01", "s02"))
    cli.add_argument("--action", choices=("read", "save", "revert", "upgrade", "camera"))
    cli.add_argument("--manifest", type=Path)
    cli.add_argument("--missing-reference", action="store_true")
    cli.add_argument("--old-oblique-photo", choices=("light",))
    args = cli.parse_args()
    if args.phase == "a_default":
        box = stage()["prior_selections"]["s01"]["first"]["request"]["box"]
        driver = partial(old.candidate, box=box, mode="revert")
        result = run(args.generation, "texture", "product_A", A, driver)
        raise SystemExit(int(result["status"] != "trial_reverted"))
    if args.phase in ("a_s01", "a_s02"):
        slot = args.phase.removeprefix("a_")
        result = run(args.generation, "texture", "product_A", A, partial(stock_strict, slot=slot))
        raise SystemExit(int(result["status"] != "stock_strict_actual_rollback"))
    ensure(args.commit and args.product, "Specify the actual fixed candidate")
    chosen = args.case or "texture"
    box = stage()["prior_selections"][args.natural_slot]["first"]["request"]["box"]
    if args.phase == "active_conflict":
        driver = partial(active_conflict, box=box)
        row = run(args.generation, "texture", args.product, args.commit, driver)
        raise SystemExit(int(row["status"] != "active_old_review_strict_guard"))
    historical = read(old.PUBLIC)["original_actual_selection"]["request"]["box"]
    action = args.action or {"full": "revert", "half": "revert", "holdout": "save", "strict": "strict",
                             "guard": "guard", "wrong_colour": "read", "shared": "save", "stale": "stale"}[args.phase]
    manifest = args.manifest
    if args.phase == "full":
        box = historical
    if args.phase == "half":
        box = {**historical, "x1": (historical["x1"] + historical["x2"] + 1) // 2}
    if args.phase == "holdout":
        chosen, manifest = "holdout", HOLDOUT
    if args.phase == "shared":
        chosen = "shared"
    if manifest:
        setting = read(manifest)
        box = setting["frozen_public_selection"]["box"]
    elif args.phase in {"guard", "shared"}:
        box = stage()["cases"][chosen]["coarse_boxes"]["front"]
    result = run(args.generation, chosen, args.product, args.commit,
                 partial(propose, box=box, action=action), manifest=manifest,
                 ref=None if args.missing_reference else "healthy", old_photo=args.old_oblique_photo)
    raise SystemExit(int(result["status"] == "driver_failure"))
