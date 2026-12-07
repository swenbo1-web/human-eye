"""Online 3-DoF Bayesian Pareto Preference Memory Cell & Parametric Manifold Synthesizer.

Phase 6 Module B (M6-VARIATIONAL-MANIFOLD-006):
- Topology- & scale-invariant 6D patch descriptor phi(X_sub) in R^6 derived purely from intrinsic
  differential geometry (no mesh topology IDs, no ground-truth target leakage).
- Exact conjugate Bayesian Matrix-Normal Memory Cell over the 4 manifold editing knobs
  theta = [c0_norm, c1_norm, c2_norm, log_keep] in R^4:
    * Closed-form O(d^3) d=6 direct ridge updates & Laplace/Bradley-Terry pairwise updates.
    * Monotonically contracting epistemic uncertainty sigma(phi) guiding exploration vs exploitation.
    * JSON state serialization for persistent artist/project style memory across unrelated meshes.
- Safe manifold candidate synthesizer integrating k_keep skin-retention regularization, 3-DoF orthogonal
  spectral basis projection, and Phase 5 Local Fold-Damping safety projection.
"""

from __future__ import annotations

from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from m6_variational_lab.adaptive_basin_critic import apply_local_fold_damping_projection
from m6_variational_lab.context_critic import score_surface_anomaly_critic
from m6_variational_lab.manifold_solver import (
    SubmeshContext,
    build_submesh_context,
    compute_spectral_manifold,
)
from m6_variational_lab.sparse_variational import build_fast_submesh_context


DEFAULT_PRIOR_W = np.array(
    [
        [0.80, 0.00, 0.00, 1.50],  # intercept baseline (~balanced dome, exp(1.5)~4.5 keep)
        [0.00, 0.00, 0.00, 0.00],  # log(1 + med(|H|) * L_area)
        [0.00, 0.00, 0.00, 0.00],  # p90_anomaly
        [0.00, 0.00, 0.00, 0.00],  # g_global
        [0.00, 0.00, 0.00, 0.00],  # fair_rms / (0.05 * L_area)
        [0.00, 0.00, 0.00, 0.00],  # normal_div_med / 30 deg
    ],
    dtype=np.float64,
)

THETA_LOW = np.array([-2.5, -2.0, -2.0, -2.0], dtype=np.float64)
THETA_HIGH = np.array([2.5, 2.0, 2.0, 4.5], dtype=np.float64)


def _clamp_theta(theta: np.ndarray) -> np.ndarray:
    return np.clip(np.asarray(theta, dtype=np.float64), THETA_LOW, THETA_HIGH)


def extract_patch_context_features(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    g_global: float = 0.0,
    ctx: Optional[Any] = None,
    base_anomaly: Optional[Dict[str, Any]] = None,
) -> np.ndarray:
    """Extract a 6D similarity- and topology-invariant feature vector phi in R^6.

    Features:
      phi[0] = 1.0  (bias)
      phi[1] = log(1 + median(|H_I|) * L_area)        (scale-invariant mean curvature)
      phi[2] = clip(p90_anomaly, 0, 1)                (intrinsic surface defect severity)
      phi[3] = clip(g_global, 0, 1)                   (donor reference trust score)
      phi[4] = clip(fair_rms / (0.05 * L_area), 0, 2) (normalized smoothing relief)
      phi[5] = clip(normal_div_med / 30.0, 0, 2)      (1-ring dihedral sharpness)
    """
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    if ctx is None or not hasattr(ctx, "L_csr") or base_anomaly is None:
        active_pts = vertices[licensed_mask] if np.any(licensed_mask) else vertices
        center = np.mean(active_pts, axis=0)
        span = max(float(np.linalg.norm(active_pts.max(axis=0) - active_pts.min(axis=0))), 1e-8)
        verts_eval = (vertices.astype(np.float64) - center) / span
        fast_ctx = build_fast_submesh_context(verts_eval, faces, licensed_mask, hard_protected_mask)
        base_anomaly = score_surface_anomaly_critic(
            verts_eval, faces, licensed_mask, hard_protected_mask, ctx=fast_ctx
        )
    else:
        verts_eval = vertices
        fast_ctx = ctx

    desc = base_anomaly["descriptors"]
    I = fast_ctx.internal_local_mask
    x0_sub = verts_eval[fast_ctx.sub_vertex_ids].astype(np.float64)
    L_area = max(float(desc["patch_area_scale"]), 1e-8)

    if np.any(I):
        med_abs_H = float(np.median(np.abs(desc["mean_curvature"][I])))
        normal_div_med = float(np.median(desc["phi_deg"][I]))
        fair_disp = base_anomaly["x_base_I"] - x0_sub[I]
        fair_rms = float(np.sqrt(np.mean(np.sum(fair_disp ** 2, axis=1))))
    else:
        med_abs_H = 0.0
        normal_div_med = 0.0
        fair_rms = 0.0

    phi = np.array(
        [
            1.0,
            float(np.log1p(max(med_abs_H * L_area, 0.0))),
            float(np.clip(base_anomaly["p90_anomaly"], 0.0, 1.0)),
            float(np.clip(g_global, 0.0, 1.0)),
            float(np.clip(fair_rms / (0.05 * L_area), 0.0, 2.0)),
            float(np.clip(normal_div_med / 30.0, 0.0, 2.0)),
        ],
        dtype=np.float64,
    )
    return phi


