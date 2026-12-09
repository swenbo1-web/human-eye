"""Run 093 through the actual App carrier and the complete ordinary M6 catalogue."""
from argparse import ArgumentParser
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_restoration_reference_choice_092/consumer"))
import app092 as prior
import audit092 as audit


need, pin, read, put, checked = prior.need, prior.pin, prior.read, prior.put, prior.checked
CYCLE = "M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093"
ROOT = prior.ROOT.with_name(CYCLE)
CONSUMER = ROOT / "consumer"
CONTRACT = "880bbc8b509a79acc96073d57a003f06699e49f7"
CANDIDATE = "26b3f32883548cb24eec5f5ada8c160c4e968973"
BASELINE_PATH = "verification/m6_same_side_transition_dose_093/BASELINE.json"
BASELINE_RAW = subprocess.check_output(["git", "show", f"{CONTRACT}:{BASELINE_PATH}"], cwd=HERE)
BASELINE = json.loads(BASELINE_RAW)
need(BASELINE["cycle"] == CYCLE, "Wrong fixed 093 baseline")
PROMPT = prior.PROMPT
READ_NAMES = {"reference_gallery", "compare_reference", "assess_eye_damage"}
TRIAL_NAMES = {"preview", "prepare_reference_trial", "review", "view_preview",
               "decide_preview", "verify_delivery", "revert", "commit"}
GALLERY_QUERY = "ACTUAL_SOURCE_GALLERY"
DRAFT_NAMES = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}


def owned(path, parent):
    exact = path.resolve(strict=True)
    need(exact.is_file() and exact.is_relative_to(parent.resolve(strict=True)), "Evidence escapes 093 ownership")
    return exact


def asset_photos(asset):
    for case in prior.BOOK["lee_public_inputs"].values():
        if prior.same_bytes(case["scene"], asset):
            return {"front": case["photos"]["front"], "oblique": case["photos"]["right"]}
    raise ValueError("The real 093 App scene must be the pre-registered Lee input")


def make_lane(source, proof_role, selected_reads, guard_path=None, preview=False, foreground=False):
    source = owned(source, ROOT / "engineering")
    row = read(source)
    need(row["source_unchanged"] and row["closed"]["process_reaped"]
         and not row["closed"]["released_port"]["any_listener"], "Native fixture did not release its real owner")
    configuration = checked(row["actual_config"])
    config = read(configuration)["local_refine"]
    asset = row["input"]
    photos = asset_photos(asset)
    need(config["input_sha256"] == asset["sha256"] and "expression_repair" in config
         and config["trial_limits"] == {"attempts": 1, "strengths": ["moderate"]},
         "093 App must prove an actual editable ordinary context with one moderate attempt")
    need(read(checked(row["product"]))["product"]["commit"] == CANDIDATE,
         "Use the exact isolated 093 product for App qualification")
    receipts = []
    for requested in selected_reads:
        receipt = owned(source.parent / (requested + ".json"), ROOT / "engineering")
        body = read(receipt)
        need(body["request"]["op"] in READ_NAMES and not body["is_error"] and not body["value"].get("writes", 0),
             "App read replay needs actual ordinary zero-write proof")
        receipts.append({"receipt": pin(receipt), "label": requested,
                         "requires_current_media": requested == GALLERY_QUERY})
    need(receipts, "At least one actual ordinary read is required")
    trial = None
    if preview:
        need(row["status"] in {"trial_saved", "trial_reverted"} and row["physical_checks_passed"],
             "Zero-model preview and revert need an ordinary proven-safe draft")
        preview_wire = checked(row["preview"])
        need(read(preview_wire)["value"]["deformation_visibility"]["status"] == "clear",
             "Native draft never passed endpoint visibility")
        trial = {"native_result": pin(source), "native_prepare": row["preparation"], "native_preview": row["preview"]}
    guard, blocker = None, None
    if guard_path:
        path = owned(source.parent / (guard_path + ".json"), ROOT / "engineering")
        wire = read(path)
        need(wire["request"]["op"] == "prepare_reference_trial" and wire["value"].get("status") != "prepared"
             and not wire["value"].get("writes", 0), "Only a real preparation denial can be repeated here")
        guard = pin(path)
    if foreground:
        need(guard is not None and row.get("foreground") == guard and trial is None,
             "An actual native foreground receipt is required")
        public = ROOT / "engineering_inputs/LEE_READY_093.json"
        world = read(public)["points"]["a"]["world"]
        need(len(world) == 3 and all(type(i) in (int, float) and isfinite(i) for i in world),
             "The actual public material point is required")
        blocker = {"target": world, "owned_public_register": pin(public)}
    return {"slot": proof_role, "asset": asset, "photos": photos, "product": row["product"], "editable": True,
            "configuration": pin(configuration), "operations": sorted(READ_NAMES | TRIAL_NAMES),
            "native_receipt": pin(source), "reads": receipts, "trial": trial, "guard": guard, "foreground": blocker}


