"""Run the installed A/F/G production entry on the registered live workloads."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import queue
from statistics import median
import subprocess
import sys
import threading
import traceback


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
PREVIOUS = HERE.parent / "m6_bvh_projection_yield_030"
CYCLE = "M6-BVH-WORK-CREDIT-031"
CONTRACT = "e1c115a8eae6a6d5ad6742c7e498bb9bc49f6c17"
ARMS = ("A", "F", "G")
WARM = ("AFG", "FGA", "GAF", "AGF", "GFA", "FAG")
COLD = ("AFG", "FGA", "GAF")
ISOLATED = "m4_independent_heavy"
HEAVY = (ISOLATED, "m3_peer")
LIGHT = ("m3_untuned", "assembly_holdout")
HOLDOUT = "m3_rotated_n02_n05"
CASES = frozenset((*HEAVY, *LIGHT, HOLDOUT))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


prior = load("_frozen030_entry", PREVIOUS / "driver.py")
base = prior.base
base.HERE, base.PRIVATE, base.CYCLE, base.CONTRACT = HERE, PRIVATE, CYCLE, CONTRACT
base.ARMS, base.TIMED_CASES, base.LIGHTS = ARMS, CASES, frozenset(LIGHT)
base.check_case = prior.previous_check
take, save, read, artifact, counters = base.take, base.save, base.read, base.artifact, base.counters


class Client(base.Client):
    def __init__(self, arm, folder, owned, diagnostic=False):
        self.folder, self.arm, self.owned, self.diagnostic = folder, arm, owned, diagnostic
        folder.mkdir(parents=True)
        runtime = (PRIVATE / "installed" / arm / "site").resolve(strict=True)
        self.audit, self.config = folder / "AUDIT.jsonl", folder / "CONFIG.json"
        save(self.config, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
              "project_root": str(runtime), "state_file": str(folder / "STATE.json"),
              "audit_file": str(self.audit), "request_budget_s": 30.,
              "blender": {"host": owned.host, "port": owned.port, "timeout_s": 30.}})
        self.seq, self.wire, self.responses = 0, [], queue.Queue()
        args = [str(Path(sys._base_executable).resolve()), "-I", "-B", "-X", "utf8", str(HERE / "runtime_entry.py"),
                str(runtime), str(self.config), "--dependencies", str(base.PYTHON_ENV), "--proof-dir", str(folder)]
        if diagnostic:
            args.append("--profile")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("HUMAN_EYE_", "PYTHON"))}
        env.update({k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")})
        self.stderr = (folder / "STDIO.stderr").open("xb")
        self.started = take()
        self.worker = subprocess.Popen(args, cwd=runtime, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                      stderr=self.stderr, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()

    def open(self):
        super().open()
        loaded = read(self.folder / "LOADED.json")
        assert loaded["identity"]["source_kind"] == "installed_distribution"
        assert loaded["installed_entry"]["name"] == "human-eye-mcp-server"
        assert loaded["launch_mode"] == "installed_distribution_declared_console_main"
        probe = read(PRIVATE / "installed" / self.arm / "identity" / "LOADED.json")
        for key in ("python_file", "dependencies", "installed_entry"):
            assert loaded[key] == probe[key], key

    def query(self, query):
        before = counters(self.owned.pid)
        row = self.observe({"name": base.TOOL, "arguments": {"session_id": "031", "include_image": False,
                                                            "query": query}})
        closed = take()
        timing = row["timing"]
        timing.update(body_decoded_ns=closed, complete_ns=closed - timing["started_ns"],
                      product_to_complete_ns=closed - self.started)
        row.update(host_before=before, host_after=counters(self.owned.pid))
        save(self.folder / (timing["id"] + ".OBSERVE.json"), row)
        return row


base.Client = Client
unchanged_check = base.check_case


def signature(fact):
    clean = deepcopy(fact)
    value = clean.get("value")
    witness = value.get("nearest_witness", {}) if isinstance(value, dict) else {}
    for field in ("source_triangles", "exact_source_triangles"):
        triangles = witness.get(field)
        if triangles is not None:
            triangles.pop("document_epoch", None)
            triangles.pop("capture_state", None)
            for endpoint in ("a", "b"):
                if isinstance(triangles.get(endpoint), dict):
                    triangles[endpoint].pop("instance_id", None)
    data = json.dumps(base.json_bits(clean), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


base.signature = signature

def check_case(peer, case, oracle, *, repeat=False):
    row = unchanged_check(peer, case, oracle, repeat=repeat)
    work = row["narrow_and_projection_work"]
    if peer.arm == "G" and not repeat and case["id"] in LIGHT:
        assert work.get("witness_projection_tests", 0) == 0
    return row


base.check_case = check_case


def check_compound(client, case, oracle):
    query = {**case["query"], "requested_facts": ["surface_proximity", "spatial_relation", "closed_solid_relation"]}
    row = client.query(query)
    assert not row["tool_error"] and not row["rpc_error"], row["result"]
    body = row["result"]
    assert not body["execution_authority"]
    assert body["binding"]["runtime_source_sha256"] == client.identity
    facts = body["facts"]
    assert set(facts) == set(query["requested_facts"])
    assert facts["surface_proximity"]["status"] == "measured"
    assert facts["surface_proximity"]["value"]["distance_m"].hex() == oracle[case["id"]]["correctly_rounded_distance_m"].hex()
    return {"case": case["id"], "arm": client.arm, "repeat_control": False, "composite": True, "status": "pass",
            "wire_timing": row["timing"], "trace_id": body["trace_id"], "product_folder": str(client.folder),
            "body": body, "compound_signature": {name: base.signature(value) for name, value in facts.items()},
            "host_before": row["host_before"], "host_after": row["host_after"]}


def same_public(triple, key, known=None):
    if any(value is None for value in triple.values()):
        return False
    source = next(iter(triple.values()))[key]
    return all(value[key] == source for value in triple.values()) and (known is None or known == source)


def grouped(folder, scene, cases, support, window, mode, oracle, frozen):
    import native

    folder.mkdir(parents=True)
    begun, errors, rows, closes = take(), [], [], []
    owned = base.try_run(folder, errors, "Blender start",
                         lambda: native.Owned(folder / "native", scene["blend"], support, window))
    holdout = cases[-1]["id"] == HOLDOUT
    if mode == "warm":
        orders = ("AG", "GA") * 3 if holdout else WARM
    else:
        orders = ("AG",) if holdout else ("AFG",)
    cache_control = cases[-1]["id"] in (ISOLATED, HOLDOUT) and mode in ("preflight", "warm")
    composite_control = cases[-1]["id"] == ISOLATED and mode == "preflight"
    terminal = None
    if owned:
        try:
            proof = base.try_run(folder, errors, "Blender source snapshot",
                                 lambda: base.real_snapshot(owned, folder, scene))
            for wave, order in enumerate(orders, 1) if proof is not None else ():
                clients = {}
                try:
                    for arm in order:
                        client = Client(arm, folder / f"wave_{wave:02d}_{arm}", owned, mode == "diagnostic")
                        clients[arm] = client
                        client.open()
                        primer = client.query({"mode": "directory"})
                        assert not primer["tool_error"] and primer["result"]["status"] == "complete"
                        assert not primer["result"]["execution_authority"]
                    jobs = [(case, False) for case in cases]
                    if cache_control and wave == 1:
                        jobs.append((cases[-1], True))
                    for case, repeat in jobs:
                        triple = {arm: base.maybe_measure(clients[arm], case, oracle, errors, repeat=repeat)
                                  for arm in order}
                        for row in triple.values():
                            if row is not None:
                                row.update(wave=wave, order=order)
                                rows.append(row)
                        if not same_public(triple, "fact_signature", (frozen or {}).get(case["id"])):
                            errors.append({"phase": "public comparison", "wave": wave,
                                           "case": case["id"], "repeat": repeat})
                    if composite_control:
                        triple = {arm: base.try_run(clients[arm].folder, errors, "compound",
                               lambda arm=arm: check_compound(clients[arm], cases[-1], oracle)) for arm in order}
                        rows.extend(row for row in triple.values() if row is not None)
                        if not same_public(triple, "compound_signature"):
                            errors.append({"phase": "compound facts comparison", "wave": wave})
                except Exception:
                    errors.append({"phase": "group setup", "wave": wave, "traceback": traceback.format_exc()})
                finally:
                    for arm, client in clients.items():
                        receipt = base.try_run(client.folder, errors, "product close", client.finished)
                        if receipt:
                            closes.append({"arm": arm, "wave": wave, **receipt})
                print(scene["id"], mode, wave, "checks", len(rows), flush=True)
        finally:
            terminal = base.try_run(folder, errors, "owned Blender close", owned.close)
            if terminal:
                base.try_run(folder, errors, "real wire and trace correlation", lambda: base.finish_rows(owned, rows))
    if mode == "diagnostic":
        for row in rows:
            sidecar = Path(row["product_folder"]) / "CREDIT_PROFILE.json"
            if sidecar.exists() and "separate_profile" in row:
                row["separate_profile"].update(read(sidecar).get(row["wire_timing"]["id"], {}))
    need = len(orders[0]) * (len(cases) * len(orders) + int(cache_control) + int(composite_control))
    result = {"status": "pass" if not errors and len(rows) == need else "fail", "mode": mode,
              "scene": scene["id"], "rows": rows, "errors": errors, "expected_rows": need,
              "product_closes": closes, "native_close": terminal, "stage_wall_ns": take() - begun}
    save(folder / "SCENE.json", result)
    return result


def summarize(rows):
    by_case = {}
    for case in (*HEAVY, *LIGHT, HOLDOUT):
        waves = {}
        for row in rows:
            if row["case"] == case and not row["repeat_control"]:
                waves.setdefault(row["wave"], {})[row["arm"]] = row["wire_timing"]["complete_ns"]
        expected = {"A", "G"} if case == HOLDOUT else set(ARMS)
        valid = [wave for _, wave in sorted(waves.items()) if set(wave) == expected]
        by_case[case] = {"waves": len(valid), "rows_ns": valid,
                         "medians_ns": {arm: median(w[arm] for w in valid) for arm in sorted(expected)} if valid else {},
                         "G_vs_A": prior.paired(valid, "G", "A"),
                         "G_vs_F": prior.paired(valid, "G", "F") if case != HOLDOUT else None}
    complete = all(case["waves"] == 6 for case in by_case.values())
    heavy = complete and all(by_case[case]["G_vs_A"]["paired_median_gain"] >= 0.10
                             and by_case[case]["G_vs_A"]["faster"] >= 5 for case in HEAVY)
    light = complete and all(by_case[case]["G_vs_A"]["paired_median_gain"] >= -0.05 for case in (*LIGHT, HOLDOUT))
    return {"workloads": by_case, "performance_requirements": {"six_waves": complete,
             "old_heavy_gains": heavy, "light_and_holdout_limits": light},
             "performance_threshold": bool(complete and heavy and light)}


def cold_matrix(out, scene, case, manifest, window, oracle, frozen):
    cold = []
    for wave, order in enumerate(COLD, 1):
        arms, checked = {}, {}
        for arm in order:
            folder = out / f"wave_{wave:02d}" / arm
            slot = base.cold_slot(folder, scene, case, arm, manifest["support"], window, oracle, frozen)
            checked[arm] = slot["row"]
            arms[arm] = {"status": slot["status"], "phase_report": artifact(folder / "SLOT.json"),
                          "cold_lifecycle_ns": slot["cold_lifecycle_ns"],
                          "cold_to_complete_ns": (slot["row"] or {}).get("cold_to_complete_ns")}
        cold.append({"wave": wave, "order": order, "case": case["id"], "arms": arms,
                     "facts_match": same_public(checked, "fact_signature", frozen[case["id"]])})
        print("cold matrix", wave, "of 3", flush=True)
    good = all(row["facts_match"] and all(item["status"] == "pass" for item in row["arms"].values()) for row in cold)
    return {"status": "pass" if good else "fail", "cold": cold, "slots": 9}


def main():
    sys.path.insert(0, str(HERE))
    import inputs
    import native

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "warm", "cold", "diagnostic"))
    parser.add_argument("tag")
    parser.add_argument("--window", required=True, type=Path)
    parser.add_argument("--gate", required=True, type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    assert args.tag and all(c.isalnum() or c in "_-" for c in args.tag)
    window = read(args.window)
    assert window["status"] == "available" and window["cycle_id"] == CYCLE
    gate = read(args.gate)
    assert gate["status"] == "pass"
    install = read(PRIVATE / "INSTALLED.json")
    assert install["status"] == "pass"
    for proof in install["executing_identity_probes"].values():
        assert artifact(proof["loaded"]["path"]) == proof["loaded"]
        assert artifact(proof["exited"]["path"]) == proof["exited"]
    for arm, ref in install["arms"].items():
        assert artifact(ref["path"]) == ref
        site = Path(read(ref["path"])["site"])
        expected = gate["active_kernels"][arm]
        actual = artifact(site / "human_eye_plugin" / "surface_proximity.py")
        assert (expected["bytes"], expected["sha256"]) == (actual["bytes"], actual["sha256"])
    source = inputs.load()
    selected = {ISOLATED} if args.mode in ("cold", "diagnostic") else CASES
    aligned = [(scene, [case for case in source["cases"] if case["id"] in selected and case["scene_id"] == scene["id"]])
               for scene in source["scenes"]]
    aligned = [(scene, cases) for scene, cases in aligned if cases]
    assert {case["id"] for _, cases in aligned for case in cases} == selected
    oracle_path = Path(gate["oracle_for_entry"]["path"])
    assert artifact(oracle_path) == gate["oracle_for_entry"]
    oracle = read(oracle_path)
    out = PRIVATE / "runs" / args.tag
    out.mkdir(parents=True)
    manifest = {"cycle_id": CYCLE, "contract": CONTRACT, "baseline": base.BASE,
                "mode": args.mode, "window": artifact(args.window), "frozen_input": artifact(HERE / "inputs.json"),
                "oracle": artifact(oracle_path), "numerical_gate": artifact(args.gate),
                "entry": {str(path): artifact(path) for path in (
                    HERE / "driver.py", HERE / "native.py", HERE / "runtime_entry.py", HERE / "inputs.py",
                    PREVIOUS / "driver.py",
                    PREVIOUS.parent / "m6_bvh_witness_projection_029" / "driver.py",
                    PREVIOUS.parent / "m6_bvh_witness_projection_029" / "runtime_entry.py",
                    PREVIOUS.parent / "m6_bounded_surface_scan_live_028" / "runtime_entry.py",
                    PREVIOUS.parent / "m6_bounded_surface_scan_live_028" / "live_host.py",
                    PREVIOUS.parent / "m6_bounded_surface_scan_027" / "driver.py",
                    PREVIOUS.parent / "m6_bvh_entry_qualification_024" / "entry.py")},
                "install": artifact(PRIVATE / "INSTALLED.json"),
                "support": native.prepare(), "orders": {"warm": list(WARM), "cold": list(COLD)},
                "original_budget_s": 30, "scope": "actual owned Blender, ordinary installed production stdio"}
    save(out / "RUN.json", manifest)
    frozen = None
    if args.mode != "preflight":
        preflight = read(args.preflight)
        assert preflight["status"] == "pass"
        for key in ("frozen_input", "oracle", "numerical_gate", "entry", "install", "support", "orders"):
            assert preflight["manifest"][key] == manifest[key], key
        frozen = preflight["fact_signatures"]
    started = take()
    if args.mode == "cold":
        (scene, (case,)), = aligned
        report = cold_matrix(out, scene, case, manifest, window, oracle, frozen)
    else:
        groups = [grouped(out / scene["id"], scene, cases, manifest["support"], window,
                          args.mode, oracle, frozen) for scene, cases in aligned]
        rows = [row for group in groups for row in group["rows"]]
        report = {"status": "pass" if all(group["status"] == "pass" for group in groups) else "fail",
                  "rows": len(rows), "scenes": {group["scene"]: artifact(out / group["scene"] / "SCENE.json")
                                               for group in groups}}
        if args.mode == "preflight":
            report["fact_signatures"] = {row["case"]: row["fact_signature"] for row in rows
                                         if row["arm"] == "A" and not row.get("composite")}
        if args.mode == "warm":
            report.update(summarize(rows))
    report.update(manifest=manifest, total_stage_wall_ns=take() - started)
    save(out / "RESULTS.json", report)
    return int(report["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
