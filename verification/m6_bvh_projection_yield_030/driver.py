"""Own the four fixed 030 live cases using the audited 029 transport and checks."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
from statistics import median
import sys
import traceback


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
PRIOR = HERE.parent / "m6_bvh_witness_projection_029"
CYCLE = "M6-BVH-PROJECTION-YIELD-030"
CONTRACT = "2dd87a22421abacd09b4ef03d63b459c277ed33e"
ARMS = ("A", "D", "F")
WARM = ("ADF", "DFA", "FAD", "AFD", "FDA", "DAF")
COLD = ("ADF", "DFA", "FAD")
ISOLATED = "m4_independent_heavy"
HEAVIES = (ISOLATED, "m3_peer")
LIGHTS = ("m3_untuned", "assembly_holdout")
CASES = frozenset((*HEAVIES, *LIGHTS))
COUNTERS = ("narrow_phase_pairs", "witness_projection_tests", "witness_projection_pruned_pairs")
FROZEN_INPUT = PRIOR / "private" / "inputs" / "INPUTS.json"
FROZEN_ORACLE = PRIOR / "private" / "oracle" / "RESULT.json"
INPUT_SHA = "593aed0a795d4ebe7a89ce42bae4560fdda24c7f04f1757eb11369d454f5da4d"
ORACLE_SHA = "c810fa06b6a07642a079a48a52ba68dfcea04564d119b70e7e1eb8c1d0196da8"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


base = load("_frozen_live029", PRIOR / "driver.py")
base.HERE, base.PRIVATE, base.CYCLE, base.CONTRACT = HERE, PRIVATE, CYCLE, CONTRACT
base.ARMS, base.TIMED_CASES, base.LIGHTS = ARMS, CASES, frozenset(LIGHTS)
take, save, read, artifact, counters = base.take, base.save, base.read, base.artifact, base.counters


class Client(base.Client):
    def query(self, query):
        before = counters(self.owned.pid)
        row = self.observe({"name": base.TOOL, "arguments": {"session_id": "030", "include_image": False,
                                                            "query": query}})
        closed = take()
        timing = row["timing"]
        timing.update(body_decoded_ns=closed, complete_ns=closed - timing["started_ns"],
                      product_to_complete_ns=closed - self.started)
        row.update(host_before=before, host_after=counters(self.owned.pid))
        save(self.folder / (timing["id"] + ".OBSERVE.json"), row)
        return row


base.Client = Client
previous_check = base.check_case


def check_case(peer, case, oracle, *, repeat=False):
    result = previous_check(peer, case, oracle, repeat=repeat)
    work = result["narrow_and_projection_work"]
    if not repeat and peer.arm == "F":
        if case["id"] in LIGHTS:
            detail = {name: val for name, val in base.projection_work(work).items()
                      if name != "witness_projection_completed_exact"}
            assert not any(bool(val) for val in detail.values()), detail
        else:
            assert work.get("witness_projection_tests", 0) > 0
            assert work.get("witness_projection_pruned_pairs", 0) > 0
            assert work.get("witness_projection_no_yield_stops", 0) == 0
    return result


base.check_case = check_case


def triple_matches(triple, known):
    if not base.compare(triple, known):
        return False
    d, f = (triple[arm]["narrow_and_projection_work"] for arm in ("D", "F"))
    return all(d.get(name, 0) == f.get(name, 0) for name in COUNTERS)


def grouped(folder, scene, cases, support, window, mode, oracle, frozen):
    import native

    folder.mkdir(parents=True)
    begun, errors, rows, closes = take(), [], [], []
    owned = base.try_run(folder, errors, "Blender start",
                         lambda: native.Owned(folder / "native", scene["blend"], support, window))
    native_close = None
    orders = WARM if mode == "warm" else ("ADF",)
    natural_repeat = scene["id"] == "m4_independent" and mode in ("preflight", "warm")
    if owned is not None:
        try:
            proof = base.try_run(folder, errors, "Blender source snapshot",
                                 lambda: base.real_snapshot(owned, folder, scene))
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
                    jobs = [(case, False) for case in cases]
                    if natural_repeat and wave == 1:
                        jobs.append((cases[-1], True))
                    for case, repeat in jobs:
                        triple = {arm: base.maybe_measure(peers[arm], case, oracle, errors, repeat=repeat)
                                  for arm in order}
                        for row in triple.values():
                            if row is not None:
                                row.update(wave=wave, order=order)
                                rows.append(row)
                        if not triple_matches(triple, (frozen or {}).get(case["id"])):
                            errors.append({"phase": "public or D/F count difference", "wave": wave,
                                           "case": case["id"], "repeat": repeat})
                except Exception:
                    errors.append({"phase": "group setup", "wave": wave, "traceback": traceback.format_exc()})
                finally:
                    for arm, peer in peers.items():
                        record = base.try_run(peer.folder, errors, "product close", peer.finished)
                        if record:
                            closes.append({"arm": arm, "wave": wave, **record})
                print(scene["id"], mode, wave, "checks", len(rows), flush=True)
        finally:
            native_close = base.try_run(folder, errors, "owned Blender close", owned.close)
            if native_close is not None:
                base.try_run(folder, errors, "real wire and trace correlation", lambda: base.finish_rows(owned, rows))
    expected = 3 * (len(cases) * len(orders) + int(natural_repeat))
    result = {"status": "pass" if not errors and len(rows) == expected else "fail", "mode": mode,
              "scene": scene["id"], "rows": rows, "errors": errors, "expected_rows": expected,
              "product_closes": closes, "native_close": native_close, "stage_wall_ns": take() - begun}
    save(folder / "SCENE.json", result)
    return result


def paired(batch, first, second):
    if not batch:
        return None
    gains = [1 - row[first] / row[second] for row in batch]
    return {"paired_median_gain": median(gains), "faster": sum(gain > 0 for gain in gains),
            "gains": gains}


def summarize(rows):
    cases = {}
    for case in (*HEAVIES, *LIGHTS):
        waves = {}
        for row in rows:
            if row["case"] == case and not row["repeat_control"]:
                waves.setdefault(row["wave"], {})[row["arm"]] = row["wire_timing"]["complete_ns"]
        matched = [wave for _, wave in sorted(waves.items()) if set(wave) == set(ARMS)]
        cases[case] = {"matched_waves": len(matched), "rows_ns": matched,
                       "median_ns": {arm: median(row[arm] for row in matched) for arm in ARMS} if matched else {},
                       "F_vs_A": paired(matched, "F", "A"), "F_vs_D": paired(matched, "F", "D")}
    independent = cases[ISOLATED]["F_vs_A"]
    requirements = {
        "complete_six_waves_each": all(row["matched_waves"] == 6 for row in cases.values()),
        "independent_F_A_ten_percent_and_five_waves": bool(independent and
             independent["paired_median_gain"] >= 0.10 and independent["faster"] >= 5),
        "two_heavies_F_D_at_most_five_percent_slower": all(cases[case]["F_vs_D"] is not None and
             cases[case]["F_vs_D"]["paired_median_gain"] >= -0.05 for case in HEAVIES),
        "two_lights_F_A_at_most_five_percent_slower": all(cases[case]["F_vs_A"] is not None and
             cases[case]["F_vs_A"]["paired_median_gain"] >= -0.05 for case in LIGHTS),
    }
    return {"workloads": cases, "performance_requirements": requirements,
            "performance_threshold": all(requirements.values())}


def cold_matrix(out, scene, case, manifest, window, oracle, frozen):
    cold = []
    for wave, order in enumerate(COLD, 1):
        triple, checked = {}, {}
        for arm in order:
            folder = out / f"wave_{wave:02d}" / arm
            slot = base.cold_slot(folder, scene, case, arm, manifest["support"], window, oracle, frozen)
            checked[arm] = slot["row"]
            triple[arm] = {"status": slot["status"], "phase_report": artifact(folder / "SLOT.json"),
                           "cold_lifecycle_ns": slot["cold_lifecycle_ns"],
                           "cold_to_complete_ns": (slot["row"] or {}).get("cold_to_complete_ns")}
        equal = triple_matches(checked, frozen[case["id"]])
        cold.append({"wave": wave, "order": order, "case": case["id"], "arms": triple, "counts_and_facts": equal})
        print("cold matrix", wave, "of 3", flush=True)
    good = all(row["counts_and_facts"] and
               all(item["status"] == "pass" for item in row["arms"].values()) for row in cold)
    return {"status": "pass" if good else "fail", "cold": cold, "slots": 9}


def main():
    sys.path.insert(0, str(HERE))
    import native
    inputs = load("inputs", PRIOR / "inputs.py")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "warm", "cold", "diagnostic"))
    parser.add_argument("tag")
    parser.add_argument("--window", required=True, type=Path)
    parser.add_argument("--gate", required=True, type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    assert args.tag and all(c.isalnum() or c in "-_" for c in args.tag)
    window = read(args.window)
    assert window["status"] == "available" and window["cycle_id"] == CYCLE
    gate = read(args.gate)
    assert gate["status"] == "pass"
    for arm in ARMS:
        kernel = PRIVATE / "runtime" / arm / "repo" / "human_eye_plugin" / "surface_proximity.py"
        assert artifact(kernel) == gate["active_kernels"][arm]
    assert artifact(FROZEN_INPUT)["sha256"] == INPUT_SHA
    assert artifact(FROZEN_ORACLE)["sha256"] == ORACLE_SHA
    registration = read(HERE / "inputs.json")
    assert registration["input_manifest029"] == artifact(FROZEN_INPUT)
    assert registration["independent_oracle_result029"] == artifact(FROZEN_ORACLE)
    source = inputs.load(FROZEN_INPUT)
    answer = read(FROZEN_ORACLE)
    oracle = {}
    for item in answer["cases"]:
        assert artifact(item["path"]) == item
        case = read(item["path"])
        oracle[case["case"]] = case["oracle"]
    domain = {ISOLATED} if args.mode in ("cold", "diagnostic") else CASES
    aligned = [(scene, [case for case in source["cases"] if case["id"] in domain and case["scene_id"] == scene["id"]])
               for scene in source["scenes"]]
    aligned = [(scene, cases) for scene, cases in aligned if cases]
    assert {case["id"] for _, cases in aligned for case in cases} == domain
    out = PRIVATE / "runs" / args.tag
    out.mkdir(parents=True)
    manifest = {"cycle_id": CYCLE, "contract": CONTRACT, "baseline": base.BASE,
                "mode": args.mode, "window": artifact(args.window), "frozen_input": artifact(FROZEN_INPUT),
                "oracle": artifact(FROZEN_ORACLE), "numerical_gate": artifact(args.gate), "registration": artifact(HERE / "inputs.json"),
                "entry": {str(path): artifact(path) for path in (
                    HERE / "driver.py", HERE / "native.py", HERE / "runtime_entry.py", PRIOR / "driver.py",
                    PRIOR / "inputs.py")},
                "builds": {arm: artifact(PRIVATE / "runtime" / arm / "BUILD.json") for arm in ARMS},
                "support": native.prepare(), "orders": {"warm": list(WARM), "cold": list(COLD)},
                "original_budget_s": 30, "scope": "actual owned Blender, original ordinary production stdio"}
    save(out / "RUN.json", manifest)
    frozen = None
    if args.mode != "preflight":
        preflight = read(args.preflight)
        assert preflight["status"] == "pass"
        for key in ("frozen_input", "oracle", "numerical_gate", "registration", "entry", "builds", "support", "orders"):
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
            report["fact_signatures"] = {row["case"]: row["fact_signature"] for row in rows if row["arm"] == "A"}
        if args.mode == "warm":
            report.update(summarize(rows))
    report.update(manifest=manifest, total_stage_wall_ns=take() - started)
    save(out / "RESULTS.json", report)
    return int(report["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
