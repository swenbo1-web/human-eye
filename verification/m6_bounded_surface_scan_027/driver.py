"""Gate and time the frozen three-frame scan through production MCP stdio."""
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
CYCLE = "M6-BOUNDED-SURFACE-SCAN-027"
RUNTIME_COMMIT = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
ARCHIVE_COMMIT = "6ab4e53409e539c71a377f48708f2f8725db6dde"
CONTRACT_COMMIT = "a699d28d57310105789d18c1af061a1adde30b09"
FRAMES = ("BASE", "REPEAT", "EDIT")
EXPECTED = {"BASE": (112, 71), "REPEAT": (112, 71), "EDIT": (114, 72)}
ORDERS = ("AB", "BA", "AB", "BA", "AB", "BA")
BUDGET_S = 30.0
TOOL = "human_eye_scene_observe"
HELPER_PATH = HERE.parent / "m6_bvh_entry_qualification_024" / "entry.py"
spec = importlib.util.spec_from_file_location("m6_024_transport_helpers", HELPER_PATH)
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)
artifact, counters, encode, fresh, read = (helpers.artifact, helpers.counters, helpers.encode,
                                         helpers.fresh, helpers.read)


class Client:
    def __init__(self, arm, folder, archive, archive_sha256, profile):
        self.folder = folder
        folder.mkdir(parents=True)
        runtime = (PRIVATE / "runtime" / arm / "repo").resolve(strict=True)
        self.audit = folder / "AUDIT.jsonl"
        config = folder / "CONFIG.json"
        fresh(config, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                       "project_root": str(runtime), "state_file": str(folder / "STATE.json"),
                       "audit_file": str(self.audit), "request_budget_s": BUDGET_S,
                       "blender": {"host": "127.0.0.1", "port": 9, "timeout_s": BUDGET_S}})
        self.config = config
        self.stderr = (folder / "STDIO.stderr").open("xb")
        dependencies = Path(sys.prefix) / "Lib" / "site-packages"
        executable = str(Path(sys._base_executable).resolve(strict=True))
        args = [executable, "-I", "-B", "-X", "utf8", str(HERE / "runtime_entry.py"),
                str(runtime), str(config), str(archive), str(dependencies), archive_sha256]
        if profile:
            args.append("--profile")
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("HUMAN_EYE_", "PYTHON"))}
        env.update({key: "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                                         "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")})
        self.responses = queue.Queue()
        self.seq = 0
        self.wire = []
        self.started = time.perf_counter_ns()
        self.worker = subprocess.Popen(args, cwd=runtime, env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=self.stderr,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()

    def receive(self):
        with self.worker.stdout:
            for line in self.worker.stdout:
                self.responses.put((time.perf_counter_ns(), line))
        self.responses.put((time.perf_counter_ns(), None))

    def call(self, method, params=None, *, notify=False):
        self.seq += 1
        key = f"{self.seq:03d}"
        req = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            req["params"] = params
        if not notify:
            req["id"] = key
        sent = encode(req) + b"\n"
        before = counters(self.worker.pid)
        started = time.perf_counter_ns()
        self.worker.stdin.write(sent)
        self.worker.stdin.flush()
        if notify:
            self.wire.append((key, sent, None))
            return None
        try:
            received, raw = self.responses.get(timeout=BUDGET_S + 15.0)
        except queue.Empty as exc:
            self.wire.append((key, sent, None))
            raise TimeoutError("production stdio did not return a complete reply") from exc
        if raw is None:
            self.wire.append((key, sent, None))
            raise RuntimeError("production stdio closed before reply")
        self.wire.append((key, sent, raw))
        wire = json.loads(raw)
        done = time.perf_counter_ns()
        after = counters(self.worker.pid)
        if wire.get("id") != key:
            raise ValueError("production stdio reply ID mismatch")
        return wire, {
            "id": key, "wire_wait_ns": received - started, "client_decode_ns": done - received,
            "client_full_ns": done - started, "process_to_receipt_ns": done - self.started,
            "started_ns": started, "closed_ns": done, "tx_bytes": len(sent), "rx_bytes": len(raw),
            "before": before, "after": after,
            "process_cpu_delta_s": after["cpu_s"] - before["cpu_s"]
                if "cpu_s" in before and "cpu_s" in after else None,
        }

    def initialize(self):
        wire, timing = self.call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                  "clientInfo": {"name": CYCLE, "version": "1"}})
        ident = wire["result"]["_meta"]["human_eye"]
        loaded = read(self.config.with_name("LOADED.json"))
        if loaded["pid"] != self.worker.pid or ident["source_sha256"] != loaded["identity"]["source_sha256"]:
            raise RuntimeError("stdio did not bind the isolated runtime process")
        self.call("notifications/initialized", notify=True)
        result, tools = self.call("tools/list")
        if TOOL not in {tool["name"] for tool in result["result"]["tools"]}:
            raise RuntimeError("production observe tool missing")
        fresh(self.folder / "STARTUP.json", {"identity": ident, "initialize": timing, "tools": tools})

    def observe(self, params):
        wire, timing = self.call("tools/call", params)
        result = wire.get("result", {})
        body = result.get("structuredContent")
        if body is None and result.get("content"):
            text = result["content"][0].get("text")
            if text is not None:
                try:
                    body = json.loads(text)
                except ValueError:
                    body = text
        return {"result": body, "tool_error": bool(result.get("isError") or "error" in wire),
                "rpc_error": wire.get("error"), "timing": timing}

    def close(self):
        start = time.perf_counter_ns()
        shutdown = "eof"
        try:
            self.worker.stdin.close()
        except (BrokenPipeError, OSError):
            shutdown = "already_closed"
        try:
            code = self.worker.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.worker.terminate()
            code = self.worker.wait(timeout=10)
            shutdown = "terminated_after_eof_timeout"
        self.reader.join(timeout=2)
        self.stderr.close()
        for key, sent, received in self.wire:
            (self.folder / (key + ".TX.bin")).write_bytes(sent)
            if received is not None:
                (self.folder / (key + ".RX.bin")).write_bytes(received)
        fresh(self.folder / "CLOSE.json", {"pid": self.worker.pid, "exit_code": code,
                                         "method": shutdown, "wall_ns": time.perf_counter_ns() - start})
        return code


def request(detail):
    return {"name": TOOL, "arguments": {"include_image": False,
            "query": {"mode": "surface_scan", "threshold_m": 0.002},
            "response_detail": detail, "session_id": "m4-surface-scan-compact-engineering"}}


def binary(value):
    """Exact published binary64 including signed zero. Preserve source row order."""
    if type(value) is float:
        return {"float64": value.hex()}
    if isinstance(value, list):
        return [binary(item) for item in value]
    if isinstance(value, dict):
        return {key: binary(item) for key, item in value.items()}
    return value


def contract_body(body):
    result = deepcopy(body)
    result.pop("trace_id", None)
    result["binding"].pop("runtime_source_sha256")
    return binary(result)


def disposition_rows(work):
    rows = []
    for row in work["dispositions"]:
        fields = ["object_ids", "status", "lower_bound_m", "reason"]
        if row["status"] == "measured_match":
            fields.append("distance_m")
        rows.append({key: row[key] for key in fields if key in row})
    return binary(rows)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    separators=(",", ":")).encode("utf8")).hexdigest()


