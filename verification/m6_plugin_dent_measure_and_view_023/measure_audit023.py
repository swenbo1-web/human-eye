"""Independently audit ordinary 023 measurements against frozen Blender readbacks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from hashlib import file_digest, sha256
from itertools import combinations
import json
from math import fsum, isclose
from pathlib import Path

import numpy as np


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def pinned(stamp):
    path = Path(stamp["path"])
    need(path.stat().st_size == stamp["bytes"] and digest(path) == stamp["sha256"], f"invalid pin: {path}")
    return path


def need(condition, description):
    if not condition:
        raise ValueError(description)


def near(expected, observed, description, tolerance=2e-9):
    need(isclose(expected, observed, rel_tol=0, abs_tol=tolerance), f"{description}: {expected} != {observed}")


def arrays_digest(*arrays):
    h = sha256()
    for data in arrays:
        h.update(repr((data.dtype.str, data.shape)).encode("ascii"))
        h.update(data.tobytes())
    return h.hexdigest()


def load_native(proof):
    live = read(pinned(proof["proof"]))
    process = read(pinned(proof["process"]))
    with np.load(pinned(proof["arrays"]), allow_pickle=False) as arrays:
        data = {name: arrays[name] for name in arrays.files}
    need(live["source_unchanged"] and process["pid"] == live["pid"], "independent native reader identity")
    index_sha = arrays_digest(data["triangles"], data["loops"], data["polygons"])
    need(index_sha == live["topology_sha256"], "independent indexed faces changed")
    return live, data


def audited_route(leaf, result, reg):
    ordinary = leaf / "ordinary"
    messages = {
        name: [json.loads(line) for line in (ordinary / (name + ".jsonl")).read_bytes().splitlines()]
        for name in ("TX", "RX")
    }
    tx, rx = messages["TX"], messages["RX"]
    need([row["id"] for row in tx] == [1, 2, 3, 4] == [row["id"] for row in rx], "ordinary id sequence")
    need([row["method"] for row in tx] == ["initialize", "tools/list", "tools/call", "tools/call"], "ordinary route")
    need(rx[1]["result"] == read(leaf / "TOOLS.json"), "catalog not the raw ordinary receipt")
    need(tx[2]["params"]["name"] == "human_eye_scene_observe", "missing ordinary scene observation")
    need(tx[3]["params"]["name"] == "human_eye_local_refine", "missing ordinary measure")
    args = tx[3]["params"]["arguments"]
    region = read(leaf / "REGION_REF.json")
    need(args["op"] == "measure" and args["measurement_detail"] == "points" and args["region_ref"] == region,
         "measure request was not tied to current observed region")
    need(region["source_triangle_indices"] == [reg["source_triangle"]], "fresh source mismatched registered face")
    raw_observe = json.loads(rx[2]["result"]["content"][0]["text"])
    need(region["region_id"] in json.dumps(raw_observe), "region absent from actual observation")
    returned = rx[3]["result"]
    measure = json.loads(returned["content"][0]["text"])
    need(measure == read(pinned(result["measure"])), "measure payload differs from actual ordinary reply")
    need(returned["isError"] == (result["status"] == "client_error"), "unrecorded error state")
    before = read(leaf / "BEFORE_MEASURE.json")
    after = read(leaf / "AFTER_MEASURE.json")
    probes = []
    for item in (before, after):
        need(item["endpoint"]["pid"] == result["pid"] and item["response"]["status"] == "success",
             "native probe process mismatch")
        output = item["response"]["result"]["result"].strip()
        need(output.startswith("QA021="), "missing native probe")
        probes.append(json.loads(output.removeprefix("QA021=")))
    need(probes[0] == probes[1] and result["unchanged"] and not list((leaf / "delivery").glob("*.blend")),
         "read-only preservation mismatch")
    closed = read(ordinary / "CLOSED.json")
    spawn = read(ordinary / "SPAWN.json")
    need(spawn["pid"] == closed["pid"] and not closed["forced"] and closed["exit_code"] == 0
         and closed["reader_closed"] and "human_eye_plugin.production_server" in spawn["argv"], "stdio custody")
    native = result["cleanup"]
    need(native["pid"] == result["pid"] and native["status"] == "pass" and native["exit_code"] == 0
         and native["process_reaped"] and not native["forced"] and not native["released_port"]["any_listener"]
         and native["source_unchanged"] and native["owned_copy_unchanged"] and native["original_addon_unchanged"],
         "owned Blender custody")
    need(digest(leaf / "native/input.blend") == result["source"]["sha256"], "armed input bytes changed")
    clocks = [read(ordinary / f"{row:03d}_CLOCK.json") for row in (1, 2, 3, 4)]
    t0, end = result["started_ns"], result["ended_ns"]
    wall = end - t0
    cursor = t0
    for clock in clocks:
        need(cursor <= clock["start_ns"] <= clock["received_ns"] <= end
             and not clock["client_response_deliberately_discarded"], "ordinary clock bounds")
        cursor = clock["received_ns"]
    stamps = {name: clock["received_ns"] - clock["start_ns"]
              for name, clock in zip(("initialize", "catalog", "observe", "measure"), clocks, strict=True)}
    sum_measured = sum(stamps.values()) + before["elapsed_ns"] + after["elapsed_ns"] + native["elapsed_ns"]
    need(sum_measured <= wall, "segmented cost exceeds full measured wall window")
    return measure, probes[0], {
        "wall_ns": wall, **{name + "_ns": number for name, number in stamps.items()},
        "before_probe_ns": before["elapsed_ns"], "after_probe_ns": after["elapsed_ns"],
        "blender_close_ns": native["elapsed_ns"], "remaining_setup_stdio_exit_and_inter_call_ns": wall - sum_measured,
        "measure_tx_bytes": clocks[-1]["tx_bytes"], "measure_rx_bytes": clocks[-1]["rx_bytes"],
        "actual_stdio_pid": closed["pid"], "ordinary_blender_pid": result["pid"],
    }


def supported_points(indices, triangles, seeds, hard):
    edges = defaultdict(set)
    for polygon in triangles:
        for left, right in combinations(map(int, polygon), 2):
            if left in indices and right in indices:
                edges[left].add(right)
                edges[right].add(left)
    queue = deque((int(starter) for starter in seeds if starter in indices and starter not in hard))
    visited = set(queue)
    while queue:
        for vertex in edges[queue.popleft()] - visited:
            visited.add(vertex)
            if vertex not in hard:
                queue.append(vertex)
    return visited


def verify_values(output, reg, profile, score, rd, cd):
    axes = np.asarray(reg["view_direction_outward"], dtype=np.float64)
    axes /= np.linalg.norm(axes)
    ref, current = rd["world"], cd["world"]
    scale = float(reg["units_m"]) * 1000
    ids = reg["source_vertices"]
    barycentric = reg["barycentric"]
    need(reg["source_triangle"] < len(rd["triangles"]) and rd["triangles"][reg["source_triangle"]].tolist() == ids
         and rd["loops"][reg["source_triangle"]].tolist() == reg["source_corner_loops"]
         and int(rd["polygons"][reg["source_triangle"]]) == reg["source_polygon"], "native source triangle")
    target_anchor = np.average(ref[ids], axis=0, weights=barycentric)
    curr_anchor = np.average(current[ids], axis=0, weights=barycentric)
    displacement = (ref - current) * scale
    axial = np.einsum("ij,j->i", displacement, axes)
    tangential = np.linalg.norm(np.cross(displacement, axes), axis=1)
    radius = np.linalg.norm((ref - target_anchor) * scale, axis=1)
    in_scope = set(map(int, np.flatnonzero(radius <= profile["read_radius_mm"])))
    hard = {name: set(rows) for name, rows in reg["hard_regions"].items()}
    protected = set().union(*hard.values())
    matching = supported_points(in_scope, rd["triangles"], ids, protected)
    passed = {i for i in matching if tangential[i] <= profile["lateral_limit_mm"]}
    need(output["coverage_points"] == len(in_scope) and output["coverage_known"] == len(passed)
         and output["coverage_unknown"] == len(in_scope - passed) and output["coverage"] ==
         ("complete" if len(in_scope) == len(passed) else "partial"), "point coverage mismatch")
    need(output["unknown_point_reasons"] == {"outside_connected_registered_skin": len(in_scope - matching),
            "lateral_or_nonfinite": len(matching - passed)}, "unknown point denominators")
    anchor_depth = float((target_anchor - curr_anchor) @ axes) * scale
    near(anchor_depth, output["target_depth_mm"], "signed anchor from independent native geometry")
    frozen_anchor_gap = anchor_depth - score["registered_barycentric_target_mm"]
    # An independently recast saved endpoint is admitted only if the original frozen quantity agrees.
    near(anchor_depth, score["registered_barycentric_target_mm"], "independent frozen anchor", tolerance=.002)
    need(np.allclose(output["reference"]["reference_anchor_world_mm"], target_anchor * scale, atol=2e-8, rtol=0)
         and np.allclose(output["anchor_current_world_mm"], curr_anchor * scale, atol=2e-8, rtol=0),
         "anchor coordinate reporting")
    need(output["reference"]["native_sample_set_sha256"] == arrays_digest(np.asarray(sorted(in_scope), dtype=np.int32)),
         "frozen sample hash mismatch")
    threshold = fsum((profile["tolerance_mm"], profile["evidence_error_mm"], 0.002))
    near(threshold, output["classification_threshold_mm"], "frozen threshold and native guard")
    for field in ("tolerance_mm", "evidence_error_mm", "lateral_limit_mm"):
        near(profile[field], output[field], field)
    writable = {i for i in set(reg["transition_vertices"]) & in_scope if radius[i] <= 1000 * reg["max_radius_m"]} - protected
    zones = {
        "permitted_write_region": writable,
        **{name: ids & in_scope for name, ids in hard.items()},
        "other_read_only_skin": in_scope - writable - protected,
    }
    counts = defaultdict(Counter)
    maximum_difference = 0.
    rows = output["points"]
    need([row["vertex"] for row in rows] == sorted(in_scope), "source point list")
    for row in rows:
        i = row["vertex"]
        zone, = (name for name, indexes in zones.items() if i in indexes)
        need(row["zone"] == zone, "wrong nominal write/protected/read-only membership")
        layer = "unmatched"
        if i in passed:
            layer = "remaining_dent" if axial[i] > threshold else "overshoot" if axial[i] < -threshold else "within_tolerance"
        counts[zone][layer] += 1
        need(row["classification"] == layer, f"different signed class at {i}")
        need(np.allclose(row["point_world_mm"], current[i] * scale, atol=2e-8, rtol=0), "native point display")
        if i in matching:
            near(axial[i], row["signed_target_mm"], f"{i} signed distance")
            near(tangential[i], row["lateral_mm"], f"{i} lateral motion")
            need(np.allclose(row["reference_point_world_mm"], ref[i] * scale, atol=2e-8, rtol=0), "reference point display")
            maximum_difference = max(maximum_difference, abs(axial[i] - row["signed_target_mm"]))
        else:
            need(all(row[field] is None for field in ("reference_point_world_mm", "signed_target_mm", "lateral_mm")),
                 "uncorroborated disconnected point received a depth")
    for name, stats in output["statistics"].items():
        expected = counts[name]
        group = zones[name]
        need(stats["points"] == len(group) and stats["known"] == len(group & passed) and
             stats["unknown"] == expected["unmatched"] and all(stats[k] == expected[k] for k in
             ("remaining_dent", "overshoot", "within_tolerance")), f"published aggregation for {name}")
    return {
        "target_depth_mm": output["target_depth_mm"], "anchor_delta_vs_frozen_score_mm": frozen_anchor_gap,
        "maximum_signed_point_difference_mm": maximum_difference, "checked_point_rows": len(rows),
        "known_points": len(passed), "unknown_points": len(in_scope - passed),
        "unknown_reasons": output["unknown_point_reasons"], "sample_pin": output["reference"]["native_sample_set_sha256"],
        "statistics": {name: dict(values) for name, values in counts.items()},
        "protected_positions_differing_from_reference": int(np.count_nonzero(
            np.any(ref[sorted(protected)] != current[sorted(protected)], axis=1))),
        "reference_anchor_mm": output["reference"]["reference_anchor_world_mm"],
    }


def audit(raw, run):
    batch = read(run / "RESULT.json")
    plan = read(pinned(batch["plan"]))
    inputs = read(pinned(plan["inputs"]))
    need([row["id"] for row in batch["rows"]] == [row["id"] for row in plan["rows"]], "frozen measurement slot order")
    rows = []
    geometry_comparisons = {}
    for result, job in zip(batch["rows"], plan["rows"], strict=True):
        leaf = run / result["id"]
        family, case = result["id"].split("_", 2)[:2]
        row = {"id": result["id"], "tool_status": result["status"], "note": None}
        try:
            need(result == read(leaf / "RESULT.json"), "measurement row differs from per-slot receipt")
            reg = read(pinned(job["registration"]))
            output, probe, costs = audited_route(leaf, result, reg)
            row["cost"] = costs
            native_case = inputs[family][case]
            cd_meta, cd = load_native(native_case["reader"])
            need(result["source"]["sha256"] == native_case["source"]["sha256"] == cd_meta["source_sha256"]
                 and cd_meta["pid"] != result["pid"], "same blend with independent native reader")
            need(probe["evaluated"] == sha256(cd["local"].astype(np.float32).tobytes()).hexdigest(),
                 "live evaluated points differ from independent readback")
            row["independent_native_pid"] = cd_meta["pid"]
            row["original_frame"] = cd_meta["frame"]
            profile = read(pinned(job["measurement"]))
            local_cfg = read(leaf / "REVIEW_SERVICE.json")["local_refine"]
            need(local_cfg["registration"] == reg, "different registration armed in production")
            active_profile = local_cfg["measurement"]
            if result["status"] == "client_error":
                row.update(audit="recorded_tool_failure", note=output.get("error"))
            elif profile["reference"] is None:
                need(active_profile == profile and output["status"] == "target_depth_unknown"
                     and output["target_depth_mm"] is None and output["writes"] == 0 and
                     "reference" not in output and not (leaf / "read_reference").exists()
                     and output["current_ring_estimate"]["basis"] == "current_mesh_only_not_a_qualified_target",
                     "hidden or absent reference became a target-depth success")
                row.update(audit="unknown_as_expected", current_ring_estimate=output["current_ring_estimate"])
            else:
                need(output["status"] == "measured" and output["writes"] == 0 and output["unit"] == "mm"
                     and output["frame"] == reg["frame"] == cd_meta["frame"]
                     and output["editable_control_layer"] == "shape_key"
                     and output["barycentric"] == reg["barycentric"], "missing millimetre measurement or native pose")
                configured = active_profile["reference"]
                original = profile["reference"]
                reference_file = Path(original["source_blend"])
                surf = Path(original["path"])
                reference_data = read(surf)
                need(digest(Path(configured["path"])) == digest(surf) == original["sha256"] ==
                     configured["sha256"] == output["reference"]["reference_sha256"] and
                     digest(Path(configured["source_blend"])) == digest(reference_file) ==
                     output["reference"]["source_blend_sha256"] == reference_data["source_blend_sha256"], "authorized reference bytes")
                need(output["reference"]["topology_sha256"] == reference_data["topology_sha256"]
                     == cd_meta["topology_sha256"] and output["reference"]["layer"] == "evaluated_main_skin"
                     and output["reference"]["correspondence"] == "same_source_native_vertex" and
                     output["reference"]["source"] == reference_data["same_source_identity"], "reference identity/layer")
                ref_meta = read(reference_file.parent / "read_reference" / "NATIVE.json")
                with np.load(reference_file.parent / "read_reference" / "NATIVE.npz", allow_pickle=False) as npz:
                    rd = {name: npz[name] for name in npz.files}
                need(ref_meta["pid"] != cd_meta["pid"] and ref_meta["pid"] != result["pid"]
                     and np.array_equal(rd["world"], np.asarray(reference_data["positions_world"]))
                     and np.array_equal(rd["matrix"], cd["matrix"])
                     and all(np.array_equal(rd[key], cd[key]) for key in ("triangles", "loops", "polygons")),
                     "reference does not match independent same-pose indexed source")
                score = read(pinned(native_case["strict_score"]))
                row.update(audit="native_values_match", comparison=verify_values(output, reg, profile, score, rd, cd))
                geometry_comparisons[result["id"]] = (output, result["pid"])
        except (KeyError, OSError, ValueError, TypeError, IndexError) as error:
            row.update(audit="audit_mismatch", note=str(error))
        rows.append(row)
    before = geometry_comparisons.get("richie_s21_samepose")
    after = geometry_comparisons.get("richie_s21_reopened")
    repeat = None
    if before and after:
        payload1, pid1 = before
        payload2, pid2 = after
        keys = ("evaluated_geometry_sha256", "reference", "target_depth_mm", "anchor_lateral_mm", "points", "statistics")
        repeat = {"distinct_normal_blender_pids": pid1 != pid2, "exact_remeasurement": all(
            payload1[key] == payload2[key] for key in keys), "blender_pids": [pid1, pid2]}
    anchor_drift = {}
    for family in ("richie", "face"):
        comparisons = [np.asarray(row["comparison"]["reference_anchor_mm"]) for row in rows if
                       row["id"].startswith(family) and row["audit"] == "native_values_match"]
        if comparisons:
            anchor_drift[family] = max((float(np.linalg.norm(b - a)) for a, b in combinations(comparisons, 2)), default=0.)
    return {"run": str(run), "source_receipt_sha256": digest(run / "RESULT.json"), "candidate": batch["product"],
            "sample_anchor_max_pairwise_drift_mm": anchor_drift, "readback_repeat": repeat,
            "actual_count": len(rows), "by_audit": dict(Counter(row["audit"] for row in rows)), "rows": rows,
            "scope": "native_value and raw ordinary receipt audit. Full wall includes setup, clients, calls and close."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.root, args.root / "runtime" / args.run)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
    print(json.dumps({"by_audit": report["by_audit"], "repeat": report["readback_repeat"],
                      "anchor_drift_mm": report["sample_anchor_max_pairwise_drift_mm"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
