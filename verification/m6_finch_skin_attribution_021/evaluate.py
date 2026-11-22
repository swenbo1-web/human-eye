"""Frozen native-edge strain and exact triangle contacts for M6 Finch 021.

No candidate generation, tuning, Blender access, or artistic acceptance gate.
The caller supplies actual evaluated coordinates in one consistent source frame.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import time
from typing import Any, Mapping

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
KERNEL_PATH = ROOT / "verification/m6_coupled_probe_001/evaluate.py"
_spec = importlib.util.spec_from_file_location("_finch021_exact_kernel", KERNEL_PATH)
KERNEL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(KERNEL)
SURFACE = KERNEL.surface
POSES = ("neutral", "arms_up", "reach_forward")


def digest(array: Any) -> str:
    a = np.ascontiguousarray(array)
    header = json.dumps([a.dtype.str, list(a.shape)], separators=(",", ":"))
    return hashlib.sha256(header.encode() + b"\0" + a.tobytes()).hexdigest()


def _points(value: Any, count: int | None = None) -> np.ndarray:
    a = np.asarray(value, dtype=np.float64)
    if a.ndim != 2 or a.shape[1] != 3 or not np.isfinite(a).all() or (count is not None and len(a) != count):
        raise ValueError("finite source-coordinate array (N,3) required")
    return a


def _indices(value: Any, count: int, name: str) -> np.ndarray:
    a = np.asarray(value)
    if a.ndim != 1 or (a.size and not np.issubdtype(a.dtype, np.integer)):
        raise ValueError(f"{name}: one-dimensional integer rows required")
    a = a.astype(np.int64)
    if len(np.unique(a)) != len(a) or (len(a) and (a.min() < 0 or a.max() >= count)):
        raise ValueError(f"{name}: duplicate or out-of-range row")
    return a


def _duplicate_rows(rows: np.ndarray) -> list[list[int]]:
    _, inverse, counts = np.unique(rows, axis=0, return_inverse=True, return_counts=True)
    return [np.flatnonzero(inverse == i).tolist() for i in np.flatnonzero(counts > 1)]


class ExactWork:
    """Instrument the verified predicates; no new implicit work/time budget."""
    def __init__(self, deadline: float | None = None):
        self.deadline = deadline
        self.started = time.perf_counter()
        self.cpu = time.process_time()
        self.counts = Counter()

    def consume(self, amount: int, stage: str) -> None:
        self.counts[stage] += amount
        if self.deadline is not None and time.perf_counter() > self.deadline:
            raise KERNEL.Stopped("caller_deadline")

    def summary(self) -> dict[str, Any]:
        return {"work_units": sum(self.counts.values()), "counts": dict(self.counts),
                "wall_s": time.perf_counter() - self.started, "cpu_s": time.process_time() - self.cpu,
                "implicit_pair_or_work_limit": None}


def _exact_geometry(vertices: np.ndarray, faces: np.ndarray, work: ExactWork) -> dict[str, Any]:
    values = vertices.tolist()
    factor = KERNEL.common_factor(values, [])
    points = []
    for point in values:
        work.consume(3, "exact_coordinate_conversion")
        points.append(KERNEL.integer_point(point, factor))
    triangles, normals, boxes = [], [], []
    for face in faces.tolist():
        work.consume(1, "exact_native_triangle_geometry")
        tri, normal, box = KERNEL.face_geometry(points, face)
        triangles.append(tri)
        normals.append(normal)
        boxes.append(box)
    return {"factor": factor, "vertices": points, "triangles": triangles,
            "normals": normals, "bounds": boxes,
            "valid": np.array([any(normal) for normal in normals], dtype=bool)}


def _domain_count(left: set[int], right: set[int]) -> int:
    shared = len(left & right)
    return len(left) * len(right) - shared * (shared + 1) // 2


def _domain_parts(left: set[int], right: set[int]):
    common = left & right
    a, b = left - common, right - common
    for x, y in ((a, b), (a, common), (b, common)):
        if x and y:
            yield sorted(x), sorted(y), False
    if len(common) > 1:
        yield sorted(common), sorted(common), True


def compile_registration(rest_vertices: Any, faces: Any, registration: Mapping[str, Any]) -> dict[str, Any]:
    """Freeze all edge rows and eligible original native triangle domains once."""
    rest = _points(rest_vertices)
    f = np.asarray(faces)
    edges = np.asarray(registration["edges"])
    for name, array, width in (("faces", f, 3), ("edges", edges, 2)):
        if array.ndim != 2 or array.shape[1] != width or not np.issubdtype(array.dtype, np.integer):
            raise ValueError(f"native {name} integer (N,{width}) required")
        if array.size and (array.min() < 0 or array.max() >= len(rest)):
            raise ValueError(f"native {name} references missing source vertex")
    f, edges = f.astype(np.int64), edges.astype(np.int64)
    if len(np.unique(np.sort(edges, axis=1), axis=0)) != len(edges):
        raise ValueError("duplicate native edge; preserve original unique mesh.edges order")
    length = np.linalg.norm(rest[edges[:, 1]] - rest[edges[:, 0]], axis=1)
    regions = {}
    for name, region in registration.get("regions", {}).items():
        if "edge_rows" in region:
            rows = _indices(region["edge_rows"], len(edges), f"region {name}")
        elif "vertex_ids" in region:
            ids = _indices(region["vertex_ids"], len(rest), f"region {name} vertex rows")
            rows = np.flatnonzero(np.isin(edges, ids).all(axis=1))
        else:
            raise ValueError(f"region {name} requires predeclared edge_rows or both-endpoint vertex_ids")
        regions[str(name)] = {"edge_rows": rows, "denominator_floor": 0.0, "category": "primary",
                              "selection": "frozen explicit edge rows" if "edge_rows" in region else "both endpoints in frozen vertex rows"}
    historical = registration.get("historical")
    historical_identity = None
    if historical is not None:
        source = _points(historical["source"], len(rest))
        comp = np.asarray(historical["component_ids"])
        if comp.shape != (len(rest),) or not np.issubdtype(comp.dtype, np.integer):
            raise ValueError("historical component labels must preserve source_components.json list numbering")
        minimum = float(historical.get("min_rest_edge_length", .03))
        if minimum != .03:
            raise ValueError("021 archived historical rule requires strict rest length > 0.03")
        ay, z = np.abs(source[:, 1]), source[:, 2]
        masks = {"historical_shoulder": (comp == 1) & (z > .74) & (ay > .065),
                 "historical_armpit": (comp == 1) & (z > .62) & (z < .75) & (ay > .055)}
        for name, mask in masks.items():
            if name in regions:
                raise ValueError("historical region name conflicts with primary region")
            rows = np.flatnonzero(mask[edges].all(axis=1) & (length > minimum))
            regions[name] = {"edge_rows": rows, "denominator_floor": 1e-8, "category": "historical_reproduction",
                             "selected_vertex_count": int(mask.sum()),
                             "selection": "source-space thresholds, component==1, both edge endpoints, strict native rest length > .03"}
        historical_identity = {"source_sha256": digest(source), "component_ids_sha256": digest(comp),
                               "source_coordinate_frame": "original binding_data source; thresholds never applied to native rest",
                               "component_numbering": "outer source_components.json list order, assigned native vertex rows",
                               "shoulder_rule": "component==1 and source.z>.74 and abs(source.y)>.065",
                               "armpit_rule": "component==1 and .62<source.z<.75 and abs(source.y)>.055",
                               "rest_edge_minimum_strict": .03, "ratio_denominator_floor": 1e-8}
    if not regions:
        raise ValueError("at least one frozen edge region required")
    rest_geometry = _exact_geometry(rest, f, ExactWork())
    valid = rest_geometry["valid"]
    groups = {str(name): set(_indices(rows, len(f), f"intersection group {name}").tolist())
              for name, rows in registration.get("intersection_groups", {}).items()}
    domains = {}
    for item in registration.get("intersection_domains", []):
        if isinstance(item, Mapping):
            left, right = item["left"], item["right"]
            name = str(item.get("name", f"{left}__{right}"))
        else:
            left, right = item
            name = f"{left}__{right}"
        if left not in groups or right not in groups or name in domains:
            raise ValueError("unknown contact group or duplicate frozen domain name")
        a, b = groups[left], groups[right]
        av, bv = {x for x in a if valid[x]}, {x for x in b if valid[x]}
        domains[name] = {"left_group": left, "right_group": right, "left": av, "right": bv,
                         "raw_domain_pairs": _domain_count(a, b), "pair_domain": _domain_count(av, bv),
                         "excluded_rest_degenerate_left": sorted(a - av),
                         "excluded_rest_degenerate_right": sorted(b - bv)}
    return {"rest": rest, "faces": f, "edges": edges, "rest_edge_lengths": length,
            "regions": regions, "groups": groups, "domains": domains,
            "rest_valid_triangles": valid, "historical": historical_identity,
            "unit": registration.get("unit", "unspecified_native_source_units"),
            "coordinate_frame": registration.get("coordinate_frame", "caller_supplied_consistent_native_frame")}


def edge_metrics(vertices: Any, compiled: Mapping[str, Any]) -> dict[str, Any]:
    xyz = _points(vertices, len(compiled["rest"]))
    edges, original = compiled["edges"], compiled["rest_edge_lengths"]
    current = np.linalg.norm(xyz[edges[:, 1]] - xyz[edges[:, 0]], axis=1)
    result = {}
    for name, region in compiled["regions"].items():
        rows = region["edge_rows"]
        valid = (original[rows] > 0) & (edges[rows, 0] != edges[rows, 1])
        selected = rows[valid]
        denominator = np.maximum(original[selected], region["denominator_floor"])
        ratios = current[selected] / denominator
        measured = {"p95_stretch_ratio": float(np.percentile(ratios, 95, method="linear")),
                    "maximum_stretch_ratio": float(ratios.max()),
                    "p05_compression_ratio": float(np.percentile(ratios, 5, method="linear")),
                    "minimum_ratio": float(ratios.min()), "median_ratio": float(np.median(ratios))} if len(ratios) else {
                        "p95_stretch_ratio": None, "maximum_stretch_ratio": None,
                        "p05_compression_ratio": None, "minimum_ratio": None, "median_ratio": None}
        result[name] = {"status": "measured" if len(rows) and valid.all() else "partial" if len(selected) else "unknown",
                        "frozen_edge_count": len(rows), "valid_frozen_edge_count": len(selected),
                        "excluded_zero_length_or_self_edge_rows": rows[~valid].tolist(),
                        "scored_edge_rows": selected.tolist(), "length_ratios_same_row_order": ratios.tolist(),
                        **measured, "ratio_definition": "evaluated length / original rest length; historical floor only where registered",
                        "percentile_method": "numpy linear", "zero_posed_length_included_as_compression": True}
    return result


def _separated(geometry: Mapping[str, Any], pair: tuple[int, int]) -> bool:
    a, b = (geometry["bounds"][i] for i in pair)
    return any(a[1][k] < b[0][k] or b[1][k] < a[0][k] for k in range(3))


def _contact_record(pair, witness, geometry, faces, source_ids, polygon_ids):
    left, right = pair
    shared = sorted(set(faces[left].tolist()) & set(faces[right].tolist()))
    dimension = SURFACE.dimension(witness)
    relation = SURFACE.relation(witness, geometry["triangles"][left], geometry["triangles"][right])
    return {"triangle_rows": list(pair),
            "native_polygon_rows": [int(polygon_ids[x]) for x in pair] if polygon_ids is not None else None,
            "source_triangle_vertex_ids": [source_ids[faces[x]].tolist() for x in pair],
            "shared_source_vertex_ids": source_ids[shared].tolist(), "dimension": dimension, "relation": relation,
            "proper_transverse_crossing": relation == "transverse_crossing",
            "boundary_contact": relation == "boundary_contact",
            "beyond_shared_native_simplex": True,
            "intersection_vertices_exact_source_units": [[str(Fraction(component) / geometry["factor"]) for component in point]
                                                         for point in witness]}


def scan_domain(geometry: Mapping[str, Any], faces: np.ndarray, domain: Mapping[str, Any],
                source_ids: np.ndarray, polygon_ids: np.ndarray | None = None,
                deadline: float | None = None) -> dict[str, Any]:
    """Exact original pair-domain scan, separating legal adjacency and contact."""
    work = ExactWork(deadline)
    left, right = domain["left"], domain["right"]
    valid = geometry["valid"]
    a, b = {i for i in left if valid[i]}, {i for i in right if valid[i]}
    valid_domain = _domain_count(a, b)
    invalid_pair_count = domain["pair_domain"] - valid_domain
    stats = {"node_pair_visits": 0, "leaf_pair_visits": 0, "aabb_pruned_pairs": 0}
    candidates = []
    candidate_complete = True
    reason = None
    trees = {}
    try:
        for first, second, self_pair in _domain_parts(a, b):
            def tree(ids):
                key = tuple(ids)
                if key not in trees:
                    trees[key] = SURFACE._bvh(geometry["bounds"], work, list(ids))
                return trees[key]
            one = tree(first)
            two = one if self_pair else tree(second)
            candidates.extend(SURFACE.candidate_pairs(geometry["bounds"], 0, work, stats, roots=(one, two)))
    except KERNEL.Stopped as error:
        candidate_complete, reason = False, str(error)
    candidates = [tuple(sorted(pair)) for pair in candidates]
    if len(set(candidates)) != len(candidates) or any(x == y for x, y in candidates):
        raise AssertionError("duplicate or self pair in disjoint frozen-domain decomposition")
    candidates.sort()
    if candidate_complete and len(candidates) + stats["aabb_pruned_pairs"] != valid_domain:
        raise AssertionError("exact BVH pair-domain accounting")
    intersections, legal, empty, classified = {}, [], [], set()
    for pair in candidates:
        try:
            work.consume(1, "exact_native_pair")
            x, y = pair
            witness = SURFACE.intersection(geometry["triangles"][x], geometry["triangles"][y], work)
            if not witness:
                empty.append(pair)
            else:
                shared = sorted(set(faces[x].tolist()) & set(faces[y].tolist()))
                if SURFACE.legal_simplex(witness, shared, geometry["vertices"]):
                    legal.append(pair)
                else:
                    intersections[pair] = _contact_record(pair, witness, geometry, faces, source_ids, polygon_ids)
            classified.add(pair)
        except KERNEL.Stopped as error:
            reason = str(error)
            break
    unknown_valid_count = valid_domain - stats["aabb_pruned_pairs"] - len(classified)
    total_unknown = invalid_pair_count + unknown_valid_count
    complete = candidate_complete and total_unknown == 0
    result = {"status": "complete" if complete else "unknown", "scan_complete": complete,
              "pair_domain_identity_sha256": hashlib.sha256(json.dumps(
                  [sorted(left), sorted(right)], separators=(",", ":")).encode()).hexdigest(),
              "candidate_complete": candidate_complete, "reason": reason or ("pose_degenerate_native_triangles" if invalid_pair_count else None),
              "frozen_pair_domain": domain["pair_domain"], "currently_valid_pair_domain": valid_domain,
              "pose_degenerate_left_triangle_rows": sorted(left - a),
              "pose_degenerate_right_triangle_rows": sorted(right - b),
              "unknown_due_pose_degenerate_pairs": invalid_pair_count,
              "unknown_due_incomplete_valid_scan_pairs": unknown_valid_count, "unknown_pair_count": total_unknown,
              "spatial_candidates": len(candidates), "aabb_certified_disjoint_pairs": stats["aabb_pruned_pairs"],
              "completed_exact_pair_tests": len(classified), "legal_shared_simplex_pair_count": len(legal),
              "legal_shared_simplex_pairs": [list(x) for x in legal], "exact_empty_pair_count": len(empty),
              "extra_intersection_count": len(intersections),
              "counts_by_relation": dict(Counter(x["relation"] for x in intersections.values())),
              "intersections": list(intersections.values()), "spatial_work": stats, "work": work.summary(),
              "exact_integer_factor_exponent": geometry["factor"].bit_length() - 1,
              "metric_conversion": "none; positive power-of-two integer frame preserves supplied binary64 coordinates exactly",
              "_intersections": intersections, "_classified": classified,
              "_geometry": geometry}
    return result


def _pair_state(scan, pair):
    if pair in scan["_intersections"]:
        return "extra"
    geometry = scan["_geometry"]
    if not all(geometry["valid"][i] for i in pair):
        return "unknown_pose_degenerate"
    if pair in scan["_classified"] or _separated(geometry, pair) or scan["scan_complete"]:
        return "no_extra"
    return "unknown_incomplete_scan"


def intersection_delta(before, after) -> dict[str, Any]:
    if before["pair_domain_identity_sha256"] != after["pair_domain_identity_sha256"]:
        raise ValueError("intersection delta requires identical frozen native pair domains")
    old, new = before["_intersections"], after["_intersections"]
    retained = sorted(set(old) & set(new))
    definite_new, definite_resolved, ambiguous_new, ambiguous_resolved = [], [], [], []
    for pair in sorted(set(new) - set(old)):
        state = _pair_state(before, pair)
        (definite_new if state == "no_extra" else ambiguous_new).append(
            {"pair": list(pair), "before_state": state, "after": new[pair]})
    for pair in sorted(set(old) - set(new)):
        state = _pair_state(after, pair)
        (definite_resolved if state == "no_extra" else ambiguous_resolved).append(
            {"pair": list(pair), "after_state": state, "before": old[pair]})
    complete = before["scan_complete"] and after["scan_complete"]
    changed = [{"pair": list(p), "before": old[p], "after": new[p]} for p in retained
               if (old[p]["dimension"], old[p]["relation"]) != (new[p]["dimension"], new[p]["relation"])]
    return {"status": "complete" if complete else "unknown", "comparison_complete": complete,
            "same_frozen_pair_domain": before["frozen_pair_domain"] == after["frozen_pair_domain"],
            "original_extra_pair_count": len(old), "after_extra_pair_count": len(new),
            "retained_original_pairs": [list(p) for p in retained], "retained_original_pair_count": len(retained),
            "definite_new": definite_new, "definite_new_count": len(definite_new),
            "definite_resolved": definite_resolved, "definite_resolved_count": len(definite_resolved),
            "after_extra_with_unknown_before": ambiguous_new, "before_extra_with_unknown_after": ambiguous_resolved,
            "retained_relation_changes": changed,
            "no_new_extra_intersections": False if definite_new else True if complete else None,
            "no_after_extra_intersections": False if new else True if after["scan_complete"] else None,
            "original_contacts_are_not_new_weight_damage": True,
            "boundary_contacts_reported_separately_from_proper_crossings": True}


def _public_scan(scan):
    return {key: value for key, value in scan.items() if not key.startswith("_")}


def evaluate_conditions(rest_vertices: Any, faces: Any, conditions: Mapping[str, Mapping[str, Any]],
                        registration: Mapping[str, Any], *, source_ids: Any = None,
                        triangle_polygon_ids: Any = None, deadline_s: float | None = None,
                        original_condition: str = "original") -> dict[str, Any]:
    """Evaluate actual original/historical/smooth pose arrays on frozen domains.

    conditions[name][pose] is Nx3 or {vertices, optional faces/source_ids}. All
    three actual evaluated poses are required; neutral is never replaced by rest.
    ``registration`` contains native edges, regions {edge_rows}, intersection_groups
    {triangle rows}, intersection_domains [{name,left,right}], unit/frame, and
    optional historical {source,component_ids,min_rest_edge_length:.03}.
    """
    started, cpu = time.perf_counter(), time.process_time()
    compiled = compile_registration(rest_vertices, faces, registration)
    rest, f = compiled["rest"], compiled["faces"]
    ids = np.arange(len(rest), dtype=np.int64) if source_ids is None else np.asarray(source_ids)
    if ids.shape != (len(rest),) or not np.issubdtype(ids.dtype, np.integer) or len(np.unique(ids)) != len(ids):
        raise ValueError("unique native source_ids required")
    polygon = None if triangle_polygon_ids is None else np.asarray(triangle_polygon_ids)
    if polygon is not None and (polygon.shape != (len(f),) or not np.issubdtype(polygon.dtype, np.integer)):
        raise ValueError("native triangle_polygon_ids shape/type mismatch")
    if original_condition not in conditions:
        raise ValueError("original reference condition missing")
    deadline = None if deadline_s is None else started + float(deadline_s)
    report_conditions, scans, failures = {}, {}, []
    for name, poses in conditions.items():
        if any(pose not in poses for pose in POSES):
            raise ValueError(f"{name}: all actual neutral/arms_up/reach_forward poses required")
        report_conditions[name], scans[name] = {}, {}
        for pose in POSES:
            packet = poses[pose]
            external_identity = {"faces_provided": False, "source_ids_provided": False,
                                 "coordinate_frame_provided": False, "unit_provided": False,
                                 "actual_readback_topology_verification": "external_to_this_bare_array_input"}
            if isinstance(packet, Mapping):
                for key in ("coordinate_frame", "unit"):
                    if key in packet:
                        if packet[key] != compiled[key]:
                            raise ValueError(f"{name}/{pose}: inconsistent {key}")
                        external_identity[key + "_provided"] = True
                if "faces" in packet:
                    if not np.array_equal(packet["faces"], f):
                        raise ValueError(f"{name}/{pose}: actual native triangle rows changed")
                    external_identity["faces_provided"] = True
                if "source_ids" in packet:
                    if not np.array_equal(packet["source_ids"], ids):
                        raise ValueError(f"{name}/{pose}: actual source vertex ID order changed")
                    external_identity["source_ids_provided"] = True
                packet = packet["vertices"]
            xyz = _points(packet, len(rest))
            row = {"vertices_sha256": digest(xyz), "edge_regions": edge_metrics(xyz, compiled),
                   "input_identity_checks": external_identity, "intersection_domains": {}}
            try:
                geometry = _exact_geometry(xyz, f, ExactWork(deadline))
                for domain_name, domain in compiled["domains"].items():
                    scan = scan_domain(geometry, f, domain, ids, polygon, deadline)
                    scans[name].setdefault(pose, {})[domain_name] = scan
                    row["intersection_domains"][domain_name] = _public_scan(scan)
            except (KERNEL.Stopped, ValueError) as error:
                # Coordinate bit-budget/deadline failures cannot certify contacts.
                if not isinstance(error, KERNEL.Stopped) and str(error) != "coordinate_bit_budget":
                    raise
                failures.append({"condition": name, "pose": pose, "reason": str(error)})
                for domain_name in compiled["domains"]:
                    row["intersection_domains"].setdefault(domain_name, {"status": "unknown", "scan_complete": False,
                                                                          "reason": str(error)})
            report_conditions[name][pose] = row
    comparisons = {}
    for name in conditions:
        if name == original_condition:
            continue
        comparisons[name] = {}
        for pose in POSES:
            before, after = report_conditions[original_condition][pose], report_conditions[name][pose]
            edges = {}
            for region in compiled["regions"]:
                first, last = before["edge_regions"][region], after["edge_regions"][region]
                edges[region] = {"same_scored_edge_rows": first["scored_edge_rows"] == last["scored_edge_rows"],
                                 "frozen_edge_count": first["frozen_edge_count"],
                                 "valid_frozen_edge_count": first["valid_frozen_edge_count"],
                                 "after_minus_original": {field: last[field] - first[field] if first[field] is not None else None
                                                          for field in ("p95_stretch_ratio", "maximum_stretch_ratio", "p05_compression_ratio")}}
            contacts = {}
            for domain in compiled["domains"]:
                first = scans[original_condition].get(pose, {}).get(domain)
                last = scans[name].get(pose, {}).get(domain)
                contacts[domain] = intersection_delta(first, last) if first and last else {
                    "status": "unknown", "comparison_complete": False, "reason": "one_or_both_exact_scans_unavailable",
                    "no_new_extra_intersections": None}
            comparisons[name][pose] = {"edge_regions": edges, "intersection_domains": contacts,
                                       "role": "primary" if pose == "arms_up" else "retention_observation"}
    regions = {name: {**{k: v for k, v in value.items() if k != "edge_rows"},
                       "edge_rows": value["edge_rows"].tolist(), "edge_rows_sha256": digest(value["edge_rows"]),
                       "source_edge_endpoint_ids": ids[compiled["edges"][value["edge_rows"]]].tolist(),
                       "rest_edge_lengths": compiled["rest_edge_lengths"][value["edge_rows"]].tolist()}
               for name, value in compiled["regions"].items()}
    domains = {name: {**{k: v for k, v in value.items() if k not in ("left", "right")},
                       "eligible_left_triangle_rows": sorted(value["left"]),
                       "eligible_right_triangle_rows": sorted(value["right"])} for name, value in compiled["domains"].items()}
    incomplete = any(not scan["scan_complete"] for condition in scans.values()
                     for pose in condition.values() for scan in pose.values())
    result = {"schema": "m6-finch-skin-attribution-021-evaluation-v1", "status": "observed" if not failures and not incomplete else "partial",
              "intersection_execution": "executed_registered_domains" if compiled["domains"] else "not_run_no_registered_domains",
              "coordinate_frame": compiled["coordinate_frame"], "unit": compiled["unit"],
              "identity": {"rest_sha256": digest(rest), "native_faces_sha256": digest(f), "source_ids_sha256": digest(ids),
                           "source_ids_supplied_by_caller": source_ids is not None,
                           "native_edges_original_order_sha256": digest(compiled["edges"]),
                           "kernel_source_sha256": hashlib.sha256(KERNEL_PATH.read_bytes()).hexdigest(),
                           "predicate_source_sha256": hashlib.sha256((ROOT / "human_eye_plugin/surface_geometry.py").read_bytes()).hexdigest()},
              "frozen_regions": regions, "historical_rule": compiled["historical"], "frozen_intersection_domains": domains,
              "rest_degenerate_triangle_rows": np.flatnonzero(~compiled["rest_valid_triangles"]).tolist(),
              "native_triangle_anomalies": {"ordered_duplicate_triangle_row_groups": _duplicate_rows(f),
                                            "same_vertex_set_triangle_row_groups": _duplicate_rows(np.sort(f, axis=1)),
                                            "duplicate_native_rows_preserved_in_domains": True},
              "conditions": report_conditions, "comparisons_to_original": comparisons, "ordinary_failures": failures,
              "interpretation": {"edge_denominators": "same original native edge rows and rest lengths for every condition and pose",
                                 "triangle_denominators": "same frozen unordered native pair domain; rest exact degenerates excluded and disclosed; pose degeneracies remain unknown",
                                 "domains_can_overlap": "counts per declared domain; do not sum as unique global pairs",
                                 "contact_predicate": "exact dyadic saved binary64 coordinates, zero tolerance; extra contact beyond shared native simplex",
                                 "proper_vs_contact": "transverse_crossing/coplanar_overlap/boundary_contact separated; legal adjacency excluded explicitly",
                                 "neutral": "actual evaluated neutral supplied by caller, never substituted by identity/rest",
                                 "native_mapping": "array/source identity only; independent saved Blender scene/weight readback remains caller responsibility",
                                 "artistic_acceptance": "not_inferred", "next_batch_qualification": "not_inferred"},
              "wall_s": time.perf_counter() - started, "cpu_s": time.process_time() - cpu}
    json.dumps(result, allow_nan=False)
    return result


def self_test() -> dict[str, Any]:
    # Two triangles initially separated; the second moves through the first.
    rest = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [.5, .5, 1], [.5, 1, 1], [1, .5, 1]], dtype=float)
    faces = np.array([[0, 1, 2], [3, 4, 5]])
    edges = np.array([[0, 1], [1, 2], [0, 2], [3, 4], [4, 5], [3, 5]])
    altered = rest.copy()
    altered[3:, 2] = [-1, 1, 1]
    conditions = {name: {pose: vertices.copy() for pose in POSES}
                  for name, vertices in [("original", rest), ("historical", altered), ("smooth", rest)]}
    source = np.array([[0, .1, .8], [0, .1, .8], [0, .1, .8], [0, .1, .7], [0, .1, .7], [0, .1, .7]])
    registration = {"edges": edges, "regions": {"main": {"edge_rows": [0, 1, 2, 3, 4, 5]}},
                    "historical": {"source": source, "component_ids": np.ones(6, dtype=int), "min_rest_edge_length": .03},
                    "intersection_groups": {"sleeve": [0], "inner": [1]},
                    "intersection_domains": [{"name": "cross", "left": "sleeve", "right": "inner"}], "unit": "synthetic"}
    result = evaluate_conditions(rest, faces, conditions, registration)
    for pose in POSES:
        delta = result["comparisons_to_original"]["historical"][pose]["intersection_domains"]["cross"]
        assert delta["definite_new_count"] == 1 and delta["no_new_extra_intersections"] is False
        assert delta["definite_new"][0]["after"]["relation"] == "transverse_crossing"
        assert result["comparisons_to_original"]["smooth"][pose]["intersection_domains"]["cross"]["no_new_extra_intersections"] is True
    assert len(result["frozen_regions"]["historical_shoulder"]["edge_rows"]) == 3
    assert len(result["frozen_regions"]["historical_armpit"]["edge_rows"]) == 3
    # Retain an original crossing and then resolve it, on the same native pair.
    compiled = compile_registration(rest, faces, registration)
    domain = compiled["domains"]["cross"]
    scan = scan_domain(_exact_geometry(altered, faces, ExactWork()), faces, domain, np.arange(6))
    retained = intersection_delta(scan, scan)
    assert retained["retained_original_pair_count"] == 1 and retained["definite_new_count"] == 0
    clear = scan_domain(_exact_geometry(rest, faces, ExactWork()), faces, domain, np.arange(6))
    assert intersection_delta(scan, clear)["definite_resolved_count"] == 1
    # A degenerate candidate cannot be credited with resolving a prior crossing.
    degenerate = altered.copy()
    degenerate[3:] = [0, 0, 1]
    invalid = scan_domain(_exact_geometry(degenerate, faces, ExactWork()), faces, domain, np.arange(6))
    assert invalid["unknown_due_pose_degenerate_pairs"] == 1
    assert len(intersection_delta(scan, invalid)["before_extra_with_unknown_after"]) == 1
    # Overlapping group domains have no duplicate/self pair, correct fixed denominator.
    assert _domain_count({0, 1, 2}, {1, 2, 3}) == 6
    combined = []
    for a, b, same in _domain_parts({0, 1, 2}, {1, 2, 3}):
        combined += [tuple(sorted((x, y))) for x in a for y in b if not same or x < y]
    assert len(set(combined)) == len(combined) == 6
    # Shared edge contact is legal adjacency, not a new crossing.
    quad = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
    qfaces = np.array([[0, 1, 2], [0, 2, 3]])
    qreg = {"edges": np.array([[0, 1]]), "regions": {"r": {"edge_rows": [0]}},
            "intersection_groups": {"all": [0, 1]}, "intersection_domains": [["all", "all"]]}
    qc = compile_registration(quad, qfaces, qreg)
    qs = scan_domain(_exact_geometry(quad, qfaces, ExactWork()), qfaces, qc["domains"]["all__all"], np.arange(4))
    assert qs["legal_shared_simplex_pair_count"] == 1 and qs["extra_intersection_count"] == 0
    # Geometrically coincident points with distinct IDs are extra boundary contact.
    touch = np.vstack([rest[:3], [[0, 0, 0], [0, 0, 1], [0, -1, 1]]])
    ts = scan_domain(_exact_geometry(touch, faces, ExactWork()), faces, domain, np.arange(6))
    assert ts["extra_intersection_count"] == 1
    assert ts["intersections"][0]["boundary_contact"] and not ts["intersections"][0]["proper_transverse_crossing"]
    # Partial group overlap exercises exact BVH accounting, not just its formula.
    separate = np.concatenate([rest[:3] + [0, 0, 3 * i] for i in range(4)])
    sf = np.arange(12).reshape(4, 3)
    sr = {"edges": np.array([[0, 1]]), "regions": {"r": {"edge_rows": [0]}},
          "intersection_groups": {"a": [0, 1, 2], "b": [1, 2, 3]}, "intersection_domains": [["a", "b"]]}
    sc = compile_registration(separate, sf, sr)
    ss = scan_domain(_exact_geometry(separate, sf, ExactWork()), sf, sc["domains"]["a__b"], np.arange(12))
    assert ss["scan_complete"] and ss["frozen_pair_domain"] == ss["aabb_certified_disjoint_pairs"] == 6
    limited = evaluate_conditions(rest, faces, conditions, registration, deadline_s=0)
    assert limited["status"] == "partial" and limited["ordinary_failures"]
    assert limited["comparisons_to_original"]["historical"]["arms_up"]["intersection_domains"]["cross"]["no_new_extra_intersections"] is None
    return {"status": "pass", "synthetic_only": True,
            "checks": ["same frozen edge denominators", "archived source-space rules", "new/retained/resolved exact crossing",
                       "pose-degenerate unknown", "overlapping group accounting", "shared native simplex exclusion",
                       "nonadjacent boundary contact classification", "caller deadline remains unknown"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if not args.self_test:
        parser.error("import evaluate_conditions for authorized actual arrays; --self-test uses synthetic data only")
    print(json.dumps(self_test(), ensure_ascii=False, allow_nan=False))