def summarize_work(work):
    operations = {}
    for pair in work.get("pairs", {}).values():
        for key, value in pair.get("surface_work", {}).items():
            if type(value) is int:
                operations[key] = operations.get(key, 0) + value
    return {"operations": operations, **{key: value for key, value in work.items()
            if key not in ("pairs", "dispositions")}}


def validate(frame, row, detail):
    body, work = row["result"], row["work"]
    assert row["tool_error"] is False and row["rpc_error"] is None, (frame, body)
    eligible, matches = EXPECTED[frame]
    assert body["status"] == "complete" and body["result_kind"] == "surface_scan", (frame, body)
    assert body.get("execution_authority") is False
    assert body["coverage"] == {"objects": 24, "total_pairs": 276, "bound_excluded": 276-eligible,
        "measured_match": matches, "measured_nonmatch": eligible-matches, "unknown": 0,
        "deferred": 0, "catalog_scope_confirmed": True}
    assert len(body["matches"]) == matches and body["delivery"]["complete"] is True
    assert work["candidate_pairs"] == eligible and work["directory_objects"] == 24
    assert len({tuple(item["object_ids"]) for item in work["dispositions"]}) == 276
    assert (body.get("display_encoding") == "surface-scan-task-table-v1") == (detail == "brief")
    if frame == "REPEAT":
        assert work["result_cache_hit"] is True and work["kernel_calls"] == 0


def validate_certificates(arm, frames):
    from fractions import Fraction

    tau_sq = Fraction.from_float(0.002) ** 2
    for frame, row in frames.items():
        excluded = []
        for info in row["work"]["dispositions"]:
            is_certificate = info.get("negative_certificate") is True
            if is_certificate:
                assert arm == "B" and info["status"] == "measured_nonmatch" and "distance_m" not in info
                numerator, denominator, exponent = info["negative_threshold_sq_key"]
                assert Fraction(numerator, denominator) * Fraction(2) ** exponent == tau_sq
                excluded.append(info)
            elif info["status"] == "measured_nonmatch":
                assert type(info.get("distance_m")) is float
        if arm == "B":
            assert len(excluded) == row["result"]["coverage"]["measured_nonmatch"], frame
        else:
            assert not excluded


