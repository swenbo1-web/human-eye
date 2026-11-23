"""Run the fixed live Blender and production stdio qualification."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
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
PRIOR = HERE.parent / "m6_bounded_surface_scan_027"
CYCLE = "M6-BOUNDED-SURFACE-SCAN-LIVE-028"
SOURCE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
CONTRACT = "60e898b764a14a922ca00ec7c245b9d309fa2842"
ORDERS = ("AB", "BA", "AB", "BA", "AB", "BA")
TOOL = "human_eye_scene_observe"
BUDGET_S = 30.0
HOST_PIN = "1f3279d0f031f4786f7bdf9b5fd112fdb9c3fdaf9e5378601ce4a48a20c46fa2"
RUNTIME_SHAS = {
    "A": "4a51c48524b66895819b69a30d2bd8eb020ce840028f0612f8d6e887c0423f09",
    "B": "7205af6fab5eb64408f8610b35f23e64d61fb7728bfa311ad90a283e53146310",
}
ARCHIVE_PIN = "98027ae8d57271311467f5b5af36ce4b13219775a941fae7e62eee0d7c38f583"
PATCH_PIN = "84b85546968b3b88617cfcb0658422c9ce6bc120fd623a391f661218b43fae21"
MEASURE = (("BASE", "BASE", "brief"), ("REPEAT", "REPEAT", "brief"), ("EDIT", "EDIT", "brief"))
PREFLIGHT = (*MEASURE[:2], ("BASE_FULL", "BASE", "full"), MEASURE[2], ("EDIT_FULL", "EDIT", "full"))
PREVIOUS_LOCAL_ARCHIVE = PRIOR / "private" / "inputs" / "INPUTS.json"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    item = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(item)
    return item


prior = load_module("_frozen_027_client", PRIOR / "driver.py")
helpers = prior.helpers
artifact, fresh, read, counters = prior.artifact, prior.fresh, prior.read, prior.counters


def elapsed(mark):
    return time.perf_counter_ns() - mark


def now():
    return datetime.now(timezone.utc).isoformat()


def product_request(detail):
    # Same business arguments as the original frozen 24-object scan.
    return prior.request(detail)


class LiveClient(prior.Client):
    """The ordinary production launcher and original wire reader, on the owned host."""
    def __init__(self, arm, folder, native, build):
        self.folder = folder
        folder.mkdir(parents=True)
        runtime = (PRIVATE / "runtime" / arm / "repo").resolve(strict=True)
        self.audit = folder / "AUDIT.jsonl"
        self.config = folder / "CONFIG.json"
        self.owned_port = native.port
        fresh(self.config, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                            "project_root": str(runtime), "state_file": str(folder / "STATE.json"),
                            "audit_file": str(self.audit), "request_budget_s": BUDGET_S,
                            "blender": {"host": native.host, "port": native.port, "timeout_s": BUDGET_S}})
        self.stderr = (folder / "STDIO.stderr").open("xb")
        deps = Path(sys.prefix) / "Lib" / "site-packages"
        args = [str(Path(sys._base_executable).resolve(strict=True)), "-I", "-B", "-X", "utf8",
                str(HERE / "runtime_entry.py"), str(runtime), str(self.config),
                "--dependencies", str(deps), "--proof-dir", str(folder)]
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("HUMAN_EYE_", "PYTHON"))}
        env.update({key: "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                                         "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")})
        self.seq, self.wire = 0, []
        self.responses = queue.Queue()
        self.started = time.perf_counter_ns()
        self.worker = subprocess.Popen(args, cwd=runtime, env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=self.stderr,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()
        self.build = build

    def open(self):
        reply, init = self.call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                         "clientInfo": {"name": CYCLE, "version": "1"}})
        identity = reply["result"]["_meta"]["human_eye"]
        assert identity["production_mode"] is True
        expected = self.build["runtime_source_sha256"]
        assert identity["source_sha256"] == expected, (identity["source_sha256"], expected)
        loaded = read(self.folder / "LOADED.json")
        assert loaded["pid"] == self.worker.pid and loaded["identity"]["source_sha256"] == expected
        assert loaded["launch_mode"] == "source_checkout_original_production_stdio"
        assert not loaded["host_substitution"] and not loaded["request_instrumentation"]
        self.call("notifications/initialized", notify=True)
        catalog, listing = self.call("tools/list")
        assert TOOL in {row["name"] for row in catalog["result"]["tools"]}
        ping, ping_cost = self.call("ping")
        assert ping["result"] == {}
        proof = {"identity": identity, "pid": self.worker.pid, "port": self.owned_port,
                 "initialize": init, "tools": listing, "ping": ping_cost}
        fresh(self.folder / "STARTUP.json", proof)
        return proof

    def business(self, label, detail, native_pid):
        before_host = counters(native_pid)
        row = self.observe(product_request(detail))
        done = time.perf_counter_ns()
        row["timing"].update(body_decoded_ns=done,
                             complete_request_ns=done - row["timing"]["started_ns"])
        row.update(label=label, detail=detail, host_before=before_host, host_after=counters(native_pid))
        fresh(self.folder / (label + "_RECEIPT.json"), row)
        return row


def runtime_build(arm):
    folder = PRIVATE / "runtime" / arm
    record = read(folder / "BUILD.json")
    assert record["arm"] == arm and record["baseline_commit"] == SOURCE, record
    return {**record, "runtime_source_sha256": RUNTIME_SHAS[arm]}


def trace_for(business, audit):
    value = business["result"]
    matching = [event for event in audit if event.get("trace_id") == value.get("trace_id")]
    observed, = [event for event in matching if event.get("event") == "observe"]
    trace, = [event["trace"] for event in matching if event.get("event") == "request_trace"]
    return observed["task_work"], trace


def verify_work(frame, label, arm, body, work, reconnect=False):
    expected_matches = 72 if frame == "EDIT" else 71
    expected_candidates = 114 if frame == "EDIT" else 112
    assert body["status"] == "complete" and body["execution_authority"] is False
    assert work["bound_pairs"] == 276 and work["candidate_pairs"] == expected_candidates
    assert body["coverage"]["measured_match"] == expected_matches
    assert not body["scope_issues"] and not body["unresolved"]
    assert work["measurement_cache_max_measurements"] == 256
    assert work["measurement_cache_after"]["max_bytes"] == 2 * 1024 * 1024
    warm = label in ("REPEAT", "BASE_FULL", "EDIT_FULL", "RECONNECT_REPEAT")
    expected_kernel = 0 if warm else 114 if reconnect else 112 if frame == "BASE" else 10
    assert work["kernel_calls"] == expected_kernel and bool(work["result_cache_hit"]) == warm
    diagnostics = work["dispositions"]
    proof_count = sum(record.get("negative_certificate") is True for record in diagnostics)
    assert proof_count == (expected_candidates - expected_matches if arm == "B" else 0)
    hits = list(work.get("pairs", {}).values())
    negative_hits = sum(bool(row.get("surface_negative_cache_hit")) for row in hits)
    if label == "EDIT":
        assert work["cache_hits"] == 104 and negative_hits == (39 if arm == "B" else 0)
        assert work["measurement_cache_after"]["measurement_entries"] == 122
    if reconnect and not warm:
        assert work["measurement_cache_before"]["measurement_entries"] == 0
        assert work["cache_hits"] == negative_hits == 0
    if warm:
        assert work["pair_calls"] == 0 and work["normalizations"] == 0


def verify_in_slot(row, frame, arm, snapshot, native, peer, archive, quality, reconnect=False):
    mark = time.perf_counter_ns()
    if row["tool_error"] or row["rpc_error"] is not None:
        raise RuntimeError((row["label"], row["result"]))
    body = row["result"]
    observed = [event for event in helpers.events(peer.audit)
                if event.get("event") == "observe" and event.get("trace_id") == body.get("trace_id")]
    event, = observed
    work = event["task_work"]
    verify_work(frame, row["label"], arm, body, work, reconnect)
    row["proof"] = quality.verify(archive, frame, body, work, row["detail"],
          snapshot=snapshot, expected_runtime_sha=peer.build["runtime_source_sha256"],
          expected_host_sha=HOST_PIN, expected_host_pid=native.ready["pid"])
    row["quality_ns"] = elapsed(mark)


def checked_wires(native, rows, quality):
    worker = helpers.events(native.workspace / "WORKER_EVENTS.jsonl")
    index = read(native.workspace / "WIRE" / "INDEX.json")
    by_seq = {record["sequence"]: record for record in index}
    assert len(by_seq) == len(index)
    business_sequences = set()
    for row in rows:
        start, end = (row["timing"][key] for key in ("started_ns", "body_decoded_ns"))
        matched = [evt for evt in worker if isinstance(evt.get("started_ns"), int)
                   and start <= evt["started_ns"] <= end]
        event, = matched
        sequence = event["sequence"]
        assert sequence not in business_sequences
        business_sequences.add(sequence)
        wire = by_seq[sequence]
        record_dir = native.workspace / "WIRE" / f"{sequence:03d}"
        tx, rx = (record_dir / name for name in ("REQUEST.bin", "RESPONSE.bin"))
        assert wire["response_sendall_completed"] is True
        assert b"capture_surface_scan" in tx.read_bytes()
        assert b"single-read-surface-scan-v1" in rx.read_bytes()
        assert tx.stat().st_size == wire["request_bytes"]
        assert rx.stat().st_size == wire["response_attempted_bytes"]
        assert not event.get("changed_or_new_PNG_files", [])
        captured = quality.acquisition_binding(rx)
        public = row["result"]["binding"]
        assert all(captured[key] == public[key] for key in ("directory_sha256", "host_source_sha256"))
        full = captured["host_identity"]
        source = row["proof"]["native_source"]
        assert full["document_epoch"] == public["document_epoch"]
        assert set(full["object_instances"]) == set(source["id_to_name"])
        for entry in source["objects"].values():
            if entry["instance_id"] is not None:
                assert full["object_instances"][entry["object_id"]] == entry["instance_id"]
        row["proof"]["actual_socket_binding_checked"] = True
        row.update(host_event=event, socket_wire=wire, socket_tx=artifact(tx), socket_rx=artifact(rx))
    return {"worker_events": worker, "host_RPC_count": len(index),
            "business_RPC_count": len(business_sequences),
            "QA_and_closure_RPC": [record for record in index if record["sequence"] not in business_sequences]}


def close_product(peer):
    mark = time.perf_counter_ns()
    sampled = counters(peer.worker.pid)
    exit_code = peer.close()
    result = read(peer.folder / "CLOSE.json")
    finished = read(peer.folder / "EXIT.json")
    modules = read(peer.folder / "MODULES.json")
    assert finished["pid"] == modules["pid"] == peer.worker.pid
    assert finished["returned_from_original_production_main"] and finished["source_inventory_unchanged"]
    assert modules["source_inventory_unchanged"] and modules["lazy_modules"]
    paths = {row["relative_path"] for row in modules["compiler_inputs"]}
    assert {"human_eye_plugin/" + name + ".py" for name in ("surface_scan", "surface_proximity", "scene_cache", "task_query")} <= paths
    return {**result, "elapsed_ns": elapsed(mark), "process_sample_before_close": sampled,
            "lazy_loaded_modules": len(modules["lazy_modules"]), "executed_source_files": len(paths),
            "process_sample_after_close": counters(peer.worker.pid), "returncode": exit_code}


def run_slot(arm, folder, archive, window, *, preflight):
    import live_host
    import quality

    started = time.perf_counter_ns()
    deadline = started + 590 * 10**9
    stages, rows, errors = {}, [], []
    native, peer = None, None
    folder.mkdir(parents=True)
    result = {"origin": "owned_Blender_real_socket_and_normal_production_stdio", "arm": arm,
              "pid": os.getpid(), "started_utc": now(), "started_ns": started, "deadline_ns": deadline,
              "stages_ns": stages, "responses": rows, "errors": errors, "preflight": preflight,
              "expected_responses": 7 if preflight else 3, "automatic_edit_retries": 0,
              "product_closes": [], "native_close": None}
    auditable = []

    def stage(name, action):
        begin = time.perf_counter_ns()
        try:
            assert begin < deadline, name
            return action()
        finally:
            stages[name] = elapsed(begin)

    def read_case(label, frame, detail, snapshot, reconnect=False):
        row = peer.business(label, detail, native.ready["pid"])
        rows.append(row)
        auditable.append((peer, row))
        verify_in_slot(row, frame, arm, snapshot, native, peer, archive, quality, reconnect)
        return row

    def advance():
        try:
            return native.qa_advance(timeout_s=BUDGET_S)
        except Exception:
            # The original helper leaves a durable attempt marker. Read state once.
            fresh(folder / "AMBIGUOUS_EDIT_STATUS.json", native.status())
            try:
                exporter = PRIVATE / "source" / "export_snapshot.py"
                receipt = native.run(exporter.read_text(encoding="utf8"))
                fresh(folder / "AMBIGUOUS_EDIT_READBACK.json", receipt)
                state = json.loads(receipt["response"]["result"]["result"])
                try:
                    outcome = quality.bind_snapshot(state, "EDIT", archive)
                except AssertionError:
                    outcome = quality.bind_snapshot(state, "BASE", archive)
                fresh(folder / "AMBIGUOUS_EDIT_CLASSIFIED.json", outcome)
            except Exception as readback:
                errors.append({"stage": "edit_readback", "error": repr(readback)})
            raise

    try:
        pin = runtime_build(arm)
        native = stage("owned_blender_restore_start", lambda: live_host.LiveHost.start(
            workspace=folder / "native", deadline_ns=deadline, exclusive_window=window["token"]))
        assert native.host == "127.0.0.1" and native.process.pid == native.ready["pid"]
        result["native_pid"] = native.ready["pid"]
        result["native_port"] = native.port

        def start_product(name):
            created = LiveClient(arm, folder / name, native, pin)
            return created

        peer = stage("product_spawn", lambda: start_product("product"))
        result["startup"] = stage("product_identity_and_metadata", peer.open)
        assert not helpers.events(native.workspace / "WORKER_EVENTS.jsonl"), "metadata unexpectedly used Blender"
        before = stage("base_QA_own_snapshot", lambda: native.snapshot("BASE", output=folder))
        stage("base_QA_bind", lambda: quality.bind_snapshot(before, "BASE", archive))
        edited = None
        for label, frame, detail in PREFLIGHT if preflight else MEASURE:
            if label == "EDIT":
                edit = stage("registered_QA_edit", advance)
                fresh(folder / "POSE_ADVANCE.json", edit)
                edited = stage("edit_QA_own_snapshot", lambda: native.snapshot("EDIT", output=folder))
                result["lifecycle_geometry"] = stage("edit_QA_bind", lambda: quality.bind_lifecycle(before, edited, archive))
            read_case(label, frame, detail, edited if frame == "EDIT" else before)

        if preflight:
            # Fresh product/cache and a real second connection against the current edited document.
            result["product_closes"].append(stage("initial_product_shutdown", lambda: close_product(peer)))
            assert result["product_closes"][-1]["returncode"] == 0
            peer = None
            peer = stage("reconnect_fresh_product_spawn", lambda: start_product("reconnect"))
            result["reconnect_startup"] = stage("reconnect_identity_and_metadata", peer.open)
            read_case("RECONNECT_COLD", "EDIT", "full", edited, reconnect=True)
            read_case("RECONNECT_REPEAT", "EDIT", "brief", edited, reconnect=True)
    except Exception:
        errors.append({"stage": "live_slot", "traceback": traceback.format_exc()})
    finally:
        if peer is not None:
            try:
                result["product_closes"].append(stage("product_shutdown", lambda: close_product(peer)))
            except Exception:
                errors.append({"stage": "product_shutdown", "traceback": traceback.format_exc()})
        if native is not None:
            try:
                result["blender_process_before_close"] = counters(native.ready["pid"])
                result["native_close"] = stage("owned_blender_shutdown", native.close)
                result["blender_process_after_close"] = counters(native.ready["pid"])
            except Exception:
                errors.append({"stage": "blender_shutdown", "traceback": traceback.format_exc()})

    result["closed_ns"] = time.perf_counter_ns()
    result["full_lifecycle_ns"] = result["closed_ns"] - started
    if rows:
        end = next((row for row in rows if row["label"] == "EDIT"), rows[-1])
        result["business_window_ns"] = end["timing"]["body_decoded_ns"] - rows[0]["timing"]["started_ns"]
    terminal_mark = time.perf_counter_ns()
    if native is not None and result["native_close"] is not None:
        try:
            assert native.process.poll() == 0
            closed = read(native.workspace / "HOST_CLOSE_PROOF.json")
            assert closed["passed"] is True
            worker_closed = closed["status"]["closed"]
            assert not worker_closed["poisoned"]
            assert worker_closed["qa_patch_applied"] is ("lifecycle_geometry" in result)
            assert worker_closed["final_geometry_fingerprint"] == worker_closed["accepted_geometry_fingerprint"]
            for row_peer, row in auditable:
                if not row["tool_error"]:
                    row["work"], row["trace"] = trace_for(row, helpers.events(row_peer.audit))
            complete_rows = [row for row in rows if not row["tool_error"] and "proof" in row]
            result["wire"] = checked_wires(native, complete_rows, quality)
            assert all(row["returncode"] == 0 and row["method"] == "eof" for row in result["product_closes"])
            assert len(result["product_closes"]) == (2 if preflight else 1)
            assert result["closed_ns"] < deadline
        except Exception:
            errors.append({"stage": "terminal_wire_and_shutdown_proof", "traceback": traceback.format_exc()})
    result["terminal_evidence_check_ns"] = elapsed(terminal_mark)
    result["status"] = "pass" if not errors and len(rows) == result["expected_responses"] else "fail"
    fresh(folder / "SLOT.json", result)
    print(f"{folder.name} {arm} {result['status']} {result['full_lifecycle_ns'] / 1e9:.3f}s", flush=True)
    return result


def costs(slot):
    return {"lifecycle": slot["full_lifecycle_ns"], "business": slot["business_window_ns"],
            **{row["label"]: row["timing"]["complete_request_ns"] for row in slot["responses"]}}


def review_matrix(rounds):
    timings = []
    for round_row in rounds:
        slots = round_row["arms"]
        record = {"round": round_row["round"], "order": round_row["order"],
                  "status": {arm: slot["status"] for arm, slot in slots.items()}}
        if all(slot["status"] == "pass" for slot in slots.values()):
            a, b = [costs(slots[arm]) for arm in "AB"]
            record.update(A_ns=a, B_ns=b, paired_gain={key: 1 - b[key] / a[key] for key in a})
        timings.append(record)
    qualified = [row for row in timings if "paired_gain" in row]
    stats = {}
    for key in qualified[0]["paired_gain"] if qualified else ():
        gains = [row["paired_gain"][key] for row in qualified]
        stats[key] = {"paired_median_gain": statistics.median(gains),
                      "faster": sum(gain > 0 for gain in gains),
                      "slower_over_5pct": sum(gain < -0.05 for gain in gains),
                      "arm_medians_ns": {arm: statistics.median(row[arm + "_ns"][key] for row in qualified)
                                         for arm in "AB"}}
    passes = (len(qualified) == 6 and stats["lifecycle"]["paired_median_gain"] >= 0.10
              and stats["lifecycle"]["faster"] >= 5
              and all(stats[frame]["paired_median_gain"] >= -0.05 for frame in ("REPEAT", "EDIT")))
    return {"waves": timings, "stats": stats, "comparable_pairs": len(qualified),
            "planned_pairs": 6, "qualifies_this_live_workload": passes}


def main():
    sys.path.insert(0, str(HERE))
    import quality
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "measure"))
    parser.add_argument("label")
    parser.add_argument("--window", type=Path, required=True)
    parser.add_argument("--archive", type=Path, default=PREVIOUS_LOCAL_ARCHIVE)
    parser.add_argument("--offline-controls", type=Path, required=True)
    parser.add_argument("--preflight", type=Path)
    opt = parser.parse_args()
    if not opt.label or not all(ch.isalnum() or ch in "-_" for ch in opt.label):
        raise ValueError("label must be a simple unused directory name")
    window = read(opt.window)
    assert window["cycle_id"] == CYCLE and window["status"] == "available"
    assert window["coordination"]["m4_formal_closed"] and not window["coordination"]["foreign_timed_native_pids"]
    assert read(opt.offline_controls)["status"] == "PASS"
    manifest = {"cycle_id": CYCLE, "contract_commit": CONTRACT, "baseline_source": SOURCE,
                "patch_sha256": PATCH_PIN, "started_utc": now(), "window": artifact(opt.window),
                "archive": artifact(opt.archive), "offline_controls": artifact(opt.offline_controls),
                "entry": {name: artifact(HERE / name) for name in
                          ("driver.py", "runtime_entry.py", "live_host.py", "quality.py")},
                "builds": {arm: artifact(PRIVATE / "runtime" / arm / "BUILD.json") for arm in "AB"},
                "orders": ORDERS, "action": opt.action, "main_detail": "brief",
                "clock_rule": "owned slot start including restoration to both child closes; actual edit and QA inside",
                "warm_rule": "paired median of REPEAT and EDIT separately, each >= -5 percent"}
    manifest["archive_preparation"] = quality.prepare_archive(opt.archive, ARCHIVE_PIN)
    out = PRIVATE / "runs" / opt.label
    out.mkdir(parents=True)
    fresh(out / "RUN.json", manifest)
    if opt.action == "measure":
        preflight = read(opt.preflight)
        assert preflight["status"] == "pass"
        for key in ("archive", "offline_controls", "entry", "builds"):
            assert preflight["manifest"][key] == manifest[key], key
        matrix = []
        for number, order in enumerate(ORDERS, 1):
            row = {"round": number, "order": order, "arms": {}}
            for arm in order:
                folder = out / f"wave_{number:02d}" / arm
                row["arms"][arm] = run_slot(arm, folder, opt.archive, window, preflight=False)
            matrix.append(row)
        report = {"manifest": manifest, **review_matrix(matrix), "preflight": artifact(opt.preflight),
                  "status": "pass" if all(slot["status"] == "pass" for row in matrix
                                          for slot in row["arms"].values()) else "fail"}
    else:
        arms = {arm: run_slot(arm, out / arm, opt.archive, window, preflight=True) for arm in "AB"}
        report = {"manifest": manifest, "slots": {arm: artifact(out / arm / "SLOT.json") for arm in "AB"},
                  "status": "pass" if all(slot["status"] == "pass" for slot in arms.values()) else "fail"}
    fresh(out / "RESULTS.json", report)
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
