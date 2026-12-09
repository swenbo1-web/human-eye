"""Qualify live posed garment contact through real production stdio."""
from argparse import ArgumentParser
from pathlib import Path

from ordinary095 import ROOT, REFINE, call, capture, ensure, export, frame, host, pin, put, qa, read, run


PUBLIC = ROOT / "fixture/release_001/PUBLIC.json"
FOREGROUND = ROOT / "fixture/foreground_002/PUBLIC.json"
B = "8f6a061c837c735fc470ad8b0eedd06d01c0ae92"
INSPECT = "inspect_garment_contact"
VIEW = "view_garment_contact"


def checked_source(row):
    checked = pin(row["path"])
    ensure(checked["sha256"] == row["sha256"] and checked["bytes"] == row["bytes"], "Public source bytes changed")
    return {key: checked[key] for key in ("path", "sha256")}


def registration(case):
    cfg = {key: case[key] for key in ("scene", "objects", "rig", "action", "fps", "units_m", "schedule")}
    cfg["registration"] = checked_source(case["registration"])
    cfg["photos"] = [{"frame": float(t), "role": role, "camera": row["camera"],
                     "file": checked_source(row), "pose_sha256": row["pose_sha256"]}
                    for t, gallery in sorted(case.get("photos", {}).items(), key=lambda x: float(x[0]))
                    for role, row in gallery.items()]
    return cfg


def use(leaf, client, name, op, **args):
    return call(client, leaf, name, REFINE, {"op": op, **args})


def valid(leaf, label, reply, expected_frames=None, photographs=False):
    value = reply["value"]
    ensure(not reply["is_error"] and value["status"] in {"posed_contact_observed", "posed_contact_partial"},
           "Ordinary production garment result not returned")
    ensure(value["writes"] == 0 and value["read_only"] and value["scene_restoration"]["exact_state_verified"]
           and value["coverage"]["continuous_check"] is False and set(value["limitations"].values()) >= {"unknown"},
           "Missing scope or read-only proof")
    if expected_frames is not None:
        ensure([row["frame"] for row in value["samples"]] == expected_frames,
               "Published sample denominator disagrees with the frozen schedule")
    if photographs:
        found = value.get("originals_delivery", {})
        files = found.get("files", [])
        ensure(found.get("status") == "complete" and len(files) == len(reply["images"]) and len(files) > 0,
               "Ordinary photos failed to bind to actual wire bytes")
        for f, image in zip(files, reply["images"], strict=True):
            linked = pin(f["path"])
            ensure(linked["sha256"] == f["sha256"] == image["sha256"] and linked["bytes"] == image["bytes"],
                   "Actual provenance picture is not the emitted original")
    return pin(leaf / f"{label}.json")


def _offset(owner, leaf, label, case, undo):
    code = "import bpy,json\n" + f"obj=bpy.context.scene.objects[{case['object_name']!r}]\n"
    if undo:
        code += "obj.location=bpy.app.driver_namespace.pop('_pose095_saved_location')\n"
    else:
        code += "bpy.app.driver_namespace['_pose095_saved_location']=list(obj.location)\nobj.location.x += .001\n"
    code += "bpy.context.view_layer.update()\nprint(json.dumps(list(obj.location)))\n"
    return qa(owner, leaf, label, code)


def _action(owner, leaf, label, case, undo):
    code = "import bpy,json\n" + f"rig=bpy.context.scene.objects[{case['rig_name']!r}]\n" + "anim=rig.animation_data\n"
    if undo:
        code += ("action,slot=bpy.app.driver_namespace.pop('_pose095_saved_action')\n"
                 "anim.action=action\n"
                 "if slot is not None: anim.action_slot=slot\n")
    else:
        code += "bpy.app.driver_namespace['_pose095_saved_action']=(anim.action,anim.action_slot)\nanim.action=None\n"
    code += "bpy.context.view_layer.update()\nprint(json.dumps(anim.action.name if anim.action else None))\n"
    return qa(owner, leaf, label, code)


def reject(result):
    ensure(result["is_error"] and result["value"].get("status") == "error" and not result["images"],
           "Old or unregistered request did not explicitly refuse")


