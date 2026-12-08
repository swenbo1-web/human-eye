"""Phase 9: Diffused Spatial Safety Guard, Unfold-Aware Crease Verifier & Spatial-Coherence Noise Gate.

Fixes three structural bottlenecks identified in Phase 8:
1. Smooth 1-ring diffused vertex damping field s(v) replacing abrupt per-vertex cascades
   that over-damped healthy wide deformations (e.g. FaceCap wide_dent).
2. Unfold-aware geometric safety guard distinguishing already-crushed/inverted damaged
   triangles (allowing restoration toward ambient macro normals) from healthy triangles.
3. Edge spatial-autocorrelation noise gate rejecting unstructured random scanner noise
   while passing true spatially coherent skin wrinkles and micro-detail.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
import numpy as np

from m6_variational_lab.context_critic import _unique_directed_edges
from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    compute_vertex_normals,
    evaluate_safety_guard,
)
from m6_variational_lab.sparse_variational import SparseSubmeshContext


def _extract_manifold_face_pairs(sub_faces: np.ndarray) -> np.ndarray:
    """Return (P, 2) array of adjacent triangle indices sharing an interior manifold edge."""
    if len(sub_faces) == 0:
        return np.zeros((0, 2), dtype=np.int64)
    e_map: Dict[Tuple[int, int], int] = {}
    pairs_list = []
    for fi in range(len(sub_faces)):
        f = sub_faces[fi]
        a0, a1, a2 = int(f[0]), int(f[1]), int(f[2])
        for a, b in ((a0, a1), (a1, a2), (a2, a0)):
            key = (a, b) if a < b else (b, a)
            if key in e_map:
                pairs_list.append((e_map[key], fi))
            else:
                e_map[key] = fi
    if not pairs_list:
        return np.zeros((0, 2), dtype=np.int64)
    return np.asarray(pairs_list, dtype=np.int64)


def _compute_face_normals_safe(verts: np.ndarray, faces: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    lens = np.linalg.norm(fn, axis=1)
    safe = fn / np.maximum(lens[:, None], 1e-15)
    return safe, lens


def _compute_macro_ref_face_normals(
    before_sub: np.ndarray,
    sub_faces: np.ndarray,
    smooth_ref_sub: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Compute reference macro face normals from smooth_ref_sub or 3-ring smoothed normals."""
    if len(sub_faces) == 0:
        return np.zeros((0, 3), dtype=np.float64)
    if smooth_ref_sub is not None and len(smooth_ref_sub) == len(before_sub):
        fn_ref, _ = _compute_face_normals_safe(np.asarray(smooth_ref_sub, dtype=np.float64), sub_faces)
        return fn_ref

    n_sub = len(before_sub)
    vn_m = compute_vertex_normals(before_sub, sub_faces)
    u_e, v_e = _unique_directed_edges(sub_faces)
    if len(u_e) > 0:
        deg = np.bincount(u_e, minlength=n_sub)
        for _ in range(3):
            nxt = np.zeros_like(vn_m)
            for c in range(3):
                nxt[:, c] = np.bincount(u_e, weights=vn_m[v_e, c], minlength=n_sub)
            vn_m = np.where(
                deg[:, None] > 0,
                0.5 * vn_m + 0.5 * (nxt / np.maximum(deg[:, None], 1)),
                vn_m,
            )
            vn_m = vn_m / np.maximum(np.linalg.norm(vn_m, axis=1, keepdims=True), 1e-15)
    fn_avg = vn_m[sub_faces[:, 0]] + vn_m[sub_faces[:, 1]] + vn_m[sub_faces[:, 2]]
    return fn_avg / np.maximum(np.linalg.norm(fn_avg, axis=1, keepdims=True), 1e-15)


