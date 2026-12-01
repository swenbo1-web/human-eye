"""Collect disjoint actual client wait and compute the 026 engineering admission."""
from __future__ import annotations

import argparse
from pathlib import Path

from run026 import ROOT, CONTRACT, checked, need, pin, put, read

COMPARE = ("holdout_full_reference", "holdout_fixed", "face_fixed", "face_full_reference")
FINAL = ("holdout_normal_control", "face_contradictory", "holdout_sparse", "face_sparse", "face_no_target")
REQUESTS = ("BEFORE_READ", "PREVIEW", "ACTIVE_READ", "REVIEW", "FIRST_VIEW", "COMPLETE_VIEW", "SAVE")


def wire(leaf):
    clocks = [read(p) for p in sorted(leaf.glob("ordinary*/*_CLOCK.json"))]
    return {"recorded_rpc": len(clocks),
            "client_rpc_wait_ns": sum(x["received_ns"]-x["start_ns"] for x in clocks),
            "client_tx_bytes": sum(x["tx_bytes"] for x in clocks),
            "client_rx_bytes": sum(x["rx_bytes"] for x in clocks)}


def lane(folder):
    receipt = read(folder/"RESULT.json")
    staged = read(checked(receipt["stage"]))
    raw_wire = wire(folder)
    stages = {}
    for op in REQUESTS:
        path = folder/(op+".json")
        if path.is_file():
            body = read(path)
            if "wall_ns" in body:
                stages[op] = body["wall_ns"]
    row = {"result":pin(folder/"RESULT.json"),"status":receipt["status"],"wall_ns":receipt["wall_ns"],
           **raw_wire,"unallocated_span_outside_recorded_rpc_wait_ns":receipt["wall_ns"]-raw_wire["client_rpc_wait_ns"],
           "client_call_wall_ns":stages, "owner_close":receipt["gui_close"],
           "reason":staged["preview"].get("reason",staged["preview"].get("error")),
           "rejection_expected":receipt.get("rejection_expected")}
    preview = staged["preview"]
    evidence = staged["before"].get("target_evidence")
    if evidence is not None:
        row["initial_target_evidence"] = {"status":evidence["status"], "reason":evidence.get("reason"),
                                          "projection_wall_ns":evidence.get("projection_wall_ns"),
                                          "native_points":len(evidence.get("points",[]))}
    if receipt["status"] == "saved_verified":
        verification = read(checked(receipt["reopen"]))
        row.update(delivery=receipt["delivery"], product_reopen_ns=verification["elapsed_ns"],
                   background_blender_reopen_ns=verification["verification"]["process"]["duration_ns"],
                   maximum_step_mm=preview["maximum_displacement_mm"])
        row["preview_before_render"] = preview["visual_before"]
        row["geometry_contact"] = staged["review"]["checks"]["contact_and_face_orientation"]
        for name in ("views", "full_views"):
            view=staged[name]
            row[name] = {"payload_png_bytes":view["payload_bytes"], "work":view["body"]["work"],
                         "roles":{key:image["file"] for key,image in view["images"].items()}}
        if measured := preview.get("surface_estimate"):
            row["solver_ns"] = measured.get("solve_wall_ns")
            row["preview_projection_ns"] = measured.get("evidence",{}).get("projection_wall_ns")
        truth = folder/"truth_026/INDEPENDENT_SCORE.json"
        if truth.is_file():
            details = read(truth)
            row["independent_native"] = pin(truth)
            row["independent_native_process"] = details["independent_reopen"]["process"]
        matched = folder/"truth_026/MATCHED_FIXED_SCORE.json"
        if matched.is_file():
            row["same_dose_reconstruction"] = pin(matched)
    return row


def evaluation(out):
    actual = {}
    for name in (*COMPARE,*FINAL):
        generation = "live_001" if name in COMPARE else "live_002"
        actual[name] = lane(ROOT/"engineering"/generation/name)
    for name in ("holdout_normal_control", "face_contradictory", "face_no_target"):
        need(actual[name]["rejection_expected"], "A mandatory no-write control is unresolved")
    native = {name:read(checked(actual[name]["independent_native"])) for name in (
        "holdout_full_reference", "holdout_sparse", "face_sparse")}
    app = ROOT/"runtime/app_qualification_001/RESULT.json"
    client = read(app)
    need(client["status"] == "pass" and client["model_sessions"] == 0,"Zero-inference ordinary App preflight not established")
    args = ROOT/"engineering/arguments_003/argument_replay/RESULT.json"
    need(read(args)["status"] == "pass" and len(read(args)["checked"]) == 4,"Four real malformed shapes not qualified")
    holdout = native["holdout_sparse"]
    need(native["holdout_full_reference"]["separate_fully_attainable_dent_outcome"],
         "Holdout complete reference did not establish attainability")
    gate = holdout["separate_fully_attainable_dent_outcome"]
    need(not gate, "This closure requires a separate decision for an eligible model grid")
    no_pro = {"fixed_slots":3,"admitted_slots":0,"actual_model_submissions":0,"paid_api_calls":0,
              "input_tokens":0,"cached_input_tokens":0,"output_tokens":0,"training":0,
              "status":"unrun_engineering_gate",
              "reason":"The sparse edit on the attainable holdout has two residuals outside the frozen 0.105 mm band.",
              "slots":[{"id":r["id"],"role":r["role"],"status":"unrun_engineering_gate"} for r in
                       read(ROOT/"intake_001/MODEL_ROUTE_PLAN.json")["formal"]]}
    rollout = ROOT/"runtime/MODEL_DECISION.json"
    put(rollout,no_pro)
    products = {x:pin(ROOT/x/"PRODUCT.json") for x in ("candidate","candidate_recovery")}
    report = {"cycle_id":ROOT.name,"contract":CONTRACT,"products":products,"lives":actual,
              "formal":pin(rollout),"ordinary_app":pin(app),"arguments":pin(args),
              "native_projection_and_controls":pin(ROOT/"projection_readonly_004/INDEX.json"),
              "decision":"guide_only_no_cross_source_area_claim",
              "cost_accounting":(
                "Lane time starts before owned GUI creation and stops after the regular client and independent "
                "product verifier have closed. Each client recorded request window is contained within its lane. "
                "The outside-RPC span includes startup, close and file work. Render, geometry and projection clocks "
                "are nested. Separate post-lane scoring processes and source preparation are excluded from lane time.")}
    put(out,report)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("--out",required=True,type=Path)
    evaluation(cli.parse_args().out)