def candidate(leaf, owner, rpc, case, result, tools):
    tool = next(entry for entry in tools if entry["name"] == REFINE)
    ensure(tool["inputSchema"]["properties"]["op"]["enum"] == [INSPECT, VIEW], "Invalid editable scope")
    initial = capture(owner, leaf, "BEFORE_ORDINARY_CUSTODY", case)
    samples = case["samples"]
    summaries = {}
    if case["objects"]["sleeve"] == "SKM_Richie.001" and (samples[0],samples[-1]) == (1,101):
        first = use(leaf, rpc, "ACTUAL_SHORT_POSE_CONTACT", INSPECT, start_frame=49, end_frame=50, include_originals=True)
        summaries["short_range"] = valid(leaf, "ACTUAL_SHORT_POSE_CONTACT", first, [49,49.5,50], True)
        ensure(capture(owner, leaf, "AFTER_SHORT_POSE_CUSTODY", case) == initial, "Short observation changed the live scene")
        view = use(leaf, rpc, "ACTUAL_PHOTO_REOPEN", VIEW, observation_ref=first["value"]["observation_ref"])
        summaries["photos"] = valid(leaf, "ACTUAL_PHOTO_REOPEN", view, [49,49.5,50], True)
        ensure(view["value"]["reused_observation"] is True, "Original photos did not reuse registered observation")
        complete = use(leaf, rpc, "ACTUAL_FULL_POSE_CONTACT", INSPECT, include_originals=False)
        summaries["full_range"] = valid(leaf, "ACTUAL_FULL_POSE_CONTACT", complete, samples)
    else:
        complete = use(leaf, rpc, "ACTUAL_FULL_POSE_CONTACT", INSPECT, include_originals=True)
        summaries["full_range"] = valid(leaf, "ACTUAL_FULL_POSE_CONTACT", complete, samples, True)
    full = complete["value"]
    if case.get("exercise_stale"):
        old = first["value"]["observation_ref"]
        reject(use(leaf, rpc, "REJECT_PREVIOUS_OBSERVATION", VIEW, observation_ref=old))
        ref = full["observation_ref"]
        initial_frame = sum(initial["frame"])
        noncurrent = next(t for t in samples if t != initial_frame)
        frame(owner, leaf, "ACTUAL_EXTERNAL_TIMELINE_CHANGE", noncurrent)
        try:
            reject(use(leaf, rpc, "REJECT_OBSERVATION_AFTER_FRAME_CHANGE", VIEW, observation_ref=ref))
        finally:
            frame(owner, leaf, "RESTORE_EXTERNAL_TIMELINE_CHANGE", initial_frame)
        _offset(owner, leaf, "ACTUAL_EXTERNAL_SUBJECT_CHANGE", case, False)
        try:
            changed = capture(owner, leaf, "EXTERNAL_SUBJECT_NATIVE_PROOF", case)
            ensure(changed["matrix"] != initial["matrix"], "Native external transform did not change")
            reject(use(leaf, rpc, "REJECT_OBSERVATION_AFTER_SUBJECT_CHANGE", VIEW, observation_ref=ref))
        finally:
            _offset(owner, leaf, "RESTORE_EXTERNAL_SUBJECT_CHANGE", case, True)
        swapped = _action(owner, leaf, "ACTUAL_EXTERNAL_ACTION_UNBIND", case, False)
        try:
            ensure(swapped is None, "Actual action unbind was not realized")
            reject(use(leaf, rpc, "REJECT_OBSERVATION_AFTER_ACTION_CHANGE", VIEW, observation_ref=ref))
        finally:
            ensure(_action(owner, leaf, "RESTORE_EXTERNAL_ACTION", case, True) == case["action_name"],
                   "Native action name did not restore")
        foreign = call(rpc, leaf, "REJECT_FOREIGN_SESSION", REFINE,
                       {"op": VIEW, "session_id": str(host.SESSION) + "-wrong", "observation_ref": ref})
        reject(foreign)
        uncovered = use(leaf, rpc, "ACTUAL_UNCOVERED_ENDPOINTS", INSPECT, start_frame=49.25, end_frame=50, include_originals=False)
        valid(leaf, "ACTUAL_UNCOVERED_ENDPOINTS", uncovered, [49.5, 50])
        ensure(uncovered["value"]["status"] == "posed_contact_partial"
               and uncovered["value"]["coverage"]["unobserved_endpoints"] == [49.25],
               "An unsampled boundary was published as covered")
        summaries["controls"] = [pin(p) for p in sorted(leaf.glob("REJECT_*.json"))]
    final = capture(owner, leaf, "AFTER_ORDINARY_CUSTODY", case)
    ensure(final == initial and not list((leaf / "delivery").glob("*.blend")), "Ordinary use changed native scene or delivered an edit")
    result.update(status="candidate_observed", preserved_native_state=True, evidence_summaries=summaries,
                  coverage=full["coverage"], poses=[{k: row[k] for k in (
                      "frame", "status", "crossing_pairs", "boundary_touch_pairs", "coplanar_overlap_pairs",
                      "marginal_intersection_pairs", "clearance", "pair_coverage", "elapsed_ns")}
                      for row in full["samples"]])


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("cases", nargs="+")
    cli.add_argument("--product-dir", default="product_B")
    cli.add_argument("--commit", default=B)
    cli.add_argument("--public", type=Path, default=PUBLIC)
    cli.add_argument("--foreground", type=Path, default=FOREGROUND)
    cli.add_argument("--stale", action="store_true")
    args = cli.parse_args()
    index = read(args.public)["cases"]
    if args.foreground.is_file():
        index = {**index, "foreground": read(args.foreground)["case"]}
    product = ROOT / args.product_dir / "PRODUCT.json"
    export(args.commit, product)
    runs = []
    for slug in args.cases:
        case = dict(index[slug])
        case["exercise_stale"] = args.stale and slug == "midpose"
        runs.append(run(args.generation, slug, product, case, candidate, candidate=registration(case), commit=args.commit))
    return all(row["status"] == "candidate_observed" for row in runs)


if __name__ == "__main__":
    raise SystemExit(int(not main()))