def case_signature(row):
    return {
        "body": fingerprint(contract_body(row["result"])),
        "dispositions": fingerprint(disposition_rows(row["work"])),
    }


def sequence(arm, folder, archive, archive_sha256, detail, *, profile=False, check=True):
    peer = Client(arm, folder, archive, archive_sha256, profile)
    rows = {}
    try:
        peer.initialize()
        for frame in FRAMES:
            rows[frame] = peer.observe(request(detail))
    finally:
        code = peer.close()
        fresh(folder / "RECEIPTS.json", rows)
    assert code == 0, (folder, code)
    audits = helpers.events(peer.audit)
    observations = [event for event in audits if event.get("event") == "observe"]
    assert len(observations) == len(FRAMES), [(name, row["result"]) for name, row in rows.items()]
    for row, event in zip(rows.values(), observations, strict=True):
        row["work"] = event["task_work"]
        row["traces"] = [event for event in audits if event.get("event") == "request_trace"
                         and (event.get("trace") or {}).get("annotations", {}).get("mcp_request_id")
                         == row["timing"]["id"]]
    common = {"arm": arm, "detail": detail, "profile": profile, "firmware": RUNTIME_COMMIT,
              "replay": read(folder / "REPLAY.json"), "frames": rows}
    fresh(folder / "SEQUENCE.json", common)
    if check:
        for frame, row in rows.items():
            validate(frame, row, detail)
        validate_certificates(arm, rows)
    return common


def paired_summary(waves):
    probes = ("sequence", *FRAMES)
    rows = []
    for wave in waves:
        def costs(arm):
            results = wave["arms"][arm]["frames"]
            return {"sequence": results["EDIT"]["timing"]["process_to_receipt_ns"],
                    "BASE": results["BASE"]["timing"]["process_to_receipt_ns"],
                    **{frame: results[frame]["timing"]["client_full_ns"] for frame in ("REPEAT", "EDIT")}}
        a, b = costs("A"), costs("B")
        rows.append({"order": wave["order"], "A_ns": a, "B_ns": b,
                     "relative_improvement": {key: 1 - b[key] / a[key] for key in probes}})
    stats = {}
    for key in probes:
        changes = [row["relative_improvement"][key] for row in rows]
        stats[key] = {"median_paired_gain": statistics.median(changes),
                      "faster_rounds": sum(value > 0 for value in changes),
                      "rounds_with_over_5pct_regression": sum(value < -0.05 for value in changes),
                      "arm_median_ns": {arm: statistics.median(row[f"{arm}_ns"][key] for row in rows)
                                        for arm in ("A", "B")}}
    qualify = (stats["sequence"]["median_paired_gain"] >= 0.10 and stats["sequence"]["faster_rounds"] >= 5
               and not any(stats[frame]["median_paired_gain"] < -0.05
                           for frame in ("REPEAT", "EDIT")))
    return {"waves": rows, "metrics": stats, "advances_to_isolated_host_qualification": qualify}


def build_receipt(arm):
    folder = PRIVATE / "runtime" / arm
    marker = folder / "BUILD.json"
    build = read(marker)
    assert build["baseline_commit"] == RUNTIME_COMMIT and build["arm"] == arm
    extraction = read(helpers.verify(build["extraction"]))
    assert extraction["baseline_commit"] == RUNTIME_COMMIT
    changed = build["sources"]
    if arm == "B":
        helpers.verify(build["patch"])
        assert len(changed) == 4
    else:
        assert not changed
    for row in extraction["files"]:
        name = row["relative_path"]
        current = artifact(folder / "repo" / name)
        expected = changed.get(name, row)
        assert all(current[key] == expected[key] for key in ("sha256", "bytes")), (arm, name)
    return artifact(marker)


