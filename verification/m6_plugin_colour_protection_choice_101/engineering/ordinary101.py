"""101 native integration. Real ordinary tools, a separate isolated owner per case."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path
import json
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_colour_surround_reference_100/engineering"))
import ordinary100 as old


CYCLE = "M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101"
PRIOR = old.ROOT
ROOT = PRIOR.with_name(CYCLE)
PUBLIC = ROOT / "engineering/inputs/PUBLIC.json"
PRIOR_FORMAL = PRIOR / "consumer/formal005"
A = "b45bb8b8ab0ad7b665eecfc89ff6aa8fcbf71e2a"
host, colour = old.host, old.colour
ensure, pin, put, read = old.ensure, old.pin, old.put, old.read


def first_actual(slot, sources):
    selected = []
    original = PRIOR_FORMAL / slot
    for path in (original / "service_wire").glob("*/IN.jsonl"):
        for index, raw in enumerate(path.read_bytes().splitlines()):
            rpc = json.loads(raw)
            args = rpc.get("params", {}).get("arguments") or {}
            if rpc["method"] == "tools/call" and args.get("op") == colour.ASSESS and "box" in args:
                selected.append({"request": args, "service_rx": pin(path), "line": index + 1})
    actual, = selected
    args = actual["request"]
    ensure(args["preserve_outside_photo_pixels"] is True and args["compare_surround_reference"] is True
           and args == read(original / "NATURAL_100_SCORE.json")["calls"][1]["actual_arguments"],
           "First protection and timing not consistent with actual requests")
    photos = original / "ACTUAL_MODEL_USER_IMAGES.json"
    received = read(photos)["attachments"]
    ensure([d["sha256"] for d in received] ==
           [sources["texture"]["views"][view]["file"]["sha256"] for view in ("front", "oblique")],
           "Different images")
    return {"first": actual, "actual_model_user_images": pin(photos)}


def stage():
    if not PUBLIC.exists():
        sources = {name: old.old.copy_registration(row, PUBLIC.parent / name)
                   for name, row in read(old.PUBLIC)["cases"].items()}
        holdout = {name: old.old.copy_registration(row, PUBLIC.parent / "alternate" / name)
                   for name, row in read(old.HOLDOUT)["cases"].items()}
        frozen = {slot: first_actual(slot, sources) for slot in ("s01", "s02")}
        engineering = PRIOR / "engineering/b_f_005/texture/FORECAST.json"
        full = read(engineering)["request"]["box"]
        boxes = {slot: rec["first"]["request"]["box"] for slot, rec in frozen.items()}
        boxes.update(full=full, half={**full, "x1": (full["x1"] + full["x2"] + 1) // 2},
                     holdout=read(old.HOLDOUT)["frozen_public_selection"]["box"],
                     shared=sources["shared"]["coarse_boxes"]["front"])
        put(PUBLIC, {"cases": sources, "holdout": holdout, "prior_selections": frozen, "boxes": boxes,
                     "prior_manifest": pin(old.PUBLIC), "alternate_manifest": pin(old.HOLDOUT),
                     "engineering_box": pin(engineering)})
    data = read(PUBLIC)
    ensure(data["prior_manifest"] == pin(old.PUBLIC) and data["alternate_manifest"] == pin(old.HOLDOUT),
           "Input registration changed")
    return data


def denied(client, folder, tag, args):
    reply = colour.ordinary(client, folder, tag, arguments=args)
    colour.guard(reply)
    return pin(folder / (tag + ".json"))


def no_write(folder, owner, subject, before, tag):
    ensure(before == colour.capture(owner, folder, tag, subject)
           and not list((folder / "delivery").glob("*.blend")), "Refusal did not preserve current work")


def ticket_control(folder, owner, client, subject, before, result, repeat, previous, selected, accept):
    observed = read(folder / "FORECAST.json")
    older = colour.action(colour.allowed(observed))
    ensure(older != accept, "Test needs two distinct current receipts")
    result["rejected"] = {}
    for name, arguments in (
        ("LEGACY_TICKET", previous),
        ("PRIOR_NEUTRAL_TICKET", older),
        ("CURRENT_TICKET_NO_CHOICE", {k: v for k, v in accept.items() if k != "protection"}),
        ("FAKE_PROTECTION", {**accept, "protection": "accept_all"}),
        ("WRONG_REFERENCE", {**accept, "reference_id": "missing-reference"}),
        ("WRONG_SESSION", {**accept, "session_id": "foreign-101"}),
    ):
        result["rejected"][name] = denied(client, folder, name, arguments)
    no_write(folder, owner, subject, before, "AFTER_REJECTIONS")
    # Replaying the earlier default endpoint cannot remove the choice requirement.
    for tag, extra in (("LEGACY_AFTER_NEUTRAL", {}), ("LEGACY_FALSE", {"preserve_outside_photo_pixels": False})):
        legacy = colour.ordinary(client, folder, tag, colour.ASSESS, arguments={**selected, **extra})
        colour.guard(legacy)
        ensure(legacy["value"]["trial_unused"], "Rejected request consumed the stroke")
        result["rejected"][tag] = pin(folder / (tag + ".json"))
    result["rejected"]["replaced"] = denied(client, folder, "OLD_AFTER_LEGACY_REQUERY", accept)
    fresh = colour.ordinary(client, folder, "FRESH_NEUTRAL", colour.ASSESS,
                            arguments={**selected, "compare_surround_reference": True})
    ensure(checked_neutral(fresh) == checked_neutral(repeat) and fresh["value"]["trial_unused"]
           and colour.allowed(fresh), "No fresh user choice after invalid trial requests")
    no_write(folder, owner, subject, before, "AFTER_TICKET_CONTROLS")
    result.update(status="rejected_tickets_and_legacy_downgrade", native_unchanged=True,
                  new_assessment=pin(folder / "FRESH_NEUTRAL.json"))


def strict_control(folder, owner, client, subject, before, result, selected, info, exact, accept):
    refused = colour.ordinary(client, folder, "STRICT_DECISION", arguments=exact)
    colour.guard(refused)
    ensure(refused["value"]["trial_unused"] and refused["value"]["strict_photo_constraint"],
           "Strict rejection did not retain the no-write constraint")
    result["strict_decision"] = pin(folder / "STRICT_DECISION.json")
    result["rejected"] = {"old_offer": denied(client, folder, "STRICT_OLD_OFFER", accept)}
    box = selected["box"]
    for tag, extra in (
        ("STRICT_DEFAULT", {}),
        ("STRICT_FALSE", {"preserve_outside_photo_pixels": False}),
        ("STRICT_NEUTRAL", {"compare_surround_reference": True}),
        ("STRICT_SHIFTED_BOX", {"box": {**box, "x1": box["x1"] + 1}}),
        ("STRICT_OTHER_PICTURE", {"picture_ref": info["photos"]["oblique"]["picture_ref"]}),
    ):
        row = colour.ordinary(client, folder, tag, colour.ASSESS, arguments={**selected, **extra})
        colour.guard(row)
        result["rejected"][tag] = pin(folder / (tag + ".json"))
    direct = {"op": "commit", "preview_ref": "local-refine-colour-preview:" + "1"*32,
              "review_ref": "local-refine-colour-review:" + "2"*32, "operation_id": "101-strict-deny",
              "delivery": "save_copy_and_reopen"}
    result["rejected"]["direct_commit"] = denied(client, folder, "STRICT_DIRECT", direct)
    repeat = colour.ordinary(client, folder, "GALLERY_POST_STRICT", colour.ASSESS)
    ensure(repeat["value"]["strict_photo_constraint"] and repeat["value"]["scope"]["trial_unused"],
           "Gallery lost lock or spent live credit")
    no_write(folder, owner, subject, before, "AFTER_STRICT_LOCK")
    result.update(status="strict_lock_retained", native_unchanged=True)



def checked_neutral(row):
    body = row["value"]
    split = body["protection_choice"]
    ensure(not row["is_error"] and body["status"] == "appearance_assessed"
           and body["reason"] == "choose_colour_protection_after_measurement"
           and body["read_only"] and not body["colour_edit_authorized"]
           and split["selected"] is None and not split["trial_started"]
           and split["material"]["live_material_writes"] == 0,
           "Non-neutral or unauthorized first outcome")
    return split


def decision(case, folder, owner, client, lane, result, *, box, action):
    old.old.catalogue(folder, client, result)
    subject = lane["source"]["object_name"]
    before = colour.capture(owner, folder, "NATIVE_BEFORE", subject)
    photo = colour.ordinary(client, folder, "GALLERY", colour.ASSESS)
    info = photo["value"]
    result["gallery"] = pin(folder / "GALLERY.json")
    selected = {"picture_ref": info["photos"]["front"]["picture_ref"], "box": box,
                "reference_id": info["reference"]["id"]}
    if action == "ticket":
        prior = colour.ordinary(client, folder, "LEGACY_ASSESS", colour.ASSESS, arguments=selected)
        previous = colour.action(colour.allowed(prior))
    query = {**selected, "compare_surround_reference": True}
    first, meter = old.measured_compare(folder, owner, client, "FORECAST", query)
    result.update(assessment=pin(folder / "FORECAST.json"), forecast_memory=meter, actual_box=box)
    proof, sources = old.prediction_originals(first)
    result.update(forecast_originals=sources, report=proof)
    split = checked_neutral(first)
    ensure(proof and before == colour.capture(owner, folder, "NATIVE_AFTER_FORECAST", subject),
           "Missing comparison or live change")
    repeat, meter = old.measured_compare(folder, owner, client, "FORECAST_REPEAT", query)
    result.update(repeat=pin(folder / "FORECAST_REPEAT.json"), repeated_memory=meter)
    reproduced, _ = old.prediction_originals(repeat, repeated=True)
    ensure(checked_neutral(repeat) == split and reproduced["views"] == proof["views"]
           and [r["sha256"] for r in sources] ==
           [r["sha256"] for r in reproduced["originals_delivery"]["files"]]
           and before == colour.capture(owner, folder, "NATIVE_AFTER_REPEAT", subject),
           "Repeated comparison changed bytes, decision or submitted scene")
    branches = repeat["value"]["next_requests"]
    exact = colour.action(branches["check_strict"])
    accept = {**exact, "protection": "material_and_improvement"}
    ensure(exact["protection"] == "exact_photo" and not split["conditions"]["exact_photo"]["met"],
           "Control requires a strict barrier")
    ensure((colour.action(branches["try_colour"]) == accept if "try_colour" in branches else False)
           == split["conditions"]["material_and_improvement"]["met"], "Offer does not track both images")
    result.update(protection_choice=split, changes=[])
    if action == "strict":
        blocked = colour.ordinary(client, folder, "STRICT_DECISION", arguments=exact)
        result["strict_decision"] = pin(folder / "STRICT_DECISION.json")
        colour.guard(blocked)
        value = blocked["value"]
        ensure(value.get("status") == "colour_preview_refused"
               and value["reason"] == "original_light_pixels_changed_outside_box"
               and not value.get("temporary_live_colour_write"), "Strict decision did not stop without a trial")
        status = "strict_pretrial_refusal"
    elif action == "mixed":
        ensure(not colour.allowed(repeat) and split["both_whole_views"]["oblique"]["mixed_channels"] > 0,
               "Half-rectangle presented a false gain")
        blocked = colour.ordinary(client, folder, "MIXED_REJECT", arguments=accept)
        result["mixed_refusal"] = pin(folder / "MIXED_REJECT.json")
        colour.guard(blocked)
        status = "mixed_pretrial_refusal"
    elif action == "ticket":
        return ticket_control(folder, owner, client, subject, before, result, repeat, previous, selected, accept)
    elif action == "mismatch":
        return disagreement(folder, owner, client, subject, before, result, proof, accept)
    else:
        return strict_control(folder, owner, client, subject, before, result, selected, info, exact, accept)
    ensure(before == colour.capture(owner, folder, "AFTER_DECISION", subject)
           and not list((folder / "delivery").glob("*.blend")), "Pretrial rejection wrote live or delivered bytes")
    result.update(status=status, native_unchanged=True)



def disagreement(folder, owner, client, subject, before, result, proof, accept):
    """Fault injection only. Corrupt one forecast receipt, not a render, asset or implementation."""
    expected = proof["views"]["front"]["rgb_sha256"]["candidate"]
    wrong = format(int(expected, 16) ^ 1, "064x")
    code = f"""