class BayesianPreferenceMemoryCell:
    """Closed-form conjugate Matrix-Normal Preference Memory Cell on R^6 -> R^4."""

    def __init__(
        self,
        prior_lambda: float = 0.35,
        obs_weight_direct: float = 2.0,
        obs_weight_pair: float = 0.65,
        dof_scales: Optional[np.ndarray] = None,
        prior_W: Optional[np.ndarray] = None,
    ) -> None:
        self.dim_x = 6
        self.dim_theta = 4
        self.prior_lambda = float(prior_lambda)
        self.obs_weight_direct = float(obs_weight_direct)
        self.obs_weight_pair = float(obs_weight_pair)
        self.dof_scales = (
            np.asarray(dof_scales, dtype=np.float64).copy()
            if dof_scales is not None
            else np.array([0.55, 0.35, 0.35, 0.70], dtype=np.float64)
        )
        self.W0 = (
            np.asarray(prior_W, dtype=np.float64).copy()
            if prior_W is not None
            else DEFAULT_PRIOR_W.copy()
        )
        self.Lambda = self.prior_lambda * np.eye(self.dim_x, dtype=np.float64)
        self.H = self.Lambda @ self.W0
        self.W = self.W0.copy()
        self.direct_updates = 0
        self.pairwise_updates = 0

    def predict(self, phi: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Return (theta_mean, theta_std) for normalized 6D feature vector phi."""
        x = np.asarray(phi, dtype=np.float64).reshape(self.dim_x)
        theta_mean = _clamp_theta(x @ self.W)
        inv_l_x = np.linalg.solve(self.Lambda, x)
        epistemic_var = max(float(x @ inv_l_x), 1e-12)
        theta_std = self.dof_scales * float(np.sqrt(epistemic_var))
        return theta_mean, theta_std

    def propose_gallery(
        self,
        phi: np.ndarray,
        seed: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Synthesize 4 orthogonal Bayesian Pareto candidates around posterior mean & uncertainty."""
        mean_th, std_th = self.predict(phi)
        rng = np.random.default_rng(seed)

        # Orthogonal axis probes avoid anti-correlating dome amplitude (u0) with skin-keep (log_keep)
        s0 = float(rng.choice((-1.0, 1.0)))
        s3 = float(rng.choice((-1.0, 1.0)))
        axis_dome = _clamp_theta(mean_th + np.array([s0 * max(0.35, float(std_th[0])), 0.0, 0.0, 0.0]))
        axis_keep = _clamp_theta(mean_th + np.array([0.0, 0.0, 0.0, s3 * max(0.55, float(std_th[3]))]))

        # Thompson sample explores joint posterior uncertainty across all 4 DoFs
        z = np.clip(rng.normal(0.0, 1.0, size=self.dim_theta), -1.6, 1.6)
        thompson = _clamp_theta(mean_th + z * np.maximum(std_th, 0.25 * self.dof_scales))

        return [
            {"name": "MAP_Mean", "theta": mean_th.copy(), "std": std_th.copy()},
            {"name": "Axis_Dome", "theta": axis_dome, "std": std_th.copy()},
            {"name": "Axis_Keep", "theta": axis_keep, "std": std_th.copy()},
            {"name": "Thompson_Explore", "theta": thompson, "std": std_th.copy()},
        ]

    def update_direct(
        self,
        phi: np.ndarray,
        theta_target: np.ndarray,
        obs_weight: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Exact closed-form conjugate Bayesian update from direct parameter choice."""
        x = np.asarray(phi, dtype=np.float64).reshape(self.dim_x)
        y = _clamp_theta(np.asarray(theta_target, dtype=np.float64).reshape(self.dim_theta))
        w = float(self.obs_weight_direct if obs_weight is None else obs_weight)

        self.Lambda = self.Lambda + w * np.outer(x, x)
        self.H = self.H + w * np.outer(x, y)
        self.W = np.linalg.solve(self.Lambda, self.H)
        self.direct_updates += 1
        pred_after, std_after = self.predict(x)
        return {
            "mode": "direct",
            "theta_mean_after": pred_after,
            "theta_std_after": std_after,
        }

    def update_pairwise(
        self,
        phi: np.ndarray,
        theta_win: np.ndarray,
        theta_lose: np.ndarray,
        obs_weight: Optional[float] = None,
        step_scale: float = 0.95,
        temp: float = 0.35,
    ) -> Dict[str, Any]:
        """Laplace-approximated Bradley-Terry preference update mapped to conjugate update."""
        x = np.asarray(phi, dtype=np.float64).reshape(self.dim_x)
        tw = _clamp_theta(np.asarray(theta_win, dtype=np.float64).reshape(self.dim_theta))
        tl = _clamp_theta(np.asarray(theta_lose, dtype=np.float64).reshape(self.dim_theta))
        w_base = float(self.obs_weight_pair if obs_weight is None else obs_weight)

        theta_hat, _ = self.predict(x)
        # Symmetric midpoint Bradley-Terry logistic score comparing tw vs tl relative to theta_hat
        norm_scales = np.maximum(self.dof_scales, 1e-4)
        mid = 0.5 * (tw + tl)
        delta = tw - tl
        score_w_over_l = float(np.sum(((theta_hat - mid) * delta) / (norm_scales ** 2)))
        logit = np.clip(score_w_over_l / max(float(temp) * 1.4, 1e-6), -20.0, 20.0)
        p_win = 1.0 / (1.0 + float(np.exp(-logit)))

        surprise = float(1.0 - p_win)
        pseudo_target = _clamp_theta(tw + 0.35 * surprise * delta)
        moved = float(np.linalg.norm(tw - theta_hat)) > 1e-8
        eff_weight = float(0.75 * (0.25 + 1.2 * surprise) if moved else 0.15)
        if obs_weight is not None:
            eff_weight *= float(obs_weight) / max(self.obs_weight_pair, 1e-6)

        self.Lambda = self.Lambda + eff_weight * np.outer(x, x)
        self.H = self.H + eff_weight * np.outer(x, pseudo_target)
        self.W = np.linalg.solve(self.Lambda, self.H)
        self.pairwise_updates += 1
        pred_after, std_after = self.predict(x)
        return {
            "mode": "pairwise",
            "p_win_before": float(p_win),
            "surprise": surprise,
            "theta_pseudo": pseudo_target,
            "theta_mean_after": pred_after,
            "theta_std_after": std_after,
        }

    def to_dict(self) -> Dict[str, Any]:
        """Serialize posterior state cleanly to JSON-compatible dict."""
        return {
            "dim_x": self.dim_x,
            "dim_theta": self.dim_theta,
            "prior_lambda": self.prior_lambda,
            "obs_weight_direct": self.obs_weight_direct,
            "obs_weight_pair": self.obs_weight_pair,
            "dof_scales": self.dof_scales.tolist(),
            "W0": self.W0.tolist(),
            "Lambda": self.Lambda.tolist(),
            "H": self.H.tolist(),
            "W": self.W.tolist(),
            "direct_updates": self.direct_updates,
            "pairwise_updates": self.pairwise_updates,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BayesianPreferenceMemoryCell":
        """Reconstruct BayesianPreferenceMemoryCell from serialized dictionary."""
        cell = cls(
            prior_lambda=float(data["prior_lambda"]),
            obs_weight_direct=float(data["obs_weight_direct"]),
            obs_weight_pair=float(data["obs_weight_pair"]),
            dof_scales=np.asarray(data["dof_scales"], dtype=np.float64),
            prior_W=np.asarray(data["W0"], dtype=np.float64),
        )
        cell.Lambda = np.asarray(data["Lambda"], dtype=np.float64)
        cell.H = np.asarray(data["H"], dtype=np.float64)
        cell.W = np.asarray(data["W"], dtype=np.float64)
        cell.direct_updates = int(data.get("direct_updates", 0))
        cell.pairwise_updates = int(data.get("pairwise_updates", 0))
        return cell


def prepare_manifold_synthesis_basis(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    primary_axis: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Precompute SubmeshContext, 3-DoF spectral modes, and normalized scale factor once per patch."""
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)
    ctx = build_submesh_context(vertices, faces, licensed_mask, hard_protected_mask)
    spec = compute_spectral_manifold(vertices, ctx, num_modes=3, primary_axis=primary_axis)
    I = ctx.internal_local_mask
    x0_sub = vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_fair_sub = spec["x_fair"]
    fair_disp = x_fair_sub[I] - x0_sub[I]
    fair_rms = float(np.sqrt(np.mean(np.sum(fair_disp ** 2, axis=1)))) if len(fair_disp) else 0.0
    fair_peak = float(np.max(np.linalg.norm(fair_disp, axis=1))) if len(fair_disp) else 0.0
    span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
    dome_unit = max(0.35 * fair_peak, 0.5 * fair_rms, 0.008 * span)

    A_II = ctx.biharmonic_matrix[np.ix_(I, I)]
    m_I = ctx.mass_diag[I]
    diag_scale = max(float(np.median(np.diag(A_II) / np.maximum(m_I, 1e-12))), 1e-12)
    Ax0_I = (ctx.biharmonic_matrix @ x0_sub)[I]

    return {
        "ctx": ctx,
        "spec": spec,
        "dome_unit": float(dome_unit),
        "A_II": A_II,
        "m_I": m_I,
        "diag_scale": diag_scale,
        "Ax0_I": Ax0_I,
        "x0_sub": x0_sub,
    }


def synthesize_preference_candidate(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    theta: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    prepared: Optional[Dict[str, Any]] = None,
    fold_increase_max_deg: float = 8.0,
    primary_axis: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Synthesize a C1-protected, fold-damped mesh candidate from 4D manifold parameter theta."""
    t0 = perf_counter_ns()
    if prepared is None:
        prepared = prepare_manifold_synthesis_basis(
            vertices, faces, licensed_mask, hard_protected_mask, primary_axis=primary_axis
        )

    th = _clamp_theta(np.asarray(theta, dtype=np.float64).reshape(4))
    ctx: SubmeshContext = prepared["ctx"]
    spec = prepared["spec"]
    I = ctx.internal_local_mask
    x0_sub = prepared["x0_sub"]
    dome_unit = prepared["dome_unit"]

    # Skin-retention keep regularization: log_keep -> k_keep * diag_scale * M_I
    k_keep = float(np.exp(th[3]))
    A_keep = prepared["A_II"] + (k_keep * prepared["diag_scale"]) * np.diag(prepared["m_I"])
    u_keep_I = np.linalg.solve(A_keep, -prepared["Ax0_I"])
    x_keep_I = x0_sub[I] + u_keep_I

    cand_sub = x0_sub.copy()
    cand_sub[I] = x_keep_I
    B3 = spec["basis_3d"]
    for m in range(min(3, len(B3))):
        if abs(float(th[m])) > 1e-12:
            cand_sub[I] += (float(th[m]) * dome_unit) * B3[m]

    safe_sub, alpha, guard = apply_local_fold_damping_projection(
        x0_sub,
        cand_sub,
        ctx.sub_faces,
        I,
        fold_increase_max_deg=fold_increase_max_deg,
    )
    full_world = vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    disp_norm = np.linalg.norm(full_world - vertices, axis=1)
    solve_ms = (perf_counter_ns() - t0) / 1e6
    return {
        "world": full_world,
        "theta": th.tolist(),
        "k_keep": k_keep,
        "dome_unit": dome_unit,
        "alpha": float(alpha),
        "safety": guard,
        "peak_disp": float(disp_norm.max()),
        "moved_vertices": int(np.count_nonzero(disp_norm > 0.0)),
        "solve_ms": solve_ms,
    }
