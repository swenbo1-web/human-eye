"""Reuse the actual 069 Blender host while fixing the 070 editing and dosage comparison."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070")
BASE = ROOT.with_name("M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069")
SESSION = "eye-editable-shading-070"
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_local_shading_repair_069"))
import run069 as prior


old, need, pin, put, read = prior.old, prior.need, prior.pin, prior.put, prior.read
CONTRACT = "3558039327e702fd016c559f51b91c19aadf9572:docs/M6_PLUGIN_EDITABLE_SHADING_TRANSITION_070_TASK.md"
REFERENCE = BASE / "intake/frozen_002/INPUTS.json"


def freeze(folder):
    folder.mkdir(parents=True, exist_ok=False)
    lanes = read(REFERENCE)["cases"]
    for name, source in (("wind", "wind"), ("yunhex", "yunhex_normal_only")):
        for amount in ("half", "full"):
            lanes[f"{name}_{amount}"] = {**deepcopy(lanes[source]), "amount": amount}
    lanes["yunhex_fresh_foreground_depth"] = deepcopy(lanes["yunhex_normal_only"])
    protected = {name: pin(BASE / "ordinary/physical_002" / name / "RESULT.json")
                 for name in ("wind", "yunhex_normal_only", "yunhex_lighting_only")}
    comparison = {"contract": CONTRACT, "previous_ordinary_scope": pin(REFERENCE),
                  "comparison_baselines": protected, "cases": lanes,
                  "dose_plan": {"half": "fixed geodesic midpoint per approved corner", "full": "legacy direction",
                                "scope": "no change to either three-vertex corner allowlist"},
                  "post_edit_controls": {"wind_vertex": 20334, "yunhex_vertex": 3784,
                                         "world_x_mm_per_edit": 1, "verify_at_registered_pose": True},
                  "chord_resolution_mm": .008}
    return put(folder / "INPUTS.json", comparison)


def configure(leaf, owner, support, source, identity, lane):
    prior.ROOT, prior.SESSION = ROOT, SESSION
    old.ROOT, old.SESSION = ROOT, SESSION
    return prior.configure(leaf, owner, support, source, identity, lane)


def probe(owner, leaf, tag, subject, native_path):
    text = old.base.gui_qa(owner, tag, "import bpy, importlib.util, json\n"
        f"_s=importlib.util.spec_from_file_location('shade_proof',{str(native_path)!r})\n"
        "_m=importlib.util.module_from_spec(_s)\n_s.loader.exec_module(_m)\n"
        f"_o=bpy.context.scene.objects[{subject!r}]\n"
        "print('STATE='+json.dumps({'signature':_m.signature(_o),'stroke':_m.is_stroke(_o)}))\n", leaf)
    return json.loads(next(line.removeprefix("STATE=") for line in text.splitlines() if line.startswith("STATE=")))


def _peek(slot, tag, assumed):
    active, envelope = slot.ask(tag, "assess_shading")
    need(not envelope["isError"] and active["status"] == "current_shading_trial"
         and active["preview_ref"] == assumed["preview_ref"] and active["shape"] == assumed["shape"],
         "The ordinary active reader did not receive the exact shading and shape.")
    return active


def drive(case, leaf, owner, rpc, lane, result):
    if case == "yunhex_fresh_foreground_depth":
        registration = lane["registration"]
        before = old.base.probe(owner, leaf, "OCCLUDED_SOURCE_BEFORE", registration["object_name"])
        prior.blocker(owner, leaf, registration)
        body, response = prior.call_assess(old.Slot(leaf, rpc), "ASSESS_FRESH_OCCLUDED", registration,
                                            lane["patches"][0]["triangle"])
        need(not response["isError"] and body["status"] == "kept" and body["shape"]["chord_comparison"]["direction"] == "unknown"
             and body["shape"]["chord_comparison"]["magnitude_mm"] is None and "next_requests" not in body
             and old.base.probe(owner, leaf, "OCCLUDED_SOURCE_AFTER", registration["object_name"]) == before,
             "The genuine foreground did not preserve shape and return unknown chord depth.")
        result.update(status="unknown_depth_held", assessed=body)
        return
    if "amount" not in lane:
        return original_drive(case, leaf, owner, rpc, lane, result)
    slot = old.Slot(leaf, rpc)
    reg, amount = lane["registration"], lane["amount"]
    identity = read(leaf / "PLAN.json")["product"]
    native_path = Path(read(old.checked(identity))["path"])/"human_eye_plugin/local_refine_shading_native.py"
    initial = probe(owner, leaf, "CORNER_ORIGINAL", reg["object_name"], native_path)
    catalogue = rpc.rpc("tools/list", {})["tools"]
    tool, = [entry for entry in catalogue if entry["name"] == old.older.TOOL]
    need(len(catalogue) == 7 and tool["inputSchema"]["properties"]["amount"]["enum"] == ["half", "full"],
         "The real service did not expose the same seven tools and the supported amounts.")
    put(leaf / "TOOLS.json", catalogue)
    if case.startswith("wind"):
        protected, seen = prior.call_assess(slot, "PROTECTED", reg, lane["patches"][1]["triangle"])
        need(not seen["isError"] and protected.get("reason") == "protection_allows_observation_only"
             and protected["authorized_shading_corners"] == 0, "Protected site gained a write permission.")
        _, denied = slot.ask("PROTECTED_PREVIEW_DENIED", "preview_shading", assessment_ref="protected-observation",
                             reference_id="registered-skin-style", amount=amount)
        need(denied["isError"], "Protected area could acquire an editable preview.")
        result["protected"] = protected

    assessed, envelope = prior.call_assess(slot, "ASSESS", reg, lane["patches"][0]["triangle"])
    result["assessed"] = assessed
    need(not envelope["isError"] and assessed["status"] == "assessed"
         and assessed["available_amounts"] == ["half", "full"] and assessed["shape"]["chord_comparison"]["direction"] != "unknown",
         "Neither a qualified draft nor the explicit chord interpretation was available.")
    args = {k:v for k,v in assessed["next_requests"]["try_shading"].items() if k not in {"session_id","op"}}
    # Wind full exercises the original omitted-amount payload.
    if case != "wind_full":
        args["amount"] = amount
    prior_trial, envelope = slot.ask("PREVIEW_FIRST", "preview_shading", **args)
    need(not envelope["isError"] and prior_trial["amount"] == amount and prior_trial["checks"]["status"] == "pass",
         "The first writable preview did not respect the chosen amount.")
    result["first_read"] = _peek(slot, "READ_CURRENT_FIRST", prior_trial)
    result["first_preview"] = prior_trial
    old_ref = prior_trial["preview_ref"]
    reverted, reply = slot.ask("REVERT_FIRST", "revert", preview_ref=old_ref)
    need(not reply["isError"] and reverted["exact_baseline_restored"]
         and probe(owner, leaf, "CORNER_RESTORED", reg["object_name"], native_path) == initial,
         "Withdrawing the preview changed any original coordinates or corner bytes.")
    result["revert"] = reverted

    current, envelope = slot.ask("RECREATED", "preview_shading", **args)
    need(not envelope["isError"] and current["checks"] == prior_trial["checks"],
         "The same fixed source and amount did not produce identical corner bytes.")
    result["preview"] = current
    now = current["preview_ref"]
    _, expired = slot.ask("HISTORIC_REVIEW_REFUSED", "review", preview_ref=old_ref)
    need(expired["isError"], "A withdrawn historical draft remained selectable.")
    result["current_read"] = _peek(slot, "READ_ACTIVE", current)
    result["pictures"] = prior.photographs(slot, "selected", current, assessed)
    review, envelope = slot.ask("SELECTED_REVIEW", "review", preview_ref=now)
    need(not envelope["isError"] and current["checks"] == review["checks"], "Different bytes at final review.")
    result["review"] = review
    args = {"preview_ref": now, "review_ref": review["review_ref"], "operation_id": "shading-070-" + case.replace("_", "-"),
            "delivery": "save_copy_and_reopen"}
    _, blocked = slot.ask("WRONG_REVIEW_DENIED", "commit", **{**args,"review_ref":"other-draft"})
    need(blocked["isError"] and not list((leaf/"delivery").glob("*.blend")), "Different review could publish.")
    saved, envelope = slot.ask("SAVE_SELECTED", "commit", **args)
    need(not envelope["isError"] and saved["status"] == "saved" and saved["preview_ref"] == now
         and saved["shading_delivery"]["mechanism"] == "authored_corner_rows"
         and saved["shading_delivery"]["amount"] == amount, "The ordinary save did not deliver editable row storage.")
    result.update(status="saved", save=saved, delivery=pin(Path(saved["path"])))
    repeated, envelope = slot.ask("RECOVER_SAVE", "commit", **args)
    need(not envelope["isError"] and repeated == saved and len(list((leaf/"delivery").glob("*.blend"))) == 1,
         "Operation recovery made another file or returned a different draft.")


original_drive = prior.drive


def launch(generation, candidate, fixtures, case):
    prior.ROOT, prior.SESSION, prior.drive = ROOT, SESSION, drive
    try:
        prior.launch(generation, candidate, fixtures, case)
    finally:
        prior.drive = original_drive


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    choices = cli.add_subparsers(dest="op", required=True)
    pins = choices.add_parser("freeze")
    pins.add_argument("destination", type=Path)
    export = choices.add_parser("export")
    export.add_argument("commit")
    export.add_argument("destination", type=Path)
    run = choices.add_parser("run")
    run.add_argument("generation")
    run.add_argument("candidate", type=Path)
    run.add_argument("public", type=Path)
    run.add_argument("cases", nargs="+")
    args = cli.parse_args()
    if args.op == "freeze":
        print(freeze(args.destination))
    elif args.op == "export":
        print(old.export_product(args.commit, args.destination))
    else:
        for label in args.cases:
            launch(args.generation, args.candidate, args.public, label)