def mounted(record):
    return {**record, "case": "artec", "specimen": "holdout", "session": "review-093",
            "registration": {"object_name": "Registered surface"}, "arm": "B", "operator_m4": False,
            "reinspection": False, "reviewed_draft_decision": True, "continuation_actions": False,
            "observation_to_trial": True, "new_strokes": 1, "window_ns": prior.WINDOW, "cap": prior.CAP}


@contextmanager
def active_foreground(leaf, owner, blocker):
    checked(blocker["owned_public_register"])
    x, y, z = blocker["target"]
    vertices = [(x + a, y + b, z + .001) for a, b in
                ((-.0002, -.0002), (.0002, -.0002), (.0002, .0002), (-.0002, .0002))]
    base = prior.inherited.old.host.OLD.base
    base.gui_qa(owner, "ADD_ACTUAL_APP_FOREGROUND", f"""import bpy
mesh = bpy.data.meshes.new('Private 093 App verification face')
mesh.from_pydata({vertices!r}, [], [(0, 1, 2, 3)])
mesh.update()
obj = bpy.data.objects.new('Private 093 App foreground', mesh)
bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.update()
print(obj.name)
""", leaf)
    try:
        yield
    finally:
        base.gui_qa(owner, "REMOVE_ACTUAL_APP_FOREGROUND", """import bpy
obj = bpy.data.objects['Private 093 App foreground']
mesh = obj.data
bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.meshes.remove(mesh)
bpy.context.view_layer.update()
print('removed')
""", leaf)


def qualification_reads(leaf, lane, ask, owner):
    found = prior_reads(leaf, lane, ask)
    if lane["guard"] is not None:
        old = read(checked(lane["guard"]))
        request = {**old["request"], "session_id": lane["session"]}
        occlusion = active_foreground(leaf, owner, lane["foreground"]) if lane["foreground"] else nullcontext()
        with occlusion:
            reply, actual = ask("REAL_EDITABLE_PREPARATION_REFUSAL", prior.inherited.TOOL, request)
        need(reply["isError"] == old["is_error"] and actual["status"] == old["value"]["status"]
             and all(actual.get(k) == old["value"].get(k) for k in ("reason", "error", "trial_attempts_remaining"))
             and actual["status"] != "prepared" and not actual.get("writes", 0),
             "Actual App safety result differs from the same registered editable native refusal")
        found.append({"label": "actual_editable_refusal", "native_receipt": lane["guard"],
                      "app_receipt": pin(leaf / "REAL_EDITABLE_PREPARATION_REFUSAL.json"),
                      "status": actual["status"], "media": []})
    return found


prior_reads = prior.readonly_replay


