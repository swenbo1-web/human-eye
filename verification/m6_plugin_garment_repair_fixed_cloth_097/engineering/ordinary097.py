"""Run 097 production stdio over real private Blender GUI instances."""
from argparse import ArgumentParser
from copy import deepcopy
from functools import partial
from pathlib import Path
from shutil import copyfileobj
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_pose_local_garment_repair_096/engineering"))
import ordinary096 as old


CYCLE = "M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097"
ROOT = old.ROOT.with_name(CYCLE)
PREVIOUS = old.SOURCE
PUBLIC = ROOT / "fixture/release_001/PUBLIC.json"
A = "2529a3fc965929a86fe240ad04993ade6394f617"
NEAR_BASE = "c7b196f61bec11eb4bca881b435e303f0534be7e"
NEAR = old.NEAR
VIEW_TRIAL = "view_garment_repair"
COMMIT = "commit_garment_repair"
ensure, pin, put, read = old.ensure, old.pin, old.put, old.read


def verified_copy(proof, target):
    origin = Path(proof["path"])
    expected = {key: proof[key] for key in ("sha256", "bytes")}
    ensure(all(pin(origin)[key] == expected[key] for key in expected), "096 shared public source differs")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with origin.open("rb") as source, target.open("xb") as destination:
            copyfileobj(source, destination)
    actual = pin(target)
    ensure(all(actual[key] == expected[key] for key in expected), "097 copy differs from 096 public source")
    return actual


def copy_case(case, label, base):
    result = deepcopy(case)
    directory = base / label
    result["blend"] = verified_copy(case["blend"], directory / "INPUT.blend")
    keys = (("registration", "PARTS.npz"), ("registration_explanation", "PARTS.json"))
    for key, filename in keys:
        if key in case:
            result[key] = verified_copy(case[key], directory / filename)
    for frame, photos in result["photos"].items():
        for role, photo in photos.items():
            photo.update(verified_copy(photo, directory / f"{frame}_{role}.png"))
    return result


def stage():
    frozen = read(PREVIOUS)
    if not PUBLIC.exists():
        base = PUBLIC.parent
        cases = {key: copy_case(frozen["cases"][key], key, base)
                 for key in ("midpose", "near", "reverse_near")}
        older_public = read(old.PREVIOUS)
        for key in ("touch", "original"):
            cases[key] = copy_case(older_public["cases"][key], key, base)
        cases["foreground"] = copy_case(read(old.FOREGROUND)["case"], "foreground", base)
        scope = verified_copy(pin(PREVIOUS.with_name("EDIT_SCOPE.json")), base / "EDIT_SCOPE.json")
        put(PUBLIC, {"cases": cases, "edit_scope": scope, "shared_096_manifest": pin(PREVIOUS)})
    actual = read(PUBLIC)
    ensure(actual["shared_096_manifest"] == pin(PREVIOUS), "Shared manifest changed")
    return actual


def run(generation, case_name, product_name, revision, drive, *, editable=False, manifest=None, near_guards=False):
    fixed = stage()
    case = fixed["cases"][case_name] if manifest is None else read(manifest)["cases"][case_name]
    verification = old.registration(case)
    if editable:
        scope = fixed["edit_scope"]
        verification["repair"] = {
            "edit_scope": {key: scope[key] for key in ("path", "sha256")},
            "interval": [49, 50], "reserved_frames": list(NEAR),
        }
        if revision != A:
            verification["repair"]["method"] = "fixed_cloth_conditioned"
    if near_guards:
        verification["schedule"] = sorted(set(verification["schedule"]) | set(NEAR))
    old.ROOT = ROOT
    return old.run(generation, case_name, ROOT / product_name / "PRODUCT.json", case, drive,
                   revision, verification)


def stock_controls(folder, owner, client, case, result, tools):
    return old.stock_guards(folder, owner, client, {**case, "control": result["case"]}, result, tools)


def original_control(folder, owner, client, case, result, tools):
    before = old.capture(owner, folder, "SOURCE_BEFORE", case)
    seen = old.use(folder, client, "ORIGINAL_ACTION", old.INSPECT, include_originals=False)
    old.valid(folder, "ORIGINAL_ACTION", seen, case["schedule"])
    frames = seen["value"]["samples"]
    ensure(all(row["crossing_pairs"] == 0 and row["pair_coverage"]["complete"] for row in frames)
           and before == old.capture(owner, folder, "SOURCE_AFTER", case), "Original action read changed or crossed")
    result.update(status="original_action_readonly", contact=pin(folder / "ORIGINAL_ACTION.json"),
                  frames=[row["frame"] for row in frames], crossing_pairs=0)