def evaluate_unfold_aware_safety_guard(
    before_sub: np.ndarray,
    after_sub: np.ndarray,
    sub_faces: np.ndarray,
    internal_local_mask: np.ndarray,
    fold_increase_max_deg: float = 8.0,
    smooth_ref_sub: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Safety guard distinguishing crushed pre-folded faces from originally healthy faces.

    - Originally healthy faces (~pre_folded) must obey strict zero flip & <= fold_increase_max_deg.
    - Crushed/inverted faces (pre_folded) are permitted to unfold toward smooth macro normals
      without flagging false violations, provided they do not worsen or create excessive folds.
    """
    n_f = len(sub_faces)
    if n_f == 0:
        return {
            "passed": True,
            "flipped_faces": 0,
            "extra_folds_above_limit": 0,
            "max_fold_increase_deg": 0.0,
            "pre_folded_faces": 0,
            "unfolded_faces": 0,
            "healthy_flipped_faces": 0,
            "healthy_extra_folds": 0,
            "unfold_aware": True,
        }

    fn0, lens0 = _compute_face_normals_safe(before_sub, sub_faces)
    fn_after, lens_after = _compute_face_normals_safe(after_sub, sub_faces)
    fn_ref = _compute_macro_ref_face_normals(before_sub, sub_faces, smooth_ref_sub=smooth_ref_sub)
    pairs = _extract_manifold_face_pairs(sub_faces)

    if len(pairs) > 0:
        ang0 = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn0[pairs[:, 0]], fn0[pairs[:, 1]]), -1.0, 1.0)))
        ang_after = np.degrees(
            np.arccos(np.clip(np.einsum("ij,ij->i", fn_after[pairs[:, 0]], fn_after[pairs[:, 1]]), -1.0, 1.0))
        )
    else:
        ang0 = np.zeros(0, dtype=np.float64)
        ang_after = np.zeros(0, dtype=np.float64)

    dot0_ref = np.einsum("ij,ij->i", fn0, fn_ref)
    dot_after_ref = np.einsum("ij,ij->i", fn_after, fn_ref)

    pre_folded = dot0_ref < 0.10

    changed = np.any(after_sub != before_sub, axis=1)
    affected = changed[sub_faces].any(axis=1) | internal_local_mask[sub_faces].any(axis=1)

    if not np.any(changed):
        return {
            "passed": True,
            "flipped_faces": 0,
            "extra_folds_above_limit": 0,
            "max_fold_increase_deg": 0.0,
            "pre_folded_faces": int(np.count_nonzero(pre_folded)),
            "unfolded_faces": 0,
            "healthy_flipped_faces": 0,
            "healthy_extra_folds": 0,
            "unfold_aware": True,
        }

    healthy_f = ~pre_folded
    degenerate_after = lens_after <= 1e-15
    flip_healthy = affected & healthy_f & ((np.einsum("ij,ij->i", fn_after, fn0) <= 0.0) | degenerate_after)
    healthy_flipped_faces = int(np.count_nonzero(flip_healthy))

    worsen_pre = (
        affected
        & pre_folded
        & (
            degenerate_after
            | (dot_after_ref < dot0_ref - 0.08)
        )
    )
    prefolded_worsened = int(np.count_nonzero(worsen_pre))
    unfolded_mask = affected & pre_folded & (dot_after_ref > dot0_ref + 0.05) & (dot_after_ref > 0.15)
    unfolded_faces = int(np.count_nonzero(unfolded_mask))

    healthy_extra_folds = 0
    prefolded_angle_bad = 0
    max_fold_increase_deg = 0.0

    if len(pairs) > 0:
        p0, p1 = pairs[:, 0], pairs[:, 1]
        pair_aff = affected[p0] | affected[p1]
        both_healthy = (~pre_folded[p0]) & (~pre_folded[p1])
        diff_deg = ang_after - ang0

        h_mask = pair_aff & both_healthy
        if np.any(h_mask):
            max_fold_increase_deg = float(max(0.0, np.max(diff_deg[h_mask])))
            healthy_extra_folds = int(np.count_nonzero(diff_deg[h_mask] > float(fold_increase_max_deg)))

        pre_pair = pair_aff & (pre_folded[p0] | pre_folded[p1])
        if np.any(pre_pair):
            bad_pre_ang = ang_after[pre_pair] > np.maximum(ang0[pre_pair] + float(fold_increase_max_deg), 45.0)
            prefolded_angle_bad = int(np.count_nonzero(bad_pre_ang))

    passed = (
        (healthy_flipped_faces == 0)
        and (healthy_extra_folds == 0)
        and (prefolded_worsened == 0)
        and (prefolded_angle_bad == 0)
    )

    return {
        "passed": bool(passed),
        "flipped_faces": healthy_flipped_faces,
        "extra_folds_above_limit": healthy_extra_folds + prefolded_angle_bad,
        "max_fold_increase_deg": float(max_fold_increase_deg),
        "pre_folded_faces": int(np.count_nonzero(pre_folded)),
        "unfolded_faces": unfolded_faces,
        "healthy_flipped_faces": healthy_flipped_faces,
        "healthy_extra_folds": healthy_extra_folds,
        "prefolded_worsened": prefolded_worsened,
        "unfold_aware": True,
    }


def apply_diffused_fold_damping_projection(
    x0_sub: np.ndarray,
    cand_sub: np.ndarray,
    sub_faces: np.ndarray,
    movable_mask: np.ndarray,
    fold_increase_max_deg: float = 8.0,
    max_passes: int = 14,
    damp_factor: float = 0.72,
    smooth_alpha: float = 0.45,
    unfold_aware: bool = False,
    smooth_ref_sub: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, float, Dict[str, Any]]:
    """Apply smooth 1-ring diffused vertex damping s(v) before final safety projection.

    Prevents abrupt per-vertex damping cascades while strictly enforcing either the
    frozen evaluate_safety_guard (unfold_aware=False) or evaluate_unfold_aware_safety_guard
    (unfold_aware=True).
    """
    x0 = np.asarray(x0_sub, dtype=np.float64)
    cand = np.asarray(cand_sub, dtype=np.float64)
    mov = np.asarray(movable_mask, dtype=bool)

    if len(sub_faces) == 0 or not np.any(mov):
        return apply_safety_projection(
            x0, cand, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg
        )

    pairs = _extract_manifold_face_pairs(sub_faces)
    if len(pairs) == 0:
        return apply_safety_projection(
            x0, cand, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg
        )

    n_sub = len(x0)
    u = cand - x0
    fn0, _ = _compute_face_normals_safe(x0, sub_faces)
    ang0 = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn0[pairs[:, 0]], fn0[pairs[:, 1]]), -1.0, 1.0)))

    u_e, v_e = _unique_directed_edges(sub_faces)
    deg = np.bincount(u_e, minlength=n_sub) if len(u_e) > 0 else np.zeros(n_sub, dtype=np.int64)

    pre_folded = np.zeros(len(sub_faces), dtype=bool)
    fn_ref = fn0
    if unfold_aware:
        fn_ref = _compute_macro_ref_face_normals(x0, sub_faces, smooth_ref_sub=smooth_ref_sub)
        pre_folded = np.einsum("ij,ij->i", fn0, fn_ref) < 0.10

    p0, p1 = pairs[:, 0], pairs[:, 1]
    s = np.where(mov, 1.0, 0.0)

    for _ in range(int(max_passes)):
        cur = x0 + s[:, None] * u
        fn, lens = _compute_face_normals_safe(cur, sub_faces)
        ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn[p0], fn[p1]), -1.0, 1.0)))

        f0_deg = lens[p0] <= 1e-15
        f1_deg = lens[p1] <= 1e-15
        f0_ok = (np.einsum("ij,ij->i", fn[p0], fn0[p0]) > 0.1) & (~f0_deg)
        f1_ok = (np.einsum("ij,ij->i", fn[p1], fn0[p1]) > 0.1) & (~f1_deg)
        ang_ok = (ang - ang0) <= float(fold_increase_max_deg)

        if unfold_aware:
            pre0, pre1 = pre_folded[p0], pre_folded[p1]
            r0_new = np.einsum("ij,ij->i", fn[p0], fn_ref[p0])
            r0_old = np.einsum("ij,ij->i", fn0[p0], fn_ref[p0])
            r1_new = np.einsum("ij,ij->i", fn[p1], fn_ref[p1])
            r1_old = np.einsum("ij,ij->i", fn0[p1], fn_ref[p1])

            f0_ok = f0_ok | (pre0 & (~f0_deg) & (r0_new >= r0_old - 0.08))
            f1_ok = f1_ok | (pre1 & (~f1_deg) & (r1_new >= r1_old - 0.08))
            ang_ok = np.where(
                pre0 | pre1,
                ang <= np.maximum(ang0 + float(fold_increase_max_deg), 45.0),
                ang_ok,
            )

        bad = (~ang_ok) | (~f0_ok) | (~f1_ok)
        if not np.any(bad):
            break

        bad_faces = np.unique(pairs[bad].ravel())
        bad_verts = np.unique(sub_faces[bad_faces].ravel())
        bm = np.zeros(n_sub, dtype=bool)
        bm[bad_verts] = True
        bm &= mov
        if not np.any(bm):
            break

        s[bm] *= float(damp_factor)
        if len(u_e) > 0:
            s_nbr = np.bincount(u_e, weights=s[v_e], minlength=n_sub) / np.maximum(deg, 1)
            s_sm = np.where(mov, (1.0 - float(smooth_alpha)) * s + float(smooth_alpha) * s_nbr, 0.0)
            s = np.where(mov, np.minimum(s, s_sm), 0.0)

    out_diff = x0 + s[:, None] * u

    if not unfold_aware:
        safe_diff, al_diff, g_diff = apply_safety_projection(
            x0, out_diff, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg
        )
        safe_unif, al_unif, g_unif = apply_safety_projection(
            x0, cand, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg
        )
        rms_diff = float(np.sqrt(np.mean(np.sum((safe_diff[mov] - x0[mov]) ** 2, axis=1))))
        rms_unif = float(np.sqrt(np.mean(np.sum((safe_unif[mov] - x0[mov]) ** 2, axis=1))))
        if rms_diff >= rms_unif:
            eff_alpha = float(np.mean(s[mov])) * float(al_diff)
            return safe_diff, eff_alpha, g_diff
        return safe_unif, float(al_unif), g_unif

    # Unfold-aware path: verify strictly with unfold-aware guard; bisect global scale if needed
    guard_u = evaluate_unfold_aware_safety_guard(
        x0, out_diff, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg, smooth_ref_sub=smooth_ref_sub
    )
    if guard_u["passed"]:
        return out_diff, float(np.mean(s[mov])), guard_u

    lo, hi = 0.0, 1.0
    best_out = x0.copy()
    best_guard = evaluate_unfold_aware_safety_guard(
        x0, best_out, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg, smooth_ref_sub=smooth_ref_sub
    )
    best_scale = 0.0
    for _ in range(12):
        mid = 0.5 * (lo + hi)
        trial = x0 + (mid * s[:, None]) * u
        g_try = evaluate_unfold_aware_safety_guard(
            x0, trial, sub_faces, mov, fold_increase_max_deg=fold_increase_max_deg, smooth_ref_sub=smooth_ref_sub
        )
        if g_try["passed"]:
            best_out = trial
            best_guard = g_try
            best_scale = mid
            lo = mid
        else:
            hi = mid

    return best_out, float(best_scale * np.mean(s[mov])), best_guard


def compute_spatial_coherence_noise_gate(
    delta_micro_I: np.ndarray,
    q_nrm_I: np.ndarray,
    ctx: SparseSubmeshContext,
    g_global: float,
) -> Dict[str, Any]:
    """Distinguish coherent micro skin details from unstructured scanner noise via 1-ring correlation."""
    I = ctx.internal_local_mask
    internal_ids = np.flatnonzero(I)
    n_I = len(internal_ids)

    if n_I <= 1 or len(ctx.sub_faces) == 0:
        g_trust_soft = float(np.clip((float(g_global) - 0.15) / 0.25, 0.0, 1.0))
        return {
            "corr_dm": 1.0,
            "qn_coh": 1.0,
            "g_coh_dm": 1.0,
            "g_coh_qn": 1.0,
            "g_coh": 1.0,
            "g_trust_soft": g_trust_soft,
            "w_macro_gate": g_trust_soft,
            "w_micro_gate": g_trust_soft,
            "donor_rejected": bool(g_trust_soft <= 1e-6),
        }

    inv_map = np.full(len(I), -1, dtype=np.int64)
    inv_map[internal_ids] = np.arange(n_I, dtype=np.int64)
    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    int_e = I[u_e] & I[v_e]

    if not np.any(int_e):
        corr_dm = 1.0
        qn_coh = 1.0
    else:
        ui = inv_map[u_e[int_e]]
        vi = inv_map[v_e[int_e]]
        dm = np.asarray(delta_micro_I, dtype=np.float64)
        e_dm = float(np.sqrt(np.sum(dm[ui] ** 2) * np.sum(dm[vi] ** 2))) + 1e-18
        corr_dm = float(np.sum(dm[ui] * dm[vi]) / e_dm)

        qn = np.asarray(q_nrm_I, dtype=np.float64)
        qn_norms = np.maximum(np.linalg.norm(qn, axis=1, keepdims=True), 1e-12)
        qn = qn / qn_norms
        qn_coh = float(np.mean(np.einsum("ij,ij->i", qn[ui], qn[vi])))

    g_coh_dm = float(np.clip((corr_dm - 0.35) / 0.30, 0.0, 1.0))
    g_coh_qn = float(np.clip((qn_coh - 0.78) / 0.14, 0.0, 1.0))
    g_coh = g_coh_dm * g_coh_qn

    g_glb = float(g_global)
    g_trust_soft = float(np.clip((g_glb - 0.15) / 0.25, 0.0, 1.0))
    w_macro_gate = g_trust_soft
    w_micro_gate = float(max(g_trust_soft, g_coh * float(np.clip(g_glb / 0.25, 0.0, 1.0))))
    donor_rejected = bool((w_macro_gate <= 1e-6) and (w_micro_gate <= 1e-6))

    return {
        "corr_dm": corr_dm,
        "qn_coh": qn_coh,
        "g_coh_dm": g_coh_dm,
        "g_coh_qn": g_coh_qn,
        "g_coh": g_coh,
        "g_trust_soft": g_trust_soft,
        "w_macro_gate": w_macro_gate,
        "w_micro_gate": w_micro_gate,
        "donor_rejected": donor_rejected,
    }
