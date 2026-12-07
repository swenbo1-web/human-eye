"""Zero-Rebuild Fast Harmonic Disk Transfer & Intrinsic Slip-Aware Router (Phase 7).

Phase 7 Module A (M6-VARIATIONAL-MANIFOLD-007):
- Optimization 1 (5x–7x+ Harmonic Disk Acceleration):
    * `fast_closest_points_with_barycentrics`: Reuses existing Blender BVHTree from ICP (`grid_local`)
      without rebuilding spatial indices, then solves exact barycentrics on hit triangles.
    * `fast_extract_donor_disk_patch`: Tight local sphere pre-crop + vectorized `np.lexsort`
      manifold edge adjacency (eliminates Python edge dicts over full cropped meshes) +
      Disk-Preserving Dual-BFS (`chi=1`, `0` non-manifold edges).
    * `sample_2d_uv_mesh_grid`: Uniform 16x16 2D UV hash bucket lookup reducing 2D barycentric
      interpolation from O(V * F) to O(V).
- Optimization 2 (Zero-Ground-Truth Intrinsic Slip-Aware Router):
    * `compute_intrinsic_slip_routing`: Evaluates Euclidean vs Harmonic area log-distortion
      `D_euc, D_har` and tangential slip ratio `slip_p90` in target coordinate geometry
      without ground truth, routing smoothly between Euclidean BVH and Harmonic UV (`gamma in [0,1]`).
    * `solve_slip_routed_hybrid`: Full Phase 5/6 critic + adaptive basin + local fold-damping
      hybrid pipeline with fast-skip gating (`D_euc < fast_skip_euc_thresh`) and C1 UV routing.
"""

from __future__ import annotations

import heapq
from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from m6_variational_lab.adaptive_basin_critic import (
    apply_local_fold_damping_projection,
    dilate_anomaly_basin,
    score_prior_verified_anomaly,
)
from m6_variational_lab.context_critic import (
    score_reference_trust_critic,
    score_surface_anomaly_critic,
)
from m6_variational_lab.cross_topology_transfer import (
    _crop_reference_submesh,
    _solve_biharmonic_extension,
    mirror_mesh,
)
from m6_variational_lab.harmonic_disk_transfer import (
    count_uv_inversions,
    extract_disk_components,
    map_boundary_loop_to_circle,
    solve_mean_value_harmonic_uv,
)
from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    compute_vertex_normals,
    evaluate_safety_guard,
)
from m6_variational_lab.spatial_accel import (
    fast_align_reference_collar_icp,
    fast_closest_points_on_triangles,
)
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    build_fast_submesh_context,
    solve_pcg,
)


