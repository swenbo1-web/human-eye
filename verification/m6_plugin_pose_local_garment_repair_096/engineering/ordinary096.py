"""Exercise pose-local sleeve operations through a private Blender and production stdio."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_posed_garment_contact_095/engineering"))
import ordinary095 as ordinary
from candidate095 import _offset, registration, use, valid


CYCLE = "M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096"
ROOT = ordinary.ROOT.with_name(CYCLE)
PREVIOUS = ordinary.ROOT / "fixture/release_001/PUBLIC.json"
SOURCE = ROOT / "fixture/release_001/PUBLIC.json"
FOREGROUND = ordinary.ROOT / "fixture/foreground_002/PUBLIC.json"
A = "9782fa79d5a3cd7dc0db444c02661bbc0e1d6caa"
B_NEAR = "c7b196f61bec11eb4bca881b435e303f0534be7e"
NEAR = (49.34375, 49.65625)
REPAIR = "prepare_garment_repair"
PREVIEW = "preview_garment_repair"
REVERT = "revert_garment_repair"
INSPECT = "inspect_garment_contact"
VIEW = "view_garment_contact"
ensure, put, pin, read, call = (
    ordinary.ensure, ordinary.put, ordinary.pin, ordinary.read, ordinary.call
)


def capture(owner, folder, label, case):
    return ordinary.capture(owner, folder, label, {**case, "rig_name": case.get("rig")})


def source_case():
    return read(SOURCE)["cases"]["midpose"]


def own_legacy_registration(case, slug):
    isolated = ROOT / "engineering_inputs" / slug
    isolated.mkdir(parents=True, exist_ok=True)
    copied = deepcopy(case)
    specs = [copied["registration"], *(img for gallery in copied["photos"].values() for img in gallery.values())]
    for index, proof in enumerate(specs):
        src = Path(proof["path"])
        dest = isolated / f"{index:02d}{src.suffix}"
        if not dest.exists():
            with dest.open("xb") as out:
                out.write(src.read_bytes())
        ident = pin(dest)
        ensure(all(ident[key] == proof[key] for key in ("sha256", "bytes")), "Legacy source mismatch")
        proof.update(ident)
    return copied


def run(generation, label, product, case, drive, commit, config=None):
    ordinary.ROOT = ROOT
    ordinary.export(commit, product)
    return ordinary.run(generation, label, product, case, drive, candidate=config, commit=commit)


def operations(tools):
    schema = next(item["inputSchema"] for item in tools if item["name"] == ordinary.REFINE)
    spec = schema["properties"]["op"]
    return set(spec.get("enum", [spec.get("const")]))


def observe(folder, client, label, frames, originals=True):
    reply = use(folder, client, label, INSPECT, start_frame=frames[0], end_frame=frames[-1],
                include_originals=originals)
    valid(folder, label, reply, list(frames), originals)
    return reply


def stock(folder, owner, client, case, result, tools):
    before = capture(owner, folder, "NATIVE_BEFORE_STOCK", case)
    result["native_before"] = put(folder / "NATIVE_BEFORE.json", before)
    contact = observe(folder, client, "STOCK_CONTACT", (49, 49.5, 50))
    contact_body = contact["value"]
    result.update(contact=pin(folder / "STOCK_CONTACT.json"), operations=sorted(operations(tools)))
    result["repair_rejection"] = pin(folder / "STOCK_REPAIR.json") if (
        failed := use(folder, client, "STOCK_REPAIR", REPAIR, observation_ref=contact_body["observation_ref"])
    )["is_error"] else None
    after = capture(owner, folder, "NATIVE_AFTER_STOCK", case)
    result["native_after"] = put(folder / "NATIVE_AFTER.json", after)
    ensure(before == after and not list((folder / "delivery").glob("*.blend")), "Stock changed the scene")
    ensure([row["crossing_pairs"] for row in contact_body["samples"]] == [0, 7, 0],
           "Stock did not reproduce genuine contact")
    ensure(REPAIR not in operations(tools) and failed["is_error"], "Stock already supports the proposed operation")
    args = {"start_frame": NEAR[0], "end_frame": NEAR[0], "include_originals": False}
    uncovered = use(folder, client, "STOCK_NEAR_UNREGISTERED", INSPECT, **args)
    result.update(status="stock_qualified", crossing_counts=[0, 7, 0],
                  near_unregistered=pin(folder / "STOCK_NEAR_UNREGISTERED.json"),
                  near_reason=uncovered["value"].get("reason"), native_unchanged=True)


def stock_guards(folder, owner, client, case, result, tools):
    before = capture(owner, folder, "NATIVE_BEFORE_STOCK_CONTROL", case)
    name = case["control"]
    states = tuple(case["schedule"])
    result["controls"] = []
    live = observe(folder, client, "STOCK_CONTROL", states)
    result["controls"].append(pin(folder / "STOCK_CONTROL.json"))
    summaries = live["value"]["sample_findings"]
    if name == "foreground":
        ensure(any(row["crossing_pairs"] == 7 and any(x["witnesses_behind_first_surface"]
                    for x in row["camera_first_layers"]) for row in summaries),
               "Actual foreground fixture did not exercise geometric contact behind the first surface")
        original_ref = live["value"]["observation_ref"]
        ordinary.frame(owner, folder, "ADVANCE_FRAME", states[-1])
        stale = use(folder, client, "STOCK_STALE", VIEW, observation_ref=original_ref)
        ordinary.frame(owner, folder, "RESTORE_START", sum(before["frame"]))
        ensure(stale["is_error"], "Stock accepted a stale reference")
        result["controls"].append(pin(folder / "STOCK_STALE.json"))
    if name == "touch":
        ensure(any(row["boundary_touch_pairs"] > 0 and row["crossing_pairs"] == 0 for row in summaries),
               "Actual touch fixture did not distinguish boundary from transverse contact")
    after = capture(owner, folder, "NATIVE_AFTER_STOCK_CONTROL", case)
    ensure(before == after and not list((folder / "delivery").glob("*.blend")), "Stock control changed scene")
    result.update(status="stock_control_qualified", native_unchanged=True, samples=summaries)


def near(folder, owner, client, case, result, tools):
    near_frame, = case["schedule"]
    before = capture(owner, folder, "NATIVE_BEFORE_NEAR", case)
    result["native_before"] = put(folder / "NATIVE_BEFORE.json", before)
    ensure(sum(before["frame"]) == near_frame, "Fixture not already open at current frame")
    contact = observe(folder, client, "NEAR_CURRENT", (near_frame,))
    row, = contact["value"]["samples"]
    ensure(row["crossing_pairs"] == row["boundary_touch_pairs"] == row["coplanar_overlap_pairs"] == 0
           and 0.0 < row["clearance"]["distance_mm"] < 1.0, "No confirmed close separation")
    pictures = use(folder, client, "NEAR_ORIGINALS_REOPEN", VIEW,
                   observation_ref=contact["value"]["observation_ref"])
    valid(folder, "NEAR_ORIGINALS_REOPEN", pictures, [near_frame], True)
    ensure(pictures["value"]["reused_observation"] is True, "Ordinary signed images did not reuse their source")
    for role in ("front", "oblique"):
        expected = next(gallery[role]["sha256"] for gallery in case["photos"].values())
        ensure(any(image["sha256"] == expected for image in pictures["images"]), f"Missing genuine {role} original")
    rejected = use(folder, client, "NEAR_NO_REPAIR", REPAIR, observation_ref=contact["value"]["observation_ref"])
    ensure(rejected["is_error"], "Near-only entry admitted editing")
    after = capture(owner, folder, "NATIVE_AFTER_NEAR", case)
    result["native_after"] = put(folder / "NATIVE_AFTER.json", after)
    ensure(before == after and not list((folder / "delivery").glob("*.blend")), "Near read changed native state")
    result.update(status="near_ordinary_qualified", frame=near_frame, native_unchanged=True,
                  contact=pin(folder / "NEAR_CURRENT.json"), originals=pin(folder / "NEAR_ORIGINALS_REOPEN.json"),
                  no_repair=pin(folder / "NEAR_NO_REPAIR.json"), sample=row, operations=sorted(operations(tools)))


def pose_fingerprints(owner, folder, case, tag, frames):
    live = capture(owner, folder, f"{tag}_CURRENT", case)
    rows = {}
    try:
        for index, sample in enumerate(frames, 1):
            name = f"{tag}_{index:02d}"
            restored = ordinary.frame(owner, folder, f"{name}_FRAME", sample)
            state = capture(owner, folder, name, case)
            ensure(sum(restored) == sample and state["frame"] == restored, "Actual fingerprint on wrong pose")
            rows[str(sample)] = state
    finally:
        ordinary.frame(owner, folder, f"{tag}_RESTORE_FRAME", sum(live["frame"]))
    ensure(live == capture(owner, folder, f"{tag}_RESTORED", case), "QA fingerprint changed current pose")
    return {"current": live, "poses": rows}


def trial(folder, owner, client, case, result, tools):
    scope = sorted(operations(tools))
    result["operations"] = scope
    ensure({REPAIR, PREVIEW, REVERT} <= set(scope), "Ordinary editable garment operations absent")
    frames = (48, 49, NEAR[0], 49.5, NEAR[1], 50, 51)
    initial = pose_fingerprints(owner, folder, case, "TRIAL_BEFORE", frames)
    result["initial"] = put(folder / "NATIVE_TRIAL_BEFORE.json", initial)
    contact = observe(folder, client, "TRIAL_CONTACT", (49, 49.5, 50))
    result["contact"] = pin(folder / "TRIAL_CONTACT.json")
    ensure([row["crossing_pairs"] for row in contact["value"]["samples"]] == [0, 7, 0],
           "No actual transverse crossing in editable source")
    prepared = use(folder, client, "TRIAL_PREPARE", REPAIR, observation_ref=contact["value"]["observation_ref"])
    result["prepare"] = {"wire": pin(folder / "TRIAL_PREPARE.json"),
                         "status": prepared["value"].get("status"), "value": prepared["value"]}
    ensure(capture(owner, folder, "AFTER_PREPARE", case) == initial["current"], "Preparation changed active state")
    proposed = prepared["value"].get("plan_ref")
    if prepared["is_error"] or not proposed:
        result.update(status="trial_prepare_refused", native_unchanged=True)
        return
    need_preview = {"op": PREVIEW, "session_id": ordinary.host.SESSION, "plan_ref": proposed, "authorize": True}
    ensure(prepared["value"]["next_request"] == need_preview
           and prepared["value"]["vertex_max_mm"] == 4 and prepared["value"]["sum_max_mm"] == 8,
           "Ordinary next request or actual allowances changed")
    withheld = use(folder, client, "TRIAL_AUTHORITY_WITHHELD", PREVIEW, plan_ref=proposed, authorize=False)
    ensure(withheld["is_error"] and capture(owner, folder, "AFTER_AUTHORITY_WITHHELD", case) == initial["current"],
           "Preview could proceed without explicit current authority")
    preview = use(folder, client, "TRIAL_PREVIEW", PREVIEW, plan_ref=proposed, authorize=True)
    body = preview["value"]
    result["preview"] = {"wire": pin(folder / "TRIAL_PREVIEW.json"), "status": body.get("status"), "value": body}
    if preview["is_error"] or body.get("status") != "garment_trial_previewed":
        after = pose_fingerprints(owner, folder, case, "TRIAL_REFUSED", frames)
        result["refused"] = put(folder / "NATIVE_TRIAL_REFUSED.json", after)
        ensure(initial == after and not list((folder / "delivery").glob("*.blend")),
               "Rejected preview did not preserve native source and all measured poses")
        result.update(status="trial_preview_refused", restored=True)
        return
    compare = pose_fingerprints(owner, folder, case, "TRIAL_ACTIVE", frames)
    result["active"] = put(folder / "NATIVE_TRIAL_ACTIVE.json", compare)
    ensure(initial["poses"]["49.5"]["evaluated"] != compare["poses"]["49.5"]["evaluated"],
           "Reported real preview did not change the crossing frame")
    for sample in (48, 49, NEAR[0], NEAR[1], 50, 51):
        key = str(sample)
        ensure(initial["poses"][key]["evaluated"] == compare["poses"][key]["evaluated"],
               f"Protected pose moved: {sample}")
    reverted = use(folder, client, "TRIAL_REVERT", REVERT, preview_ref=body["preview_ref"])
    result["revert"] = {"wire": pin(folder / "TRIAL_REVERT.json"),
                        "status": reverted["value"].get("status"), "value": reverted["value"]}
    after = pose_fingerprints(owner, folder, case, "TRIAL_REVERTED", frames)
    result["after"] = put(folder / "NATIVE_TRIAL_REVERTED.json", after)
    ensure(not reverted["is_error"] and after == initial and not list((folder / "delivery").glob("*.blend")),
           "Explicit ordinary revert did not restore the active scene")
    result.update(status="trial_preview_and_revert_observed", restored=True)


def editable_guards(folder, owner, client, case, result, tools):
    before = capture(owner, folder, "EDIT_GUARD_INITIAL", case)
    ordinary.frame(owner, folder, "NEAR_CURRENT_FRAME", NEAR[0])
    near_before = capture(owner, folder, "EDIT_GUARD_NEAR_BEFORE", case)
    now = observe(folder, client, "EDIT_GUARD_NEAR", (NEAR[0],), originals=False)
    unchanged = use(folder, client, "EDIT_GUARD_PREPARE_NEAR", REPAIR,
                    observation_ref=now["value"]["observation_ref"])
    ensure(not unchanged["is_error"] and unchanged["value"]["status"] == "unchanged"
           and unchanged["value"]["writes"] == 0 and "plan_ref" not in unchanged["value"]
           and near_before == capture(owner, folder, "EDIT_GUARD_NEAR_AFTER", case),
           "Fresh editable registration offered an edit for a verified near gap")
    ordinary.frame(owner, folder, "RETURN_INITIAL_FRAME", sum(before["frame"]))
    crossed = use(folder, client, "EDIT_GUARD_CONTACT", INSPECT, start_frame=49, end_frame=50,
                  include_originals=False)
    ensure(not crossed["is_error"], "Current crossing view not available in the editable controls")
    ref = crossed["value"]["observation_ref"]
    foreign = call(client, folder, "EDIT_GUARD_FOREIGN_SESSION", ordinary.REFINE,
                   {"op": REPAIR, "observation_ref": ref, "session_id": "unregistered-other-session"})
    ensure(foreign["is_error"], "Other session could prepare")
    prepared = use(folder, client, "EDIT_GUARD_PREPARE", REPAIR, observation_ref=ref)
    ensure(not prepared["is_error"] and prepared["value"].get("plan_ref"), "Valid current plan required")
    _offset(owner, folder, "EDIT_GUARD_OUTSIDE_CHANGE", case, False)
    outside = capture(owner, folder, "EDIT_GUARD_OUTSIDE_STATE", case)
    ensure(outside["matrix"] != before["matrix"], "Actual detached-source test did not change")
    try:
        stale = use(folder, client, "EDIT_GUARD_STALE_OBSERVATION", REPAIR, observation_ref=ref)
        denied = use(folder, client, "EDIT_GUARD_STALE_PLAN", PREVIEW, plan_ref=prepared["value"]["plan_ref"],
                     authorize=True)
        ensure(stale["is_error"] and denied["is_error"] and outside == capture(owner, folder, "OUTSIDE_AFTER", case),
               "Actual external change was accepted or overwritten")
    finally:
        _offset(owner, folder, "RETURN_OUTSIDE_CHANGE", case, True)
    final = capture(owner, folder, "EDIT_GUARD_FINAL", case)
    ensure(before == final and not list((folder / "delivery").glob("*.blend")),
           "Read-only and stale operations did not preserve source")
    result.update(status="editable_guards_qualified", native_unchanged=True,
                  controls=[pin(folder / f"{name}.json") for name in (
                      "EDIT_GUARD_NEAR", "EDIT_GUARD_PREPARE_NEAR", "EDIT_GUARD_FOREIGN_SESSION",
                      "EDIT_GUARD_PREPARE", "EDIT_GUARD_STALE_OBSERVATION", "EDIT_GUARD_STALE_PLAN")])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("phase", choices=("stock", "stock-controls", "near", "trial", "editable-guards"))
    parser.add_argument("--commit")
    parser.add_argument("--product")
    args = parser.parse_args()
    case = source_case()
    product = ROOT / "product_A/PRODUCT.json"
    if args.phase == "stock":
        receipt = run(args.generation, "midpose", product, case, stock, A, registration(case))
        return int(receipt["status"] != "stock_qualified")
    if args.phase == "near":
        product = ROOT / "product_near/PRODUCT.json"
        cases = read(SOURCE)["cases"]
        rows = [run(args.generation, name, product, cases[name], near, B_NEAR, registration(cases[name]))
                for name in ("near", "reverse_near")]
        return int(any(row["status"] != "near_ordinary_qualified" for row in rows))
    if args.phase in ("trial", "editable-guards"):
        ensure(args.commit and args.product, "Provide a frozen editable product generation and commit")
        cfg = registration(case)
        scope = pin(SOURCE.with_name("EDIT_SCOPE.json"))
        cfg["repair"] = {"edit_scope": {key: scope[key] for key in ("path", "sha256")},
                         "interval": [49, 50], "reserved_frames": list(NEAR)}
        product = ROOT / args.product / "PRODUCT.json"
        if args.phase == "trial":
            result = run(args.generation, "midpose", product, case, trial, args.commit, cfg)
            return int(result["status"] != "trial_preview_and_revert_observed")
        cfg["schedule"] = sorted(set(cfg["schedule"]) | set(NEAR))
        result = run(args.generation, "midpose", product, case, editable_guards, args.commit, cfg)
        return int(result["status"] != "editable_guards_qualified")
    controls = {slug: own_legacy_registration(control, slug) for slug, control in
                {"foreground": read(FOREGROUND)["case"], "touch": read(PREVIOUS)["cases"]["touch"]}.items()}
    receipts = [run(args.generation, name, product, dict(control, control=name), stock_guards, A,
                    registration(control)) for name, control in controls.items()]
    return int(any(receipt["status"] != "stock_control_qualified" for receipt in receipts))


if __name__ == "__main__":
    raise SystemExit(main())
