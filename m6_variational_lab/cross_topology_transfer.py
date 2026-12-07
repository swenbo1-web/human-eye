"""Cross-Topology, Cross-Contralateral & Cross-Expression Differential Transfer.

Pure NumPy engine that transfers intrinsic surface detail between meshes of
completely different topologies, vertex counts, global poses, expressions,
or mirrored sides without relying on vertex/triangle index correspondence.
"""
from __future__ import annotations

from time import perf_counter_ns
from typing import Any, Dict, Optional, Tuple

import numpy as np

from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    compute_vertex_normals,
)
from m6_variational_lab.sparse_variational import (
    SparseSubmeshContext,
    build_fast_submesh_context,
    solve_pcg,
    solve_sparse_reference_transfer,
)


def _crop_reference_submesh(
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
    query_points: np.ndarray,
    pad: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Crop reference mesh triangles intersecting an expanded AABB around query_points."""
    bmin = query_points.min(axis=0) - pad
    bmax = query_points.max(axis=0) + pad
    tv0 = ref_vertices[ref_faces[:, 0]]
    tv1 = ref_vertices[ref_faces[:, 1]]
    tv2 = ref_vertices[ref_faces[:, 2]]
    tri_min = np.minimum(np.minimum(tv0, tv1), tv2)
    tri_max = np.maximum(np.maximum(tv0, tv1), tv2)
    hit = np.all((tri_max >= bmin) & (tri_min <= bmax), axis=1)
    if not np.any(hit):
        return ref_vertices, ref_faces
    sub_f_global = ref_faces[hit]
    used_v = np.unique(sub_f_global.ravel())
    mapper = np.full(len(ref_vertices), -1, dtype=np.int64)
    mapper[used_v] = np.arange(len(used_v), dtype=np.int64)
    return ref_vertices[used_v], mapper[sub_f_global]


def closest_points_on_triangles(
    points: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fast AABB-pruned exact closest points & normals on a triangle mesh."""
    v0 = ref_vertices[ref_faces[:, 0]]
    v1 = ref_vertices[ref_faces[:, 1]]
    v2 = ref_vertices[ref_faces[:, 2]]
    e0 = v1 - v0
    e1 = v2 - v0

    a = np.einsum("ij,ij->i", e0, e0)
    b = np.einsum("ij,ij->i", e0, e1)
    c = np.einsum("ij,ij->i", e1, e1)
    det = a * c - b * b
    safe_det = np.where(np.abs(det) > 1e-18, det, 1.0)

    tri_min = np.minimum(np.minimum(v0, v1), v2)
    tri_max = np.maximum(np.maximum(v0, v1), v2)
    tri_centroids = (v0 + v1 + v2) / 3.0

    fn = np.cross(e0, e1)
    fn_norm = np.linalg.norm(fn, axis=1, keepdims=True)
    fn = np.divide(fn, np.maximum(fn_norm, 1e-15))

    n_pts = len(points)
    closest_pts = np.empty((n_pts, 3), dtype=np.float64)
    closest_nrm = np.empty((n_pts, 3), dtype=np.float64)
    closest_dist = np.empty(n_pts, dtype=np.float64)

    for idx in range(n_pts):
        p = points[idx]
        # Initial upper bound from closest triangle centroid
        cd2 = np.sum((tri_centroids - p) ** 2, axis=1)
        seed = int(np.argmin(cd2))
        upper_d2 = float(cd2[seed]) * 1.0001 + 1e-12

        # AABB prune all impossible triangles
        box_delta = np.maximum(np.maximum(tri_min - p, p - tri_max), 0.0)
        box_d2 = np.einsum("ij,ij->i", box_delta, box_delta)
        cand = np.flatnonzero(box_d2 <= upper_d2)
        if len(cand) == 0:
            cand = np.array([seed], dtype=np.int64)

        v0p = v0[cand] - p
        e0c = e0[cand]
        e1c = e1[cand]
        ac = a[cand]
        bc = b[cand]
        cc = c[cand]
        sdc = safe_det[cand]

        d = np.einsum("ij,ij->i", e0c, v0p)
        e = np.einsum("ij,ij->i", e1c, v0p)
        s = bc * e - cc * d
        t = bc * d - ac * e

        u_raw = np.clip(s / sdc, 0.0, 1.0)
        v_raw = np.clip(t / sdc, 0.0, 1.0)
        over = (u_raw + v_raw) > 1.0
        if np.any(over):
            numer = (cc[over] + e[over]) - (bc[over] + d[over])
            denom = np.maximum(ac[over] - 2.0 * bc[over] + cc[over], 1e-18)
            u_e = np.clip(numer / denom, 0.0, 1.0)
            u_raw[over] = u_e
            v_raw[over] = 1.0 - u_e

        neg_s = s < 0.0
        if np.any(neg_s):
            v_edge = np.clip(-e[neg_s] / np.maximum(cc[neg_s], 1e-18), 0.0, 1.0)
            u_edge2 = np.clip(-d[neg_s] / np.maximum(ac[neg_s], 1e-18), 0.0, 1.0)
            p1 = v0[cand[neg_s]] + v_edge[:, None] * e1c[neg_s]
            p2 = v0[cand[neg_s]] + u_edge2[:, None] * e0c[neg_s]
            use_p1 = np.sum((p1 - p) ** 2, axis=1) <= np.sum((p2 - p) ** 2, axis=1)
            u_raw[neg_s] = np.where(use_p1, 0.0, u_edge2)
            v_raw[neg_s] = np.where(use_p1, v_edge, 0.0)

        neg_t = (t < 0.0) & ~neg_s
        if np.any(neg_t):
            u_edge = np.clip(-d[neg_t] / np.maximum(ac[neg_t], 1e-18), 0.0, 1.0)
            u_raw[neg_t] = u_edge
            v_raw[neg_t] = 0.0

        cands_pt = v0[cand] + u_raw[:, None] * e0c + v_raw[:, None] * e1c
        d2 = np.sum((cands_pt - p) ** 2, axis=1)
        best_local = int(np.argmin(d2))
        closest_pts[idx] = cands_pt[best_local]
        closest_nrm[idx] = fn[cand[best_local]]
        closest_dist[idx] = float(np.sqrt(d2[best_local]))

    return closest_pts, closest_nrm, closest_dist


def mirror_mesh(
    vertices: np.ndarray,
    faces: np.ndarray,
    axis: int = 0,
    plane_coord: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Mirror mesh across coordinate plane x[axis] = plane_coord and flip winding."""
    mv = vertices.copy().astype(np.float64)
    mv[:, axis] = 2.0 * plane_coord - mv[:, axis]
    mf = faces[:, [0, 2, 1]].copy()
    return mv, mf


def _kabsch_rigid(src: np.ndarray, dst: np.ndarray, weights: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Compute rigid R (det=+1) and translation t minimizing sum w_i ||R src_i + t - dst_i||^2."""
    if weights is None:
        w = np.ones(len(src), dtype=np.float64)
    else:
        w = np.asarray(weights, dtype=np.float64)
    w_sum = max(float(w.sum()), 1e-15)
    c_src = np.sum(w[:, None] * src, axis=0) / w_sum
    c_dst = np.sum(w[:, None] * dst, axis=0) / w_sum
    X = src - c_src
    Y = dst - c_dst
    H = (X.T * w[None, :]) @ Y
    U, _, Vt = np.linalg.svd(H)
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0.0:
        Vt[-1, :] *= -1.0
        R = Vt.T @ U.T
    t = c_dst - (R @ c_src)
    return R, t


def align_reference_collar_icp(
    collar_pts: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
    max_iters: int = 8,
    crop_pad_factor: float = 0.65,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
) -> Dict[str, Any]:
    """Rigidly align reference mesh to the healthy 2-ring collar of target submesh."""
    t0 = perf_counter_ns()
    rv = ref_vertices.astype(np.float64).copy()
    rf = ref_faces.astype(np.int64).copy()
    if mirror_axis is not None:
        rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)

    span = float(np.linalg.norm(collar_pts.max(axis=0) - collar_pts.min(axis=0)))
    pad = max(span * crop_pad_factor, 1e-4)
    rv_crop, rf_crop = _crop_reference_submesh(rv, rf, collar_pts, pad=pad)

    R_total = np.eye(3, dtype=np.float64)
    t_total = np.zeros(3, dtype=np.float64)
    rv_cur = rv_crop.copy()

    prev_rms = float("inf")
    for _ in range(max_iters):
        q_pts, _, dists = closest_points_on_triangles(collar_pts, rv_cur, rf_crop)
        # Robust Tukey/Huber weight downweighting severe boundary outliers
        med = max(float(np.median(dists)), 1e-6)
        w = 1.0 / np.maximum(dists / (2.5 * med), 1.0)
        R_step, t_step = _kabsch_rigid(q_pts, collar_pts, weights=w)
        rv_cur = (rv_cur @ R_step.T) + t_step
        R_total = R_step @ R_total
        t_total = R_step @ t_total + t_step
        cur_rms = float(np.sqrt(np.mean(dists ** 2)))
        if abs(prev_rms - cur_rms) < 1e-7:
            break
        prev_rms = cur_rms

    _, _, final_dists = closest_points_on_triangles(collar_pts, rv_cur, rf_crop)
    return {
        "ref_aligned_verts": rv_cur,
        "ref_aligned_faces": rf_crop,
        "R": R_total,
        "t": t_total,
        "collar_rms": float(np.sqrt(np.mean(final_dists ** 2))),
        "collar_max_err": float(final_dists.max()),
        "collar_median_err": float(np.median(final_dists)),
        "align_ms": (perf_counter_ns() - t0) / 1e6,
    }


def _solve_biharmonic_extension(ctx: SparseSubmeshContext, boundary_values: np.ndarray) -> np.ndarray:
    """Solve C1-clamped biharmonic extension u_I given boundary values on B."""
    rhs = -ctx.A_IB_csr.matvec(boundary_values)
    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        return np.linalg.solve(ctx.A_II_dense, rhs)
    u_I, _ = solve_pcg(ctx.A_II_csr, rhs)
    return u_I


def transfer_differential_detail_cross_topology(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    detail_scale: float = 1.0,
    lap_weight: float = 20.0,
    pos_weight: float = 1.0,
    fold_increase_max_deg: float = 8.0,
    run_icp: bool = True,
    crop_pad_factor: float = 0.65,
) -> Dict[str, Any]:
    """Cross-topology differential coordinate transfer with base-detail decoupling.

    Steps:
      1. Rigidly align reference mesh to target's healthy 2-ring collar (never touching dent interior).
      2. Project target submesh onto aligned reference surface -> q_sub.
      3. Decouple smooth C1 base vs intrinsic detail on target's own biharmonic operator:
           delta_ref_I = q_I - q_base_I  (removes global depth shifts, low-freq pose & symmetry offset!)
           target_prior_I = target_base_I + detail_scale * delta_ref_I
      4. Solve protected sparse biharmonic transfer toward target_prior with C0/C1 boundary clamping
         and analytical fold/flip safety projection.
    Also computes Naive Shrinkwrap (direct q_I projection without base-detail decoupling) for ablation.
    """
    t0 = perf_counter_ns()
    n_global = len(target_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_fast_submesh_context(target_vertices, target_faces, licensed_mask, hard_protected_mask)
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0_sub = target_vertices[ctx.sub_vertex_ids].astype(np.float64)

    if run_icp:
        align_res = align_reference_collar_icp(
            x0_sub[B],
            ref_vertices,
            ref_faces,
            crop_pad_factor=crop_pad_factor,
            mirror_axis=mirror_axis,
            mirror_plane_coord=mirror_plane_coord,
        )
        rv_aligned = align_res["ref_aligned_verts"]
        rf_aligned = align_res["ref_aligned_faces"]
        collar_rms = align_res["collar_rms"]
        collar_max_err = align_res["collar_max_err"]
        align_ms = align_res["align_ms"]
    else:
        rv = ref_vertices.astype(np.float64)
        rf = ref_faces.astype(np.int64)
        if mirror_axis is not None:
            rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)
        span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
        rv_aligned, rf_aligned = _crop_reference_submesh(rv, rf, x0_sub, pad=max(span * crop_pad_factor, 1e-4))
        _, _, b_dists = closest_points_on_triangles(x0_sub[B], rv_aligned, rf_aligned)
        collar_rms = float(np.sqrt(np.mean(b_dists ** 2)))
        collar_max_err = float(b_dists.max())
        align_ms = 0.0

    # Sample closest points on aligned reference surface for entire target submesh
    q_sub, _, sample_dists = closest_points_on_triangles(x0_sub, rv_aligned, rf_aligned)

    # Decouple smooth C1 base vs intrinsic detail using target's own biharmonic operator
    target_base_I = _solve_biharmonic_extension(ctx, x0_sub[B])
    q_base_I = _solve_biharmonic_extension(ctx, q_sub[B])
    delta_ref_I = q_sub[I] - q_base_I

    prior_sub = x0_sub.copy()
    prior_sub[I] = target_base_I + detail_scale * delta_ref_I
    prior_world = target_vertices.copy()
    prior_world[ctx.sub_vertex_ids] = prior_sub

    # Protected differential transfer toward decoupled prior_world
    diff_res = solve_sparse_reference_transfer(
        target_vertices,
        prior_world,
        target_faces,
        licensed_mask,
        hard_protected_mask,
        lap_weight=lap_weight,
        pos_weight=pos_weight,
        fold_increase_max_deg=fold_increase_max_deg,
    )

    # Also compute Naive Shrinkwrap baseline (direct copy of q_I without decoupling, under same safety guard)
    naive_sub = x0_sub.copy()
    naive_sub[I] = q_sub[I]
    naive_safe_sub, naive_alpha, naive_guard = apply_safety_projection(
        x0_sub, naive_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    naive_world = target_vertices.copy()
    naive_world[ctx.sub_vertex_ids] = naive_safe_sub

    return {
        "world": diff_res["world"],
        "alpha": diff_res["alpha"],
        "safety": diff_res["safety"],
        "naive_shrinkwrap_world": naive_world,
        "naive_alpha": float(naive_alpha),
        "naive_safety": naive_guard,
        "collar_rms": collar_rms,
        "collar_max_err": collar_max_err,
        "mean_sample_dist": float(np.mean(sample_dists)),
        "align_ms": align_ms,
        "total_ms": (perf_counter_ns() - t0) / 1e6,
    }
