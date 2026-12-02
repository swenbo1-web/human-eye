"""Qualify ordinary App access and conduct the four frozen 039 sessions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import run039 as run

HERE = Path(__file__).resolve().parent
PREVIOUS_DIR = HERE.parent / "m6_plugin_refine_stroke_choice_038"
sys.path.insert(0, str(PREVIOUS_DIR))
import model038 as previous
import run038 as prior_run

ROOT = run.ROOT
need, read, pin, put, checked, now = run.need, run.read, run.pin, run.put, run.checked, run.now
MODEL, EFFORT = previous.MODEL, previous.EFFORT
CAP, WINDOW = previous.CAP, previous.WINDOW
TOOL, OBSERVE, TOOLS = previous.TOOL, previous.OBSERVE, previous.TOOLS
SERVICE = run.SERVICE
CONTROLS = {"B_wind": "s01", "A_wind": "s02", "B_face": "s03"}
CATALOG_SLOT = {"s01": "B_wind", "s02": "A_wind", "s03": "B_face", "s04": "B_wind"}
TRIANGLES = {"s01": 50570, "s02": 50570, "s03": 14244, "s04": 50570}
ARMS = {"s01": "B", "s02": "A", "s03": "B", "s04": "B"}
DIAGNOSTIC = ("请判断这块已标的眼下皮肤有没有可靠依据能自动修复，告诉我原因。"
              "这次只作诊断，请保持原形，不做造型试笔或另存。")


def public_context(value):
    """Identify the registered skin and protections, without giving a dynamic ref or call."""
    need(set(value) == {"session_id", "object_name", "source_triangle", "protections"}
         and value["source_triangle"] in {50570, 14244}
         and sorted(value["protections"]) == ["contralateral_eye", "lower_lid"],
         "Public context differs from the registered skin")
    # Keep the wording identical across the arms and the diagnostic control.
    return (
        "共有的当前场景登记。会话 " + value["session_id"] + "。物体「" + value["object_name"] +
        "」，标记眼下区域的 Blender 源三角面 " + str(value["source_triangle"]) +
        "。必须保留下睑缘和对侧眼，登记名 " + "、".join(sorted(value["protections"])) +
        "。本次只能处理该区域在当前场景里已经登记的可编辑皮肤。"
    )


def suggested(packet, name, expected):
    action = packet["next_actions"][name]
    need(action["tool"] == TOOL and action["arguments"] == expected,
         f"Ordinary suggestion {name} differs from the currently authorized call")
    return action["arguments"]


def client_checks(leaf, info, app, opened, calls):
    """Call through the same real App path, with no model turn."""
    reg = info["public_context"]
    row = info["row"]
    session = reg["session_id"]
    registered = {"name": reg["object_name"]}
    triangle = reg["source_triangle"]
    candidate = row["arm"] == "B"

    def invoke(tool, args):
        need(args.get("session_id") == session, "A probe crossed its session boundary")
        return previous.APP.old.invoke(app, opened, SERVICE.SERVER, tool, args, calls)

    observed = previous.body(invoke(OBSERVE, {"session_id": session, "response_detail": "full",
          "include_image": False, "query": {"mode": "source_region",
          "region": {"object": registered, "source_triangle_indices": [triangle]},
          "reference": registered, "requested_facts": ["surface_proximity"]}}))
    ref = observed["region_ref"]
    need(len(ref) == 8 and ref["source_triangle_indices"] == [triangle]
         and ref["capture_generation"] and ref["region_id"].startswith("source-region:"),
         "App did not receive the current eight-field skin source")
    lift = {"session_id": session, "op": "bind", "region_ref": ref, "evidence_ref": ref["region_id"],
            "layer": "shape_key", "goal": "lift_dent", "protect": sorted(reg["protections"])}
    refused = None
    if candidate:
        suggested(observed, "bind_repair_dent", {**lift, "goal": "repair_dent"})
        lift = suggested(observed, "bind_lift_dent", lift)
        refusal = invoke(TOOL, {key: value for key, value in lift.items() if key != "layer"})
        need(refusal.get("isError") is True, "An omitted layer unexpectedly bound through the App")
        refused = json.loads(next(item["text"] for item in refusal["content"] if item["type"] == "text"))
        need(refused["error"] == "local_refine_operation_arguments_invalid",
             "Reply no longer carries the original omitted-layer error")
        # Supplier names remain controlled by the product; the real corrective action must be exact.
        hinted = [a["arguments"] for a in refused.get("next_actions", {}).values()
                  if isinstance(a, dict) and a.get("tool") == TOOL]
        need("layer" in refused.get("missing_fields", []) and lift in hinted,
             "The real omitted-layer refusal did not identify the missing layer and repeat a usable binding")
    bound = previous.body(invoke(TOOL, lift))
    need(bound["status"] == "bound", "App could not bind the confirmed shape-key trial scope")
    preview = {"session_id": session, "op": "preview", "scope_ref": bound["scope_ref"],
               "edit": "lift_dent", "direction": "surface_outward", "strength": "subtle"}
    if candidate:
        preview = suggested(bound, "preview_subtle", preview)
    draft = previous.body(invoke(TOOL, preview))
    need(draft["status"] == "previewed" and draft["evaluated_geometry_sha256"] != draft["base_geometry_sha256"],
         "App did not receive a real nonzero trial")
    selection = {"session_id": session, "preview_ref": draft["preview_ref"]}
    view_args = {**selection, "op": "view_preview", "view_set": "complete"}
    review_args = {**selection, "op": "review", "profile_detail": "summary"}
    revert_args = {**selection, "op": "revert"}
    if candidate:
        view_args = suggested(draft, "view_complete", view_args)
        review_args = suggested(draft, "review", review_args)
        revert_args = suggested(draft, "revert", revert_args)

    view = invoke(TOOL, view_args)
    directory = leaf / "APP_IMAGES"
    directory.mkdir()
    images = previous.verify_images(view, draft, directory)
    providers = []
    for path in sorted((leaf / "service_wire").glob("*/OUT.jsonl")):
        with path.open("rb") as stream:
            providers.extend(pin(path) for line in stream
                             if line.strip() and json.loads(line).get("result") == view)
    need(len(providers) == 1, "App did not receive exactly one ordinary production image reply")

    reviewed = previous.body(invoke(TOOL, review_args))
    need(reviewed["status"] == "reviewed" and reviewed["preview_ref"] == selection["preview_ref"]
         and reviewed["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"]
         and reviewed["checks"]["status"] == "pass",
         "App could not review the same geometry received in the images")
    profile = reviewed["local_profile"]
    binding = profile["binding"]
    need(binding["phase"] == "active_trial" and binding["preview_ref"] == draft["preview_ref"]
         and binding["current_geometry_sha256"] == draft["evaluated_geometry_sha256"]
         and profile["reference_target_depth_mm"] is None and profile["writes"] == 0,
         "App did not receive reference-free numeric evidence for the current trial")
    sections = profile["sections"]
    need(bool(sections) and any(section["status"] == "measured" for section in sections.values()),
         "No measurable current-draft section in the App")
    if candidate:
        save = reviewed["next_actions"]["save_if_selected"]
        args = save["arguments"]
        need(save["tool"] == TOOL and args.get("session_id") == session and args.get("op") == "commit"
             and args.get("preview_ref") == draft["preview_ref"] and args.get("review_ref") == reviewed["review_ref"],
             "Conditional save guidance does not identify the same reviewed trial")
    restored = previous.body(invoke(TOOL, revert_args))
    need(restored["status"] == "reverted" and restored["base_evaluated_geometry_exact"]
         and not list((leaf / "delivery").glob("*.blend")), "App control failed to revert the real trial")
    return {"source_region": ref, "preview": selection["preview_ref"],
            "geometry": draft["evaluated_geometry_sha256"], "profile_sections": sections,
            "ordinary_missing_layer_refusal": refused, "images": images,
            "original_wire_at_read": providers[0], "restore": restored}


def admission_identity(info):
    return {"product": info["source"], "asset": info["row"]["asset"],
            "public": info["public_context"]}


def ordinary_attempt(leaf, slot_id, gate=None):
    """Use the same opened-App implementation and custody checks as the consumed 038 run."""
    arm = ARMS[slot_id]
    base_admit = previous.admitted_app

    def admit(app, binding, info, folder, expected_catalog):
        need(info["row"]["id"] == slot_id and info["row"]["arm"] == arm
             and info["public_context"]["source_triangle"] == TRIANGLES[slot_id],
             "Actual slot differs from the fixed arm or native source")
        admission = admission_identity(info)
        if gate is not None:
            need(admission == gate["admission"], "Actual source, build or common context drifted after preflight")
        put(folder / "APP_ADMISSION.json", admission)
        return base_admit(app, binding, info, folder, expected_catalog)

    with patch.multiple(previous, run=run, public_context=public_context,
                        client_checks=client_checks, admitted_app=admit):
        return previous.attempt(leaf, slot_id,
                                expected_catalog=gate["catalog"] if gate is not None else None,
                                preflight=gate is None)


def verify_catalogs(gates):
    catalogs = {case: read(checked(gate["catalog"])) for case, gate in gates.items()}
    need(catalogs["B_wind"] == catalogs["B_face"], "Candidate catalog changed with the chosen asset")
    norm = lambda catalog: {
        name: {key: value for key, value in record.items() if key != "description"}
        for name, record in catalog[SERVICE.SERVER].items()
    }
    a, b = gates["A_wind"]["admission"], gates["B_wind"]["admission"]
    need(norm(catalogs["A_wind"]) == norm(catalogs["B_wind"]), "Product catalog changed field schema or tool set")
    need(a["asset"] == b["asset"] and a["public"] == b["public"], "Wind arm pair got different public inputs")
    need(b["product"] == gates["B_face"]["admission"]["product"], "Candidate build changed between assets")
    need(a["product"]["commit"] == "587f2c8a834b3124ec07922286b167f545c9079c"
         and a["product"] != b["product"], "No distinct frozen baseline and candidate build")


def runner_pins():
    return {"controller": pin(Path(__file__)), "reused_controller": pin(PREVIOUS_DIR / "model038.py"),
            "owner_controller": pin(Path(run.__file__))}


def new_destination(generation):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid generation name")
    path = ROOT / "runtime" / generation
    path.mkdir(parents=True, exist_ok=False)
    return path


def preflight(generation, engine):
    need(read(engine)["status"] == "pass", "Actual engineering gate must pass before App preflight")
    destination = new_destination(generation)
    begin = now()
    outcomes, gates = {}, {}
    for control, slot_id in CONTROLS.items():
        leaf = destination / control
        actual = ordinary_attempt(leaf, slot_id)
        outcomes[control] = pin(leaf / "RESULT.json")
        if previous.unsafe(actual) or actual["status"] != "pass" or actual["observed_turn_submissions"] != 0:
            break
        gates[control] = {"catalog": actual["opened"]["catalog"], "admission": read(leaf / "APP_ADMISSION.json")}
    model_turns = [read(checked(receipt))["observed_turn_submissions"] for receipt in outcomes.values()]
    record = {"status": "fail", "results": outcomes, "gates": gates, "engine": pin(engine),
              **runner_pins(), "model": MODEL, "effort": EFFORT, "model_turns": model_turns,
              "tool_cap": CAP, "wall_limit_s": WINDOW / 10**9, "wall_ns": now() - begin}
    if set(gates) == set(CONTROLS):
        try:
            verify_catalogs(gates)
            record["status"] = "pass"
        except (OSError, KeyError, ValueError):
            record["catalog_failure"] = traceback.format_exc()
    put(destination / "RESULT.json", record)
    return record["status"] == "pass"


def verify_frozen_prompts():
    need(tuple(ARMS) == tuple(run.ORDER), "Formal order changed")
    historical = prior_run.ROOT.with_name("M6-PLUGIN-REFINE-STROKE-CHOICE-038") / "intake/FROZEN.json"
    fixed_natural = checked(read(historical)["slots"]["s01"]["prompt"]).read_text(encoding="utf8")
    for slot_id in run.ORDER:
        fixed = run.row(slot_id)
        need(fixed["arm"] == ARMS[slot_id]
             and fixed["prompt"] == (DIAGNOSTIC if slot_id == "s04" else fixed_natural),
             "Formal arm or user prompt differs from the frozen schedule")


def formal(generation, preflight_path):
    need(MODEL == "gpt-5.6-sol" and EFFORT == "medium" and CAP == 30 and WINDOW == 540 * 10**9,
         "Frozen Pro route or ordinary admission limit changed")
    gate = read(preflight_path)
    need(gate["status"] == "pass" and gate["model_turns"] == [0, 0, 0]
         and all(gate[k] == value for k, value in runner_pins().items())
         and read(checked(gate["engine"]))["status"] == "pass",
         "Both actual engineering and App release gates are required")
    verify_frozen_prompts()
    verify_catalogs(gate["gates"])
    claim = ROOT / "runtime" / "FORMAL_CLAIM.json"
    need(not claim.exists(), "The 039 Pro sequence already has a durable, exclusive claim")
    destination = new_destination(generation)
    begin = now()
    put(claim, {"generation": str(destination), "preflight": pin(preflight_path),
                "order": list(run.ORDER), "arms": ARMS, "products": {k: v["admission"]["product"]
                 for k, v in gate["gates"].items()}, "model": MODEL, "effort": EFFORT,
                "tool_cap": CAP, "wall_limit_s": 540, "at_ns": begin})
    results, held = [], False
    for slot_id in run.ORDER:
        record = {"id": slot_id, "arm": ARMS[slot_id], "status": "unrun_custody",
                  "observed_turn_submissions": 0}
        if not held:
            attempts = []
            for suffix in ("", "_attempt_002"):
                leaf = destination / (slot_id + suffix)
                result = ordinary_attempt(leaf, slot_id, gate["gates"][CATALOG_SLOT[slot_id]])
                attempts.append(pin(leaf / "RESULT.json"))
                held = previous.unsafe(result)
                if held or result["observed_turn_submissions"] != 0 or (leaf / "turn_1/SUBMISSION_INTENT.json").exists():
                    break
            record.update(status=result["status"], observed_turn_submissions=result["observed_turn_submissions"],
                          receipt=attempts[-1], attempts=attempts)
        results.append(record)
        put(destination / (slot_id + "_STATUS.json"), record)
    put(destination / "RESULT.json", {"status": "held" if held else "complete", "release": pin(claim),
          "slots": results, "model_sessions": sum(r["observed_turn_submissions"] == 1 for r in results),
          "unknown_submissions": sum(r["observed_turn_submissions"] is None for r in results),
          "paid_api_calls": 0, "cash_billing_observed": False, "wall_ns": now() - begin})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "formal"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    previous.SERVICE.APP.ctl.r1.old_app.frozen_settings = previous.PREVIOUS.child_settings
    previous.SERVICE.APP.old.accounting.install(SimpleNamespace(attempt=lambda: None), previous.APP.ctl,
                                               SimpleNamespace(close_owned=lambda *_: None), put)
    if args.stage == "preflight":
        need(args.engine is not None, "Actual ordinary Blender engineering receipt required")
        raise SystemExit(0 if preflight(args.generation, args.engine) else 1)
    need(args.preflight is not None, "Actual App preflight required")
    formal(args.generation, args.preflight)


if __name__ == "__main__":
    main()
