"""Recalculate the post-049 parallel qualification from saved measurements only."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from statistics import median
import subprocess

import numpy as np


RAW = Path("D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001")
IMPLEMENTATION = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "5cb8ed919eedffecde5e7b1fb9218957dd7a1539"
CASE = "verification/m6_r3_pair_parallel_001"
SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"


def read(path):
    return json.loads(path.read_bytes())


def canonical(x):
    return json.dumps(x, sort_keys=True, allow_nan=False)


def checked(ref):
    path = Path(ref["path"])
    assert path.stat().st_size == ref["bytes"] and sha256(path.read_bytes()).hexdigest() == ref["sha256"]
    return path


def raw_identity():
    def git(*command):
        return subprocess.check_output(["git", "-C", str(IMPLEMENTATION), *command])

    changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in changed:
        assert name.startswith(CASE + "/")
        assert git("show", COMMIT + ":" + name) == (IMPLEMENTATION / name).read_bytes()
    index = json.loads(git("show", COMMIT + ":" + CASE + "/EVIDENCE.json"))["artifact_index"]
    manifest = read(checked(index))
    files = manifest["files"]
    assert set(files) == {p.relative_to(RAW).as_posix() for p in RAW.rglob("*")
                          if p.is_file() and p != RAW / "RAW_INVENTORY.json"}
    for name, ref in files.items():
        checked({"path": RAW / name, **ref})
    assert len(files) == index["files"]
    assert sum(ref["bytes"] for ref in files.values()) == index["total_bytes"]
    return {"commit": COMMIT, "git_files": len(changed), "raw_files": len(files),
            "raw_bytes": index["total_bytes"], "manifest_sha256": index["sha256"]}


def value(x):
    return Fraction(x["rational"] if isinstance(x, dict) else x)


def exact_distance_squared(task):
    numerator, denominator, exponent = task["expected_result"]["_exact_distance_sq"]
    return Fraction(numerator, denominator) * Fraction(2) ** exponent


def check_surface_point(p, corners):
    # Solve on a non-degenerate coordinate projection; check all three coordinates.
    a, b, c = corners
    u, v, w = [[y - x for x, y in zip(a, q)] for q in [b, c, p]]
    for i, k in [(0, 1), (0, 2), (1, 2)]:
        det = u[i] * v[k] - u[k] * v[i]
        if det:
            s = (w[i] * v[k] - w[k] * v[i]) / det
            t = (u[i] * w[k] - u[k] * w[i]) / det
            assert s >= 0 and t >= 0 and s + t <= 1
            assert all(s * x + t * y == z for x, y, z in zip(u, v, w))
            return
    raise ValueError("Unexpected degenerate witness triangle in the two frozen nearest queries")


def check_exclusions(family, tasks, arrays, public):
    trial = RAW / "certificate" / family / "attempt_001"
    shortcut, full = [read(trial / name) for name in ["B3.json", "FULL_REFERENCE.json"]]
    meshes = {}
    def mesh(obj):
        key = obj["array_key"]
        if key not in meshes:
            verts, tris = arrays[key + "_vertices"], arrays[key + "_faces"]
            assert sha256(verts.astype("<f8").tobytes()).hexdigest() == obj["vertices_f64_sha256"]
            assert sha256(tris.astype("<i8").tobytes()).hexdigest() == obj["faces_i64_sha256"]
            exact_verts = [tuple(map(value, row.tolist())) for row in verts]
            meshes[key] = (exact_verts, tris, [exact_verts[i] for i in set(tris.flat)])
        return meshes[key]

    distances, incumbent, exclusions = [], None, 0
    for task, short, reference in zip(tasks, shortcut["rows"], full["rows"], strict=True):
        assert task["task_id"] == short["task_id"] == reference["task_id"]
        assert reference["measured_result"] == task["expected_result"]
        endpoints, vertices = [], []
        geometry = task["integer_witness"]
        for side, idx, pt in zip(("left", "right"), task["native_tree_returns"][-1]["native_pair"],
                                 geometry["points"], strict=True):
            verts, triangles, domain = mesh(task[side])
            position = [value(o) + value(q) / value(geometry["factor"]) for o, q in zip(geometry["origin"], pt)]
            assert 0 <= idx < len(triangles)
            check_surface_point(position, [verts[i] for i in triangles[idx]])
            endpoints.append(position)
            vertices.append(domain)
        distance = sum((v - u) ** 2 for u, v in zip(*endpoints))
        assert distance == exact_distance_squared(task)
        distances.append((distance, task["right"]["object_id"]))
        if short["disposition"] == "measured":
            assert short["measured_result"] == task["expected_result"]
            incumbent = distance if incumbent is None else min(incumbent, distance)
        else:
            assert short["disposition"] == "strict_champion_exclusion" and short["measured_result"] is None
            axis = short["proof"]["proof_receipt"]["axis"]
            projected = [[sum(p * d for p, d in zip(v, axis)) for v in domain] for domain in vertices]
            lo, hi = projected
            gap = max(0, min(lo) - max(hi), min(hi) - max(lo))
            lower = gap ** 2 / sum(d ** 2 for d in axis)
            assert incumbent is not None and incumbent < lower <= distance
            exclusions += 1
    best = min(d for d, _ in distances)
    assert incumbent == best
    assert {obj for d, obj in distances if d == best} == {obj["id"] for obj in public["nearest_objects"]}
    assert public["coverage"]["distance_valid"] == len(tasks) and public["coverage"]["unresolved"] == 0
    return {"source_endpoints_checked": 2 * len(tasks), "full_count": len(tasks),
            "shortcut_measured": len(tasks) - exclusions, "strict_exclusions": exclusions,
            "winner": [o["name"] for o in public["nearest_objects"]],
            "full_offline_ms": (full["end_ns"] - full["started_ns"]) / 1e6,
            "shortcut_offline_ms": (shortcut["end_ns"] - shortcut["started_ns"]) / 1e6}


def live_records():
    records, feeds, proofs = {}, {}, {}
    for family in ["G508", "D48", "Yanyite"]:
        group = read(RAW / "serial" / "attempt_001" / family / "GROUP.json")
        assert group["valid"] and group["close"]["exit_code"] == 0 and group["close"]["process_reaped"]
        cells = group["cells"]
        assert all(c["valid"] and c["close"]["exit_code"] == 0 for c in cells.values())
        ordinary, timed = cells["untouched"]["rows"], cells["diagnostic"]["rows"]
        feed = read(checked(cells["diagnostic"]["pair_bundle"]))
        feeds[family] = feed
        rows = []
        for original, diagnostic in zip(ordinary, timed, strict=True):
            assert original["label"] == diagnostic["label"]
            assert original["result"]["status"] == diagnostic["result"]["status"] == "complete"
            assert not any(r["tool_error"] or r["rpc_error"] for r in (original, diagnostic))
            if "nearest" in original["label"]:
                assert original["result"]["binding"]["runtime_source_sha256"] == SOURCE
                for k in ["coverage", "distance_m", "nearest_objects", "best_known_evidence"]:
                    assert original["result"][k] == diagnostic["result"][k]
            ts = [t for t in feed["tasks"] if diagnostic["timing"]["started_ns"] <= t["start_ns"]
                  <= t["end_ns"] <= diagnostic["body_decoded_ns"]]
            times = [t["end_ns"] - t["start_ns"] for t in ts]
            span = original["body_decoded_ns"] - original["timing"]["started_ns"]
            assert all(t["error"] is None for t in ts)
            if original["label"] == "nearest":
                with np.load(checked(feed["arrays"]), allow_pickle=False) as arrays:
                    proofs[family] = check_exclusions(family, ts, arrays, original["result"])
            row = {"read": original["label"], "ordinary_ms": span / 1e6, "calls": len(ts),
                   "pair_total_ms": sum(times) / 1e6, "longest_ms": max(times, default=0) / 1e6,
                   "kernel": dict(Counter(t["native_tree_returns"][-1]["module"] for t in ts))}
            if family == "D48" and original["label"] == "nearest":
                lanes = [0, 0]
                for duration in sorted(times, reverse=True):
                    lanes[lanes.index(min(lanes))] += duration
                row["headroom_for_20_percent_ms"] = (sum(times) - max(lanes) - span / 5) / 1e6
            rows.append(row)
        assert sum(r["calls"] for r in rows) == len(feed["tasks"])
        records[family] = rows
    return records, feeds, proofs


def parallel_arms(feed):
    run = RAW / "spawn/run_001"
    plan = read(checked(read(run / "A/SUPERVISOR.json")["plan"]))
    bundle = read(checked(plan["bundle"]))
    assert bundle["runtime"]["source_sha256"] == SOURCE
    tasks = {t["task_id"]: t for t in feed["tasks"][:11]}
    assert list(tasks) == [t["task_id"] for t in bundle["tasks"]]
    for frozen in bundle["tasks"]:
        original = tasks[frozen["task_id"]]
        assert frozen["options"] == original["options"]
        for side in ("left", "right"):
            obj, source = frozen[side], original[side]
            assert obj["object_id"] == source["object_id"]
            for field, dtype, key in [("vertices", "<f8", "vertices_f64_sha256"),
                                      ("faces", "<i8", "faces_i64_sha256")]:
                assert sha256(np.asarray(obj[field], dtype=dtype).tobytes()).hexdigest() == source[key]
    loads, roster = [0, 0], [[], []]
    for t in sorted(tasks.values(), key=lambda t: (t["start_ns"] - t["end_ns"], t["ordinal"])):
        lane = loads.index(min(loads))
        roster[lane].append(t["task_id"])
        loads[lane] += t["end_ns"] - t["start_ns"]
    for lane, ids in enumerate(roster):
        assert sorted(ids, key=lambda i: tasks[i]["ordinal"]) == bundle["S2"]["workers"][str(lane)]
    ranking = [[obj for _, obj in group] for _, group in groupby(sorted(
        (exact_distance_squared(t), t["right"]["object_id"]) for t in tasks.values()), key=lambda item: item[0])]
    arms = {}
    for arm in ("A", "S1", "S2"):
        outer, state, sup = [read(run / f) for f in [arm + "_OUTER.json", arm + "/BATCH_STATE.json",
                                                      arm + "/SUPERVISOR.json"]]
        assert sup["plan"] == read(run / "A/SUPERVISOR.json")["plan"]
        assert sup["job_accounting"]["active_processes"] == 0 and sup["cleanup_ok"] and not sup["job_final_pids"]
        assert not outer["outer_timeout"] and outer["exit_code"] == 0 and sup["force_termination_ns"] is None
        assert state["merged_ns"] < sup["absolute_deadline_ns"] == sup["t0_ns"] + 30_000_000_000
        assert sup["end_ns"] - sup["cleanup_start_ns"] <= 5_000_000_000
        assert state["merged"]["ordered_object_id_groups"] == ranking and not state["merged"]["unresolved"]
        observed_ids = [o["task_id"] for o in state["ordered_results"]]
        assert observed_ids == list(tasks) and set(state["clocks"]) == set(tasks)
        for o in state["ordered_results"]:
            t = tasks[o["task_id"]]
            assert canonical(o["result"]) == canonical(t["expected_result"])
            terminal = [{k: r[k] for k in ["native_pair", "integer_best"]} for r in t["native_tree_returns"]]
            assert state["clocks"][o["task_id"]]["native_returns"] == terminal
        events = [json.loads(r) for r in (run / arm / "EVENTS.jsonl").read_bytes().splitlines()]
        ready = next(e["at_ns"] for e in events if e["event"] == "parent_ready")
        samples = sup["samples"]
        assert all(sum(r["working_bytes"] for r in s["rows"]) == s["group_working_bytes"] for s in samples)
        ns = outer["end_ns"] - outer["mark_ns"]
        assert outer["mark_ns"] <= sup["t0_ns"] <= sup["end_ns"] <= outer["end_ns"]
        accepted = [e["task_id"] for e in events if e["event"] == "accepted"]
        assert sorted(accepted) == sorted(tasks)
        dispatched = [(e["lane"], e["task_id"]) for e in events if e["event"] == "dispatched"]
        assert len(dispatched) == (0 if arm == "A" else len(tasks))
        pending = {}
        for e in events:
            if e["event"] == "dispatched":
                assert e["lane"] not in pending and e["binding"]["deadline_ns"] == sup["absolute_deadline_ns"]
                pending[e["lane"]] = e["task_id"]
            if e["event"] == "accepted" and arm != "A":
                assert pending.pop(e["lane"]) == e["task_id"] and e["at_ns"] < sup["absolute_deadline_ns"]
        assert not pending
        assert not state["publication"] and state["cache_writes"] == state["retries"] == 0
        clocks = state["clocks"]
        arms[arm] = {"wall_ms": ns / 1e6, "calls": len(accepted),
                     "job_cpu_s": sup["job_accounting"]["cpu_ns"] / 1e9,
                     "sampled_job_working_set_MiB": max(s["group_working_bytes"] for s in samples) / 2**20,
                     "parent_ready_to_first_ms": (min(c["start_ns"] for c in clocks.values()) - ready) / 1e6}
        if arm == "S2":
            lanes = bundle["S2"]["workers"]
            topo = read(checked(bundle["topology"]))["lanes"]
            assert topo["0"]["physical_core_id"] != topo["1"]["physical_core_id"]
            worker_pids = set()
            for lane, ids in lanes.items():
                assert ids == [task for n, task in dispatched if n == int(lane)]
                affinity = state["affinities"][lane]
                assert affinity["actual_thread_mask"] == affinity["after"]["process_mask"] == topo[lane]["mask"]
                assert affinity["actual_thread_group"] == topo[lane]["group"] and topo[lane]["mask"].bit_count() == 1
                assert len({(clocks[t]["pid"], clocks[t]["tid"]) for t in ids}) == 1
                assert all(clocks[a]["end_qpc"] <= clocks[b]["start_qpc"] for a, b in zip(ids, ids[1:]))
                worker_pids.add(clocks[ids[0]]["pid"])
            assert len(worker_pids) == 2
            # A single union-of-time bound, independent of the author's per-pair overlap calculation.
            spans = sorted((c["start_qpc"], c["end_qpc"]) for c in clocks.values())
            assert len({c["qpf"] for c in clocks.values()}) == 1
            end = size = 0
            for start, stop in spans:
                size += max(0, stop - max(start, end))
                end = max(end, stop)
            union_s = size / next(iter(clocks.values()))["qpf"]
            cpu_s = sum(c["execution_thread_cpu_ns"] for c in clocks.values()) / 1e9
            arms[arm]["overlap_estimate_s_from_union"] = max(0, cpu_s - union_s)
            arms[arm]["overlap_s_deduct_31_25ms_each_counter_interval"] = max(0, cpu_s - len(clocks) * .03125 - union_s)
    for name in ["A", "S1"]:
        arms["S2"]["reduction_vs_" + name] = 1 - arms["S2"]["wall_ms"] / arms[name]["wall_ms"]
    return arms


def second_family_and_controls():
    evidence = read(RAW / "ARCHIVE_SCREEN_PLAN.json")
    bounds = []
    for ref in evidence["sources"]:
        cell = read(checked(ref))
        row, = [r for r in cell["rows"] if r["step"] == "nearest"]
        reducer, = [s for s in row["telemetry"]["spans"] if s["name"] == "observation.surface_nearest"]
        window = row["body_decoded_ns"] - row["timing"]["started_ns"]
        assert row["observe"]["task_work"]["kernel_calls"] == 10
        bounds.append(reducer["duration_ns"] / (2 * window))
    assert len(bounds) == 6
    admission = RAW / "admission_049"
    eviction = read(admission / "initial_Q_hit_evicted_by_P.json")
    ev = eviction["original_serial"]["source_prefix"]
    after_p, after_q = [e["cache_after_original_return"]["keys"] for e in ev if "cache_after_original_return" in e]
    assert eviction["initial"]["keys"][0] not in after_p and eviction["initial"]["keys"][0] in after_q
    stops = {}
    for name in ["absolute_expiry_after_P", "absolute_expiry_before_Q", "terminal_failure_during_P"]:
        row = read(admission / (name + ".json"))["reducer"]
        calls = [e["candidate_id"] for e in row["source_prefix"] if e["event"] == "call"
                 and e["function"] == "measure_surface_proximity"]
        assert calls == ["P"] and row["error"] and row["result"] is None
        stops[name] = {"computed": calls, "cached_count": len(row["cache"]["keys"])}
    cancel = read(RAW / "spawn/cancel_001/RESULT.json")
    c = read(Path(cancel["supervisor_receipt"]))
    assert c["job_zero_processes"] and c["job_accounting"]["active_processes"] == 0
    assert cancel["first_dispatches"] == 2 and cancel["accepted_events_total"] == 0
    assert cancel["merged_events"] == cancel["automatic_retries"] == c["cache_writes"] == 0
    return {"B02_best_case_per_group": bounds, "B02_median": median(bounds),
            "B02_groups_potentially_above_20_percent": sum(b >= .20 for b in bounds),
            "ordinary_entry_counterexamples": stops,
            "offline_cancel_signal_to_controller_ms": cancel["time_from_signal_to_controller_receipt_ns"] / 1e6}


if __name__ == "__main__":
    identity = raw_identity()
    ordinary, feeds, proofs = live_records()
    result = {"identity": identity, "ordinary_reads": ordinary, "offline_exclusion": proofs,
              "offline_arms": parallel_arms(feeds["G508"]), "controls": second_family_and_controls()}
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