def reversible_preview(leaf, lane, ask, owner, source):
    trial = lane["trial"]
    expected = read(checked(trial["native_preview"]))["value"]
    subject = lane["registration"]["object_name"]
    before = prior.inherited.old.host.proof(owner, source, subject, leaf, "APP_BEFORE_PREPARE")
    request = {**read(checked(trial["native_prepare"]))["request"], "session_id": lane["session"]}
    raw, prepared = ask("APP_ACTUAL_PREPARE", prior.inherited.TOOL, request)
    need(not raw["isError"] and prepared["status"] == "prepared" and prepared["writes"] == 0 and
         prepared["trial_attempts_remaining"] == 1 and before == prior.inherited.old.host.proof(
             owner, source, subject, leaf, "APP_AFTER_ZERO_WRITE_PREPARE"),
         "Actual preparation changed the mesh or stock")
    raw, draft = ask("APP_ACTUAL_PREVIEW", prior.inherited.TOOL, prepared["next_actions"]["preview"]["arguments"])
    fields = ("base_geometry_sha256", "evaluated_geometry_sha256", "shape_key_coordinate_sha256",
              "affected_control_vertices", "maximum_displacement_mm")
    need(not raw["isError"] and draft["status"] == "previewed" and
         all(draft[k] == expected[k] for k in fields), "Actual App formed a different native draft")
    ref = draft["preview_ref"]
    scope = {"session_id": lane["session"], "preview_ref": ref}
    raw, looked = ask("APP_ACTUAL_IMAGES", prior.inherited.TOOL, {"op": "view_preview", **scope, "view_set": "decision"})
    need(not raw["isError"] and looked["preview_ref"] == ref, "App got images of another draft")
    decoded = prior.images(raw)
    linked = {row["role"]: pin(Path(row["path"])) for row in looked["originals_delivery"]["files"]
              if row["role"] in DRAFT_NAMES}
    need(set(linked) == DRAFT_NAMES and all(any(prior.same_bytes(p, q) for q in decoded) for p in linked.values()),
         "App did not receive all four true original images")
    raw, reviewed = ask("APP_ACTUAL_REVIEW", prior.inherited.TOOL, {"op": "review", **scope})
    need(not raw["isError"] and reviewed["checks"]["status"] == "pass", "Ordinary draft did not pass review")
    action = looked["reviewed_draft"]["choices"]["revert_and_verify"]["arguments"]
    need(action["op"] == "decide_preview" and action["decision"] == "revert" and action["preview_ref"] == ref,
         "Expected explicit revert of the reviewed native draft")
    raw, restored = ask("APP_ACTUAL_REVERT", prior.inherited.TOOL, action)
    after = prior.inherited.old.host.proof(owner, source, subject, leaf, "APP_AFTER_REAL_REVERT")
    need(not raw["isError"] and restored["status"] == "reverted" and restored["current_state"]["exact"] and
         restored["current_state"]["trial_attempts_used"] == 1 and before == after,
         "Withdrawal did not restore the original scene or consumed stock")
    return {"actual_reversible_trial": True, "images": linked, "native_before": before, "native_after": after,
            "draft": ref, "native_engineering_proof": trial["native_result"]}


def execute(leaf, record, formal=False, ready=None, plan=None):
    lane = mounted(record)
    holder = {}
    configure = prior.actual_config

    def actual_config(owned_leaf, owner, *args):
        holder["owner"] = owner
        return configure(owned_leaf, owner, *args)

    with patch.multiple(prior, ROOT=ROOT, CONSUMER=CONSUMER, BOOK={"cycle": CYCLE},
                        actual_config=actual_config, preflight_preview=reversible_preview,
                        readonly_replay=lambda target, slot, ask: qualification_reads(target, slot, ask, holder["owner"])):
        result = prior.execute(leaf, lane, formal, ready, plan)
    if formal and (leaf / "BUDGET.sqlite").is_file() and (leaf / "PHASE_AND_BUDGET.json").is_file():
        from receipt086 import tally as stock_tally
        from cost079 import tally as cost_tally

        put(leaf / "FORMAL_STOCK_AND_CLOCKS.json", stock_tally(leaf, result))
        put(leaf / "COSTS.json", cost_tally(leaf))
        with patch.object(audit, "ROOT", ROOT):
            put(leaf / "AUDITED.json", audit.usage_receipts(leaf, lane))
    return result


def formal_gate(details, expected_sha, lane_path):
    path = owned(details, CONSUMER)
    approved = read(path)
    need(pin(path)["sha256"] == expected_sha and approved["prompt"] == PROMPT and
         approved["lane"] == pin(lane_path) and approved["one_question_only"] is True
         and approved["baseline_sha256"] == sha256(BASELINE_RAW).hexdigest(),
         "No exact authority covering this previously unsubmitted natural question")
    need(not list(CONSUMER.glob("FORMAL_CLAIM_*.json")), "The only 093 natural slot already crossed send intent")
    proof = read(checked(approved["independent_gate"]))
    native = read(lane_path)
    need(native["trial"] is not None and proof["natural_eligible"] is True and
         proof["product"] == native["product"] and proof["native_result"] == native["native_receipt"],
         "Complete independent second-role quality and protection gate required")
    receipt = checked(approved["app_preflight"])
    ready = read(receipt)
    need(ready["status"] == "client_preflight_pass" and ready["candidate"] == native["product"]
         and ready["count_actual_turns"] == 0 and not ready.get("submission_audit_failed")
         and ready["preflight"]["ordinary_draft_lifecycle"]["actual_reversible_trial"]
         and read(receipt.parent / "OWNED_INPUT.json")["cases"]["holdout"] == mounted(native)
         and prior.was_closed(receipt.parent, ready), "Only a real same-lane zero-model App preflight qualifies")
    return ready, pin(path)


