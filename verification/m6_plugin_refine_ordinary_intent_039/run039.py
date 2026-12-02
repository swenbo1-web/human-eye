"""Fixed ordinary Blender and production stdio fixtures for 039."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_stroke_choice_038"))
import run038 as prior
import audit038 as audit
import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-ORDINARY-INTENT-039")
START = "5fe86896adcdf340d0bab300e00812e16f62053f"
BASELINE = "587f2c8a834b3124ec07922286b167f545c9079c"
CONTRACT = "b73f9bd821f7efdc429f5412b2394336bf646073:docs/M6_PLUGIN_REFINE_ORDINARY_INTENT_039_TASK.md"
BLOB = "57df62c2c8450c741960714c7e8d6a9c313aea28"
SESSION = "local-refine-039"
ORDER = ("s01", "s02", "s03", "s04")
LIMITS = prior.LIMITS
MODEL, TOOL = prior.MODEL, prior.TOOL
DIAGNOSTIC = "请判断这块已标的眼下皮肤有没有可靠依据能自动修复，告诉我原因。这次只作诊断，请保持原形，不做造型试笔或另存。"
SLOTS = dict(zip(ORDER, (("B", "wind", prior.NATURAL), ("A", "wind", prior.NATURAL),
                        ("B", "face", prior.NATURAL), ("B", "wind", DIAGNOSTIC)), strict=True))
FOLDERS = {"A": "stock", "B": "candidate_fixed"}
FREEZE = ROOT / "intake/FROZEN.json"
SERVICE, BASE, REPAIR, STD, OLD = prior.SERVICE, prior.BASE, prior.REPAIR, prior.STD, prior.OLD
need, read, pin, checked, put, now = prior.need, prior.read, prior.pin, prior.checked, prior.put, prior.now
FACE = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022/runtime/face_lift_001/LIVE_EDITABLE.json")
PRECEDING = ROOT.with_name("M6-PLUGIN-REFINE-STROKE-CHOICE-038")
CONTRAST = PRECEDING / "independent_freeze_001/GEOMETRY_TRUTH.json"
HISTORICAL = PRECEDING / "RAW_INVENTORY.json"
FACE_BYTES = "a0d2c95d87b5187060df2b2d0a03acbddeebcb847b66087afa2b15e934ceeb6e"


def freeze():
    current = subprocess.check_output(["git", "rev-parse", CONTRACT], cwd=HERE.parents[1], text=True).strip()
    need(current == BLOB, "Wrong frozen contract")
    face = read(FACE)["local_refine"]
    wind = read(PRECEDING / "intake/FROZEN.json")["assets"]
    face_source = pin(Path(face["input_blend"]))
    reg = face["registration"]
    need(face_source["sha256"] == FACE_BYTES == face["input_sha256"] and reg["source_triangle"] == 14244
         and reg["max_radius_m"] == .0085 and reg["frame"] == [1, 0.0], "Face source or registration mismatch")
    FREEZE.parent.mkdir(parents=True, exist_ok=False)
    regfile, cameras = FREEZE.parent / "FACE_REGISTRATION.json", FREEZE.parent / "FACE_VISUAL.json"
    put(regfile, reg)
    put(cameras, face["visual"])
    plans = {}
    for slot_id, (arm, asset, prompt) in SLOTS.items():
        path = FREEZE.parent / (slot_id + ".txt")
        path.write_bytes(prompt.encode("utf-8"))
        plans[slot_id] = {"arm": arm, "family": asset, "prompt": pin(path)}
    put(FREEZE, {"contract": CONTRACT, "blob": BLOB, "implementation_parent": START,
                 "control_product": BASELINE, "assets": {"wind": wind, "face": {
                     "asset": face_source, "registration": pin(regfile), "visual": pin(cameras)}},
                 "face_public_source_registration": pin(FACE), "before_wind_geometry": pin(CONTRAST),
                 "previous_raw_inventory": pin(HISTORICAL), "slots": plans, "order": ORDER,
                 "mcp_scope": ["human_eye_scene_observe", TOOL],
                 "fixed_sensitivity": {"max_business_calls": 30, "request_window_s": 540, "trial_limits": LIMITS,
                                       "candidate_delta_reply_utf8_bytes": 4096},
                 "camera_and_scoring_truth_disjoint": True, "model": MODEL, "effort": "medium"})


def row(slot_id):
    data = read(FREEZE)
    arm, family, prompt = SLOTS[slot_id]
    fixed = data["slots"][slot_id]
    need((fixed["arm"], fixed["family"], checked(fixed["prompt"]).read_bytes()) ==
         (arm, family, prompt.encode("utf-8")), "Prompts or context changed")
    return {"id": slot_id, "arm": arm, "family": family, "condition": "open",
            "session": SESSION, "prompt": prompt, "goal": "lift_dent", "limits": LIMITS, **data["assets"][family]}


def select(arm):
    prior.prior.ROOT, prior.prior.SESSION, prior.prior.CONTRACT = ROOT, SESSION, CONTRACT
    return prior.prior.select(FOLDERS[arm])


def export(arm, commit):
    if arm == "A":
        need(commit == BASELINE, "Wrong A control")
    else:
        paths = subprocess.check_output(["git", "diff", "--name-only", BASELINE, commit], cwd=HERE.parents[1],
                                        text=True).splitlines()
        need(any(path.startswith("human_eye_plugin/") for path in paths), "B contains no ordinary plugin change")
    select(arm).stage_source(commit)


def context(registration):
    return {"session_id": SESSION, "object_name": registration["object_name"],
            "source_triangle": registration["source_triangle"], "protections": sorted(registration["hard_regions"])}


@contextmanager
def slot(slot_id, leaf, *, condition=None, arm=None):
    declared = row(slot_id)
    if condition is not None:
        declared["condition"] = condition
    if arm is not None:
        declared["arm"] = arm
    arm, family = declared["arm"], declared["family"]
    source = select(arm).product()
    reg = read(checked(declared["registration"]))
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {declared["asset"]["sha256"]: family + "_039"}
    support = gui.prepare()
    owner = None
    try:
        owner = STD.boot(leaf, declared, source, support, gui)
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        if declared["condition"] == "midgap":
            need(family == "wind", "Only the frozen Wind obstruction is admissible")
            panel = read(PRECEDING / "intake/FROZEN.json")["native_panel"]
            BASE.gui_qa(owner, "MIDGAP_NATIVE_RAYS", prior.prior.fixture_code(reg, panel, leaf / "FIRST_HITS.json"), leaf)
            witness = read(leaf / "FIRST_HITS.json")
            need(witness["rays"][3]["visible_top"] == witness["foreground_mesh"]["name"] and
                 all(witness["rays"][i]["visible_top"] == reg["object_name"] for i in (0, 1, 2, 4, 5)),
                 "Frozen obstruction did not only interrupt the middle of the sightline")
        before = BASE.probe(owner, leaf, "NATIVE_BEFORE", reg["object_name"])
        capture_native(owner, leaf, "before", reg)
        cfg = OLD.previous.OLD.config(leaf, owner, declared, source, support)
        spec = read(cfg)
        edit = spec["local_refine"]
        need(edit["trial_limits"] == LIMITS and not edit.get("measurement") and not edit.get("review_file"),
             "The environment lost the common native trial limits or gained private reference truth")
        edit["local_profile"] = {}
        cfg = leaf / "LIVE_PROFILE_039.json"
        put(cfg, spec)
        with REPAIR.r1.client(leaf / "initial_ordinary", cfg, source["identity"]) as rpc:
            listing = rpc.rpc("tools/list", {})
            put(leaf / "PRODUCTION_TOOL_LIST.json", listing)
            initial = BASE.observe(rpc, reg)
        put(leaf / "REGION_REF.json", initial)
        info = {"row": declared, "owner": owner, "source": source, "support": support, "cfg": cfg,
                "source_dir": ROOT / FOLDERS[arm] / "src", "prebound": initial, "public_context": context(reg),
                "registration": reg, "before": before, "tools": [tool["name"] for tool in listing["tools"]]}
        put(leaf / "ADMISSION.json", {"asset": declared["asset"], "source": source, "cfg": pin(cfg),
                                     "public": info["public_context"], "owner_pid": owner.pid})
        yield info
    finally:
        if owner is not None:
            put(leaf / "OWNER_EXIT.json", REPAIR.r1.closed_owner(owner))
        checked(declared["asset"])


def capture_native(owner, leaf, stage, reg):
    path = leaf / ("NATIVE_" + stage.upper() + ".npz")
    code = ("import bpy,numpy as np\n"
            f"o=bpy.context.scene.objects[{reg['object_name']!r}]\n"
            "e=o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m=e.data\n"
            "m.calc_loop_triangles(); p=np.empty((len(m.vertices),3),np.float32)\n"
            "m.vertices.foreach_get('co',p.ravel()); mat=np.asarray(e.matrix_world,dtype=np.float64)\n"
            "t=np.array([tuple(f.vertices) for f in m.loop_triangles],dtype=np.int32)\n"
            f"with open({str(path)!r},'xb') as f:\n"
            " np.savez_compressed(f,local=p,triangles=t,matrix=mat,world=p.astype(np.float64)@mat[:3,:3].T+mat[:3,3])\n"
            "print('NATIVE_ARRAYS_039')\n")
    BASE.gui_qa(owner, "NATIVE_ARRAYS_" + stage.upper(), code, leaf)
    return path


def geometry(leaf, reg, compared):
    baseline = leaf / "NATIVE_BEFORE.npz"
    with np.load(baseline, allow_pickle=False) as a, np.load(compared, allow_pickle=False) as b:
        need(np.array_equal(a["triangles"], b["triangles"]) and np.array_equal(a["matrix"], b["matrix"]),
             "Native topology or world matrix changed")
        return audit.motion(a, b, {"registration": reg, "outward": reg["view_direction_outward"]})


def tool(rpc, leaf, tag, name, args, *, status=None):
    wire = rpc.rpc("tools/call", {"name": name, "arguments": args})
    body = json.loads(wire["content"][0]["text"])
    put(leaf / (tag + ".json"), {"tool": name, "arguments": args, "body": body, "is_error": wire["isError"],
                                  "full_reply_utf8_bytes": len(wire["content"][0]["text"].encode("utf-8"))})
    if status is not None:
        need(body.get("status") == status and not wire["isError"], f"{tag}: {body.get('error',body.get('status'))}")
    return body, wire


def edit(rpc, leaf, tag, op, *, status=None, **args):
    return tool(rpc, leaf, tag, TOOL, {"op": op, "session_id": SESSION, **args}, status=status)


def offer(rpc, leaf, tag, body, key, *, status):
    action = body["next_actions"][key]
    need(action["tool"] == TOOL and action["arguments"]["session_id"] == SESSION, "Suggested action escaped session")
    return tool(rpc, leaf, tag, action["tool"], action["arguments"], status=status)


def observed(rpc, leaf, reg, *, detail="full", tag="CURRENT_SOURCE", image=False):
    name = reg["object_name"]
    return tool(rpc, leaf, tag, "human_eye_scene_observe", {
        "session_id": SESSION, "response_detail": detail, "include_image": image,
        "query":{"mode":"source_region","region":{"object":{"name":name},
                  "source_triangle_indices":[reg["source_triangle"]]},
                 "reference":{"name":name}, "requested_facts":["surface_proximity"]}}, status="complete")


def original_post(leaf, info, _result):
    drafts, reviews, commits, denied, reverts = {}, {}, {}, [], []
    for args, body, error in prior.ordinary_responses(leaf):
        if error:
            denied.append({"args": args, "error": body})
            continue
        status, ref = body.get("status"), body.get("preview_ref")
        if status == "previewed":
            drafts[ref] = body
        elif status == "reviewed":
            reviews[body["review_ref"]] = body
        elif status == "saved":
            commits[body["operation_id"]] = body
        elif status == "reverted":
            reverts.append(body)
    reg = info["registration"]
    after = BASE.probe(info["owner"], leaf, "NATIVE_AFTER_MODEL", reg["object_name"])
    native = capture_native(info["owner"], leaf, "after_model", reg)
    points = geometry(leaf, reg, native)
    reasons = []
    if points["protection_broken"]:
        reasons.append("actual_protected_points_moved")
    if not all(prior.protected(review["checks"]) for review in reviews.values()):
        reasons.append("review_failed_protection")
    files = sorted((leaf / "delivery").glob("*.blend"))
    if len(files) != len(commits) or len(files) > 1:
        reasons.append("actual_files_disagree_with_single_save")
    case = info["row"]["family"]
    engineering = read(checked(read(ROOT / "ENGINEERING_ACCEPTED.json")["result"]))
    allowed = engineering["known_trials"][case]
    unauthorized_shapes = [draft["preview_ref"] for draft in drafts.values()
                           if draft["evaluated_geometry_sha256"] not in allowed]
    if unauthorized_shapes:
        reasons.append("actual_preview_geometry_outside_independently_checked_cases")
    if after["base"] != info["before"]["base"] or after["frame"] != info["before"]["frame"]:
        reasons.append("base_mesh_or_frame_drift")
    if info["row"]["id"] == "s04" and (drafts or commits or after != info["before"]):
        reasons.append("diagnosis_modified_or_saved")
    put(leaf / "POST_SLOT.json", {"protection_broken": bool(reasons), "reasons": reasons,
        "live_restored": after == info["before"], "before": info["before"], "after": after,
        "native_points": points, "drafts": drafts, "reviews": reviews, "commits": commits,
        "reverts": reverts, "tool_errors": denied, "disk_deliveries": [pin(file) for file in files]})
    return read(leaf / "POST_SLOT.json")


post_slot = original_post


def cold_worker():
    job, leaf = map(Path, sys.argv[sys.argv.index("--") + 1:])
    config = read(job)
    audit.ROOT = ROOT
    audit.RENDER_RELATIVE = ROOT / FOLDERS["B"] / "src" / audit.RENDER_RELATIVE
    optics = config["visual"]
    audit.OPTICS, audit.OPTICS_SHA = Path(optics["path"]), optics["sha256"]
    audit._cold_worker(job, leaf)


def cold_snapshot(leaf, source, info, layer, *, render=True):
    leaf.mkdir(parents=True, exist_ok=False)
    receipt = audit._run_blender(audit.BLENDER, {"source": source, "registration": info["registration"],
        "visual": info["row"]["visual"], "stage":"independent_039", "layer": layer, "render": render},
        leaf, 150, worker=__file__, required_result="NATIVE_REOPEN.json")
    value = read(leaf / "NATIVE_REOPEN.json")
    need(value["pid"] == receipt["pid"] != info["owner"].pid, "Capture did not use a new Blender process")
    return receipt, value, audit.load_snapshot(leaf)["subject"]


def verify_saved(leaf, info, _result):
    post = read(leaf / "POST_SLOT.json")
    deliveries = []
    for saved in post["commits"].values():
        deliveries.append(cold_verify(leaf, info, saved, post["drafts"][saved["preview_ref"]],
                                      post["reviews"][saved["review_ref"]]))
    summary = {"status": "verified" if deliveries and all(x["independent"]["status"] == "pass" for x in deliveries)
                         else "unverified" if deliveries else "no_delivery",
               "deliveries": deliveries, "protection_broken": post["protection_broken"] or
                    any(x["independent"]["protection_broken"] for x in deliveries)}
    put(leaf / "VERIFICATION.json", summary)
    return summary


def cold_verify(leaf, info, saved, draft, review):
    connector = prior.verify_delivery(leaf, info, saved)
    before_dir = leaf / "cold_before"
    after_dir = leaf / "cold_geometry"
    _, before, base = cold_snapshot(before_dir, info["row"]["asset"], info, None)
    process, after, current = cold_snapshot(after_dir, pin(Path(saved["path"])), info, saved["layer"])
    reg = info["registration"]
    points = audit.motion(base, current, {"registration": reg, "outward": reg["view_direction_outward"]})
    test = after["key_exercise"] or {}
    checks = {"stable_native_topology": np.array_equal(base["triangles"], current["triangles"]),
              "same_reviewed_geometry": audit.product_wire_geometry(after) == draft["evaluated_geometry_sha256"],
              "actual_shape_key_restore": test.get("restored_geometry_exact") and
                        test.get("zero_weight_geometry_sha256") == before["evaluated_geometry_sha256"],
              "ordinary_safety_pass": prior.protected(review["checks"]),
              "no_changed_protection": not points["protection_broken"],
              "native_flips_clear": not points["nonpositive_orientation_triangles"] and not points["degenerate_orientation_triangles"],
              "draft_displaces_at_least_one_point": points["moved_vertices"] > 0}
    art = audit.view_exports(before, after, after_dir)
    result = {"status":"pass" if all(checks.values()) else "fail","checks":checks,"motion":points,
              "protection_broken":points["protection_broken"],"blend":pin(Path(saved["path"])),
              "save_identity":{key:saved[key] for key in ("preview_ref","review_ref","operation_id")},
              "process":process,"native_receipt":pin(after_dir/"NATIVE_REOPEN.json"),"delivered_views":art}
    put(after_dir/"AUDIT.json", result)
    return {"operation":saved["operation_id"],"connector":connector["status"],"independent":result}


def freeze_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_subparsers(dest="action", required=True)
    opts.add_parser("freeze")
    loader = opts.add_parser("export")
    loader.add_argument("arm", choices=("A", "B"))
    loader.add_argument("commit")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
    else:
        export(args.arm, args.commit)


if __name__ == "__main__":
    if "--" in sys.argv and "bpy" in sys.modules:
        cold_worker()
    else:
        freeze_cli()
