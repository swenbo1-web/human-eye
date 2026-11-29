"""Build and solve public-reference inequalities for the currently observed contour."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
PYTHON = Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
WORKER = HERE / "qp_worker.py"
MARGIN_PX = 1.0
ROWS_PER_CHUNK = 1024


def projected_edges(positions, faces, first_row, stop_row):
    """Return stable undirected edge keys, all triangle owners, and row crossings."""
    paired = faces[:, ((0, 1), (1, 2), (2, 0))].reshape(-1, 2)
    keys, inverse = np.unique(np.sort(paired, axis=1), return_inverse=True, axis=0)
    inverses = inverse.reshape(-1).astype(np.int64)
    owners = (np.argsort(inverses, kind="stable") // 3).astype(np.int32)
    owner_offsets = np.r_[0, np.cumsum(np.bincount(inverses, minlength=len(keys)))]
    segments = positions[keys, :2]
    # Any secondary or rear silhouette source may become exposed after the front edge moves.
    lo = np.minimum(segments[:, 0, 1], segments[:, 1, 1])
    hi = np.maximum(segments[:, 0, 1], segments[:, 1, 1])
    crosses = np.flatnonzero((hi >= first_row + .5) & (lo < stop_row + .5))
    edge_numbers, rows, t_values = [], [], []
    sample_count = 0
    for batch in range(0, len(crosses), ROWS_PER_CHUNK):
        selected = crosses[batch:batch + ROWS_PER_CHUNK]
        low = np.clip(np.ceil(lo[selected] - .5), first_row, stop_row).astype(np.int32)
        high = np.clip(np.ceil(hi[selected] - .5), first_row, stop_row).astype(np.int32)
        counts = high - low
        count = int(counts.sum())
        if count:
            sample_count += count
            if sample_count > 2_000_000:
                raise ValueError("row_crossing_work_budget")
            numbered = np.repeat(np.arange(len(selected), dtype=np.int32), counts)
            offsets = np.r_[0, np.cumsum(counts[:-1], dtype=np.int64)]
            y = low[numbered] + np.arange(count) - offsets[numbered]
            edge_id = selected[numbered]
            a, b = segments[edge_id, 0, 1], segments[edge_id, 1, 1]
            t = (y + .5 - a) / (b - a)
            edge_numbers.append(edge_id)
            rows.append(y)
            t_values.append(t)
        # Closed horizontal edge on a sample line contributes both endpoint extrema.
        horizontal = (lo[selected] == hi[selected]) & (lo[selected] - .5 == np.floor(lo[selected] - .5))
        if np.any(horizontal):
            line_ids = selected[horizontal]
            line_rows = np.floor(lo[line_ids]).astype(np.int32)
            valid = (line_rows >= first_row) & (line_rows < stop_row)
            edge_numbers.append(np.repeat(line_ids[valid], 2))
            rows.append(np.repeat(line_rows[valid], 2))
            t_values.append(np.tile([0.0, 1.0], np.count_nonzero(valid)))
            sample_count += int(2 * np.count_nonzero(valid))
    if not edge_numbers:
        raise ValueError("no_local_edge_crossings")
    return keys, owners, owner_offsets, np.concatenate(edge_numbers), np.concatenate(rows), np.concatenate(t_values)


def run_qp(variables, caps, endpoints, weights, rhs, folder):
    request = {"count": len(variables), "cap": float(caps), "endpoints": endpoints.tolist(),
               "coefficients": weights.tolist(), "rhs": rhs.tolist()}
    raw = json.dumps(request, allow_nan=False, separators=(",", ":")).encode()
    with (folder / "QP_REQUEST.json").open("xb") as handle:
        handle.write(raw)
    argv = [str(PYTHON), "-I", "-B", str(WORKER)]
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    start = perf_counter_ns()
    completed = subprocess.run(argv, env=env, input=raw, capture_output=True, timeout=25,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    elapsed = perf_counter_ns() - start
    (folder / "QP_STDERR.bin").write_bytes(completed.stderr)
    (folder / "QP_STDOUT.bin").write_bytes(completed.stdout)
    if completed.returncode or not completed.stdout:
        raise RuntimeError("owned_local_qp_worker_failed")
    result = json.loads(completed.stdout)
    result.update(worker_wall_ns=elapsed, worker_argv=argv, worker_returncode=completed.returncode)
    return result


def write_details(folder, keys, owners, offsets, edge_ids, rows, weights, excess, adjusted, irreducible,
                  vertices, allow, selected, current_x, shifts):
    with (folder / "CONSTRAINTS.npz").open("xb") as handle:
        np.savez_compressed(handle, edge_native_vertices=keys, edge_owner_triangle_rows=owners,
            edge_owner_offsets=offsets, crossing_edge_indices=edge_ids, crossing_image_rows=rows,
            crossing_endpoint_weights=weights, signed_before_excess_px=excess,
            qp_rhs_with_irreducible_slack_px=adjusted, required_slack_per_row_px=irreducible,
            editable_native_vertices=vertices, crossing_eligible_endpoint_flags=allow,
            qp_crossing_mask=selected, current_crossing_px=current_x, solved_source_shift_px=shifts)


def solve(pixels, faces, current, reference, region, max_delta_px, work):
    """Select only individually supported vertices and compute inward displacements."""
    region_side = region["edge"]
    outward = -1.0 if region_side == 0 else 1.0
    if region["correction_sign"] != -outward:
        return None, {"reason": "single_front_view_does_not_support_recess_reconstruction"}
    first, stop = region["begin"], region["end"]
    height = len(reference)
    rows_for_vertex = np.floor(pixels[:, 1]).astype(np.int64)
    valid = (rows_for_vertex >= 0) & (rows_for_vertex < height)
    threshold = np.full(len(pixels), np.nan)
    threshold[valid] = reference[rows_for_vertex[valid], region_side]
    x0, y0, x1, y1 = region["window"]
    x, y = pixels[:, 0], pixels[:, 1]
    exterior_vertex = outward * (x - threshold)
    allowed = (valid & np.isfinite(threshold) & (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
               & (exterior_vertex > MARGIN_PX))
    vertex_ids = np.flatnonzero(allowed)
    if not len(vertex_ids):
        return None, {"reason": "no_native_vertices_supported_outside_reference"}
    if len(vertex_ids) > min(2400, len(pixels) // 8):
        return None, {"reason": "native_candidate_scope_exceeds_existing_bound"}

    opened = perf_counter_ns()
    keys, owners, offsets, edge_ids, rows, t = projected_edges(pixels, faces, first, stop)
    keep = np.isfinite(reference[rows, region_side])
    edge_ids, rows, t = edge_ids[keep], rows[keep], t[keep]
    weights = np.column_stack((1. - t, t))
    endpoints = keys[edge_ids]
    if not len(endpoints) or np.any(weights < -1e-12) or np.any(weights > 1 + 1e-12):
        raise ValueError("local_edge_sample_weights_or_domain_invalid")
    weights = np.clip(weights, 0., 1.)
    current_x = np.sum(x[endpoints] * weights, axis=1)
    excess = outward * (current_x - reference[rows, region_side])
    # Include the public tolerance band and all more-outward edges regardless of depth.
    # Inward moves cannot make an omitted edge violate an upper envelope.
    in_band = excess >= -MARGIN_PX
    edge_ids, rows, weights, endpoints, current_x, excess = (a[in_band] for a in
        (edge_ids, rows, weights, endpoints, current_x, excess))
    if not len(endpoints):
        return None, {"reason": "observed_deviation_has_no_supporting_edges"}
    flags = allowed[endpoints]
    unadjusted_rhs = excess - MARGIN_PX
    movement_at_cap = np.sum(weights * flags, axis=1) * max_delta_px
    row_floor = np.zeros(height)
    np.maximum.at(row_floor, rows, np.maximum(unadjusted_rhs - movement_at_cap, 0))
    rhs = np.minimum(unadjusted_rhs - row_floor[rows], movement_at_cap)
    needs_constraint = rhs > 0.
    shift = np.zeros(len(pixels))
    local_ids = np.full(len(pixels), -1, dtype=np.int32)
    local_ids[vertex_ids] = np.arange(len(vertex_ids))
    assembly = perf_counter_ns() - opened
    if np.any(needs_constraint):
        result = run_qp(vertex_ids, max_delta_px, local_ids[endpoints[needs_constraint]],
                        weights[needs_constraint], rhs[needs_constraint], work)
    else:
        result = {"status": "solved", "shift": [0.] * len(vertex_ids), "iterations": 0,
                  "solver_note": "all_excess_irreducible_at_frozen_support"}
    if result["status"] == "solved":
        local_shift = np.asarray(result["shift"], dtype=np.float64)
        if (local_shift.shape != (len(vertex_ids),) or not np.isfinite(local_shift).all()
                or np.any(local_shift < -1e-9) or np.any(local_shift > max_delta_px + 1e-9)):
            raise ValueError("qp_return_outside_frozen_bounds")
        shift[vertex_ids] = np.clip(local_shift, 0., max_delta_px)
        after_excess = excess - np.sum(weights * shift[endpoints], axis=1)
        residual = np.maximum(after_excess - MARGIN_PX, 0)
        if np.max(residual - row_floor[rows]) > 1e-6:
            result["status"] = "unknown"
            result["solver_note"] = "primal_edge_check_failed"
    else:
        residual = np.maximum(unadjusted_rhs, 0)
    row_residual = np.zeros(height)
    np.maximum.at(row_residual, rows, residual)
    row_before = np.zeros(height)
    np.maximum.at(row_before, rows, np.maximum(unadjusted_rhs, 0))
    row_reasons = []
    for row in np.flatnonzero(row_floor > 1e-8):
        options = (rows == row) & (np.abs(unadjusted_rhs - movement_at_cap - row_floor[row]) <= 1e-8)
        limit = np.flatnonzero(options)
        row_reasons.append({"row": int(row), "unavoidable_excess_px": float(row_floor[row]),
            "limiting_edges": keys[edge_ids[limit]].tolist(),
            "reasons": ["caps" if float(weight @ flag) > 0 else "both_effective_endpoints_locked"
                        for weight, flag in zip(weights[limit], flags[limit], strict=True)]})
    write_details(work, keys, owners, offsets, edge_ids, rows, weights, excess, rhs, row_floor,
                  vertex_ids, flags, needs_constraint, current_x, shift)
    summary = {"reason": "bounded_source_edge_solution" if result["status"] == "solved" else "edge_qp_unknown",
        "assembly_ns": assembly, "eligible_source_vertices": len(vertex_ids),
        "scope_vote": "strictly_exterior_native_vertices_in_current_window",
        "edge_owner_universe": len(keys), "local_crossings_in_reference_band": len(rows),
        "local_edge_count": len(np.unique(edge_ids)), "qp_inequalities": int(np.count_nonzero(needs_constraint)),
        "row_interval": [first, stop], "rows_above_band_before": int(np.count_nonzero(row_before > 1e-6)),
        "rows_above_band_after_prediction": int(np.count_nonzero(row_residual > 1e-6)),
        "initial_excess_over_band_l1_px": float(row_before.sum()),
        "predicted_excess_over_band_l1_px": float(row_residual.sum()),
        "irreducible_excess_over_band_l1_px": float(row_floor.sum()),
        "unsatisfied_rows": row_reasons,
        "worker": {k: v for k, v in result.items() if k not in ("shift", "worker_argv")}}
    if result["status"] != "solved" or not np.any(shift > 0.):
        return None, summary
    return -outward * shift, summary