def _exact_barycentrics_on_tris(
    points: np.ndarray,
    rv: np.ndarray,
    rf: np.ndarray,
    tri_ids: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute exact clamped barycentric projections on a known triangle ID per query point."""
    t_verts = rf[tri_ids]
    v0 = rv[t_verts[:, 0]]
    v1 = rv[t_verts[:, 1]]
    v2 = rv[t_verts[:, 2]]
    e0 = v1 - v0
    e1 = v2 - v0

    a = np.einsum("ij,ij->i", e0, e0)
    b = np.einsum("ij,ij->i", e0, e1)
    c = np.einsum("ij,ij->i", e1, e1)
    diff = v0 - points
    d = np.einsum("ij,ij->i", e0, diff)
    e = np.einsum("ij,ij->i", e1, diff)

    det = np.maximum(a * c - b * b, 1e-18)
    s = b * e - c * d
    t = b * d - a * e
    u_raw = np.clip(s / det, 0.0, 1.0)
    v_raw = np.clip(t / det, 0.0, 1.0)

    over = (u_raw + v_raw) > 1.0
    if np.any(over):
        num = (c[over] + e[over]) - (b[over] + d[over])
        den = np.maximum(a[over] - 2.0 * b[over] + c[over], 1e-18)
        u_e = np.clip(num / den, 0.0, 1.0)
        u_raw[over] = u_e
        v_raw[over] = 1.0 - u_e

    neg_s = s < 0.0
    if np.any(neg_s):
        v_edge = np.clip(-e[neg_s] / np.maximum(c[neg_s], 1e-18), 0.0, 1.0)
        u_edge = np.clip(-d[neg_s] / np.maximum(a[neg_s], 1e-18), 0.0, 1.0)
        p1 = v0[neg_s] + v_edge[:, None] * e1[neg_s]
        p2 = v0[neg_s] + u_edge[:, None] * e0[neg_s]
        use_p1 = np.sum((p1 - points[neg_s]) ** 2, axis=1) <= np.sum((p2 - points[neg_s]) ** 2, axis=1)
        u_raw[neg_s] = np.where(use_p1, 0.0, u_edge)
        v_raw[neg_s] = np.where(use_p1, v_edge, 0.0)

    neg_t = (t < 0.0) & ~neg_s
    if np.any(neg_t):
        u_edge = np.clip(-d[neg_t] / np.maximum(a[neg_t], 1e-18), 0.0, 1.0)
        u_raw[neg_t] = u_edge
        v_raw[neg_t] = 0.0

    q_pts = v0 + u_raw[:, None] * e0 + v_raw[:, None] * e1
    w0 = np.maximum(0.0, 1.0 - u_raw - v_raw)
    bary = np.stack((w0, u_raw, v_raw), axis=1)
    bary /= np.maximum(np.sum(bary, axis=1, keepdims=True), 1e-14)
    dists = np.linalg.norm(q_pts - points, axis=1)
    return q_pts, dists, bary


def fast_closest_points_with_barycentrics(
    points: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
    grid_local: Optional[Any] = None,
    ref_normals: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Fast exact closest points + hit triangles + barycentrics reusing ICP BVHTree when available."""
    pts = np.asarray(points, dtype=np.float64)
    rv = np.asarray(ref_vertices, dtype=np.float64)
    rf = np.asarray(ref_faces, dtype=np.int64)
    n_pts = len(pts)
    rn = ref_normals if ref_normals is not None else compute_vertex_normals(rv, rf)

    if n_pts == 0 or len(rf) == 0:
        return (
            pts.copy(),
            np.tile(np.array([[0.0, 0.0, 1.0]], dtype=np.float64), (n_pts, 1)),
            np.zeros(n_pts, dtype=np.float64),
            np.zeros(n_pts, dtype=np.int64),
            np.tile(np.array([[1.0, 0.0, 0.0]], dtype=np.float64), (n_pts, 1)),
        )

    bvh = getattr(grid_local, "bvh", None) if grid_local is not None else None
    Vec = getattr(grid_local, "_Vector", None) if grid_local is not None else None

    if bvh is None:
        try:
            from mathutils import Vector  # type: ignore
            from mathutils.bvhtree import BVHTree  # type: ignore

            bvh = BVHTree.FromPolygons(rv.tolist(), rf.tolist(), all_triangles=True)
            Vec = Vector
        except Exception:
            bvh = None

    if bvh is not None and Vec is not None:
        tri_hits = np.zeros(n_pts, dtype=np.int64)
        find_nearest = bvh.find_nearest
        n_rf = len(rf)
        miss_indices: List[int] = []
        for i in range(n_pts):
            _, _, idx, _ = find_nearest(Vec((float(pts[i, 0]), float(pts[i, 1]), float(pts[i, 2]))))
            if idx is not None and 0 <= int(idx) < n_rf:
                tri_hits[i] = int(idx)
            else:
                miss_indices.append(i)
        if miss_indices:
            v0_f = rv[rf[:, 0]]
            v1_f = rv[rf[:, 1]]
            v2_f = rv[rf[:, 2]]
            cent = (v0_f + v1_f + v2_f) / 3.0
            for mi in miss_indices:
                tri_hits[mi] = int(np.argmin(np.sum((cent - pts[mi]) ** 2, axis=1)))
        q_pts, dists, bary_hits = _exact_barycentrics_on_tris(pts, rv, rf, tri_hits)
    else:
        # Pure NumPy fallback with point-cloud AABB pre-crop & per-point AABB pruning
        v0 = rv[rf[:, 0]]
        v1 = rv[rf[:, 1]]
        v2 = rv[rf[:, 2]]
        e0 = v1 - v0
        e1 = v2 - v0
        tri_min = np.minimum(np.minimum(v0, v1), v2)
        tri_max = np.maximum(np.maximum(v0, v1), v2)
        all_tris = np.arange(len(rf), dtype=np.int64)
        tri_hits = np.zeros(n_pts, dtype=np.int64)
        bary_hits = np.zeros((n_pts, 3), dtype=np.float64)
        q_pts = np.zeros((n_pts, 3), dtype=np.float64)
        dists = np.zeros(n_pts, dtype=np.float64)

        a = np.einsum("ij,ij->i", e0, e0)
        b = np.einsum("ij,ij->i", e0, e1)
        c = np.einsum("ij,ij->i", e1, e1)
        det = np.maximum(a * c - b * b, 1e-18)

        for i in range(n_pts):
            p = pts[i]
            dv2 = np.sum((rv - p[None, :]) ** 2, axis=1)
            r_ub = float(np.sqrt(np.min(dv2))) + 1e-9
            outside = np.maximum(np.maximum(tri_min - p[None, :], p[None, :] - tri_max), 0.0)
            cand = np.flatnonzero(np.sum(outside * outside, axis=1) <= r_ub * r_ub + 1e-12)
            if len(cand) == 0:
                cand = all_tris

            tv0, te0, te1 = v0[cand], e0[cand], e1[cand]
            ac, bc, cc, dc_det = a[cand], b[cand], c[cand], det[cand]
            diff = tv0 - p[None, :]
            d = np.einsum("ij,ij->i", te0, diff)
            e = np.einsum("ij,ij->i", te1, diff)
            s = bc * e - cc * d
            t = bc * d - ac * e
            u_raw = np.clip(s / dc_det, 0.0, 1.0)
            v_raw = np.clip(t / dc_det, 0.0, 1.0)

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
                u_edge = np.clip(-d[neg_s] / np.maximum(ac[neg_s], 1e-18), 0.0, 1.0)
                p1 = tv0[neg_s] + v_edge[:, None] * te1[neg_s]
                p2 = tv0[neg_s] + u_edge[:, None] * te0[neg_s]
                use_p1 = np.sum((p1 - p) ** 2, axis=1) <= np.sum((p2 - p) ** 2, axis=1)
                u_raw[neg_s] = np.where(use_p1, 0.0, u_edge)
                v_raw[neg_s] = np.where(use_p1, v_edge, 0.0)
            neg_t = (t < 0.0) & ~neg_s
            if np.any(neg_t):
                u_edge = np.clip(-d[neg_t] / np.maximum(ac[neg_t], 1e-18), 0.0, 1.0)
                u_raw[neg_t] = u_edge
                v_raw[neg_t] = 0.0

            closest = tv0 + u_raw[:, None] * te0 + v_raw[:, None] * te1
            d2 = np.sum((closest - p[None, :]) ** 2, axis=1)
            loc_best = int(np.argmin(d2))
            w1 = float(u_raw[loc_best])
            w2 = float(v_raw[loc_best])
            w0 = max(0.0, 1.0 - w1 - w2)
            b_vec = np.array([w0, w1, w2], dtype=np.float64)
            b_vec /= max(float(b_vec.sum()), 1e-14)
            q_pts[i] = closest[loc_best]
            dists[i] = float(np.sqrt(d2[loc_best]))
            tri_hits[i] = int(cand[loc_best])
            bary_hits[i] = b_vec

    tri_v = rf[tri_hits]
    q_nrm = (
        bary_hits[:, 0:1] * rn[tri_v[:, 0]]
        + bary_hits[:, 1:2] * rn[tri_v[:, 1]]
        + bary_hits[:, 2:3] * rn[tri_v[:, 2]]
    )
    q_nrm = np.divide(q_nrm, np.maximum(np.linalg.norm(q_nrm, axis=1, keepdims=True), 1e-14))
    return q_pts, q_nrm, dists, tri_hits, bary_hits


def fast_extract_donor_disk_patch(
    x_query_comp: np.ndarray,
    rv: np.ndarray,
    rf: np.ndarray,
    hit_tris: np.ndarray,
    expand_pad_rings: int = 3,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Tight sphere pre-crop + vectorized manifold adjacency + Disk-Preserving Dual-BFS."""
    if len(rf) == 0 or len(rv) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), np.zeros(0, dtype=np.int64)

    centroid = np.mean(x_query_comp, axis=0)
    span_r = float(np.max(np.linalg.norm(x_query_comp - centroid[None, :], axis=1)))
    sample_rf = rf[hit_tris] if len(hit_tris) > 0 else rf[: min(len(rf), 256)]
    mean_edge = max(
        float(np.mean(np.linalg.norm(rv[sample_rf[:, 1]] - rv[sample_rf[:, 0]], axis=1))),
        1e-9,
    )
    crop_r = span_r + (max(1, expand_pad_rings) + 2.5) * mean_edge

    # Pre-crop donor faces to tight sphere enclosing the target disk component
    vert_keep = np.linalg.norm(rv - centroid[None, :], axis=1) <= crop_r
    if len(hit_tris) > 0:
        vert_keep[rf[hit_tris].ravel()] = True
    face_mask = vert_keep[rf[:, 0]] & vert_keep[rf[:, 1]] & vert_keep[rf[:, 2]]
    if len(hit_tris) > 0:
        face_mask[hit_tris] = True

    kept_face_orig = np.flatnonzero(face_mask)
    if len(kept_face_orig) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), np.zeros(0, dtype=np.int64)

    orig_to_loc_face = np.full(len(rf), -1, dtype=np.int64)
    orig_to_loc_face[kept_face_orig] = np.arange(len(kept_face_orig), dtype=np.int64)
    rf_sub_raw = rf[kept_face_orig]
    used_verts_loc = np.unique(rf_sub_raw.ravel())
    v_remap = np.full(len(rv), -1, dtype=np.int64)
    v_remap[used_verts_loc] = np.arange(len(used_verts_loc), dtype=np.int64)

    rv_loc = rv[used_verts_loc]
    rf_loc = v_remap[rf_sub_raw]
    n_floc = len(rf_loc)
    hit_tris_loc = (
        orig_to_loc_face[hit_tris[orig_to_loc_face[hit_tris] >= 0]]
        if len(hit_tris) > 0
        else np.zeros(0, dtype=np.int64)
    )

    # Vectorized face normals, centroids, and manifold dual adjacency
    v0 = rv_loc[rf_loc[:, 0]]
    v1 = rv_loc[rf_loc[:, 1]]
    v2 = rv_loc[rf_loc[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-14)
    fc = (v0 + v1 + v2) / 3.0

    e01 = rf_loc[:, [0, 1]]
    e12 = rf_loc[:, [1, 2]]
    e20 = rf_loc[:, [2, 0]]
    edges_raw = np.vstack((e01, e12, e20))
    edges_sorted = np.sort(edges_raw, axis=1)
    edge_faces = np.tile(np.arange(n_floc, dtype=np.int64), 3)

    order = np.lexsort((edges_sorted[:, 1], edges_sorted[:, 0]))
    es = edges_sorted[order]
    fs = edge_faces[order]
    is_new = np.ones(len(es), dtype=bool)
    if len(es) > 1:
        is_new[1:] = (es[1:, 0] != es[:-1, 0]) | (es[1:, 1] != es[:-1, 1])
    starts = np.flatnonzero(is_new)
    counts = np.diff(np.append(starts, len(es)))
    manifold_runs = starts[counts == 2]

    manifold_adj: List[List[int]] = [[] for _ in range(n_floc)]
    for s in manifold_runs:
        f0 = int(fs[s])
        f1 = int(fs[s + 1])
        manifold_adj[f0].append(f1)
        manifold_adj[f1].append(f0)

    d_cent = np.linalg.norm(fc - centroid[None, :], axis=1)
    order_seeds = np.argsort(d_cent)
    seed = int(order_seeds[0])
    for cand_s in order_seeds[:16]:
        if manifold_adj[int(cand_s)]:
            seed = int(cand_s)
            break

    hit_vec = fn[hit_tris_loc].mean(axis=0) if len(hit_tris_loc) > 0 else fn[seed]
    hit_norm = float(np.linalg.norm(hit_vec))
    ref_n = (hit_vec / hit_norm) if hit_norm > 1e-12 else fn[seed]
    if float(np.dot(fn[seed], ref_n)) < 0.0:
        ref_n = fn[seed]

    hit_set = set(int(h) for h in hit_tris_loc)
    max_r = span_r + (max(1, expand_pad_rings) + 1.5) * mean_edge

    in_S = {seed}
    verts_S = set(int(x) for x in rf_loc[seed])
    edge_cnt: Dict[Tuple[int, int], int] = {}

    def _tri_edges(fi: int) -> List[Tuple[int, int]]:
        a, b, c = int(rf_loc[fi, 0]), int(rf_loc[fi, 1]), int(rf_loc[fi, 2])
        return [
            (a, b) if a < b else (b, a),
            (b, c) if b < c else (c, b),
            (c, a) if c < a else (a, c),
        ]

    for e in _tri_edges(seed):
        edge_cnt[e] = 1

    pq: List[Tuple[float, int]] = []

    def _push_neighbors(fi: int) -> None:
        for nb in manifold_adj[fi]:
            if nb in in_S:
                continue
            if float(np.dot(fn[nb], ref_n)) < -0.35:
                continue
            if d_cent[nb] > max_r and nb not in hit_set:
                continue
            es_nb = _tri_edges(nb)
            b_shared = sum(1 for e in es_nb if edge_cnt.get(e, 0) == 1)
            prio = (-1e6 + float(d_cent[nb])) if b_shared >= 2 else float(d_cent[nb])
            heapq.heappush(pq, (prio, nb))

    _push_neighbors(seed)

    while pq:
        _, cand = heapq.heappop(pq)
        if cand in in_S:
            continue
        es_c = _tri_edges(cand)
        if any(edge_cnt.get(e, 0) >= 2 for e in es_c):
            continue
        b_edges = [e for e in es_c if edge_cnt.get(e, 0) == 1]
        if len(b_edges) == 1:
            e0 = b_edges[0]
            vs = [int(x) for x in rf_loc[cand]]
            opp = [v for v in vs if v not in e0][0]
            if opp in verts_S:
                continue
        elif len(b_edges) != 2:
            continue

        in_S.add(cand)
        for v in rf_loc[cand]:
            verts_S.add(int(v))
        for e in es_c:
            edge_cnt[e] = edge_cnt.get(e, 0) + 1
        _push_neighbors(cand)

    kept_faces_loc = rf_loc[sorted(in_S)]
    used_bfs = np.unique(kept_faces_loc.ravel())
    bfs_remap = np.full(len(rv_loc), -1, dtype=np.int64)
    bfs_remap[used_bfs] = np.arange(len(used_bfs), dtype=np.int64)

    donor_global = used_verts_loc[used_bfs]
    return rv_loc[used_bfs], bfs_remap[kept_faces_loc], donor_global


def sample_2d_uv_mesh_grid(
    query_uv: np.ndarray,
    donor_uv: np.ndarray,
    donor_faces: np.ndarray,
    donor_pos_3d: np.ndarray,
    donor_nrm_3d: np.ndarray,
    grid_res: int = 16,
    eps: float = 1e-4,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Uniform 2D hash-grid accelerated barycentric interpolation inside donor UV disk."""
    n_q = len(query_uv)
    q_pos = np.zeros((n_q, 3), dtype=np.float64)
    q_nrm = np.zeros((n_q, 3), dtype=np.float64)
    hits = np.zeros(n_q, dtype=bool)
    if len(donor_faces) == 0 or n_q == 0:
        return q_pos, q_nrm, hits

    u0 = donor_uv[donor_faces[:, 0]]
    u1 = donor_uv[donor_faces[:, 1]]
    u2 = donor_uv[donor_faces[:, 2]]
    tri_min = np.minimum(np.minimum(u0, u1), u2) - eps
    tri_max = np.maximum(np.maximum(u0, u1), u2) + eps

    d1 = u1 - u0
    d2 = u2 - u0
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    valid_tri = np.abs(det) > 1e-14

    uv_lo = np.min(tri_min, axis=0)
    uv_hi = np.max(tri_max, axis=0)
    uv_span = np.maximum(uv_hi - uv_lo, 1e-9)
    res = max(4, int(grid_res))

    cx0 = np.clip(np.floor((tri_min[:, 0] - uv_lo[0]) / uv_span[0] * res).astype(np.int64), 0, res - 1)
    cx1 = np.clip(np.floor((tri_max[:, 0] - uv_lo[0]) / uv_span[0] * res).astype(np.int64), 0, res - 1)
    cy0 = np.clip(np.floor((tri_min[:, 1] - uv_lo[1]) / uv_span[1] * res).astype(np.int64), 0, res - 1)
    cy1 = np.clip(np.floor((tri_max[:, 1] - uv_lo[1]) / uv_span[1] * res).astype(np.int64), 0, res - 1)

    buckets: List[List[int]] = [[] for _ in range(res * res)]
    for tid in np.flatnonzero(valid_tri):
        x0_c, x1_c, y0_c, y1_c = int(cx0[tid]), int(cx1[tid]), int(cy0[tid]), int(cy1[tid])
        itid = int(tid)
        for cy in range(y0_c, y1_c + 1):
            row_off = cy * res
            for cx in range(x0_c, x1_c + 1):
                buckets[row_off + cx].append(itid)

    bucket_arrs = [np.asarray(b, dtype=np.int64) if b else np.zeros(0, dtype=np.int64) for b in buckets]

    q_cx = np.clip(np.floor((query_uv[:, 0] - uv_lo[0]) / uv_span[0] * res).astype(np.int64), 0, res - 1)
    q_cy = np.clip(np.floor((query_uv[:, 1] - uv_lo[1]) / uv_span[1] * res).astype(np.int64), 0, res - 1)

    def _test_cands(uv: np.ndarray, cand: np.ndarray) -> Optional[Tuple[int, np.ndarray]]:
        if len(cand) == 0:
            return None
        dp = uv[None, :] - u0[cand]
        c_d1 = d1[cand]
        c_d2 = d2[cand]
        c_det = det[cand]
        w1 = (dp[:, 0] * c_d2[:, 1] - dp[:, 1] * c_d2[:, 0]) / c_det
        w2 = (c_d1[:, 0] * dp[:, 1] - c_d1[:, 1] * dp[:, 0]) / c_det
        w0 = 1.0 - w1 - w2
        inside = (w0 >= -eps) & (w1 >= -eps) & (w2 >= -eps)
        if not np.any(inside):
            return None
        in_idx = np.flatnonzero(inside)
        min_b = np.minimum(np.minimum(w0[in_idx], w1[in_idx]), w2[in_idx])
        best_local = in_idx[int(np.argmax(min_b))]
        tri_id = int(cand[best_local])
        b = np.array(
            [max(0.0, float(w0[best_local])), max(0.0, float(w1[best_local])), max(0.0, float(w2[best_local]))],
            dtype=np.float64,
        )
        b /= max(float(b.sum()), 1e-14)
        return tri_id, b

    for i in range(n_q):
        uv = query_uv[i]
        b_idx = int(q_cy[i]) * res + int(q_cx[i])
        hit = _test_cands(uv, bucket_arrs[b_idx])
        if hit is None:
            cand_all = np.flatnonzero(
                valid_tri
                & (uv[0] >= tri_min[:, 0])
                & (uv[0] <= tri_max[:, 0])
                & (uv[1] >= tri_min[:, 1])
                & (uv[1] <= tri_max[:, 1])
            )
            hit = _test_cands(uv, cand_all)
        if hit is None:
            continue
        tri_id, b = hit
        fa, fb, fc = donor_faces[tri_id]
        q_pos[i] = b[0] * donor_pos_3d[fa] + b[1] * donor_pos_3d[fb] + b[2] * donor_pos_3d[fc]
        n_interp = b[0] * donor_nrm_3d[fa] + b[1] * donor_nrm_3d[fb] + b[2] * donor_nrm_3d[fc]
        n_len = float(np.linalg.norm(n_interp))
        q_nrm[i] = n_interp / max(n_len, 1e-14)
        hits[i] = True

    return q_pos, q_nrm, hits


def fast_sample_donor_via_harmonic_disk(
    x0_sub: np.ndarray,
    sub_faces: np.ndarray,
    rv_crop: np.ndarray,
    rf_crop: np.ndarray,
    R_tot: Optional[np.ndarray] = None,
    t_tot: Optional[np.ndarray] = None,
    grid_local: Optional[Any] = None,
    donor_pad_rings: int = 3,
    q_euc_sub: Optional[np.ndarray] = None,
    q_euc_nrm: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Zero-rebuild fast two-step Mean-Value Harmonic UV correspondence."""
    n_sub = len(x0_sub)
    if R_tot is not None and t_tot is not None:
        x_query = (x0_sub - t_tot) @ R_tot
        if q_euc_sub is not None and q_euc_nrm is not None:
            q_fb_in_ref = (q_euc_sub - t_tot) @ R_tot
            qn_fb_in_ref = q_euc_nrm @ R_tot
        else:
            q_fb_in_ref, qn_fb_in_ref, _ = fast_closest_points_on_triangles(
                x_query, rv_crop, rf_crop, grid=grid_local
            )
    else:
        x_query = x0_sub.copy()
        if q_euc_sub is not None and q_euc_nrm is not None:
            q_fb_in_ref = q_euc_sub.copy()
            qn_fb_in_ref = q_euc_nrm.copy()
        else:
            q_fb_in_ref, qn_fb_in_ref, _ = fast_closest_points_on_triangles(
                x_query, rv_crop, rf_crop, grid=grid_local
            )

    q_in_ref = q_fb_in_ref.copy()
    qn_in_ref = qn_fb_in_ref.copy()

    components = extract_disk_components(sub_faces, n_sub)
    rn_crop = compute_vertex_normals(rv_crop, rf_crop)

    total_verts = 0
    uv_hit_count = 0
    target_uv_inversions = 0
    donor_uv_inversions = 0
    disk_comp_count = 0
    fallback_count = 0

    for comp in components:
        comp_verts_sub = comp["verts"]
        comp_faces = comp["faces"]
        total_verts += len(comp_verts_sub)
        if not comp["is_disk"]:
            fallback_count += len(comp_verts_sub)
            continue

        disk_comp_count += 1
        tgt_loop_local = comp["loops"][0]
        tgt_loop_sub = comp["loops_sub"][0]

        # Step 1: Project ONLY target boundary loop using pre-built grid_local (zero BVH rebuild)
        _, _, _, hit_tris, _ = fast_closest_points_with_barycentrics(
            x_query[tgt_loop_sub], rv_crop, rf_crop, grid_local=grid_local, ref_normals=rn_crop
        )
        donor_pts, donor_faces, donor_global = fast_extract_donor_disk_patch(
            x_query[comp_verts_sub],
            rv_crop,
            rf_crop,
            hit_tris,
            expand_pad_rings=donor_pad_rings,
        )
        donor_comps = extract_disk_components(donor_faces, len(donor_pts))
        if not donor_comps or not donor_comps[0]["is_disk"]:
            fallback_count += len(comp_verts_sub)
            continue

        donor_nrm = rn_crop[donor_global]
        donor_loop = donor_comps[0]["loops"][0]
        donor_b_uv = map_boundary_loop_to_circle(donor_pts, donor_loop)
        donor_uv = solve_mean_value_harmonic_uv(donor_pts, donor_faces, donor_loop, donor_b_uv)
        donor_uv_inversions += count_uv_inversions(donor_uv, donor_faces)

        # Map target boundary loop vertices onto donor disk UV via barycentrics
        _, _, _, d_hit_tris, d_bary = fast_closest_points_with_barycentrics(
            x_query[tgt_loop_sub], donor_pts, donor_faces, grid_local=None, ref_normals=donor_nrm
        )
        tri_verts = donor_faces[d_hit_tris]
        tgt_b_uv = (
            d_bary[:, 0:1] * donor_uv[tri_verts[:, 0]]
            + d_bary[:, 1:2] * donor_uv[tri_verts[:, 1]]
            + d_bary[:, 2:3] * donor_uv[tri_verts[:, 2]]
        )

        # Solve target Mean-Value Harmonic UV
        tgt_pts = x0_sub[comp_verts_sub]
        tgt_uv = solve_mean_value_harmonic_uv(tgt_pts, comp_faces, tgt_loop_local, tgt_b_uv)
        inv_tgt = count_uv_inversions(tgt_uv, comp_faces)

        if inv_tgt > 0:
            angles_tgt = np.arctan2(tgt_b_uv[:, 1], tgt_b_uv[:, 0])
            base_circle = map_boundary_loop_to_circle(tgt_pts, tgt_loop_local)
            angles_circ = np.arctan2(base_circle[:, 1], base_circle[:, 0])
            best_inv = inv_tgt
            best_uv = tgt_uv
            for sign_w in (1.0, -1.0):
                circ_cand = np.stack((base_circle[:, 0], sign_w * base_circle[:, 1]), axis=1)
                ang_c = sign_w * angles_circ
                diff = angles_tgt - ang_c
                theta0 = float(np.arctan2(np.mean(np.sin(diff)), np.mean(np.cos(diff))))
                c0, s0 = np.cos(theta0), np.sin(theta0)
                R2 = np.array([[c0, -s0], [s0, c0]], dtype=np.float64)
                uv_c = solve_mean_value_harmonic_uv(tgt_pts, comp_faces, tgt_loop_local, circ_cand @ R2.T)
                inv_c = count_uv_inversions(uv_c, comp_faces)
                if inv_c < best_inv:
                    best_inv = inv_c
                    best_uv = uv_c
            tgt_uv = best_uv
            inv_tgt = best_inv

        target_uv_inversions += inv_tgt

        # Step 2: 2D uniform hash-grid UV barycentric lookup inside donor disk
        comp_q, comp_qn, comp_hits = sample_2d_uv_mesh_grid(
            tgt_uv, donor_uv, donor_faces, donor_pts, donor_nrm
        )
        hit_sub_ids = comp_verts_sub[comp_hits]
        q_in_ref[hit_sub_ids] = comp_q[comp_hits]
        qn_in_ref[hit_sub_ids] = comp_qn[comp_hits]
        n_hits = int(np.count_nonzero(comp_hits))
        uv_hit_count += n_hits
        fallback_count += int(len(comp_verts_sub) - n_hits)

    if R_tot is not None and t_tot is not None:
        q_sub = (q_in_ref @ R_tot.T) + t_tot
        q_nrm = qn_in_ref @ R_tot.T
        q_euc_world = (q_fb_in_ref @ R_tot.T) + t_tot
        qn_euc_world = qn_fb_in_ref @ R_tot.T
    else:
        q_sub = q_in_ref
        q_nrm = qn_in_ref
        q_euc_world = q_fb_in_ref
        qn_euc_world = qn_fb_in_ref

    return {
        "q_sub": q_sub,
        "q_nrm": q_nrm,
        "q_euc_sub": q_euc_world,
        "q_euc_nrm": qn_euc_world,
        "uv_hit_ratio": float(uv_hit_count / max(total_verts, 1)),
        "target_uv_inversions": int(target_uv_inversions),
        "donor_uv_inversions": int(donor_uv_inversions),
        "disk_components": int(disk_comp_count),
        "total_components": int(len(components)),
        "fallback_vertices": int(fallback_count),
    }


def _face_area_distortion(x_pts: np.ndarray, q_pts: np.ndarray, active_faces: np.ndarray) -> float:
    """Mean absolute log area distortion |log(A(q) / A(x))| over active patch triangles."""
    if len(active_faces) == 0:
        return 0.0
    fn0 = np.cross(x_pts[active_faces[:, 1]] - x_pts[active_faces[:, 0]], x_pts[active_faces[:, 2]] - x_pts[active_faces[:, 0]])
    fnq = np.cross(q_pts[active_faces[:, 1]] - q_pts[active_faces[:, 0]], q_pts[active_faces[:, 2]] - q_pts[active_faces[:, 0]])
    a0 = np.maximum(np.linalg.norm(fn0, axis=1), 1e-14)
    aq = np.linalg.norm(fnq, axis=1)
    return float(np.mean(np.abs(np.log(np.clip(aq / a0, 0.05, 20.0)))))


def compute_intrinsic_slip_routing(
    x0_sub: np.ndarray,
    sub_faces: np.ndarray,
    internal_local_mask: np.ndarray,
    q_euc: np.ndarray,
    q_har: np.ndarray,
) -> Dict[str, Any]:
    """Zero-ground-truth intrinsic metric routing between Euclidean BVH and Harmonic UV."""
    I = internal_local_mask
    face_touch_I = I[sub_faces].any(axis=1)
    active_faces = sub_faces[face_touch_I] if np.any(face_touch_I) else sub_faces

    d_euc = _face_area_distortion(x0_sub, q_euc, active_faces)
    d_har = _face_area_distortion(x0_sub, q_har, active_faces)

    edges = x0_sub[sub_faces[:, [0, 1]]]
    med_edge_len = max(float(np.median(np.linalg.norm(edges[:, 1] - edges[:, 0], axis=1))), 1e-9) if len(sub_faces) else 1e-3
    slip_p90 = float(np.percentile(np.linalg.norm(q_har[I] - q_euc[I], axis=1) / med_edge_len, 90)) if np.any(I) else 0.0

    def _sig(x: float) -> float:
        return 1.0 / (1.0 + float(np.exp(-float(np.clip(x, -20.0, 20.0)))))

    s_dist = _sig((d_euc - 0.10) / 0.025)
    s_slip = _sig((slip_p90 - 0.36) / 0.050)
    s_gain = _sig((d_euc - d_har) / 0.020)
    gamma_global = float(np.clip(s_dist * s_slip * s_gain, 0.0, 1.0))

    if gamma_global >= 0.5:
        decision = "harmonic_uv"
    elif gamma_global >= 0.15:
        decision = "blended"
    else:
        decision = "euclidean"

    return {
        "gamma_global": gamma_global,
        "area_dist_euc": d_euc,
        "area_dist_har": d_har,
        "slip_p90": slip_p90,
        "s_dist": s_dist,
        "s_slip": s_slip,
        "s_gain": s_gain,
        "route_decision": decision,
    }


def solve_slip_routed_hybrid(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    detail_scale: float = 1.0,
    keep_weight: float = 8.0,
    data_weight: float = 1.0,
    trigger_thresh: float = 0.25,
    dilation_rings: int = 2,
    ring_decay: float = 0.72,
    fold_increase_max_deg: float = 8.0,
    fast_skip_euc_thresh: float = 0.06,
    force_harmonic: bool = False,
    use_critic_gating: bool = True,
    use_local_fold_damping: bool = True,
    run_icp: bool = True,
    crop_pad_factor: float = 0.65,
    dense_threshold: int = 1200,
) -> Dict[str, Any]:
    """Phase 7 unified solver: Zero-Rebuild BVH + Fast Harmonic Disk + Intrinsic Slip-Aware Routing."""
    t0 = perf_counter_ns()
    n_global = len(target_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_fast_submesh_context(
        target_vertices,
        target_faces,
        licensed_mask,
        hard_protected_mask,
        dense_threshold=dense_threshold,
    )
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0_sub = target_vertices[ctx.sub_vertex_ids].astype(np.float64)

    base_anomaly = score_surface_anomaly_critic(
        target_vertices, target_faces, licensed_mask, hard_protected_mask, ctx=ctx
    )
    x_base_I = base_anomaly["x_base_I"]

    collar_rms = 0.0
    collar_max_err = 0.0
    align_ms = 0.0
    harmonic_ms = 0.0
    harmonic_skipped = False
    uv_diag: Dict[str, Any] = {
        "uv_hit_ratio": 0.0,
        "target_uv_inversions": 0,
        "donor_uv_inversions": 0,
        "disk_components": 0,
        "total_components": 0,
        "fallback_vertices": 0,
    }
    routing_info: Dict[str, Any] = {
        "gamma_global": 0.0,
        "area_dist_euc": 0.0,
        "area_dist_har": 0.0,
        "slip_p90": 0.0,
        "s_dist": 0.0,
        "s_slip": 0.0,
        "s_gain": 0.0,
        "route_decision": "zero_ref",
    }

    if ref_vertices is not None and ref_faces is not None:
        if run_icp:
            align_res = fast_align_reference_collar_icp(
                x0_sub[B],
                ref_vertices,
                ref_faces,
                crop_pad_factor=crop_pad_factor,
                mirror_axis=mirror_axis,
                mirror_plane_coord=mirror_plane_coord,
            )
            collar_rms = float(align_res["collar_rms"])
            collar_max_err = float(align_res["collar_max_err"])
            align_ms = float(align_res["align_ms"])
            rv_crop = align_res["ref_crop_local_verts"]
            rf_crop = align_res["ref_aligned_faces"]
            grid_local = align_res["grid_local"]
            R_tot = align_res["R"]
            t_tot = align_res["t"]
            x0_in_ref = (x0_sub - t_tot) @ R_tot
            qe_loc, qne_loc, _ = grid_local.query(x0_in_ref)
            q_euc = (qe_loc @ R_tot.T) + t_tot
            qn_euc = qne_loc @ R_tot.T
        else:
            rv = np.asarray(ref_vertices, dtype=np.float64)
            rf = np.asarray(ref_faces, dtype=np.int64)
            if mirror_axis is not None:
                rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)
            span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
            rv_crop, rf_crop = _crop_reference_submesh(rv, rf, x0_sub, pad=max(span * crop_pad_factor, 1e-4))
            grid_local = None
            R_tot, t_tot = None, None
            q_euc, qn_euc, d_all = fast_closest_points_on_triangles(x0_sub, rv_crop, rf_crop)
            collar_rms = float(np.sqrt(np.mean(d_all[B] ** 2))) if np.any(B) else 0.0
            collar_max_err = float(d_all[B].max()) if np.any(B) else 0.0

        face_touch_I = I[ctx.sub_faces].any(axis=1)
        active_faces = ctx.sub_faces[face_touch_I] if np.any(face_touch_I) else ctx.sub_faces
        d_euc_fast = _face_area_distortion(x0_sub, q_euc, active_faces)

        if (not force_harmonic) and fast_skip_euc_thresh > 0.0 and d_euc_fast < fast_skip_euc_thresh:
            harmonic_skipped = True
            q_sub = q_euc
            q_nrm = qn_euc
            routing_info = {
                "gamma_global": 0.0,
                "area_dist_euc": d_euc_fast,
                "area_dist_har": d_euc_fast,
                "slip_p90": 0.0,
                "s_dist": 0.0,
                "s_slip": 0.0,
                "s_gain": 0.0,
                "route_decision": "euclidean_fast_skip",
            }
        else:
            th0 = perf_counter_ns()
            uv_res = fast_sample_donor_via_harmonic_disk(
                x0_sub,
                ctx.sub_faces,
                rv_crop,
                rf_crop,
                R_tot=R_tot,
                t_tot=t_tot,
                grid_local=grid_local,
                q_euc_sub=q_euc,
                q_euc_nrm=qn_euc,
            )
            harmonic_ms = (perf_counter_ns() - th0) / 1e6
            uv_diag = {k: uv_res[k] for k in uv_diag.keys()}
            q_har = uv_res["q_sub"]
            qn_har = uv_res["q_nrm"]

            if force_harmonic:
                gamma = 1.0
                routing_info = compute_intrinsic_slip_routing(x0_sub, ctx.sub_faces, I, q_euc, q_har)
                routing_info["gamma_global"] = 1.0
                routing_info["route_decision"] = "forced_harmonic"
            else:
                routing_info = compute_intrinsic_slip_routing(x0_sub, ctx.sub_faces, I, q_euc, q_har)
                gamma = routing_info["gamma_global"]

            q_sub = (1.0 - gamma) * q_euc + gamma * q_har
            q_nrm_raw = (1.0 - gamma) * qn_euc + gamma * qn_har
            q_nrm = np.divide(q_nrm_raw, np.maximum(np.linalg.norm(q_nrm_raw, axis=1, keepdims=True), 1e-14))

        q_base_I = _solve_biharmonic_extension(ctx, q_sub[B])
        delta_ref_I = q_sub[I] - q_base_I
        trust_res = score_reference_trust_critic(x0_sub, q_sub, q_nrm, ctx, collar_rms, delta_ref_I)
        fused_anomaly = score_prior_verified_anomaly(
            x0_sub, x_base_I, delta_ref_I, ctx, base_anomaly, trust_res, collar_rms
        )
        g_I = trust_res["trust_I"] if use_critic_gating else np.ones(int(np.count_nonzero(I)), dtype=np.float64)
        x_hybrid_I = x_base_I + g_I[:, None] * (float(detail_scale) * delta_ref_I)
    else:
        trust_res = {"g_global": 0.0, "trust_mean": 0.0, "trust_I": np.zeros(int(np.count_nonzero(I)))}
        fused_anomaly = {
            "anomaly_I": base_anomaly["anomaly_I"].copy(),
            "prior_verified_used": False,
            "mean_anomaly": base_anomaly["mean_anomaly"],
            "p90_anomaly": base_anomaly["p90_anomaly"],
            "max_anomaly": base_anomaly["max_anomaly"],
        }
        x_hybrid_I = x_base_I

    if use_critic_gating:
        b_I = dilate_anomaly_basin(
            fused_anomaly["anomaly_I"],
            ctx,
            trigger_thresh=trigger_thresh,
            dilation_rings=dilation_rings,
            ring_decay=ring_decay,
        )
        m_I = ctx.mass_diag[I]
        d_I = x0_sub[I] - x_hybrid_I
        diag_med = max(float(np.median(ctx.A_II_csr.diagonal() / np.maximum(m_I, 1e-12))), 1e-12)
        ad_I = ctx.A_II_csr.matvec(d_I)
        num_r = float(np.sum(d_I * ad_I))
        den_r = float(np.sum(m_I[:, None] * (d_I ** 2)))
        rayleigh_scale = float(np.clip(num_r / max(den_r, 1e-18), 1e-4 * diag_med, diag_med))

        w_keep = float(keep_weight) * rayleigh_scale * ((1.0 - b_I) ** 2) * m_I
        w_data = float(data_weight) * rayleigh_scale * b_I * m_I
        w_tot = w_keep + w_data
        rhs_I = -(ad_I + w_data[:, None] * d_I)

        if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
            u_I = np.linalg.solve(ctx.A_II_dense + np.diag(w_tot), rhs_I)
        else:
            row_ids = np.repeat(np.arange(ctx.A_II_csr.nrows, dtype=np.int64), np.diff(ctx.A_II_csr.indptr))
            is_diag = row_ids == ctx.A_II_csr.indices
            new_data = ctx.A_II_csr.data.copy()
            new_data[is_diag] += w_tot[row_ids[is_diag]]
            H_csr = CSRMatrix(
                ctx.A_II_csr.nrows,
                ctx.A_II_csr.ncols,
                ctx.A_II_csr.indptr,
                ctx.A_II_csr.indices,
                new_data,
                ctx.A_II_csr.row_ids,
            )
            u_I, _ = solve_pcg(H_csr, rhs_I)
        cand_sub = x0_sub.copy()
        cand_sub[I] = x0_sub[I] + u_I
    else:
        cand_sub = x0_sub.copy()
        cand_sub[I] = x_hybrid_I

    if use_local_fold_damping:
        safe_sub, alpha, guard = apply_local_fold_damping_projection(
            x0_sub,
            cand_sub,
            ctx.sub_faces,
            I,
            fold_increase_max_deg=fold_increase_max_deg,
        )
    else:
        safe_sub, alpha, guard = apply_safety_projection(
            x0_sub,
            cand_sub,
            ctx.sub_faces,
            I,
            fold_increase_max_deg=fold_increase_max_deg,
        )

    if not guard.get("passed", True):
        guard = evaluate_safety_guard(x0_sub, safe_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg)

    full_world = target_vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    solve_ms = (perf_counter_ns() - t0) / 1e6
    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "collar_rms": collar_rms,
        "collar_max_err": collar_max_err,
        "align_ms": align_ms,
        "harmonic_ms": harmonic_ms,
        "harmonic_skipped": harmonic_skipped,
        "solve_ms": solve_ms,
        "solve_mode": ctx.solve_mode,
        "routing": routing_info,
        "uv_diagnostics": uv_diag,
        "trust_critic": {k: v for k, v in trust_res.items() if k != "trust_I"},
        "anomaly_summary": {
            "mean_anomaly": float(fused_anomaly["mean_anomaly"]),
            "p90_anomaly": float(fused_anomaly["p90_anomaly"]),
            "max_anomaly": float(fused_anomaly["max_anomaly"]),
            "prior_verified_used": bool(fused_anomaly["prior_verified_used"]),
        },
        "context": ctx,
    }