def main():
    sys.path.insert(0, str(HERE))
    import inputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "gate", "measure"))
    parser.add_argument("tag")
    parser.add_argument("--archive", type=Path, default=PRIVATE / "inputs" / "INPUTS.json")
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--controls", type=Path)
    opt = parser.parse_args()
    if not opt.tag or not all(ch.isalnum() or ch in "_-" for ch in opt.tag):
        raise ValueError("run tag must be a simple directory name")
    opt.archive = opt.archive.resolve(strict=True)
    out = PRIVATE / "runs" / opt.tag
    out.mkdir(parents=True)
    start = time.perf_counter_ns()
    sources = {name: artifact(HERE / name) for name in ("driver.py", "inputs.py", "runtime_entry.py")}
    sources["stdio_client_helpers_024"] = artifact(HELPER_PATH)
    controls = artifact(opt.controls) if opt.controls else None
    if opt.action in ("gate", "measure"):
        if not controls:
            raise ValueError("successful independent controls are required")
        control_report = read(opt.controls)
        assert control_report["status"] == "PASS"
        assert control_report["source_sha256"] == artifact(HERE / "test_controls.py")["sha256"]
        helpers.verify(control_report["independent_oracle"])
        for group in control_report["runtime_sources"].values():
            for source in group.values():
                helpers.verify(source)
    runtime_builds = {arm: build_receipt(arm) for arm in
                      (("A",) if opt.action == "preflight" else ("A", "B"))}
    manifest = {"cycle_id": CYCLE, "runtime_commit": RUNTIME_COMMIT, "archive_commit": ARCHIVE_COMMIT,
                "runtime_builds": runtime_builds, "controls": controls,
                "contract_commit": CONTRACT_COMMIT, "entry_sources": sources,
                "archive": artifact(opt.archive), "mode": opt.action, "orders": ORDERS,
                "timed_detail": "brief", "request_budget_s": BUDGET_S,
                "warm_regression_rule": "paired median over 5 percent slower in REPEAT or EDIT; report per-wave excursions"}
    fresh(out / "RUN.json", manifest)
    archive_sha = manifest["archive"]["sha256"]
    try:
        # Bind the production parameters to the original wire requests before any timing.
        inputs.load(opt.archive)
        for frame in FRAMES:
            for detail in ("brief", "full"):
                assert inputs.request(frame, detail, opt.archive)["params"] == request(detail)
        if opt.action in ("preflight", "gate"):
            arms = ("A",) if opt.action == "preflight" else ("A", "B")
            result = {detail: {arm: sequence(arm, out / detail / arm, opt.archive, archive_sha, detail)
                       for arm in arms} for detail in ("brief", "full")}
            signatures = {}
            archive_checks = {}
            for detail, variants in result.items():
                archive_checks[detail] = {}
                for arm, seq in variants.items():
                    archive_checks[detail][arm] = {frame: inputs.verify(
                        opt.archive, frame, row["result"], row["work"], detail)
                        for frame, row in seq["frames"].items()}
                signatures[detail] = {frame: case_signature(row)
                                      for frame, row in variants["A"]["frames"].items()}
                if "B" in variants:
                    assert signatures[detail] == {frame: case_signature(row)
                                                   for frame, row in variants["B"]["frames"].items()}, detail
            summary = {"status": "passed", "signatures": signatures, "archive_checks": archive_checks,
                       "source_bindings": manifest}
            if opt.action == "gate":
                profiles = {arm: sequence(arm, out / "profile" / arm, opt.archive, archive_sha, "brief", profile=True)
                            for arm in arms}
                assert all({frame: case_signature(row) for frame, row in seq["frames"].items()}
                           == signatures["brief"] for seq in profiles.values())
        else:
            if opt.gate is None:
                raise ValueError("a successful two-arm public replay gate is required")
            gate = read(opt.gate)
            assert gate["status"] == "passed" and gate["source_bindings"]["mode"] == "gate"
            assert gate["source_bindings"]["archive"] == manifest["archive"]
            for key in ("entry_sources", "runtime_builds", "controls"):
                assert gate["source_bindings"][key] == manifest[key], key
            waves = []
            for number, order in enumerate(ORDERS, 1):
                variants = {arm: sequence(arm, out / f"wave_{number:02d}" / arm, opt.archive, archive_sha, "brief")
                            for arm in order}
                for arm, seq in variants.items():
                    assert {frame: case_signature(row) for frame, row in seq["frames"].items()} == (
                        gate["signatures"]["brief"]), (number, arm)
                waves.append({"round": number, "order": order, "arms": variants})
                print(f"round {number}/6 {order} complete", flush=True)
            summary = {"status": "passed", **paired_summary(waves), "gate": artifact(opt.gate),
                       "source_bindings": manifest, "work": {
                str(wave["round"]): {arm: {frame: summarize_work(row["work"])
                    for frame, row in seq["frames"].items()} for arm, seq in wave["arms"].items()}
                for wave in waves}}
        summary["driver_wall_ns"] = time.perf_counter_ns() - start
        print(json.dumps(fresh(out / "RESULTS.json", summary)), flush=True)
    except Exception:
        fresh(out / "FAILURE.json", {"error": traceback.format_exc(),
                                     "elapsed_ns": time.perf_counter_ns() - start})
        raise


if __name__ == "__main__":
    main()