def qa_preview_copy(folder, owner, case, preview):
    out = folder / "qa_cold_candidate"
    out.mkdir()
    target = out / "seen_preview.blend"
    source_before = old.capture(owner, folder, "BEFORE_READBACK_COPY", case)
    proof = old.ordinary.qa(owner, out, "SNAPSHOT", f"""
import bpy,json
from pathlib import Path
target = Path({str(target)!r})
assert not target.exists()
scene = bpy.context.scene
owned_input = bpy.data.filepath
before = [scene.frame_current,scene.frame_subframe]
assert bpy.ops.wm.save_as_mainfile(filepath=str(target),copy=True,check_existing=False,relative_remap=False) == {{'FINISHED'}}
assert bpy.data.filepath == owned_input and [scene.frame_current,scene.frame_subframe] == before
print(json.dumps({{'active_input': owned_input, 'copied_frame': before, 'path': str(target)}}))
""")
    ensure(proof["path"] == str(target) and source_before == old.capture(owner, folder, "AFTER_READBACK_COPY", case),
           "Independent readback copy changed the active native scene")
    return put(out / "CLONE_BINDING.json", {"kind": "engineering_only_unsettled_active_preview_readback_copy",
               "preview_ref": preview["preview_ref"], "copy": pin(target), "original_proof": proof,
               "active_snapshot": put(out / "ACTIVE.json", source_before)})


def four_originals(reply):
    body = reply["value"]
    files = body["originals_delivery"]["files"]
    roles = {"front_before", "oblique_before", "front_preview", "oblique_preview"}
    ensure(len(reply["images"]) == len(files) == 4 and set(item["role"] for item in files) == roles
           and [img["sha256"] for img in reply["images"]] == [img["sha256"] for img in files]
           and all(pin(item["path"])["sha256"] == item["sha256"] for item in files), "Draft originals missing")
    return files


