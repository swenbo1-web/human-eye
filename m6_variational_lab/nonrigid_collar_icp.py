"""Phase 8: Cavity-filtered SE(3) Point-to-Plane Collar ICP & Regularized Collar RBF Warp.

Fixes Kabsch / naive ICP misalignment caused by back-facing / inner-cavity donor triangles
(e.g. LeePerrySmith decimated/wide holes near mouth/eye/ear cavities) and adds a
clamped, smooth RBF/TPS collar residual warp for slight non-rigid pose/shape mismatch.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional, Tuple
import numpy as np

from m6_variational_lab.spatial_accel import SpatialHashTriangles
from m6_variational_lab.cross_topology_transfer import _crop_reference_submesh


def _so3_exp(omega: np.ndarray) -> np.ndarray:
    """Rodrigues exponential map so(3) -> SO(3)."""
    w = np.asarray(omega, dtype=np.float64)
    theta = float(np.linalg.norm(w))
    if theta < 1e-12:
        K = np.array(
            [
                [0.0, -w[2], w[1]],
                [w[2], 0.0, -w[0]],
                [-w[1], w[0], 0.0],
            ],
            dtype=np.float64,
        )
        return np.eye(3, dtype=np.float64) + K + 0.5 * (K @ K)
    axis = w / theta
    K = np.array(
        [
            [0.0, -axis[2], axis[1]],
            [axis[2], 0.0, -axis[0]],
            [-axis[1], axis[0], 0.0],
        ],
        dtype=np.float64,
    )
    return (
        np.eye(3, dtype=np.float64)
        + np.sin(theta) * K
        + (1.0 - np.cos(theta)) * (K @ K)
    )


def _compute_face_normals(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    if len(faces) == 0:
        return np.zeros((0, 3), dtype=np.float64)
    v0 = vertices[faces[:, 0]]
    v1 = vertices[faces[:, 1]]
    v2 = vertices[faces[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(fn, axis=1, keepdims=True)
    return fn / np.maximum(norms, 1e-12)


def _normalize_rows(arr: np.ndarray) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float64)
    if a.ndim != 2 or len(a) == 0:
        return a
    norms = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.maximum(norms, 1e-12)


def _farthest_point_sample(pts: np.ndarray, k: int) -> np.ndarray:
    n = len(pts)
    if n <= k:
        return np.arange(n, dtype=np.int64)
    selected = np.zeros(k, dtype=np.int64)
    centroid = np.mean(pts, axis=0)
    d0 = np.sum((pts - centroid) ** 2, axis=1)
    selected[0] = int(np.argmax(d0))
    min_d2 = np.sum((pts - pts[selected[0]]) ** 2, axis=1)
    for i in range(1, k):
        idx = int(np.argmax(min_d2))
        selected[i] = idx
        d2 = np.sum((pts - pts[idx]) ** 2, axis=1)
        min_d2 = np.minimum(min_d2, d2)
    return selected


def align_collar_point_to_plane_se3(
    collar_pts: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
    collar_normals: Optional[np.ndarray] = None,
    n_iter: int = 15,
    pad_factor: float = 3.5,
    normal_dot_min: float = 0.05,
    huber_k: float = 2.5,
    max_step_rot_deg: float = 15.0,
) -> Dict[str, object]:
    """Rigidly aligns collar_pts onto ref mesh using cavity-filtered SE(3) point-to-plane GN.

    Filters donor crop triangles whose face normals oppose the mean collar outward normal
    before building the spatial acceleration structure, keeping full rv_crop indexing intact
    so triangle vertex IDs remain aligned with SpatialHashTriangles / Blender BVH.
    """
    pts = np.asarray(collar_pts, dtype=np.float64)
    rv = np.asarray(ref_vertices, dtype=np.float64)
    rf = np.asarray(ref_faces, dtype=np.int64)

    if len(pts) < 4 or len(rv) < 3 or len(rf) == 0:
        grid = SpatialHashTriangles(rv, rf, backend="auto") if (len(rv) >= 3 and len(rf) > 0) else None
        return {
            "R": np.eye(3, dtype=np.float64),
            "t": np.zeros(3, dtype=np.float64),
            "collar_rms": 0.0,
            "collar_med": 0.0,
            "rv_crop": rv,
            "rf_crop": rf,
            "rf_front": rf,
            "grid_local": grid,
            "n_raw_faces": int(len(rf)),
            "n_front_faces": int(len(rf)),
            "n_iters": 0,
        }

    span = max(float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))), 1e-6)
    pad = float(pad_factor) * span
    rv_c, rf_c = _crop_reference_submesh(rv, rf, pts, pad=pad)
    if len(rv_c) < 3 or len(rf_c) == 0:
        rv_c, rf_c = rv, rf

    cn = None
    mean_tn = None
    if collar_normals is not None and len(collar_normals) == len(pts):
        cn = _normalize_rows(collar_normals)
        m = np.mean(cn, axis=0)
        m_norm = float(np.linalg.norm(m))
        if m_norm > 1e-8:
            mean_tn = m / m_norm

    rf_f = rf_c
    if mean_tn is not None and len(rf_c) > 0:
        fn_c = _compute_face_normals(rv_c, rf_c)
        keep_f = (fn_c @ mean_tn) > float(normal_dot_min)
        if int(np.sum(keep_f)) >= max(4, min(16, len(rf_c) // 4)):
            rf_f = rf_c[keep_f]

    # CRITICAL: pass full rv_c so vertex indices in rf_f stay synchronized with rv_c.
    grid = SpatialHashTriangles(rv_c, rf_f, backend="auto")

    R = np.eye(3, dtype=np.float64)
    t = np.zeros(3, dtype=np.float64)
    max_step_rot_rad = float(np.deg2rad(max_step_rot_deg))
    n_pts = len(pts)
    n_iters_done = 0

    for _it in range(int(n_iter)):
        P = pts @ R.T + t
        q, q_nrm, d_euclid = grid.query(P)

        if cn is not None:
            cn_rot = cn @ R.T
            dots = np.sum(cn_rot * q_nrm, axis=1)
            orient_ok = dots > float(normal_dot_min)
            if int(np.sum(orient_ok)) < max(4, n_pts // 4):
                orient_ok = dots > -0.2
            if int(np.sum(orient_ok)) < 4:
                orient_ok = np.ones(n_pts, dtype=bool)
        else:
            orient_ok = np.ones(n_pts, dtype=bool)

        d_ok = d_euclid[orient_ok]
        med_d = float(np.median(d_ok))
        mad = max(
            float(np.median(np.abs(d_ok - med_d))) * 1.4826,
            0.25 * med_d,
            1e-6,
        )
        thresh = max(med_d + float(huber_k) * mad, 1e-5)
        w = np.where(d_euclid <= thresh, 1.0, thresh / np.maximum(d_euclid, 1e-12))
        w = np.where(orient_ok, w, 0.0)
        w_sum = float(np.sum(w))
        if w_sum <= 1e-12:
            break

        mu_P = np.sum(P * w[:, None], axis=0) / w_sum
        P_c = P - mu_P

        # Linearize (d_omega x P_c + d_v + P - q) . q_nrm = 0
        # => (P_c x q_nrm) . d_omega + q_nrm . d_v = - (P - q) . q_nrm
        J = np.empty((n_pts, 6), dtype=np.float64)
        J[:, :3] = np.cross(P_c, q_nrm)
        J[:, 3:] = q_nrm
        rhs_vec = -np.sum((P - q) * q_nrm, axis=1)

        Jw = J * w[:, None]
        H = Jw.T @ J
        g = Jw.T @ rhs_vec

        rot_damp = max(span * span, 1e-4) * 1e-3 * max(w_sum, 1.0)
        trn_damp = 1e-5 * max(w_sum, 1.0)
        H += np.diag([rot_damp, rot_damp, rot_damp, trn_damp, trn_damp, trn_damp])

        try:
            delta = np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            delta, *_ = np.linalg.lstsq(H, g, rcond=None)

        omega = delta[:3]
        dv = delta[3:]

        om_norm = float(np.linalg.norm(omega))
        if om_norm > max_step_rot_rad:
            omega = omega * (max_step_rot_rad / om_norm)
        dv_norm = float(np.linalg.norm(dv))
        max_step_trn = 0.5 * span
        if dv_norm > max_step_trn:
            dv = dv * (max_step_trn / dv_norm)

        dR = _so3_exp(omega)
        R = dR @ R
        # Re-orthogonalize numerically via SVD on tiny drift
        U_r, _, Vt_r = np.linalg.svd(R)
        R = U_r @ Vt_r
        if np.linalg.det(R) < 0.0:
            U_r[:, -1] *= -1.0
            R = U_r @ Vt_r

        t = dR @ t + (mu_P - dR @ mu_P + dv)
        n_iters_done += 1

        if float(np.linalg.norm(omega)) < 1e-5 and dv_norm < 1e-6 * span:
            break

    P_final = pts @ R.T + t
    _, _, d_final = grid.query(P_final)
    collar_rms = float(np.sqrt(np.mean(d_final ** 2)))
    collar_med = float(np.median(d_final))

    return {
        "R": R,
        "t": t,
        "collar_rms": collar_rms,
        "collar_med": collar_med,
        "rv_crop": rv_c,
        "rf_crop": rf_c,
        "rf_front": rf_f,
        "grid_local": grid,
        "n_raw_faces": int(len(rf_c)),
        "n_front_faces": int(len(rf_f)),
        "n_iters": int(n_iters_done),
    }


def fit_collar_nonrigid_warp(
    collar_pts: np.ndarray,
    align_res: Dict[str, object],
    reg_lambda: float = 1e-2,
    max_warp_frac: float = 0.15,
    max_anchors: int = 64,
    sigma_frac: float = 0.45,
) -> Dict[str, object]:
    """Fits a collar-only regularized Gaussian RBF residual warp after rigid SE(3).

    Models residual displacement disp(p_rigid) = q_collar - p_rigid on the boundary collar,
    with radial magnitude hard-clamped by max_warp_frac * collar_span so extrapolation across
    deep interior holes stays smooth, bounded, and inversion-safe.
    """
    pts = np.asarray(collar_pts, dtype=np.float64)
    R = np.asarray(align_res["R"], dtype=np.float64)
    t = np.asarray(align_res["t"], dtype=np.float64)
    grid: Optional[SpatialHashTriangles] = align_res.get("grid_local")  # type: ignore[assignment]

    if len(pts) < 4 or grid is None:
        def _id_eval(p: np.ndarray) -> np.ndarray:
            return np.zeros((len(p), 3), dtype=np.float64)

        return {
            "warp_fn": _id_eval,
            "transform_to_donor": lambda x: np.asarray(x, dtype=np.float64) @ R.T + t,
            "pull_donor_to_target": lambda q, x_rigid_ref=None: (np.asarray(q, dtype=np.float64) - t) @ R,
            "warped_collar_rms": float(align_res.get("collar_rms", 0.0)),
            "rigid_collar_rms": float(align_res.get("collar_rms", 0.0)),
            "max_warp_disp": 0.0,
            "n_anchors": 0,
        }

    P_rigid = pts @ R.T + t
    q_col, _, d_col = grid.query(P_rigid)
    rigid_rms = float(np.sqrt(np.mean(d_col ** 2)))

    span = max(float(np.linalg.norm(P_rigid.max(axis=0) - P_rigid.min(axis=0))), 1e-6)
    max_warp = float(max_warp_frac) * span

    med_d = float(np.median(d_col))
    p85_d = float(np.percentile(d_col, 85)) if len(d_col) > 0 else med_d
    outlier_cut = max(3.0 * med_d, 1.5 * p85_d, 1e-6)
    valid = d_col <= outlier_cut
    if int(np.sum(valid)) < max(4, len(P_rigid) // 4):
        valid = np.ones(len(P_rigid), dtype=bool)

    P_fit = P_rigid[valid]
    disp_fit = q_col[valid] - P_fit

    # Huber weights on collar residuals
    d_fit = np.linalg.norm(disp_fit, axis=1)
    med_df = max(float(np.median(d_fit)), 1e-6)
    huber_cut = max(2.5 * med_df, 1e-5)
    w_fit = np.where(d_fit <= huber_cut, 1.0, huber_cut / np.maximum(d_fit, 1e-12))

    anchor_idx = _farthest_point_sample(P_fit, int(max_anchors))
    centers = P_fit[anchor_idx]
    m = len(centers)
    sigma = max(float(sigma_frac) * span, 1e-5)
    inv_2sig2 = 1.0 / (2.0 * sigma * sigma)

    d2_nm = np.sum((P_fit[:, None, :] - centers[None, :, :]) ** 2, axis=2)
    Phi_nm = np.exp(-d2_nm * inv_2sig2)

    d2_mm = np.sum((centers[:, None, :] - centers[None, :, :]) ** 2, axis=2)
    Phi_mm = np.exp(-d2_mm * inv_2sig2)

    Phi_w = Phi_nm * w_fit[:, None]
    w_scale = max(float(np.sum(w_fit)) / max(m, 1), 1.0)
    lam = max(float(reg_lambda), 1e-6) * w_scale

    A = Phi_w.T @ Phi_nm + lam * Phi_mm + (1e-6 * w_scale) * np.eye(m, dtype=np.float64)
    B = Phi_w.T @ disp_fit
    try:
        alpha = np.linalg.solve(A, B)
    except np.linalg.LinAlgError:
        alpha, *_ = np.linalg.lstsq(A, B, rcond=None)

    def _eval_warp(points_rigid: np.ndarray) -> np.ndarray:
        P_in = np.asarray(points_rigid, dtype=np.float64)
        if len(P_in) == 0:
            return np.zeros((0, 3), dtype=np.float64)
        d2 = np.sum((P_in[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        K = np.exp(-d2 * inv_2sig2)
        disp = K @ alpha
        mags = np.linalg.norm(disp, axis=1, keepdims=True)
        # Smooth saturation + hard safety ceiling at max_warp
        if max_warp > 0.0:
            scale = np.where(mags > max_warp, max_warp / np.maximum(mags, 1e-12), 1.0)
            disp = disp * scale
        return disp

    def _transform_to_donor(target_pts: np.ndarray) -> np.ndarray:
        p_rig = np.asarray(target_pts, dtype=np.float64) @ R.T + t
        return p_rig + _eval_warp(p_rig)

    def _pull_donor_to_target(
        donor_pts: np.ndarray,
        target_pts_ref: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        q_in = np.asarray(donor_pts, dtype=np.float64)
        if target_pts_ref is not None:
            p_rig = np.asarray(target_pts_ref, dtype=np.float64) @ R.T + t
            w_ref = _eval_warp(p_rig)
        else:
            # Approximate inverse at donor location by subtracting predicted warp at q_in
            w_ref = _eval_warp(q_in)
        return (q_in - w_ref - t) @ R

    w_col = _eval_warp(P_rigid)
    P_warped = P_rigid + w_col
    _, _, d_warped = grid.query(P_warped)
    warped_rms = float(np.sqrt(np.mean(d_warped ** 2)))
    max_warp_disp = float(np.max(np.linalg.norm(w_col, axis=1))) if len(w_col) > 0 else 0.0

    return {
        "warp_fn": _eval_warp,
        "transform_to_donor": _transform_to_donor,
        "pull_donor_to_target": _pull_donor_to_target,
        "centers": centers,
        "alpha": alpha,
        "sigma": sigma,
        "max_warp": max_warp,
        "rigid_collar_rms": rigid_rms,
        "warped_collar_rms": warped_rms,
        "max_warp_disp": max_warp_disp,
        "n_anchors": int(m),
    }


def warp_and_sample_donor(
    pts_target: np.ndarray,
    align_res: Dict[str, object],
    warp_res: Optional[Dict[str, object]] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Maps target points via SE(3) + optional collar warp, queries donor BVH, pulls back."""
    R = np.asarray(align_res["R"], dtype=np.float64)
    t = np.asarray(align_res["t"], dtype=np.float64)
    grid: SpatialHashTriangles = align_res["grid_local"]  # type: ignore[assignment]

    pts = np.asarray(pts_target, dtype=np.float64)
    if warp_res is not None:
        p_query = warp_res["transform_to_donor"](pts)
    else:
        p_query = pts @ R.T + t

    q_donor, qn_donor, d_query = grid.query(p_query)

    if warp_res is not None:
        q_target = warp_res["pull_donor_to_target"](q_donor, target_pts_ref=pts)
    else:
        q_target = (q_donor - t) @ R
    qn_target = qn_donor @ R
    return q_target, qn_target, d_query
