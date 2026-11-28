"""Exercise frozen R3 nearest queries at the ordinary stdio and Blender GUI entry."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
VER = HERE.parents[1]
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-R3-NEAREST-ANSWER-002/live"
PRIOR = RUNS / "M6-R3-PAIR-PARALLEL-001"
FINAL = RUNS / "M6-049-R3-FINAL-REPLACEMENT"
S1 = RUNS / "M6-041-KERNEL-HOOK/s1/s1.py"
CLIENT = VER / "m6_r3_final_replacement_049/g60_b02/client.py"
CYCLE = RAW.parent.name
CONTRACT = "81199b6d979b2de3563f4f83e5afd5c2eb7fcdbb"
PLAN = RAW / "PLAN_02.json"
ORDER = ("AB", "BA", "BA", "AB")
FAMILIES = ("G508", "D48", "B02")
NOW = time.perf_counter_ns


def require(ok, reason):
    if not ok:
        raise ValueError("nearest_live_" + reason)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as handle:
        hashval = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": hashval}


def check(ref):
    path = Path(ref["path"])
    actual = pin(path)
    require(all(actual[k] == ref[k] for k in ("bytes", "sha256")), "stale:" + str(path))
    return path.resolve()


def dump(path, value):
    path = Path(path).resolve()
    require(path.is_relative_to(RAW.resolve()), "outside_scope")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")
    return pin(path)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def canon(value):
    if type(value) is float:
        return {"f64": value.hex()}
    if isinstance(value, list):
        return [canon(item) for item in value]
    if isinstance(value, dict):
        return {key: canon(item) for key, item in value.items()}
    return value


def equal(left, right, label):
    require(canon(left) == canon(right), label)


def api():
    old = load("_nearest_002_s1", S1)
    gui, svc = old.api()
    gui.PRIVATE = RAW
    gui.CYCLE = svc.CYCLE = CYCLE
    gui.ASSET_SHAS = {pin(old.ASSETS[name])["sha256"]: name for name in FAMILIES}
    gui_client = str(CLIENT.parent)
    if gui_client not in sys.path:
        sys.path.insert(0, gui_client)
    transport = load("_nearest_002_client", CLIENT)
    from lifecycle import validate_lifecycle
    return old, gui, svc, transport.client_class(svc), validate_lifecycle


def arm(spec, binding_ref=None):
    desc = dict(spec)
    desc["binding"] = pin(check(binding_ref or spec["binding"]))
    binding = read(desc["binding"]["path"])
    require(desc["source_sha256"] == binding["identity"]["source_sha256"], "runtime_pin")
    desc["source_file_count"] = len(binding["source_files"])
    for row in binding["source_files"]:
        require(pin(Path(desc["site_packages"]) / row["path"])["sha256"] == row["sha256"], "source_byte")
    require(pin(desc["command_prefix"][-1])["sha256"] == binding["launcher_sha256"], "launcher_pin")
    return desc


def frozen_cases(old):
    spot = read(PRIOR / "serial/PLAN_02.json")
    assembly = read(FINAL / "g60_b02/PLAN.json")["cases"]["B02"]
    cases = {}
    for name in FAMILIES:
        if name == "B02":
            prior = assembly
            past = FINAL / "g60_b02/B02/main_001/G01-AF/F/CELL.json"
            reference = prior["independent"]["B02_exact"]
            native = prior["old_actual_before"]
        else:
            prior = spot["cases"][name]
            path = PRIOR / "serial/attempt_001" / name
            past = path / "untouched/CELL.json"
            reference = pin(PRIOR / "certificate" / name / "attempt_001/FULL_REFERENCE.json")
            native = pin(path / "BEFORE.json")
        case = {k: prior[k] for k in ("frame", "subframe", "scale")}
        asset = pin(check(prior["asset"]))
        require(asset == pin(old.ASSETS[name]), "historical_source_disagreement")
        case.update(asset=asset, request=prior["requests"]["nearest"], historical=pin(past),
                    native_reference=pin(check(native)), independent_reference=pin(check(reference)))
        cases[name] = case
    return cases


def prepare(candidate_pins, model_spec):
    old = api()[0]
    final_pins = FINAL / "candidate/PINS.json"
    baseline = read(final_pins)
    study = read(model_spec)
    require(study["cycle_id"] == CYCLE and study["contract"] == CONTRACT
            and study["ordinary"]["order_per_family"] == list(ORDER), "root_study_plan")
    require(pin(final_pins)["sha256"] == "d30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567",
            "frozen_049")
    formal = RAW.parent / "PRE_TIMING_FREEZE.json"
    candidate = read(candidate_pins)
    support_plan = PRIOR / "serial/PLAN_02.json"
    support = {key: pin(check(ref)) for key, ref in read(support_plan)["support"].items()}
    sources = [*sorted(HERE.glob("*.py")), S1, CLIENT, CLIENT.parent / "lifecycle.py",
               CLIENT.parent / "g60_windows.py", *(VER / "m6_post032_profile_036" / item
               for item in ("gui.py", "gui_worker.py", "snapshot.py", "run.py")),
               VER / "m6_bounded_surface_scan_027/driver.py",
               VER / "m6_bvh_entry_qualification_024/entry.py"]
    plan = {"cycle_id": CYCLE, "contract": CONTRACT, "phases": "ordinary live first; no model until verified gate",
            "arms": {"A": arm(baseline["arm"], baseline["binding"]),
                     "B": arm(candidate["arm"], candidate.get("binding"))},
            "releases": {"A": pin(final_pins), "B": pin(candidate_pins)}, "model_spec": pin(model_spec),
            "formal_model_and_versions_freeze": pin(formal),
            "recovered_driver_preflight": pin(RAW / "PLAN.json"),
            "frozen_model_contract": "four fixed pairs, same real Pro model and effort, eight sessions after ordinary gate",
            "sources": [pin(file) for file in sources], "support": support, "support_reused_from": pin(support_plan),
            "cases": frozen_cases(old), "order": list(ORDER), "assets": list(FAMILIES),
            "ordinary_gate": {"asset": "G508", "cold_pairs": 4, "min_b_faster": 3, "median_relative_save": 0.20},
            "expected": {"gui": 3, "fresh_services": 24, "cold": 24, "natural_warm": 24},
            "budget_s": 30.0, "os_cache_reset": False, "hook_condition": "observe_on_prompt false in both services",
            "design": "Each family one private GUI and fixed source; fresh MCP service per arm/slot; no pre-observe call"}
    for family, case in plan["cases"].items():
        frozen = study["ordinary"]["families"][family]
        require(case["asset"]["sha256"] == frozen["asset_sha256"]
                and case["request"]["arguments"]["query"]["objects"] == [{"name": frozen["focal"]}],
                "root_scene_pin")
    print(dump(PLAN, plan), flush=True)


def current():
    plan = read(PLAN)
    require(plan["contract"] == CONTRACT and plan["order"] == list(ORDER) and plan["assets"] == list(FAMILIES),
            "plan")
    for ref in (*plan["sources"], *plan["support"].values(), *plan["releases"].values(),
                plan["support_reused_from"], plan["model_spec"],
                plan["formal_model_and_versions_freeze"]):
        check(ref)
    for name, spec in plan["arms"].items():
        require(arm(spec) == spec, "arm_drift:" + name)
    return plan


def copy_snapshot(host, slot, label, case, apis, *, match=True):
    old, _, svc, _, _ = apis
    doc = old.loadsnap(host, label, slot)
    equal([doc[k] for k in ("frame", "subframe", "scale")],
          [case[k] for k in ("frame", "subframe", "scale")], "frame_scale")
    if match:
        family = next(s for s in FAMILIES if case["asset"] == pin(old.ASSETS[s]))
        require(old.check_input(family, doc, svc), "native_array_fixture")
        fields = ("local_sha256", "world_sha256", "triangles_sha256", "matrix", "visible")
        meshes = lambda d: {name: {k: r[k] for k in fields} for name, r in d["geometry"].items()
                            if r["type"] == "MESH"}
        equal(meshes(doc), meshes(read(check(case["native_reference"]))), "native_mesh_world_fixture")
    return doc


def response_body(response):
    payload = response["result"]
    text, = [row["text"] for row in payload["content"] if row["type"] == "text"]
    return json.loads(text)


def bind_row(cell, client, row):
    folder = client.folder
    timing = row["timing"]
    rid = timing["id"]
    tx, rx = (folder / (rid + suffix) for suffix in (".TX.bin", ".RX.bin"))
    sent, received = read(tx), read(rx)
    require(sent["id"] == received["id"] == rid and sent["params"] == row["request"], "bad_wire_binding")
    equal(response_body(received), row["result"], "mcp_complete_decode")
    require(tx.stat().st_size == timing["tx_bytes"] and rx.stat().st_size == timing["rx_bytes"], "wire_size")
    logs = [json.loads(line) for line in client.audit.read_bytes().splitlines() if line]
    event, = [x for x in logs if x.get("event") == "request_trace"
              and str(x["trace"]["annotations"].get("mcp_request_id")) == rid]
    trace = event["trace"]
    observed, = [x for x in logs if x.get("event") == "observe" and x.get("request_id") == trace["request_id"]]
    require(event["pid"] == trace["pid"] == observed["pid"] == cell["product_pid"]
            and event["runtime_identity"]["build_id"] == "sha256:" + client.source
            and event["identity_check"]["compatible"], "execution_identity")
    annotations = trace["annotations"]
    require(not trace["image_events"] and annotations["include_image"] is False
            and annotations["delivery"] == "stdio_write_completed" and annotations["mcp_native_image_block_count"] == 0,
            "original_stdio_publication")
    body = row["result"]
    require(body["binding"]["runtime_source_sha256"] == client.source
            and body.get("trace_id") == trace["trace_id"]
            and body["binding"]["scene_revision"] == observed["scene_revision"], "body_binding")
    spans = [[v["name"], v["duration_ns"]] for v in trace["spans"]]
    row.update(tx=pin(tx), rx=pin(rx), observe=observed, trace=trace, telemetry={"spans": spans,
               "work": observed.get("task_work"), "outcome": trace["outcome"], "duration_ns": trace["duration_ns"]})


def query(client, label, request):
    row = client.observe(request)
    end = NOW()
    row.update(label=label, request=request, body_decoded_ns=end,
               business_ns=end - row["timing"]["started_ns"])
    require(not row["tool_error"] and row["rpc_error"] is None, "observe_" + label)
    return row


def start(cell, client, family, svc):
    client.launch()
    client.open("B02" if family == "B02" else "G60")
    cell.update(product_pid=client.server_pid, wrapper_pid=client.worker.pid, ready_ns=NOW())
    cell["product_before"] = svc.transport.counters(client.server_pid)
    config = read(client.config)
    require(config["enabled"] and config["observe_on_prompt"] is False
            and config["request_budget_s"] == config["blender"]["timeout_s"] == 30.0
            and config["blender"]["port"] == client.owner.port
            and config["expected_identity"]["source_sha256"] == client.source, "config_binding")
    client.mark("before_first_observe")


def finish(cell, client, verify_lifecycle):
    if client.worker is None:
        if hasattr(client, "stderr"):
            client.stderr.close()
        return
    code = client.close()
    client.mark("close_readback_begin")
    raw = (client.folder / "CLOSE.json").read_bytes()
    cell["product_close"] = json.loads(raw)
    client.read_bytes["close_readback"] = [len(raw)]
    client.mark("close_readback_end")
    cell["workflow_start_ns"] = cell["started_ns"]
    cell["workflow_end_ns"] = NOW()
    client.mark("client_end")
    cell["ended_ns"] = cell["workflow_end_ns"]
    cell["workflow_ns"] = cell["workflow_end_ns"] - cell["workflow_start_ns"]
    cell["lifecycle"] = client.lifecycle()
    cell["lifecycle_audit"] = verify_lifecycle(cell, client.folder)
    require(code == 0 and cell["product_close"]["method"] == "eof" and cell["lifecycle"]["valid"],
            "normal_eof")
    require(cell["lifecycle_audit"]["status"] == "measured", "complete_os_lifetime")
    cell["startup"] = pin(client.folder / "STARTUP.json")
    cell["audit"] = pin(client.audit)
    for row in cell["rows"]:
        bind_row(cell, client, row)


def new_cell(folder, name, family, plan, host, apis):
    folder.mkdir(parents=True)
    rec = {"arm": name, "family": family, "host_pid": host.pid, "host_port": host.port,
           "started_ns": NOW(), "errors": [], "rows": []}
    return rec, apis[3](folder / "client", host, plan["arms"][name])


def measure(folder, host, family, name, plan, apis):
    cell, client = new_cell(folder, name, family, plan, host, apis)
    request = plan["cases"][family]["request"]
    try:
        start(cell, client, family, apis[2])
        for label in ("cold", "warm"):
            cell["rows"].append(query(client, label, request))
        client.mark("last_business_decode")
        cell["product_after"] = apis[2].transport.counters(client.server_pid)
    except BaseException:
        cell["errors"].append(traceback.format_exc())
    finally:
        try:
            finish(cell, client, apis[4])
        except BaseException:
            cell["errors"].append(traceback.format_exc())
    cell["valid"] = not cell["errors"] and len(cell["rows"]) == 2
    dump(folder / "CELL.json", cell)
    print(family, folder.parent.name, name, cell["valid"], flush=True)
    return cell


def semantic(body):
    keys = ("focal", "result_kind", "status", "scope", "distance_m", "best_known_distance_m", "unit",
            "unresolved", "measurement_semantics", "best_known_evidence", "best_known_objects", "nearest_objects",
            "execution_authority")
    return {key: body[key] for key in keys}


def coverage(row):
    body = row["result"]
    cov = body["coverage"]
    require(cov["distance_valid"] + cov["strictly_excluded"] + cov["unresolved"] == cov["targets_excluding_focal"],
            "coverage_sum")
    require(body["status"] != "complete" or (not body["unresolved"] and cov["unresolved"] == 0), "unresolved_hidden")
    catalog = cov.get("catalog_strictly_excluded", cov["strictly_excluded"])
    certified = cov.get("certified_strictly_excluded", 0)
    require(catalog + certified == cov["strictly_excluded"], "proof_split")
    return catalog, certified


def pair_check(cells, case, plan):
    expected = read(check(case["historical"]))["rows"][0]["result"]
    both = {}
    catalog = read(cells["A"]["startup"]["path"])["catalog"]["result"]["tools"]
    equal(catalog, read(cells["B"]["startup"]["path"])["catalog"]["result"]["tools"], "catalog_changed")
    for name, rec in cells.items():
        require(rec["valid"], "failed_cell:" + name)
        cold, warm = rec["rows"]
        for row in (cold, warm):
            body = row["result"]
            equal(semantic(body), semantic(expected), "historical_native_truth_" + name)
            require(body["coverage"]["targets_excluding_focal"] == expected["coverage"]["targets_excluding_focal"],
                    "full_target_inventory")
            coverage(row)
            covcat = expected["coverage"]["strictly_excluded"]
            covproof = body["coverage"]["strictly_excluded"] - covcat
            require(covproof >= 0, "catalog_exclusion_drift")
            if name == "A":
                equal(body["coverage"], expected["coverage"], "original_coverage")
            require(body["binding"]["host_source_sha256"] == expected["binding"]["host_source_sha256"],
                    "host_release_changed")
            work = row["telemetry"]["work"]
            if row["label"] == "cold":
                require(work.get("kernel_calls") == body["coverage"]["distance_valid"], "cold_kernel_count")
            else:
                require(not work or work.get("kernel_calls", 0) == 0, "warm_kernel_reevaluation")
            if name == "B" and row["label"] == "cold":
                proof = work["preproof"]
                require(proof["catalog_strictly_excluded"] == covcat
                        and proof["certified_strictly_excluded"] == covproof
                        and len(proof["certificates"]) == covproof, "certificate_count_and_coverage")
                require(proof["source_binding"]["scene_fingerprint"] == body["binding"]["scene_fingerprint"]
                        and proof["source_binding"]["directory_sha256"] == body["binding"]["directory_sha256"],
                        "current_certificate_binding")
                require(proof["work_units"] <= proof["max_work_units"], "proof_work_allowance")
        equal(cold["result"]["binding"], warm["result"]["binding"], "same_scene_natural_repeat")
        equal(cold["result"]["coverage"], warm["result"]["coverage"], "cached_proof_coverage")
        both[name] = cold["result"]["binding"]
    shared = ("document_epoch", "directory_sha256", "scene_fingerprint", "host_source_sha256")
    equal({k: both["A"][k] for k in shared}, {k: both["B"][k] for k in shared}, "same_scene_arms")
    return {key: both["A"][key] for key in shared}


def paired(cells, label):
    task = lambda arm: next(r for r in cells[arm]["rows"] if r["label"] == label)
    a, b = (task(arm)["business_ns"] for arm in "AB")
    return {"A_ns": a, "B_ns": b, "saved_fraction": 1 - b / a, "B_faster": b < a,
            "A_bytes": task("A")["timing"]["rx_bytes"], "B_bytes": task("B")["timing"]["rx_bytes"]}


def host_close(host, rec):
    rec["gui_close"] = host.close()
    require(rec["gui_close"]["status"] == "pass" and rec["gui_close"]["forced"] is None
            and rec["gui_close"]["process_reaped"], "normal_gui_close")


def main(window, run_name):
    plan, apis = current(), api()
    folder = RAW / run_name
    folder.mkdir()
    dump(folder / "WINDOW.json", window)
    all_families = {}
    for family in FAMILIES:
        slot = folder / family
        slot.mkdir()
        case = plan["cases"][family]
        rec = {"family": family, "groups": [], "errors": [], "started_ns": NOW()}
        host = None
        try:
            host = apis[1].Owned(slot / "native", case["asset"], plan["support"], window)
            rec["gui_ready_ns"] = NOW()
            before = copy_snapshot(host, slot, "BEFORE", case, apis)
            for group, order in enumerate(ORDER, 1):
                pair = slot / f"round_{group:02d}"
                cells = {name: measure(pair / name, host, family, name, plan, apis) for name in order}
                refs = {name: pin(pair / name / "CELL.json") for name in order}
                result = {"group": group, "order": order, "cells": refs, "errors": []}
                try:
                    result["scene"] = pair_check(cells, case, plan)
                    result["cold"] = paired(cells, "cold")
                    result["warm"] = paired(cells, "warm")
                    result["workflow_ns"] = {arm: cells[arm]["workflow_ns"] for arm in order}
                except BaseException:
                    result["errors"].append(traceback.format_exc())
                result["valid"] = not result["errors"]
                result["receipt"] = dump(pair / "PAIR.json", result)
                rec["groups"].append(result)
                require(result["valid"], "first_invalid_pair_retained")
            after = copy_snapshot(host, slot, "AFTER", case, apis)
            equal({k: v for k, v in before.items() if k != "resident"},
                  {k: v for k, v in after.items() if k != "resident"}, "no_edit_in_main")
            rec.update(before=pin(slot / "BEFORE.json"), after=pin(slot / "AFTER.json"))
        except BaseException:
            rec["errors"].append(traceback.format_exc())
        finally:
            if host is not None:
                try:
                    host_close(host, rec)
                except BaseException:
                    rec["errors"].append(traceback.format_exc())
        rec.update(ended_ns=NOW(), valid=not rec["errors"] and len(rec["groups"]) == 4)
        if rec["valid"]:
            rec["paired"] = {
                label: {"median_saved_fraction": median(g[label]["saved_fraction"] for g in rec["groups"]),
                        "B_faster": sum(g[label]["B_faster"] for g in rec["groups"])}
                for label in ("cold", "warm")}
        all_families[family] = {**rec, "receipt": dump(slot / "ASSET.json", rec)}
    g508 = all_families["G508"].get("paired", {}).get("cold", {})
    passed = all(f["valid"] for f in all_families.values())
    gate = passed and g508["B_faster"] >= 3 and g508["median_saved_fraction"] >= .20
    result = {"status": "pass" if passed else "failed", "g508_technical_timing_signal": gate,
              "controls_required_before_Pro": True, "plan": pin(PLAN), "families": all_families}
    print(dump(folder / "RESULTS.json", result), flush=True)


def entry():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="action", required=True)
    prep = subs.add_parser("prepare")
    prep.add_argument("--candidate", type=Path, required=True)
    prep.add_argument("--model-spec", type=Path, required=True)
    for mode in ("run", "controls"):
        parser = subs.add_parser(mode)
        parser.add_argument("--window", type=Path, required=True)
        parser.add_argument("--generation", default="main_001" if mode == "run" else "controls_001")
    args = cli.parse_args()
    if args.action == "prepare":
        prepare(args.candidate, args.model_spec)
    elif args.action == "run":
        main(read(args.window), args.generation)
    else:
        from controls import controls
        controls(read(args.window), args.generation)


if __name__ == "__main__":
    entry()

