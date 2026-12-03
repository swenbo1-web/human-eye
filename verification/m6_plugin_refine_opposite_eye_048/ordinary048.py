"""Read 048's frozen poses through the unmodified ordinary 041 plugin."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns, process_time_ns
import traceback

HERE = Path(__file__).resolve().parent
for sibling in ("m6_plugin_refine_user_direction_readback_047", "m6_plugin_refine_local_profile_037",
                "m6_plugin_dent_measure_and_view_023"):
    sys.path.insert(0, str(HERE.parent / sibling))

from audit_readonly047 import rpc_path
import ordinary037
import run023 as product
import run047 as ordinary

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
SOURCE = ROOT.with_name("M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042") / "stock/src"
COMMIT = "51ec9456fa736a6e520dfdedf0bacfa5be3fa341"
SOURCE_SHA = "b96c0e5aaa8c19fc4074a1998505ef7dd6982432ce2b432f6ca76862b23e0a9b"
CONTRACT = "d4b812ca64e5d8aeb1ef80b446931f5ba54d952f:docs/M6_PLUGIN_REFINE_OPPOSITE_EYE_048_TASK.md"
SESSION = "local-refine-048"
OPS = {"measure", "review"}
STAGES = ("base", "subtle", "light")
need, read, put, pin, checked = ordinary.need, ordinary.read, ordinary.put, ordinary.pin, ordinary.checked


class ReadOnly(ordinary.ReadOnly):
    def call(self, tag, tool, args):
        permitted = ((tool == ordinary.TOOL and args["op"] in OPS)
                     or (tool == ordinary.OBSERVE and args["include_image"] is False
                         and args["query"]["mode"] == "source_region"))
        need(permitted and args["session_id"] == SESSION, "Unexpected tool, session, or mutation")
        body, is_error = self._call(tag, tool, args)
        receipt = self.leaf / f"{tag}.json"
        clock = read(checked(read(receipt)["clock"]))
        return body, is_error, {"receipt": pin(receipt), "wall_ns": clock["received_ns"] - clock["start_ns"],
                                "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"]}


def frozen(generation, stage):
    path = ROOT / "INPUTS.json"
    declared = read(path)
    need(subprocess.check_output(["git", "rev-parse", CONTRACT], cwd=HERE.parents[1]).decode().strip()
         == "bb34998aaa3bef04a13801766bd284480b052208" and CONTRACT.startswith(declared["contract"]),
         "048 contract differs from the frozen object")
    reg = declared["registration"]
    need(reg == read(checked(declared["registration_source"])) and declared["coarse_faces"] == {"target": 50570, "reference": 16730}
         and reg["source_triangle"] == 50570 and reg["max_radius_m"] == .007 and reg["units_m"] == 1.0
         and {name: len(indices) for name, indices in reg["hard_regions"].items()} == {"lower_lid": 518, "contralateral_eye": 483},
         "Frozen native skin registration or hard boundaries drifted")
    checked(declared["inputs"][stage])
    checked(declared["inputs"]["base"])
    visual = read(ordinary037.run.READBACK)["local_refine"]["visual"]
    need(visual["views"]["front"]["back"] == reg["view_direction_outward"], "Original profile orientation changed")
    pairs = [ROOT / "native" / name for name in ("base", stage)]
    for native, name in zip(pairs, ("base", stage), strict=True):
        header = read(native / "NATIVE.json")
        closed = read(native / "CLOSED.json")
        need(header["source"] == declared["inputs"][name] and header["registered_triangle"] == 50570
             and header["status"] == "captured" and header["pid"] == closed["pid"] and closed["exit_code"] == 0
             and closed["completed"] and closed["source_unchanged"] and checked(header["array_file"]).parent == native,
             "Missing actual independently closed Blender native endpoint")
    out = ROOT / "ordinary" / generation
    out.mkdir(parents=True, exist_ok=False)
    reg_path, visual_path = out / "REGISTRATION.json", out / "VISUAL.json"
    put(reg_path, reg)
    put(visual_path, visual)
    stage_path = out / stage
    row = {"asset": declared["inputs"][stage], "before": declared["inputs"]["base"], "registration": pin(reg_path),
           "visual": pin(visual_path), "id": stage, "session": SESSION}
    put(out / "PLAN.json", {"inputs": pin(path), "current": row["asset"], "registration": row["registration"],
        "profile_native_sources": [{"receipt": pin(folder / "NATIVE.json"), "closed": pin(folder / "CLOSED.json"),
                                     "array": pin(folder / "NATIVE.npz")} for folder in pairs],
        "stage": stage, "product": COMMIT, "source_root": str(SOURCE), "write_operations": 0,
        "reference_observation_triangle": declared["coarse_faces"]["reference"]})
    return stage_path, row, reg, pairs


def observe(client, reg, face, tag):
    obj = {"name": reg["object_name"]}
    body, error, token = client.call(tag, ordinary.OBSERVE, {"session_id": SESSION, "response_detail": "full",
        "include_image": False, "query": {"mode": "source_region", "region": {
        "object": obj, "source_triangle_indices": [face]}, "reference": obj, "requested_facts": ["surface_proximity"]}})
    ref = body.get("region_ref")
    need(not error and ref and ref["source_triangle_indices"] == [face] and ref["capture_generation"],
         f"Ordinary source region did not verify triangle {face}")
    return ref, {**token, "region_id": ref["region_id"], "source_triangle": face}


def verify_wire(folder, source):
    tx, rx = rpc_path(folder)
    need(tx.keys() == rx.keys(), "A production request did not return or an unmatched response appeared")
    init, = [key for key, (_, request) in tx.items() if request["method"] == "initialize"]
    identity = rx[init][1]["result"]["_meta"]["human_eye"]
    closed = read(folder / "CLOSED.json")
    need(identity["production_mode"] and identity["identity_check"]["compatible"]
         and identity["source_sha256"] == source["identity"]["source_sha256"]
         and closed["exit_code"] == 0 and closed["reader_closed"] and not closed["forced"], "Ordinary source/cleanup is unverifiable")
    calls = [request["params"] for _, request in tx.values() if request["method"] == "tools/call"]
    need(all((value["name"] == ordinary.TOOL and value["arguments"]["op"] in OPS)
             or (value["name"] == ordinary.OBSERVE and value["arguments"]["include_image"] is False)
             for value in calls), "Wire contains an unexpected operation")
    return {"calls": len(calls), **{name: pin(folder / name) for name in ("SPAWN.json", "TX.jsonl", "RX.jsonl", "CLOSED.json")}}


def execute(generation, stage):
    leaf, row, reg, endpoints = frozen(generation, stage)
    started, cpu = perf_counter_ns(), process_time_ns()
    source = product.product()
    need(source["commit"] == COMMIT and source["identity"]["source_sha256"] == SOURCE_SHA,
         "Physical plugin checkout differs from the frozen 041 source")
    gui = product.BASE.load_owner()
    gui.ASSET_SHAS = {row["asset"]["sha256"]: stage + "_048"}
    support = gui.prepare()
    report = {"status": "failed", "stage": stage, "real_preview_attempts": 0, "save_calls": 0, "models": 0,
              "source": source, "business": {}}
    owner = None
    try:
        owner = ordinary.PREV.STD.boot(leaf, row, source, support, gui)
        product.repair.prepare_owner(owner, leaf, reg["object_name"])
        config = product.make_config(leaf, owner, row, source, support)
        cfg = ordinary037.append_setting(leaf, config, endpoints)
        need(read(cfg)["local_refine"]["registration"] == reg and not read(cfg)["local_refine"].get("measurement"),
             "Ordinary profile config promoted the protected side to a scoring or writing reference")
        info = {"leaf": leaf, "owner": owner, "registration": reg, "row": row, "session": SESSION}
        before = ordinary.snapshot(info, "before")
        business = report["business"]
        with product.repair.r1.client(leaf / "production", cfg, source["identity"]) as rpc:
            tools = rpc.rpc("tools/list", {})["tools"]
            put(leaf / "TOOLS_PRODUCTION.json", tools)
            client = ReadOnly(rpc, leaf, "production", False)
            profile, refused, timer = client.call("TARGET_PROFILE", ordinary.TOOL,
                  {"op": "review", "session_id": SESSION, "preview_ref": "current", "profile_detail": "summary"})
            detail = profile.get("local_profile", {})
            business["target_profile"] = {**timer, "outer_status": profile.get("status"), "profile_status": detail.get("status"),
                                          "is_error": refused, "reason": detail.get("reason"), "sections": detail.get("sections")}
            if not refused and detail.get("status") == "measured":
                binding, target = detail["binding"], detail["sections"]["horizontal_radius_div_2"]
                need(binding["before_file_sha256"] == row["before"]["sha256"] and binding["current_file_sha256"] == row["asset"]["sha256"]
                     and detail["registered_triangle"] == 50570 and detail["writes"] == 0 and detail["reference_target_depth_mm"] is None
                     and target["status"] == "measured" and target["full_width_mm"] == 7.0, "Profile binding or units disagree")
                if stage == "base":
                    need(abs(target["center_sag_decrease_mm"]) < 1e-8 and abs(target["center_outward_motion_mm"]) < 1e-8,
                         "Same-source zero control moved")
            if stage == "base":
                target_ref, business["target_observe"] = observe(client, reg, 50570, "TARGET_OBSERVE")
                measure, refused, timer = client.call("TARGET_MEASURE", ordinary.TOOL,
                      {"op": "measure", "session_id": SESSION, "region_ref": target_ref})
                business["target_measure"] = {**timer, "is_error": refused, "status": measure.get("status"), "reason": measure.get("reason")}
            left_ref, business["reference_observe"] = observe(client, reg, 16730, "REFERENCE_OBSERVE")
            left, refused, timer = client.call("REFERENCE_MEASURE", ordinary.TOOL,
                  {"op": "measure", "session_id": SESSION, "region_ref": left_ref})
            business["reference_measure"] = {**timer, "is_error": refused, "status": left.get("status"),
                                             "reason": left.get("error", left.get("reason"))}
        after = ordinary.snapshot(info, "after")
        ordinary.assert_same(before, after)
        need(before["scope"] is None, "A read-only request activated an editable region")
        report.update(status="profile_measured" if detail.get("status") == "measured" else "profile_unavailable",
                      cfg=pin(cfg), unchanged_before=before, unchanged_after=after, wire=verify_wire(leaf / "production", source))
    except Exception:
        report["error"] = traceback.format_exc()
        print(report["error"], flush=True)
    finally:
        if owner is not None:
            try:
                closed = product.repair.r1.closed_owner(owner)
                put(leaf / "OWNER_EXIT.json", closed)
                report["owner_exit"] = pin(leaf / "OWNER_EXIT.json")
                need(closed["status"] == "pass" and closed["process_reaped"] and not closed["released_port"]["any_listener"],
                     "Owned Blender or the private socket did not close")
            except Exception:
                report.update(status="failed_custody", cleanup_error=traceback.format_exc())
        checked(row["asset"])
        leaf.mkdir(parents=True, exist_ok=True)
        report.update(total_ns=perf_counter_ns() - started, controller_cpu_ns=process_time_ns() - cpu)
        put(leaf / "RESULT.json", report)
    print(stage, report["status"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=STAGES)
    cli.add_argument("--generation", required=True)
    args = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.generation), "Invalid isolated run name")
    product.ROOT, product.SOURCE, product.SESSION = ROOT, SOURCE, SESSION
    product.connect_helpers()
    ordinary.ROOT, ordinary.SESSION = ROOT, SESSION
    ordinary.PREV.STD.ROOT = ROOT
    execute(args.generation, args.stage)
