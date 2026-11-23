"""Actual MCP/Blender matrix for the five frozen 029 workloads."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import queue
import statistics
import subprocess
import sys
import threading
import time
import traceback


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
CYCLE = "M6-BVH-WITNESS-PROJECTION-029"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
CONTRACT = "ee04be7a1fddfcbeee98e95adefa3aef031be79e"
ARMS = ("A", "O", "D")
WARM = ("AOD", "ODA", "DAO", "ADO", "DOA", "OAD")
COLD = ("AOD", "ODA", "DAO")
TOOL = "human_eye_scene_observe"
TIMED_CASES = {
    "m3_development", "m3_peer", "m3_untuned",
    "assembly_holdout", "m4_independent_heavy",
}
LIGHTS = {"m3_untuned", "assembly_holdout"}
HEAVY = "m4_independent_heavy"
LINEAR = "m3_linear"
PYTHON_ENV = Path(sys.prefix) / "Lib" / "site-packages"


def load(name, source):
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prior = load("_frozen_027_wire_client", HERE.parent / "m6_bounded_surface_scan_027" / "driver.py")
task024 = load("_frozen_024_public_fields", HERE.parent / "m6_bvh_entry_qualification_024" / "entry.py")
artifact, read, save, counters = prior.artifact, prior.read, prior.fresh, prior.counters


def take():
    return time.perf_counter_ns()


class Client(prior.Client):
    def __init__(self, arm, folder, owned, diagnostic=False):
        self.folder = folder
        folder.mkdir(parents=True)
        self.arm, self.owned, self.diagnostic = arm, owned, diagnostic
        runtime = (PRIVATE / "runtime" / arm / "repo").resolve(strict=True)
        self.audit, self.config = folder / "AUDIT.jsonl", folder / "CONFIG.json"
        save(self.config, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
              "project_root": str(runtime), "state_file": str(folder / "STATE.json"),
              "audit_file": str(self.audit), "request_budget_s": 30.,
              "blender": {"host": owned.host, "port": owned.port, "timeout_s": 30.}})
        self.seq, self.wire, self.responses = 0, [], queue.Queue()
        args = [str(Path(sys._base_executable).resolve()), "-I", "-B", "-X", "utf8",
                str(HERE / "runtime_entry.py"), str(runtime), str(self.config),
                "--dependencies", str(PYTHON_ENV), "--proof-dir", str(folder)]
        if diagnostic:
            args.append("--profile")
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("HUMAN_EYE_", "PYTHON"))}
        env.update({name: "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                                          "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")})
        self.stderr = (folder / "STDIO.stderr").open("xb")
        self.started = take()
        self.worker = subprocess.Popen(args, cwd=runtime, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=self.stderr, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()

    def open(self):
        request = {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": CYCLE, "version": "1"}}
        wire, clock = self.call("initialize", request)
        ident = wire["result"]["_meta"]["human_eye"]
        actual = read(self.folder / "LOADED.json")
        assert ident["production_mode"] and actual["pid"] == self.worker.pid
        assert ident["source_sha256"] == actual["identity"]["source_sha256"] and actual["arm"] == self.arm
        assert actual["request_instrumentation"] == self.diagnostic and not actual["host_substitution"]
        self.identity = ident["source_sha256"]
        self.call("notifications/initialized", notify=True)
        response, listed = self.call("tools/list")
        assert TOOL in {tool["name"] for tool in response["result"]["tools"]}
        save(self.folder / "STARTUP.json", {"pid": self.worker.pid, "initialize": clock, "tools": listed,
                                            "identity": ident, "port": self.owned.port})

    def query(self, query):
        before = counters(self.owned.pid)
        row = self.observe({"name": TOOL, "arguments": {"session_id": "029", "include_image": False,
                                                       "query": query}})
        closed = take()
        row["timing"].update(body_decoded_ns=closed, complete_ns=closed - row["timing"]["started_ns"],
                             product_to_complete_ns=closed - self.started)
        row.update(host_before=before, host_after=counters(self.owned.pid))
        save(self.folder / (row["timing"]["id"] + ".OBSERVE.json"), row)
        return row

    def finished(self):
        mark = take()
        before = counters(self.worker.pid)
        result = self.close()
        after = counters(self.worker.pid)
        wire = read(self.folder / "CLOSE.json")
        loaded = read(self.folder / "MODULES.json")
        closed = read(self.folder / "EXIT.json")
        assert result == 0 and wire["method"] == "eof" and closed["returncode"] == 0
        assert loaded["pid"] == closed["pid"] == self.worker.pid
        assert closed["returned_from_original_production_main"] and loaded["source_inventory_unchanged"]
        return {"status": "pass", "cpu_rss": after if "cpu_s" in after else before,
                "close_wall_ns": take() - mark, "wire_close": wire,
                "lazy_modules": len(loaded["lazy_modules"])}


def json_bits(obj):
    if type(obj) is float:
        return {"binary64": obj.hex()}
    if type(obj) is list:
        return [json_bits(x) for x in obj]
    if type(obj) is dict:
        return {key: json_bits(x) for key, x in obj.items()}
    return obj


def signature(fact):
    clean = deepcopy(fact)
    witness = (clean.get("value") or {}).get("nearest_witness") or {}
    triangles = witness.get("source_triangles") or {}
    triangles.pop("document_epoch", None)
    triangles.pop("capture_state", None)
    for end in ("a", "b"):
        if isinstance(triangles.get(end), dict):
            triangles[end].pop("instance_id", None)
    data = json.dumps(json_bits(clean), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def projection_work(work):
    return {k: v for k, v in work.items() if k.startswith("witness_projection_")}


def extract_work(event):
    value = event.get("task_work", {})
    return task024.surface_work({"latest_observe_work": value, "trace": [], "kernel": []}) or {}, value


def check_case(peer, case, oracle, *, repeat=False):
    start = take()
    row = peer.query(case["query"])
    assert not row["tool_error"] and not row["rpc_error"], row["result"]
    body = row["result"]
    fact = task024.fact_from(body)
    assert isinstance(fact, dict) and fact["status"] == "measured", body
    assert body["execution_authority"] is False
    binding = body["binding"]
    assert binding["runtime_source_sha256"] == peer.identity
    assert [obj["name"] for obj in binding["objects"]] == case["pair"]
    assert binding["source"] == "blender" and binding["capture_scope"] == "selected_objects"
    assert binding["selected_count"] == 2
    trace_id = body["trace_id"]
    audit = [event for event in prior.helpers.events(peer.audit) if event.get("trace_id") == trace_id]
    observation, = [event for event in audit if event.get("event") == "observe"]
    work, all_work = extract_work(observation)
    counted = work.get("narrow_phase_pairs", 0)
    anchor = oracle[case["id"]]
    assert fact["value"]["distance_m"].hex() == anchor["correctly_rounded_distance_m"].hex(), (case["id"], fact, anchor)
    if repeat:
        assert all_work.get("result_cache_hit") is True and counted == 0, (case["id"], all_work)
    else:
        assert not all_work.get("result_cache_hit") and counted > 0, (case["id"], all_work)
        if case["id"] in TIMED_CASES:
            assert work.get("node_pair_visits", 0) > 0, (case["id"], work)
        if peer.arm == "D":
            if case["id"] in LIGHTS | {LINEAR}:
                props = {key: val for key, val in projection_work(work).items()
                         if key != "witness_projection_completed_exact"}
                assert not any(bool(v) for v in props.values()), (case["id"], work)
            else:
                assert work.get("witness_projection_tests", 0) > 0, (case["id"], work)
    return {"case": case["id"], "arm": peer.arm, "repeat_control": repeat, "status": "pass",
            "fact_signature": signature(fact), "body": body, "wire_timing": row["timing"],
            "host_before": row["host_before"], "host_after": row["host_after"],
            "narrow_and_projection_work": work, "work": all_work, "trace_id": trace_id,
            "product_folder": str(peer.folder), "check_wall_ns": take() - row["timing"]["body_decoded_ns"],
            "extra_dispatch_before_clock_ns": row["timing"]["started_ns"] - start}


def finish_rows(owned, rows):
    import native

    index = {row["sequence"]: row for row in read(owned.workspace / "WIRE" / "INDEX.json")}
    events = native.events(owned.workspace / "WORKER_EVENTS.jsonl")
    used = set()
    for row in rows:
        timing = row["wire_timing"]
        host_event, = [event for event in events if timing["started_ns"] <= event.get("started_ns", -1)
                                                            <= timing["body_decoded_ns"]]
        serial = host_event["sequence"]
        assert serial not in used and index[serial]["response_sendall_completed"]
        used.add(serial)
        wire_dir = owned.workspace / "WIRE" / str(serial).zfill(3)
        tx, rx = [wire_dir / (name + ".bin") for name in ("REQUEST", "RESPONSE")]
        assert tx.stat().st_size == index[serial]["request_bytes"] and rx.stat().st_size == index[serial]["response_attempted_bytes"]
        assert b"capture_task" in tx.read_bytes() and b"blender" in rx.read_bytes()
        assert not host_event.get("changed_or_new_PNG_files", [])
        row.update(native_event=host_event, host_wire=index[serial], host_request=artifact(tx), host_response=artifact(rx))
        product = Path(row["product_folder"])
        records = prior.helpers.events(product / "AUDIT.jsonl")
        trace, = [event["trace"] for event in records if event.get("event") == "request_trace"
                  and event.get("trace_id") == row["trace_id"]]
        row["product_spans"] = trace["spans"]
        row["raw_tx"] = artifact(product / (timing["id"] + ".TX.bin"))
        row["raw_rx"] = artifact(product / (timing["id"] + ".RX.bin"))
        if (product / "PROFILE.json").exists():
            row["separate_profile"] = read(product / "PROFILE.json")["spans"][timing["id"]]


def try_run(slot, errors, phase, action):
    try:
        return action()
    except Exception:
        errors.append({"phase": phase, "slot": str(slot), "traceback": traceback.format_exc()})
        return None


def maybe_measure(peer, case, oracle, errors, *, repeat=False):
    return try_run(peer.folder, errors, case["id"], lambda: check_case(peer, case, oracle, repeat=repeat))


def compare(triple, known=None):
    if not all(row is not None for row in triple.values()) or set(triple) != set(ARMS):
        return False
    signs = {row["fact_signature"] for row in triple.values()}
    return len(signs) == 1 and (known is None or known in signs)


def real_snapshot(owned, folder, scene):
    import inputs

    source = owned.snapshot(folder)
    observed = {row["name"]: row for row in source["objects"]}
    original = {row["name"]: row for row in inputs.scene_objects(scene)}
    assert set(original) == set(observed)
    checks = {}
    for name, row in original.items():
        match = observed[name]
        for key in ("object_id", "vertices_local", "matrix_world", "triangles"):
            assert json_bits(match[key]) == json_bits(row[key]), (scene["id"], name, key)
        checks[name] = {"faces": len(row["triangles"]), "object_id": row["object_id"]}
    check = {"status": "pass", "objects": checks, "pid": owned.pid, "blend": scene["blend"]}
    save(folder / "REOPEN_BINDING.json", check)
    return check


def grouped(folder, scene, cases, support, window, mode, oracle, frozen):
    import native

    folder.mkdir(parents=True)
    begun, errors, rows, closes = take(), [], [], []
    owned = try_run(folder, errors, "Blender start", lambda: native.Owned(folder / "native", scene["blend"], support, window))
    native_close = None
    if owned is not None:
        try:
            proof = try_run(folder, errors, "Blender source snapshot", lambda: real_snapshot(owned, folder, scene))
            orders = WARM if mode == "warm" else ("AOD",)
            for wave, order in enumerate(orders, 1) if proof is not None else ():
                peers = {}
                try:
                    for arm in order:
                        client = Client(arm, folder / f"wave_{wave:02d}_{arm}", owned, mode == "diagnostic")
                        peers[arm] = client
                        client.open()
                        primer = client.query({"mode": "directory"})
                        assert not primer["tool_error"] and primer["result"]["status"] == "complete"
                        assert primer["result"]["execution_authority"] is False
                    for case in cases:
                        variants = {arm: maybe_measure(peers[arm], case, oracle, errors) for arm in order}
                        for row in variants.values():
                            if row:
                                row.update(wave=wave, order=order)
                                rows.append(row)
                        if not compare(variants, (frozen or {}).get(case["id"])):
                            errors.append({"phase": "same-case publication", "case": case["id"], "wave": wave})
                    if mode in ("preflight", "warm") and wave == 1:
                        case = cases[-1]
                        variants = {arm: maybe_measure(peers[arm], case, oracle, errors, repeat=True) for arm in order}
                        for row in variants.values():
                            if row:
                                row.update(wave=wave, order=order)
                                rows.append(row)
                        if not compare(variants, (frozen or {}).get(case["id"])):
                            errors.append({"phase": "natural cache control", "case": case["id"]})
                except Exception:
                    errors.append({"phase": "group setup", "wave": wave, "traceback": traceback.format_exc()})
                finally:
                    for arm, peer in peers.items():
                        record = try_run(peer.folder, errors, "product close", peer.finished)
                        if record:
                            closes.append({"arm": arm, "wave": wave, **record})
                print(scene["id"], mode, wave, "checks", len(rows), flush=True)
        finally:
            native_close = try_run(folder, errors, "owned Blender close", owned.close)
            if native_close is not None:
                try_run(folder, errors, "real wire and trace correlation", lambda: finish_rows(owned, rows))
    expected = (len(cases) * 3 * (len(WARM) if mode == "warm" else 1)
                 + (3 if mode in ("preflight", "warm") else 0))
    result = {"status": "pass" if not errors and len(rows) == expected else "fail", "mode": mode,
              "scene": scene["id"], "rows": rows, "errors": errors, "expected_rows": expected,
              "product_closes": closes, "native_close": native_close, "stage_wall_ns": take() - begun}
    save(folder / "SCENE.json", result)
    return result


def cold_slot(folder, scene, case, arm, support, window, oracle, frozen):
    import native

    started, errors = take(), []
    folder.mkdir(parents=True)
    owned = try_run(folder, errors, "Blender start", lambda: native.Owned(folder / "native", scene["blend"], support, window))
    peer, measured, product_close, native_close, snap = None, None, None, None, None
    if owned:
        try:
            peer = Client(arm, folder / "product", owned)
            peer.open()
            measured = maybe_measure(peer, case, oracle, errors)
            if measured:
                measured["cold_to_complete_ns"] = measured["wire_timing"]["body_decoded_ns"] - started
                if frozen is not None and measured["fact_signature"] != frozen[case["id"]]:
                    errors.append({"phase": "cold result differs from frozen publication", "case": case["id"]})
            snap = try_run(folder, errors, "independent cold Blender readback", lambda: real_snapshot(owned, folder, scene))
        except Exception:
            errors.append({"phase": "cold setup", "traceback": traceback.format_exc()})
        finally:
            if peer is not None:
                product_close = try_run(folder, errors, "product close", peer.finished)
            native_close = try_run(folder, errors, "owned Blender close", owned.close)
    closure = take()
    if measured is not None and native_close is not None:
        try_run(folder, errors, "real cold wire and trace correlation", lambda: finish_rows(owned, [measured]))
    result = {"arm": arm, "case": case["id"], "status": "pass" if not errors and measured is not None else "fail",
              "row": measured, "errors": errors, "cold_lifecycle_ns": closure - started,
              "snapshot": snap, "Blender_start": owned.start_proof if owned else None,
              "Blender_close": native_close, "product_close": product_close}
    save(folder / "SLOT.json", result)
    return result


def median_gain(pairs, key):
    ratios = [1 - pair["D"][key] / pair["baseline"][key] for pair in pairs]
    return {"paired_median_gain": statistics.median(ratios), "faster": sum(gain > 0 for gain in ratios),
            "gains": ratios} if ratios else None


def summarize(rows):
    by_case = {}
    for case in sorted(TIMED_CASES):
        waves = {}
        for row in rows:
            if row["case"] != case or row["repeat_control"]:
                continue
            waves.setdefault(row["wave"], {})[row["arm"]] = row["wire_timing"]
        matched = [arms for _, arms in sorted(waves.items()) if set(arms) == set(ARMS)]
        exact = {arm: statistics.median(row[arm]["complete_ns"] for row in matched)
                 for arm in ARMS} if matched else {}
        # Select the better valid corresponding control by its six observed warm medians.
        reference = min(("A", "O"), key=lambda arm: exact[arm]) if exact else None
        compare_to = {"A", "O"} if matched else set()
        by_case[case] = {"matched_waves": len(matched), "each_median_ns": exact, "faster_control": reference,
                        "D_vs": {arm: median_gain([{"D": row["D"], "baseline": row[arm]} for row in matched],
                                                  "complete_ns") for arm in sorted(compare_to)}}
    item = by_case[HEAVY]
    value = item["D_vs"].get(item["faster_control"])
    lights_ok = all(by_case[case]["matched_waves"] == 6
                    and by_case[case]["D_vs"]["A"]["paired_median_gain"] >= -0.05 for case in LIGHTS)
    qualifies = bool(item["matched_waves"] == 6 and value["paired_median_gain"] >= 0.10
                     and value["faster"] >= 5 and lights_ok)
    return {"workloads": by_case, "lights_no_median_regression_over_5pct": lights_ok,
            "performance_threshold": qualifies}


def main():
    sys.path.insert(0, str(HERE))
    import inputs
    import native

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "warm", "cold", "diagnostic"))
    parser.add_argument("tag")
    parser.add_argument("--window", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--oracle", required=True, type=Path)
    parser.add_argument("--controls", required=True, type=Path)
    parser.add_argument("--archive-check", required=True, type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    assert args.tag and all(c.isalnum() or c in "_-" for c in args.tag)
    window = read(args.window)
    assert window["status"] == "available" and window["cycle_id"] == CYCLE
    controls = read(args.controls)
    assert controls["status"].lower() in ("pass", "passed")
    assert read(args.archive_check)["status"] == "pass"
    source = inputs.load(args.input)
    answer = read(args.oracle)
    assert answer["status"].lower() in ("pass", "passed")
    oracle = {}
    for ref in answer["cases"]:
        assert artifact(ref["path"]) == ref
        piece = read(ref["path"])
        oracle[piece["case"]] = piece["oracle"]
    by_id = {scene["id"]: scene for scene in source["scenes"]}
    select = TIMED_CASES | ({LINEAR} if args.mode == "preflight" else set())
    aligned = [(scene, [case for case in source["cases"] if case["id"] in select and case["scene_id"] == scene["id"]])
               for scene in by_id.values()]
    aligned = [(scene, cases) for scene, cases in aligned if cases]
    assert {case["id"] for _, cases in aligned for case in cases} == select
    out = PRIVATE / "runs" / args.tag
    out.mkdir(parents=True)
    manifest = {"cycle_id": CYCLE, "contract": CONTRACT, "baseline": BASE,
                "mode": args.mode, "window": artifact(args.window), "frozen_input": artifact(args.input),
                "oracle": artifact(args.oracle), "controls": artifact(args.controls), "archive_check": artifact(args.archive_check),
                "entry": {name: artifact(HERE / name) for name in ("driver.py", "native.py", "runtime_entry.py")},
                "builds": {arm: artifact(PRIVATE / "runtime" / arm / "BUILD.json") for arm in ARMS},
                "support": native.prepare(), "orders": {"warm": list(WARM), "cold": list(COLD)}, "original_budget_s": 30,
                "scope": "real owned Blender + original production stdio only"}
    save(out / "RUN.json", manifest)
    if args.mode != "preflight":
        gate = read(args.preflight)
        assert gate["status"] == "pass"
        for key in ("frozen_input", "oracle", "controls", "archive_check", "entry", "builds", "support", "orders"):
            assert gate["manifest"][key] == manifest[key], key
        frozen = gate["fact_signatures"]
    else:
        frozen = None
    started = take()
    if args.mode == "cold":
        cold = []
        for wave, order in enumerate(COLD, 1):
            for scene, cases in aligned:
                for case in cases:
                    triple = {}
                    for arm in order:
                        folder = out / f"wave_{wave:02d}" / case["id"] / arm
                        slot = cold_slot(folder, scene, case, arm, manifest["support"], window, oracle, frozen)
                        triple[arm] = {"status": slot["status"], "phase_report": artifact(folder / "SLOT.json"),
                                       "cold_lifecycle_ns": slot["cold_lifecycle_ns"],
                                       "cold_to_complete_ns": (slot["row"] or {}).get("cold_to_complete_ns")}
                    cold.append({"wave": wave, "order": order, "case": case["id"], "arms": triple})
            print("cold matrix", wave, "of 3", flush=True)
        report = {"status": "pass" if all(v["status"] == "pass" for w in cold for v in w["arms"].values()) else "fail",
                  "cold": cold, "slots": sum(len(w["arms"]) for w in cold)}
    else:
        groups = [grouped(out / scene["id"], scene, cases, manifest["support"], window,
                          args.mode, oracle, frozen) for scene, cases in aligned]
        rows = [row for group in groups for row in group["rows"]]
        success = all(group["status"] == "pass" for group in groups)
        report = {"status": "pass" if success else "fail", "rows": len(rows),
                  "scenes": {group["scene"]: artifact(out / group["scene"] / "SCENE.json") for group in groups}}
        if args.mode == "preflight":
            report["fact_signatures"] = {row["case"]: row["fact_signature"] for row in rows if row["arm"] == "A"}
        if args.mode == "warm":
            report.update(summarize(rows))
    report.update(manifest=manifest, total_stage_wall_ns=take() - started)
    save(out / "RESULTS.json", report)
    return int(report["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
