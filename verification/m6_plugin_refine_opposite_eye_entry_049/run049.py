"""Drive ordinary 049 calls while holding each frozen Wind copy unchanged."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import perf_counter_ns, process_time_ns
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_opposite_eye_048"))
import ordinary048 as stock

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049")
ARCHIVE = stock.ROOT
BASELINE = "3522e7331f75543e0914b8f1ea847a48b3ecbb5a"
IMPLEMENTATION_PARENT = "bac8e9e88e91b179b5b32244908bfd4a958aacf3"
BASE_SOURCE = ROOT.with_name("M6-PLUGIN-REFINE-TRANSITION-GUIDE-046") / "candidate_bundle_recovery/src"
BASE_SHA256 = "08b9d779521946d33c1527e8e5ba34f4a1f749c87602b8f370c8e84a67a53fae"
CONTRACT = "732aab0f1a7c7c695bbeefa0a6cd5febb317d860:docs/M6_PLUGIN_REFINE_OPPOSITE_EYE_ENTRY_049_TASK.md"
CONTRACT_BLOB = "a5ac8ed187ab8151e164711249147ba2361ee14f"
SESSION = "local-refine-049"
CASES = ("base", "subtle", "light")
TARGET_FACE, COARSE_FACE = 50570, 16730
need, read, put, pin, checked = stock.need, stock.read, stock.put, stock.pin, stock.checked
ordinary, product, ordinary037 = stock.ordinary, stock.product, stock.ordinary037
TOOL, OBSERVE = ordinary.TOOL, ordinary.OBSERVE


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE.parents[1])


def select(src, expected):
    product.ROOT, product.SOURCE, product.SESSION = ROOT, src, SESSION
    product.connect_helpers()
    ordinary.ROOT, ordinary.SESSION, ordinary.PREV.STD.ROOT = ROOT, SESSION, ROOT
    stock.SESSION = SESSION
    actual = product.product()
    need(actual["commit"] == expected, "Actual ordinary source differs")
    if expected == BASELINE:
        need(actual["identity"]["source_sha256"] == BASE_SHA256, "Frozen A ordinary source differs")
    return actual


def setup_directory(generation, arm, source, dossier=None):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid private generation")
    need(git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB, "Wrong fixed 049 contract")
    need(not git("diff", "--name-only", BASELINE, IMPLEMENTATION_PARENT, "--", "human_eye_plugin"),
         "Installed baseline differs from the formal source")
    inputs_path = ARCHIVE / "INPUTS.json"
    old = read(inputs_path)
    reg = read(checked(old["registration_source"]))
    visual = read(ordinary037.run.READBACK)["local_refine"]["visual"]
    need(old["registration"] == reg and old["coarse_faces"] == {"target": TARGET_FACE, "reference": COARSE_FACE}
         and reg["source_triangle"] == TARGET_FACE and visual["views"]["front"]["back"] == reg["view_direction_outward"]
         and {key: len(value) for key, value in reg["hard_regions"].items()}
         == {"lower_lid": 518, "contralateral_eye": 483}, "Published Wind proofs drifted")
    location = ROOT / "ordinary" / generation
    location.mkdir(parents=True, exist_ok=False)
    put(location / "REGISTRATION.json", reg)
    put(location / "VISUAL.json", visual)
    stages = {}
    for stage in CASES:
        pair = [ARCHIVE / "native" / name for name in ("base", stage)]
        for native, name in zip(pair, ("base", stage), strict=True):
            header = read(native / "NATIVE.json")
            close = read(native / "CLOSED.json")
            need(header["source"] == old["inputs"][name] and header["registered_triangle"] == TARGET_FACE
                 and header["status"] == "captured" and header["pid"] == close["pid"] and close["exit_code"] == 0
                 and close["source_unchanged"] and checked(header["array_file"]).parent == native,
                 "Frozen ordinary single-side profile lacks a real archived reference")
        stages[stage] = (location / stage, {"asset": old["inputs"][stage], "before": old["inputs"]["base"],
            "registration": pin(location / "REGISTRATION.json"), "visual": pin(location / "VISUAL.json"),
            "id": stage, "session": SESSION}, pair)
    put(location / "PLAN.json", {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "arm": arm,
        "actual_product": source, "inputs": pin(inputs_path), "order": CASES,
        "dossier": pin(dossier) if dossier else None, "runner": pin(Path(__file__)), "new_models": 0,
        "actual_edit_attempts": 0, "source_048_full_score_inputs_given_to_runtime": False})
    return location, reg, stages


class ReadOnly(stock.ReadOnly):
    def __init__(self, rpc, leaf, name, *, allow_bind=False):
        super().__init__(rpc, leaf, name, False)
        self.allow_bind = allow_bind

    def call(self, tag, tool, args, *, foreign_session=False):
        permitted = (tool == TOOL and (args["op"] in {"measure", "review"} or
                     self.allow_bind and args["op"] == "bind") or
                     tool == OBSERVE and args.get("include_image") is False
                     and args.get("query", {}).get("mode") == "source_region")
        need(permitted and ((args["session_id"] != SESSION) == foreign_session), "Unexpected 049 operation or session")
        body, error = self._call(tag, tool, args)
        rec = self.leaf / f"{tag}.json"
        clock = read(checked(read(rec)["clock"]))
        return body, error, {"receipt": pin(rec), "wall_ns": clock["received_ns"] - clock["start_ns"],
                             "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"]}


def verify_single(packet, row, stage):
    body, error, timer = packet
    detail = body.get("local_profile") or {}
    if not error and detail.get("status") == "measured":
        target = detail["sections"]["horizontal_radius_div_2"]
        binding = detail["binding"]
        need(target["status"] == "measured" and target["full_width_mm"] == 7.0
             and detail["registered_triangle"] == TARGET_FACE and detail["writes"] == 0
             and detail["reference_target_depth_mm"] is None
             and binding["before_file_sha256"] == row["before"]["sha256"]
             and binding["current_file_sha256"] == row["asset"]["sha256"], "Ordinary one-side profile binding changed")
        if stage == "base":
            need(abs(target["center_sag_decrease_mm"]) < 1e-8 and abs(target["center_outward_motion_mm"]) < 1e-8,
                 "Same-input profile did not produce zero movement")
    return {"timer": timer, "outer_status": body.get("status"), "profile_status": detail.get("status"),
            "is_error": error, "error": body.get("error"), "sections": detail.get("sections")}


def old_protection(leaf, cfg, source, reg, info):
    protected = deepcopy(read(cfg))
    local = protected["local_refine"]
    local.pop("review_file", None)
    local.pop("local_profile", None)
    local.pop("opposite_eye", None)
    protected["state_file"] = str(leaf / "left_bind_state.json")
    protected["audit_file"] = str(leaf / "left_bind_audit.jsonl")
    path = leaf / "LEFT_BIND_EDITABLE_CONFIG.json"
    put(path, protected)
    with product.repair.r1.client(leaf / "left_guard", path, source["identity"]) as rpc:
        client = ReadOnly(rpc, leaf, "left_guard", allow_bind=True)
        reference, observed = stock.observe(client, reg, COARSE_FACE, "LEFT_PROTECTED_OBSERVE")
        args = product.BASE.scope_request(reference, reg)
        body, error, elapsed = client.call("LEFT_BIND_DENIED", TOOL, {"op": "bind", "session_id": SESSION,
                                            **args, "goal": "lift_dent"})
        reason = body.get("error", "")
        need(error and body["status"] == "error" and reason.removeprefix("RefineRefused: ") ==
             "local_refine_approved_source_face_mismatch",
             f"Original edit binding did not specifically reject left source: {reason}")
    after = ordinary.snapshot(info, "after_left_guard")
    ordinary.assert_same(info["original"], after)
    return {"observed": observed, "denied": elapsed, "reason": reason, "zero_native_changes": True,
            "wire": wire_identity(leaf / "left_guard", source, allow_bind=True)}


def wire_identity(folder, source, *, allow_bind=False):
    tx, rx = stock.rpc_path(folder)
    need(tx.keys() == rx.keys(), "Ordinary send/receive denominator differs")
    initial, = [key for key, (_, packet) in tx.items() if packet["method"] == "initialize"]
    info = rx[initial][1]["result"]["_meta"]["human_eye"]
    closed = read(folder / "CLOSED.json")
    need(info["production_mode"] and info["identity_check"]["compatible"]
         and info["source_sha256"] == source["identity"]["source_sha256"]
         and closed["exit_code"] == 0 and closed["reader_closed"] and not closed["forced"],
         "Ordinary identity or custody did not verify")
    calls = []
    for ident, (_, actual) in tx.items():
        if actual["method"] != "tools/call":
            continue
        params = actual["params"]
        kind, args = params["name"], params["arguments"]
        need(kind == TOOL and (args["op"] in {"measure", "review"} or allow_bind and args["op"] == "bind")
             or kind == OBSERVE and args.get("include_image") is False, "A writing or image operation was forwarded")
        calls.append({"request": ident, "tool": kind, "op": args.get("op")})
    return {"calls": calls, **{name: pin(folder / name) for name in ("SPAWN.json", "TX.jsonl", "RX.jsonl", "CLOSED.json")}}


def candidate_query(client, catalog, leaf, stage, stale_ref):
    entry, = [value for value in catalog if value["name"] == TOOL]
    schema = entry["inputSchema"]["properties"]
    current = schema["reference_ref"]["const"]
    need(isinstance(current, str) and current, "No actual catalog reference for the mounted source")
    args = {"op": "review", "session_id": SESSION, "preview_ref": "current", "profile_detail": "opposite_eye"}
    body, error, clock = client.call("OPPOSITE_EYE", TOOL, {**args, "reference_ref": current})
    result = {"query": {"returned": clock, "is_error": error, "body": body}, "current_reference": current,
              "controls": {}}

    def control(label, values, *, different_session=False):
        answer, refused, elapsed = client.call(label, TOOL, values, foreign_session=different_session)
        result["controls"][label] = {"returned": elapsed, "is_error": refused, "body": answer}

    if stage == "base":
        control("MISSING_OPPOSITE_REFERENCE", args)
        control("WRONG_OPPOSITE_REFERENCE", {**args, "reference_ref": current + "-mismatch"})
        control("FOREIGN_OPPOSITE_SESSION", {**args, "reference_ref": current, "session_id": SESSION + "-other"},
                different_session=True)
    if stale_ref is not None:
        need(stale_ref != current, "Remount did not change the opaque reference")
        control("STALE_OPPOSITE_REFERENCE", {**args, "reference_ref": stale_ref})
    return result


def execute(leaf, row, registration, endpoints, stage, *, arm, source, dossier=None, stale_ref=None,
            only_left_guard=False):
    began, cpu = perf_counter_ns(), process_time_ns()
    report = {"status": "failed", "stage": stage, "arm": arm, "business": {}, "actual_edit_attempts": 0,
              "renders": 0, "save_calls": 0, "models": 0}
    owner = None
    try:
        gui = product.BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]: stage + "_049"}
        support = gui.prepare()
        owner = ordinary.PREV.STD.boot(leaf, row, source, support, gui)
        product.repair.prepare_owner(owner, leaf, registration["object_name"])
        config = product.make_config(leaf, owner, row, source, support)
        cfg = ordinary037.append_setting(leaf, config, endpoints)
        if dossier:
            content = read(cfg)
            copy = leaf / "OPPOSITE_EYE_DOSSIER.json"
            shutil.copyfile(dossier, copy)
            controlled = pin(copy)
            need(controlled["sha256"] == pin(dossier)["sha256"], "Private dossier copy changed")
            content["local_refine"]["opposite_eye"] = {"dossier_path": controlled["path"],
                                                     "dossier_sha256": controlled["sha256"]}
            cfg = leaf / "LIVE_OPPOSITE_049.json"
            put(cfg, content)
        need(read(cfg)["local_refine"]["registration"] == registration and not read(cfg)["local_refine"].get("measurement"),
             "Ordinary review unexpectedly got a complete healthy reference")
        info = {"leaf": leaf, "owner": owner, "registration": registration, "row": row, "session": SESSION}
        before = ordinary.snapshot(info, "before")
        info["original"] = before
        report["cfg"] = pin(cfg)
        if only_left_guard:
            need(arm == "A" and stage == "base" and before["scope"] is None, "Wrong left-guard recovery")
            report.update(status="readback_complete", unchanged_before=before,
                          left_guard=old_protection(leaf, cfg, source, registration, info), actual_product=source)
            return report
        with product.repair.r1.client(leaf / "production", cfg, source["identity"]) as rpc:
            tools = rpc.rpc("tools/list", {})["tools"]
            put(leaf / "TOOLS_PRODUCTION.json", tools)
            client = ReadOnly(rpc, leaf, "production")
            single = client.call("TARGET_PROFILE", TOOL, {"op": "review", "session_id": SESSION,
                                 "preview_ref": "current", "profile_detail": "summary"})
            report["business"]["one_side"] = verify_single(single, row, stage)
            _, report["business"]["reference_observe"] = stock.observe(client, registration, COARSE_FACE, "REFERENCE_OBSERVE")
            if arm == "A":
                ref = read(leaf / "REFERENCE_OBSERVE.json")["body"]["region_ref"]
                outcome, error, elapsed = client.call("REFERENCE_MEASURE", TOOL,
                                             {"op": "measure", "session_id": SESSION, "region_ref": ref})
                report["business"]["reference_measure"] = {"status": outcome.get("status"), "is_error": error,
                    "reason": outcome.get("error", outcome.get("reason")), **elapsed}
            else:
                report["business"]["opposite_eye"] = candidate_query(client, tools, leaf, stage, stale_ref)
        after = ordinary.snapshot(info, "after")
        ordinary.assert_same(before, after)
        need(before["scope"] is None, "An ordinary read opened an editing scope")
        report.update(status="readback_complete", unchanged_before=before, unchanged_after=after,
                      wire=wire_identity(leaf / "production", source), actual_product=source)
        if arm == "A" and stage == "base":
            report["left_guard"] = old_protection(leaf, cfg, source, registration, info)
    except Exception:
        report.update(status="failed", error=traceback.format_exc())
        print(report["error"], flush=True)
    finally:
        if owner is not None:
            try:
                closed = product.repair.r1.closed_owner(owner)
                put(leaf / "OWNER_EXIT.json", closed)
                report["owner_exit"] = pin(leaf / "OWNER_EXIT.json")
                need(closed["status"] == "pass" and closed["process_reaped"] and not closed["released_port"]["any_listener"],
                     "Owned Blender or its exact private socket did not close")
            except Exception:
                report.update(status="failed_custody", cleanup_error=traceback.format_exc())
        checked(row["asset"])
        leaf.mkdir(parents=True, exist_ok=True)
        report.update(total_ns=perf_counter_ns() - began, controller_cpu_ns=process_time_ns() - cpu)
        put(leaf / "RESULT.json", report)
    print(stage, report["status"], round(report["total_ns"] / 1e9, 3), flush=True)
    return report


def main(generation, arm, source_dir, commit, dossier, *, guard_recovery=None):
    begin = perf_counter_ns()
    actual = select(source_dir, commit)
    out, reg, stages = setup_directory(generation, arm, actual, dossier)
    results, old_ref = {}, None
    if guard_recovery:
        previous = ROOT / "ordinary" / guard_recovery
        prior = read(previous / "base" / "RESULT.json")
        need(arm == "A" and prior["status"] == "failed" and
             "RefineRefused: local_refine_approved_source_face_mismatch" in prior["error"] and
             all(read(previous / stage / "RESULT.json")["business"]["one_side"]["profile_status"] == "measured"
                 for stage in CASES), "Recovery requires closed first baseline and exact harness failure")
        leaf, row, pair = stages["base"]
        recovered = execute(leaf, row, reg, pair, "base", arm=arm, source=actual, only_left_guard=True)
        passed = recovered["status"] == "readback_complete"
        put(out / "RESULT.json", {"status": "pass" if passed else "failed", "arm": arm,
            "recover_only": "left_guard_snapshot", "prior": pin(previous / "RESULT.json"),
            "new_result": pin(leaf / "RESULT.json"), "models": 0, "saved": 0,
            "repeated_primary_reads": 0, "wall_ns": perf_counter_ns() - begin})
        return passed
    for stage, (leaf, row, pair) in stages.items():
        result = execute(leaf, row, reg, pair, stage, arm=arm, source=actual, dossier=dossier, stale_ref=old_ref)
        results[stage] = {"status": result["status"], "artifact": pin(leaf / "RESULT.json"),
                          "wall_ns": result["total_ns"]}
        if "opposite_eye" in result["business"]:
            old_ref = result["business"]["opposite_eye"]["current_reference"]
        if result["status"] == "failed_custody":
            break
    complete = len(results) == len(CASES) and all(x["status"] == "readback_complete" for x in results.values())
    put(out / "RESULT.json", {"status": "pass" if complete else "partial", "arm": arm, "stages": results,
                             "models": 0, "saved": 0, "wall_ns": perf_counter_ns() - begin})
    return complete


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("arm", choices=("A", "B"))
    cli.add_argument("--generation", required=True)
    cli.add_argument("--source-dir", type=Path)
    cli.add_argument("--commit")
    cli.add_argument("--dossier", type=Path)
    cli.add_argument("--left-guard-recovery")
    options = cli.parse_args()
    if options.arm == "A":
        need(options.source_dir is None and options.commit is None and options.dossier is None, "Baseline is already fixed")
        result = main(options.generation, "A", BASE_SOURCE, BASELINE, None, guard_recovery=options.left_guard_recovery)
    else:
        need(options.source_dir and options.commit and options.dossier, "Actual candidate and approved dossier required")
        need(not options.left_guard_recovery, "Only baseline admits a left-guard recovery")
        result = main(options.generation, "B", options.source_dir, options.commit, options.dossier)
    raise SystemExit(0 if result else 1)
