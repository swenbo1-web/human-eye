"""Exercise original and candidate live review through owned Blender and production stdio."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys
from time import perf_counter_ns as now
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_opposite_eye_entry_049"))
import run049 as old
from native037 import blender_snapshot

ROOT = old.ROOT.with_name("M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050")
ARCHIVE = old.ROOT
BASE = "b7ff0f0a969aab2808e74184d69d66af17938d96"
BASE_SOURCE = ARCHIVE / "candidate_b7ff0f0a_002/src"
CONTRACT = "8e8964d05f1eda560db40f47b107d90e1c13c39a:docs/M6_PLUGIN_REFINE_LIVE_OPPOSITE_EYE_050_TASK.md"
CONTRACT_BLOB = "ed69bc0134255cc3ff8b41a80c4ee6b4281f1503"
SESSION = "local-refine-050"
DOSES = ("subtle", "light")
ORIGINAL_042 = ROOT.with_name("M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042")
ORIGINAL_041 = ROOT.with_name("M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
OLD_DOSSIER = ARCHIVE / "registration/DOSSIER.json"
DOSSIER = ROOT / "registration/DOSSIER.json"
LIMITS = {"attempts": 3, "strengths": list(DOSES)}
need, read, put, pin, checked = old.need, old.read, old.put, old.pin, old.checked
product, ordinary, TOOL, OBSERVE = old.product, old.ordinary, old.TOOL, old.OBSERVE


def select(source, commit, *, export=False):
    old.ROOT, old.SESSION = ROOT, SESSION
    if export:
        product.ROOT, product.SOURCE, product.SESSION = ROOT, source, SESSION
        product.connect_helpers()
        product.stage_source(commit)
    return old.select(source, commit)


def sources(leaf):
    need(old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB, "Wrong 050 contract")
    previous = old.ARCHIVE / "INPUTS.json"
    known = read(previous)
    reg = read(checked(known["registration_source"]))
    fixed = read(ORIGINAL_042 / "intake/FROZEN.json")
    prior_cfg = ORIGINAL_042 / "engineering/candidate_001/forward/LIVE_PROFILE_039.json"
    prior_reg = read(prior_cfg)["local_refine"]
    need(reg == known["registration"] == prior_reg["registration"] and prior_reg["trial_limits"] == LIMITS,
         "Original authorization or trial limits disagree")
    marks = read(ORIGINAL_041 / "intake/ARCHIVE_ORACLE.json")["comparison_oracles_not_product_inputs"]
    locks = marks["subtle"]["fixed_native_vertices"]
    need(len(locks) == 9 and marks["light"]["fixed_native_vertices"] == locks, "Original fixed support changed")
    leaf.mkdir(parents=True, exist_ok=False)
    put(leaf / "REGISTRATION.json", reg)
    put(leaf / "VISUAL.json", prior_reg["visual"])
    row = {"asset": known["inputs"]["base"], "registration": pin(leaf / "REGISTRATION.json"),
           "visual": pin(leaf / "VISUAL.json"), "id": "wind_050", "session": SESSION}
    freeze = {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "input": row,
              "comparison_only_048": pin(previous), "registration": reg,
              "prior_ordinary_scope": pin(prior_cfg), "original_trial_limits": LIMITS,
              "locked_native_vertices": locks, "order": ["base", "subtle", "light", "restored_subtle"],
              "tolerance_mm": 0.008, "old_native_arrays_for_independent_comparison_only":
                  {stage: pin(old.ARCHIVE / "native" / stage / "NATIVE.npz") for stage in ("base", *DOSES)},
              "previous_frozen_scope_order": fixed["directions"], "runner": pin(Path(__file__))}
    put(leaf / "PLAN.json", freeze)
    return row, reg, freeze


class Business(old.ReadOnly):
    def call(self, tag, tool, arguments, *, foreign_session=False):
        need(((arguments["session_id"] != SESSION) == foreign_session) and
             (tool == TOOL and arguments.get("op") in
              {"bind", "plan_visible_lift", "preview", "review", "revert", "measure"} or
              tool == OBSERVE and arguments.get("include_image") is False
              and arguments.get("query", {}).get("mode") == "source_region"), "Unexpected 050 operation")
        if arguments.get("op") == "preview":
            need(arguments.get("edit") == "lift_dent" and arguments.get("direction") == "surface_outward"
                 and arguments.get("strength") in DOSES and arguments.get("visible_lift_plan_ref"),
                 "Only existing permitted visible-only preview")
        return self._call(tag, tool, arguments)

    def refine(self, tag, op, *, status=None, session=SESSION, **arguments):
        reply, error = self.call(tag, TOOL, {"op": op, "session_id": session, **arguments},
                                 foreign_session=session != SESSION)
        if status:
            need(not error and reply["status"] == status, f"{tag} refused: {reply.get('error', reply['status'])}")
        return reply, error


@contextmanager
def owned(leaf, row, reg, source, *, dossier=None):
    gui = product.BASE.load_owner()
    gui.ASSET_SHAS = {row["asset"]["sha256"]: row["id"]}
    support = gui.prepare()
    owner = None
    try:
        owner = ordinary.PREV.STD.boot(leaf, row, source, support, gui)
        product.repair.prepare_owner(owner, leaf, reg["object_name"])
        cfg = product.make_config(leaf, owner, row, source, support)
        content = read(cfg)
        local = content["local_refine"]
        local["trial_limits"] = LIMITS
        local["local_profile"] = {}
        need("review_file" not in local and "measurement" not in local, "Editable flow has an archived draft/target")
        if dossier:
            local_dossier = leaf / "OPPOSITE_EYE_DOSSIER.json"
            shutil.copyfile(dossier, local_dossier)
            copied = pin(local_dossier)
            need(copied["sha256"] == pin(dossier)["sha256"], "Private registration was changed")
            local["opposite_eye"] = {"dossier_path": copied["path"], "dossier_sha256": copied["sha256"]}
        cfg = leaf / "LIVE_PROFILE_050.json"
        put(cfg, content)
        yield {"owner": owner, "cfg": cfg, "registration": reg, "row": row, "leaf": leaf,
               "input": pin(Path(local["input_blend"])), "source": source}
    finally:
        if owner is not None:
            closed = product.repair.r1.closed_owner(owner)
            put(leaf / "OWNER_EXIT.json", closed)
            need(closed["status"] == "pass" and closed["process_reaped"] and
                 not closed["released_port"]["any_listener"], "Owned Blender or socket did not end")
        checked(row["asset"])


def catalog(rpc, leaf, name="production"):
    tools = rpc.rpc("tools/list", {})["tools"]
    put(leaf / f"TOOLS_{name.upper()}.json", tools)
    entry, = [tool for tool in tools if tool["name"] == TOOL]
    return entry["inputSchema"]["properties"]


def bind(client, info):
    reg = info["registration"]
    ref = observe(client, reg, reg["source_triangle"], "CURRENT_SOURCE")
    return client.refine("ORDINARY_BIND", "bind", status="bound", **product.BASE.scope_request(ref, reg))[0]


def observe(client, reg, triangle, tag):
    object_name = {"name": reg["object_name"]}
    body, error = client.call(tag, OBSERVE, {"session_id": SESSION, "response_detail": "full", "include_image": False,
        "query": {"mode": "source_region", "region": {"object": object_name, "source_triangle_indices": [triangle]},
                  "reference": object_name, "requested_facts": ["surface_proximity"]}})
    ref = body.get("region_ref", {})
    need(not error and ref.get("source_triangle_indices") == [triangle] and ref.get("capture_generation"),
         "Ordinary observation has no current native source")
    return ref


def preview(client, bound, strength, previous=None):
    scope = bound["scope_ref"]
    plan, _ = client.refine(strength.upper()+"_PLAN", "plan_visible_lift",
                            status="visible_lift_plan", scope_ref=scope, strength=strength)
    need(plan["writes"] == 0 and not plan["trial_attempt_consumed"]
         and plan["visible_support"]["basis_preview_ref"] == previous, "Planning changed the draft")
    proposal = plan["next_actions"]["preview_visible_only"]
    need(proposal == {"tool": TOOL, "arguments": {"op": "preview", "session_id": SESSION,
        "scope_ref": scope, "edit": "lift_dent", "direction": "surface_outward", "strength": strength,
        "visible_lift_plan_ref": plan["plan_ref"]}}, "Unfamiliar proposed action")
    body, error = client.call(strength.upper()+"_PREVIEW", TOOL, proposal["arguments"])
    need(not error and body["status"] == "previewed" and body["strength"] == strength,
         f"{strength} trial did not execute: {body.get('reason', body.get('error'))}")
    return body


def native(info, stage, which, ref):
    leaf, reg, owner = info["leaf"], info["registration"], info["owner"]
    where = leaf / "states" / stage / which
    where.mkdir(parents=True, exist_ok=False)
    job = where / "JOB.json"
    put(job, {"source": info["input"], "registration": reg, "stage": stage, "preview_ref": ref, "session_id": SESSION})
    script = (f"import sys, pathlib\nimport bpy,numpy as np\n"
              f"sys.path.insert(0,{str(Path(blender_snapshot.__code__.co_filename).parent)!r})\n"
              f"from native037 import blender_snapshot\nblender_snapshot(pathlib.Path({str(job)!r}),"
              f"pathlib.Path({str(where)!r}))\n"
              f"obj=bpy.context.scene.objects[{reg['object_name']!r}]\n"
              "mesh=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data\n"
              "normals=np.empty((len(mesh.corner_normals),3),dtype=np.float32)\n"
              "mesh.corner_normals.foreach_get('vector',normals.ravel())\n"
              "authored=obj.data.attributes.get('custom_normal')\n"
              "parts={'corner_normals':normals}\n"
              "if authored is not None: parts['authored_normals']=np.array([tuple(row.value) for row in authored.data],"
              "dtype=np.int16)\n"
              f"with open({str(where / 'NORMALS.npz')!r},'xb') as output: np.savez_compressed(output,**parts)\n"
              "print('050_NATIVE_CAPTURED')\n")
    text = product.BASE.gui_qa(owner, f"NATIVE_{stage.upper()}_{which.upper()}", script, leaf)
    meta = read(where / "NATIVE.json")
    need("050_NATIVE_CAPTURED" in text and meta["status"] == "captured" and meta["pid"] == owner.pid,
         "Independent native capture does not identify this owned GUI")
    scope = ordinary.prior.stock.native_active(info, leaf, f"SCOPE_{stage.upper()}_{which.upper()}")
    need((scope or {}).get("preview_ref") == (None if ref == "base" else ref), "Wrong live preview in the GUI snapshot")
    put(where / "STATE.json", {"session_id": SESSION, "expected_preview_ref": ref, "scope": scope, "native": meta})
    return {"state": pin(where / "STATE.json"), "native": pin(where / "NATIVE.json"),
            "array": pin(where / "NATIVE.npz"), "normals": pin(where / "NORMALS.npz")}


def invariant(before, after):
    a, b = (read(checked(x["state"])) for x in (before, after))
    need(a["scope"] == b["scope"], "A review changed active scope/key identity or trial attempts")
    fields = ("source", "pid", "scene", "view_layer", "object", "mesh", "frame", "units_m", "material_binding",
              "registered_triangle", "observed_scene_objects", "occluder_arrays", "shape_keys", "active_shape_key_index")
    need(all(a["native"][key] == b["native"][key] for key in fields), "A review changed native identity or shape key")
    for item in ("array", "normals"):
        with np.load(checked(before[item]), allow_pickle=False) as a, np.load(checked(after[item]), allow_pickle=False) as b:
            need(a.files == b.files and all(np.array_equal(a[key], b[key]) for key in a.files),
                 "A review changed actual Blender geometry")


def call_proof(leaf, tag):
    summary = read(leaf / (tag + ".json"))
    clock = read(checked(summary["clock"]))
    return {"receipt": pin(leaf / (tag + ".json")), "is_error": summary["is_error"],
            "wall_ns": clock["received_ns"] - clock["start_ns"], "rx_bytes": clock["rx_bytes"],
            "tx_bytes": clock["tx_bytes"], "status": summary["body"]["status"]}


def unchanged_artifacts(leaf):
    return {path.relative_to(leaf).as_posix(): pin(path) for path in sorted(leaf.rglob("*"))
            if path.is_file() and path.suffix.lower() in {".png", ".blend", ".blend1"}}


def checked_geometry(base, draft, registration, freeze, expected):
    base_path, draft_path = (checked(item["array"]) for item in (base, draft))
    with (np.load(base_path, allow_pickle=False) as original, np.load(draft_path, allow_pickle=False) as live,
          np.load(checked(freeze["old_native_arrays_for_independent_comparison_only"][expected]), allow_pickle=False) as prior):
        fixed_fields = {"triangles", "triangle_loops", "polygons", "material_slots", "matrix", "native_base"}
        need(all(np.array_equal(original[key], live[key]) for key in fixed_fields),
             "Native topology, base or material changed")
        moved = np.flatnonzero(np.any(original["local"] != live["local"], axis=1))
        hard = set().union(*registration["hard_regions"].values(), freeze["locked_native_vertices"])
        outside = set(moved).difference(registration["transition_vertices"])
        need(not hard.intersection(moved) and not outside, "Protected, fixed or unauthorized coordinates moved")
        matches_archive = all(np.array_equal(live[field], prior[field]) for field in (*fixed_fields, "local", "world"))
        if expected == "base":
            need(len(moved) == 0 and matches_archive, "Live baseline does not bind the pre-registered source")
        else:
            need(len(moved) == 57, "Earlier visible-only limited support changed")
        return {"moved_vertices": moved.tolist(), "moved_count": int(len(moved)),
                "protected_changed": 0, "outside_changed": 0, "archive_coordinates_exact": matches_archive}


def opposite(client, tag, ref, scope, registered, *, session=SESSION):
    return client.refine(tag, "review", preview_ref=ref, scope_ref=scope, profile_detail="opposite_eye",
                         reference_ref=registered, session=session)


def rejected(body, error):
    data = body.get("opposite_eye_comparison", {})
    need(error and body.get("status") == "unknown" and data.get("status") == "unknown"
         and "target_excess_sag_mm" not in data.get("section", {}),
         f"Disallowed current conclusion: {body['status']}")
    return data.get("reason") or data.get("section", {}).get("reason")


def stage_read(client, info, ref, stage, scope, registered, expected="measured"):
    before = native(info, stage, "before_read", ref)
    leaf = info["leaf"]
    media = unchanged_artifacts(leaf)
    tag = stage.upper() + "_OPPOSITE_EYE"
    body, error = opposite(client, tag, ref, scope, registered)
    after = native(info, stage, "after_read", ref)
    invariant(before, after)
    need(media == unchanged_artifacts(leaf), "Review generated media or wrote a scene")
    if expected == "measured":
        data = body.get("opposite_eye_comparison", {})
        need(not error and body["status"] == "reviewed" and data.get("section", {}).get("status") == "measured"
             and data.get("binding", {}).get("scope_ref") == scope
             and data["binding"]["preview_ref"] == (None if ref == "base" else ref) and body["preview_ref"] == ref
             and data.get("writes") == body.get("writes") == 0,
             f"Same-stage live evidence unavailable: {data.get('reason') or body.get('error')}")
    else:
        rejected(body, error)
    return {"native_before": before, "native_after": after, "reply": call_proof(leaf, tag),
            "expected_preview": ref, "artifact_changes": 0, "body": body}


def left_guard(client, info):
    ref = observe(client, info["registration"], old.COARSE_FACE, "LEFT_SOURCE")
    args = product.BASE.scope_request(ref, info["registration"])
    body, error = client.refine("LEFT_BIND_REFUSED", "bind", **args)
    need(error and "local_refine_approved_source_face_mismatch" in body.get("error", ""),
         "Read-only registration opened editing on the left")
    return call_proof(info["leaf"], "LEFT_BIND_REFUSED")


def exercise_candidate(info, source, leaf, freeze):
    results = {"status": "failed", "stages": {}, "controls": {}, "trial_calls": {}}
    with product.repair.r1.client(leaf / "production", info["cfg"], source["identity"]) as rpc:
        client = Business(rpc, leaf, "production")
        schema = catalog(rpc, leaf)
        registered = schema["reference_ref"]["const"]
        need("opposite_eye" in schema["profile_detail"]["enum"], "Live bilateral absent from actual catalog")
        results["controls"]["left_guard"] = left_guard(client, info)
        bound = bind(client, info)
        scope = bound["scope_ref"]
        def read_state(stage, ref, dose=None):
            state = stage_read(client, info, ref, stage, scope, registered)
            results["stages"][stage] = state
            original = results["stages"]["base"]["native_before"]
            state["native_geometry"] = checked_geometry(original, state["native_before"],
                info["registration"], freeze, dose or stage)
            put(leaf / (stage.upper() + "_STAGE.json"), state)
            return state

        read_state("base", "base")
        subtle = preview(client, bound, "subtle")["preview_ref"]
        first = read_state("subtle", subtle)
        light = preview(client, bound, "light", previous=subtle)["preview_ref"]
        read_state("light", light)
        for tag, chosen, session in (("OLD_SUBTLE_WHILE_LIGHT", subtle, SESSION),
                                      ("WRONG_SESSION", light, SESSION + "-wrong")):
            body, error = opposite(client, tag, chosen, scope, registered, session=session)
            results["controls"][tag] = {"reason": rejected(body, error), **call_proof(leaf, tag)}
        reverted, _ = client.refine("REVERT_LIGHT", "revert", status="reverted", preview_ref=light)
        restored_ref = reverted["restored_selected_preview_ref"]
        need(restored_ref == subtle, "Ordinary withdrawal did not identify its actual recovered draft")
        restored = read_state("restored_subtle", restored_ref, dose="subtle")
        # The second ordinary preview remains counted after reverting. Only compare
        # geometry and key state with the first review, not the historic attempt count.
        for item in ("array", "normals"):
            with (np.load(checked(first["native_after"][item]), allow_pickle=False) as a,
                  np.load(checked(restored["native_before"][item]), allow_pickle=False) as b):
                need(a.files == b.files and all(np.array_equal(a[key], b[key]) for key in a.files),
                     "Restored draft array is not the earlier subtle draft")
        false_body, false_error = opposite(client, "REVERTED_LIGHT", light, scope, registered)
        results["controls"]["reverted_light"] = {"reason": rejected(false_body, false_error),
                                                   **call_proof(leaf, "REVERTED_LIGHT")}
        results["trial_calls"] = {name: call_proof(leaf, name) for name in
            ("SUBTLE_PLAN", "SUBTLE_PREVIEW", "LIGHT_PLAN", "LIGHT_PREVIEW", "REVERT_LIGHT")}
        results["registration_ref"] = registered
        results["scope_ref"] = scope
        results["status"] = "native_live_readback_complete"
    return results


def baseline(info, source, leaf, freeze):
    with product.repair.r1.client(leaf / "production", info["cfg"], source["identity"]) as rpc:
        schema = catalog(rpc, leaf)
        need(schema["profile_detail"].get("const") == "summary" and "reference_ref" not in schema,
             "Check if the original live entry already supports bilateral review")
        client = Business(rpc, leaf, "production")
        bound = bind(client, info)
        base = native(info, "base", "before_read", "base")
        draft = preview(client, bound, "subtle")
        actual = draft["preview_ref"]
        before = native(info, "subtle", "before_read", actual)
        trial, _ = client.refine("ORDINARY_SINGLE_SIDE", "review", status="reviewed",
                                preview_ref=actual, profile_detail="summary")
        denied, error = client.refine("LIVE_BILATERAL_NOT_AVAILABLE", "review", preview_ref=actual,
                                       profile_detail="opposite_eye")
        need(error and denied["status"] == "unknown" and "opposite_eye_reference_not_registered" in
             str(denied.get("opposite_eye_comparison")), "Original bilateral availability differed")
        after = native(info, "subtle", "after_read", actual)
        invariant(before, after)
        client.refine("RETURN_ORIGINAL", "revert", status="reverted", preview_ref=actual)
        restored = native(info, "restored_base", "after_read", "base")
        with np.load(checked(base["array"])) as x, np.load(checked(restored["array"])) as y:
            need(x.files == y.files and all(np.array_equal(x[key], y[key]) for key in x.files),
                 "Original revert did not recover the exact base")
        return {"status": "gap_confirmed", "actual_preview": actual, "single_side": trial["local_profile"]["status"],
                "base": base, "subtle_before": before, "subtle_after": after, "restored_base": restored,
                "calls": {name: call_proof(leaf, name) for name in ("SUBTLE_PLAN", "SUBTLE_PREVIEW",
                    "ORDINARY_SINGLE_SIDE", "LIVE_BILATERAL_NOT_AVAILABLE", "RETURN_ORIGINAL")}}


def run_baseline(generation):
    leaf = ROOT / "ordinary" / generation
    begin = now()
    source = select(BASE_SOURCE, BASE)
    row, reg, freeze = sources(leaf.with_name(generation + "_plan"))
    answer = {"status": "failed"}
    try:
        with owned(leaf, row, reg, source) as info:
            answer = baseline(info, source, leaf, freeze)
        need(not list((leaf / "delivery").glob("*.blend*")), "Baseline unexpectedly wrote a delivery")
    except Exception:
        answer.update(status="failed", error=traceback.format_exc())
        print(answer["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        answer.update(actual_product=source, plan=pin(leaf.with_name(generation + "_plan") / "PLAN.json"),
                      wall_ns=now()-begin, models=0, saves=0,
                      owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        put(leaf / "RESULT.json", answer)
    return answer["status"] == "gap_confirmed"


def run_candidate(generation, source_dir, commit, *, export=False):
    leaf = ROOT / "ordinary" / generation
    begin = now()
    source = select(source_dir, commit, export=export)
    row, reg, freeze = sources(leaf.with_name(generation + "_plan"))
    answer = {"status": "failed"}
    try:
        with owned(leaf, row, reg, source, dossier=DOSSIER) as info:
            answer = exercise_candidate(info, source, leaf, freeze)
        need(not list((leaf / "delivery").glob("*.blend*")), "Candidate unexpectedly wrote a delivery")
    except Exception:
        answer.update(status="failed", error=traceback.format_exc())
        print(answer["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        answer.update(actual_product=source, plan=pin(leaf.with_name(generation + "_plan") / "PLAN.json"),
                      wall_ns=now()-begin, models=0, saves=0,
                      owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        put(leaf / "RESULT.json", answer)
    return answer["status"] == "native_live_readback_complete"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--candidate-source", type=Path)
    parser.add_argument("--candidate-commit")
    parser.add_argument("--export", action="store_true")
    options = parser.parse_args()
    if options.candidate_source:
        need(options.candidate_commit, "An exact candidate Git object is required")
        passed = run_candidate(options.generation, options.candidate_source, options.candidate_commit, export=options.export)
    else:
        need(not options.export and not options.candidate_commit, "A fixed baseline needs no export options")
        passed = run_baseline(options.generation)
    raise SystemExit(0 if passed else 1)