import bpy
slot = bpy.app.driver_namespace["human_eye_skin_appearance_v1"][{accept['session_id']!r}]
assert not slot["attempted"] and not slot["active"]
t = slot["assessment"]
assert t["ref"] == {accept['assessment_ref']!r}
assert t["expected_candidate_rgb_sha256"]["front"] == {expected!r}
t["expected_candidate_rgb_sha256"] = dict(t["expected_candidate_rgb_sha256"], front={wrong!r})
print("QA101_INJECTED_ONE_BIT")
"""
    report = host.host.base.gui_qa(owner, "CORRUPTED_RECEIPT_ONLY", code, folder)
    ensure("QA101_INJECTED_ONE_BIT" in report, "Negative control not armed")
    reply = colour.ordinary(client, folder, "CONFLICT_PREVIEW", arguments=accept)
    result.update(injected={"only_expected_front_sha256": [expected, wrong]},
                  conflict_preview=pin(folder / "CONFLICT_PREVIEW.json"))
    value = reply["value"]
    colour.guard(reply)
    ensure(value["status"] == "colour_preview_refused" and value["temporary_live_colour_write"]
           and value["temporary_colour_layer_restored_exactly"] and not value["persistent_scene_writes"]
           and value["reason"] == "actual_draft_does_not_reproduce_surround_forecast"
           and value["rendered_fit"]["views"]["front"]["candidate_rgb_sha256"] == expected,
           "Contradictory simulated receipt was not checked against the real trial")
    result["denied_reuse"] = denied(client, folder, "CONFLICT_EXPIRED", accept)
    check = colour.ordinary(client, folder, "GALLERY_AFTER_CONFLICT", colour.ASSESS)
    ensure(check["value"]["scope"]["trial_unused"] is False, "Temporary write was not charged")
    no_write(folder, owner, subject, before, "AFTER_CONFLICT")
    result.update(status="injected_forecast_mismatch_rolled_back", native_unchanged=True)


def run(generation, selection, product, commit, action, *, case="texture", ref="healthy", old_photo=False):
    manifest = stage()
    entries = manifest["cases"]
    if selection == "holdout":
        entries, case = manifest["holdout"], "holdout"
    if selection == "shared":
        case = "shared"
    source = entries[case]
    lane = host.lee_lane(source)
    registered = None if ref is None else colour.visible_reference(entries[ref], "same-side-source")
    config = colour.arm(lane, source, registered)
    if old_photo:
        current = source["views"]["oblique"]
        obsolete = entries["light"]["views"]["oblique"]
        ensure(obsolete["world_camera"] == current["world_camera"]
               and obsolete["file"]["sha256"] != current["file"]["sha256"],
               "Obsolete-photo control needs a different registered capture")
        config["skin_appearance"]["photos"]["oblique"]["file"] = colour.source_pin(obsolete["file"])
    package = ROOT / product / "PRODUCT.json"
    old.old.export(commit, package)
    host.ROOT = ROOT
    box = source["coarse_boxes"]["front"] if selection == "coarse" else manifest["boxes"][selection]
    if action == "active_conflict":
        driver = partial(old.active_conflict, box=box)
    elif action in {"strict", "mixed", "ticket", "protection", "mismatch"}:
        driver = partial(decision, box=box, action=action)
    elif action == "legacy":
        driver = partial(old.old.candidate, box=box, mode="revert")
    else:
        driver = partial(old.propose, box=box, action="strict" if action == "preset" else action)
    return host.run(generation, case, package, lane, driver, candidate=config, product_commit=commit)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("selection", choices=("s01", "s02", "full", "half", "coarse", "shared", "holdout"))
    cli.add_argument("action", choices=("save", "revert", "strict", "mixed", "ticket", "protection",
                                        "preset", "active_conflict", "upgrade", "camera", "stale",
                                        "legacy", "guard", "mismatch"))
    cli.add_argument("--case", default="texture")
    cli.add_argument("--product", default="product_B")
    cli.add_argument("--commit", default="144c8cc57dbdebe6d6ad38fcdd9634f6c7308291")
    cli.add_argument("--missing-reference", action="store_true")
    cli.add_argument("--old-photo", action="store_true")
    args = cli.parse_args()
    outcome = run(args.generation, args.selection, args.product, args.commit, args.action,
                  case=args.case, ref=None if args.missing_reference else "healthy", old_photo=args.old_photo)
    raise SystemExit(int(outcome["status"] == "driver_failure"))