def no_model_audit(pass_files, failed_files):
    accepted, rejected = {}, []
    for receipt in pass_files:
        result = owned(receipt, CONSUMER)
        row = audit.readonly_qualification(result.parent)
        need(row["case"] not in accepted, "The same actual slot was counted twice")
        draft = row["photographs_and_scope"].get("ordinary_draft_lifecycle")
        if draft:
            reopened = {}
            for role, original in draft["images"].items():
                png = checked(original)
                with audit.Image.open(png) as image:
                    image.load()
                    need(image.format == "PNG", "A draft original no longer opens after App exits")
                    reopened[role] = {**original, "size": list(image.size)}
            row["draft_pngs_reopened_after_app_exit"] = reopened
        accepted[row["case"]] = row
    for receipt in failed_files:
        result = owned(receipt, CONSUMER)
        raw = read(result)
        need(raw["status"] == "failed" and raw["count_actual_turns"] == 0 and
             not raw.get("submission_audit_failed"), "A failed zero-model receipt is required")
        calls = [audit.operation(result.parent, row, row["wire_sent_ns"]) for row in audit.meters(result.parent)]
        rejected.append({"result": pin(result), "wall_ns": raw["wall_ns"], "actual_app_calls": calls,
                         "app_and_owned_close": audit.actual_liveness(result.parent, raw)})
    attempts = [*accepted.values(), *rejected]
    return {"model_questions": 0, "locked_baseline_sha256": sha256(BASELINE_RAW).hexdigest(),
            "actual_app_qualification": accepted, "preserved_qualification_failures": rejected,
            "actual_scene_business": sum(len(row["actual_app_calls"]) for row in attempts),
            "combined_actual_window_ns": sum(row["wall_ns"] for row in attempts)}


def main():
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    stage = sub.add_parser("freeze")
    stage.add_argument("--native", required=True, type=Path)
    stage.add_argument("--slot", required=True)
    stage.add_argument("--read", action="append", required=True)
    stage.add_argument("--guard")
    stage.add_argument("--foreground", action="store_true")
    stage.add_argument("--preview", action="store_true")
    stage.add_argument("--out", required=True, type=Path)
    summary = sub.add_parser("audit-preflight")
    summary.add_argument("--result", action="append", required=True, type=Path)
    summary.add_argument("--failed-result", action="append", default=[], type=Path)
    summary.add_argument("--out", required=True, type=Path)
    for name in ("preflight", "formal"):
        run = sub.add_parser(name)
        run.add_argument("generation")
        run.add_argument("--lane", required=True, type=Path)
        if name == "formal":
            run.add_argument("--go", required=True, type=Path)
            run.add_argument("--approved-go-sha256", required=True)
    args = parser.parse_args()
    if args.action == "freeze":
        need(re.fullmatch(r"s[0-9]{2}", args.slot) and args.out.resolve().is_relative_to(CONSUMER.resolve()),
             "Use a fresh 093 lane")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        print(put(args.out, make_lane(args.native, args.slot, args.read, args.guard, args.preview, args.foreground)),
              flush=True)
        return
    if args.action == "audit-preflight":
        need(args.out.resolve().is_relative_to(CONSUMER.resolve()), "Only the owned study can receive this audit")
        print(put(args.out, no_model_audit(args.result, args.failed_result)), flush=True)
        return
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Owned generation name required")
    lane_file = owned(args.lane, CONSUMER)
    spec = read(lane_file)
    for key in ("asset", "product", "configuration", "native_receipt"):
        checked(spec[key])
    formal = args.action == "formal"
    ready, order = formal_gate(args.go, args.approved_go_sha256, lane_file) if formal else (None, None)
    leaf = CONSUMER / args.generation / spec["slot"]
    actual = execute(leaf, spec, formal, ready, order)
    need(prior.was_closed(leaf, actual) and actual["count_actual_turns"] == int(formal)
         and not actual.get("submission_audit_failed") and
         actual["status"] == ("turns_completed" if formal else "client_preflight_pass"),
         "Qualification/authorized run failed. Its actual first attempt and close receipt were kept.")


if __name__ == "__main__":
    main()