def candidate(folder, owner, client, case, result, tools, action):
    result["operations"] = sorted(old.operations(tools))
    frames = (48, 49, NEAR[0], 49.5, NEAR[1], 50, 51)
    initial = old.pose_fingerprints(owner, folder, case, "BEFORE", frames)
    result["initial"] = put(folder / "NATIVE_BEFORE.json", initial)
    seen = old.observe(folder, client, "CONTACT", (49, 49.5, 50))
    result["contact"] = pin(folder / "CONTACT.json")
    prepared = old.use(folder, client, "PREPARE", old.REPAIR, observation_ref=seen["value"]["observation_ref"])
    result["prepare"] = pin(folder / "PREPARE.json")
    ensure(initial["current"] == old.capture(owner, folder, "AFTER_PREPARE", case), "Prepare changed active source")
    ref = prepared["value"].get("plan_ref")
    if prepared["is_error"] or not ref:
        result.update(status="trial_prepare_refused", restored=True)
        return
    args = prepared["value"]["next_request"]
    ensure(args == {"op": old.PREVIEW, "session_id": old.ordinary.host.SESSION, "plan_ref": ref, "authorize": True},
           "Prepared request did not bind the exact permitted preview")
    denied = old.use(folder, client, "WITHOUT_AUTHORITY", old.PREVIEW, plan_ref=ref, authorize=False)
    ensure(denied["is_error"] and initial["current"] == old.capture(owner, folder, "AFTER_NO_AUTHORITY", case),
           "Unapproved preview was not stopped")
    preview = old.call(client, folder, "PREVIEW", old.ordinary.REFINE, args)
    result["preview"] = pin(folder / "PREVIEW.json")
    body = preview["value"]
    result["preview_phase"] = body.get("stopped_phase")
    result["preview_reason"] = body.get("reason")
    if preview["is_error"] or body.get("status") != "garment_trial_previewed":
        after = old.pose_fingerprints(owner, folder, case, "AFTER_REFUSAL", frames)
        result["restored_state"] = put(folder / "NATIVE_AFTER_REFUSAL.json", after)
        ensure(after == initial and not list((folder / "delivery").glob("*.blend")),
               "Rejected preview did not restore all measured original states")
        result.update(status="trial_preview_refused", restored=True)
        return
    key = body["preview_ref"]
    compare = old.pose_fingerprints(owner, folder, case, "ACTIVE", frames)
    result["active"] = put(folder / "NATIVE_ACTIVE.json", compare)
    result["observed_reference_pose_unchanged"] = {
        str(frame): initial["poses"][str(frame)]["evaluated"] == compare["poses"][str(frame)]["evaluated"]
        for frame in (48, 49, NEAR[0], NEAR[1], 50, 51)
    }
    result["qa_only_preview_copy"] = qa_preview_copy(folder, owner, case, body)
    if action != "capture":
        if action == "retain":
            invalid = old.use(folder, client, "UNREVIEWED_COMMIT", COMMIT, preview_ref=key,
                              review_ref="local-refine-garment-review:" + "1" * 32, operation_id="before-review")
            ensure(invalid["is_error"] and not list((folder / "delivery").glob("*.blend")),
                   "Pre-review commit claimed or wrote a delivery")
        reviewed = old.use(folder, client, "REVIEW", VIEW_TRIAL, preview_ref=key)
        ensure(not reviewed["is_error"] and reviewed["value"]["preview_ref"] == key, "Review failed to bind actual draft")
        result["review"] = pin(folder / "REVIEW.json")
        result["review_originals"] = four_originals(reviewed)
        ensure(compare["current"] == old.capture(owner, folder, "AFTER_REVIEW", case), "Review changed draft")
    if action == "retain":
        review = reviewed["value"]["review_ref"]
        old._offset(owner, folder, "OUTSIDE_CHANGE_AFTER_SEEING_DRAFT", case, False)
        outside = old.capture(owner, folder, "DRAFT_WITH_EXTERNAL_CHANGE", case)
        try:
            stale = old.use(folder, client, "EXTERNAL_CHANGE_COMMIT", COMMIT, preview_ref=key,
                            review_ref=review, operation_id="externally-modified")
            ensure(stale["is_error"] and not list((folder / "delivery").glob("*.blend"))
                   and outside == old.capture(owner, folder, "FAILED_COMMIT_KEEPS_EXTERNAL_CHANGE", case),
                   "Real post-review external change allowed stale commit")
        finally:
            old._offset(owner, folder, "RESTORE_EXTERNAL_CHANGE", case, True)
        ensure(compare["current"] == old.capture(owner, folder, "EXACT_DRAFT_AFTER_CONTROL", case),
               "Post-review control failed to restore the exact intended draft")
        reviewed_again = old.use(folder, client, "REVIEW_FOR_SAVING", VIEW_TRIAL, preview_ref=key)
        ensure(not reviewed_again["is_error"] and reviewed_again["value"]["preview_ref"] == key,
               "Recheck of actual current draft did not establish fresh evidence")
        four_originals(reviewed_again)
        review = reviewed_again["value"]["review_ref"]
        saved = old.use(folder, client, "COMMIT", COMMIT, preview_ref=key, review_ref=review,
                        operation_id="pose-local-097-save")
        files = list((folder / "delivery").glob("*.blend"))
        ensure(not saved["is_error"] and len(files) == 1, "Normal plugin did not publish one file")
        before_repeat = pin(files[0])
        same = old.use(folder, client, "COMMIT_REPLAY", COMMIT, preview_ref=key, review_ref=review,
                       operation_id="pose-local-097-save")
        ensure(not same["is_error"] and list((folder / "delivery").glob("*.blend")) == files
               and pin(files[0]) == before_repeat, "Lost-ack replay did not preserve one actual delivery")
        result.update(status="trial_saved_needs_independent_reopen", delivery=pin(files[0]),
                      saved=pin(folder / "COMMIT.json"))
        return
    undone = old.use(folder, client, "REVERT", old.REVERT, preview_ref=key)
    after = old.pose_fingerprints(owner, folder, case, "AFTER_REVERT", frames)
    result["revert"] = pin(folder / "REVERT.json")
    result["restored_state"] = put(folder / "NATIVE_AFTER_REVERT.json", after)
    ensure(not undone["is_error"] and after == initial and not list((folder / "delivery").glob("*.blend")),
           "Normal explicit revert did not restore the independent native states")
    result.update(status="trial_preview_and_revert_observed", restored=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("phase", choices=("a", "near", "ref_controls", "original", "candidate", "editable_guards"))
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--case", default="midpose")
    parser.add_argument("--product")
    parser.add_argument("--revision")
    parser.add_argument("--action", choices=("capture", "revert", "retain"), default="capture")
    args = parser.parse_args()
    if args.phase == "a":
        row = run(args.generation, "midpose", "product_A", A, old.trial, editable=True)
        return int(row["status"] != "trial_preview_refused")
    if args.phase == "near":
        rows = [run(args.generation, name, "product_near", NEAR_BASE, old.near)
                for name in ("near", "reverse_near")]
        return int(any(row["status"] != "near_ordinary_qualified" for row in rows))
    if args.phase == "candidate":
        ensure(args.product and args.revision, "Use the frozen candidate product")
        row = run(args.generation, args.case, args.product, args.revision, partial(candidate, action=args.action),
                  editable=True, manifest=args.manifest)
        return int(row["status"] == "driver_failure")
    if args.phase == "editable_guards":
        ensure(args.product and args.revision, "Use the frozen candidate product")
        row = run(args.generation, "midpose", args.product, args.revision, old.editable_guards,
                  editable=True, near_guards=True)
        return int(row["status"] != "editable_guards_qualified")
    if args.phase == "original":
        row = run(args.generation, "original", "product_A", A, original_control)
        return int(row["status"] != "original_action_readonly")
    rows = [run(args.generation, name, "product_A", A, stock_controls)
            for name in ("touch", "foreground")]
    original = run(args.generation, "original", "product_A", A, original_control)
    return int(any(row["status"] != "stock_control_qualified" for row in rows)
               or original["status"] != "original_action_readonly")


if __name__ == "__main__":
    raise SystemExit(main())
