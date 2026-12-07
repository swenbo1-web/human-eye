"""Per-DoF Directional Plackett-Luce Listwise Bayesian Preference Memory (Phase 7).

Phase 7 Module B (M6-VARIATIONAL-MANIFOLD-007):
- Optimization 3 (Eliminates cross-DoF parameter confounding & negative pairwise drift):
    * `ListwisePreferenceMemoryCell`: Maintains 4 independent 6x6 conjugate Gaussian
      posteriors `(L[d], H[d], W[:, d])` for d in {0, 1, 2, 3} corresponding to
      `[c0_norm, c1_norm, c2_norm, log_keep]`.
    * `propose_gallery(phi, round_idx, seed)`: Alternating disentangled symmetric +
      orthogonal 4-card proposals (even rounds probe `+/- c0_norm` + `axis_keep`;
      odd rounds probe `+/- log_keep` + `Thompson_4D`), allowing single-click visual
      identification without confounding dome height with skin retention.
    * `update_listwise(phi, gallery_thetas, win_idx)`: Exact 1-vs-3 Plackett-Luce
      directional Fisher-Laplace update decomposing preference comparisons strictly
      along normalized per-DoF energy shares `rel[d] = (delta_d/s_d)^2 / sum((delta/s)^2)`.
      Updates only active DoFs (`rel[d] >= 0.08`), preventing cross-axis leakage.
    * `update_direct(phi, theta_target)`: Supports interactive slider confirmation in
      Two-Stage Hybrid workflows (`Gallery coarse-select + Slider direct confirm`).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from m6_variational_lab.preference_memory import (
    DEFAULT_PRIOR_W,
    THETA_HIGH,
    THETA_LOW,
    _clamp_theta,
)


class ListwisePreferenceMemoryCell:
    """Per-DoF decoupled conjugate Bayesian Memory with Plackett-Luce Listwise updates."""

    def __init__(
        self,
        prior_lambda: float = 0.35,
        obs_weight_direct: float = 2.0,
        dof_scales: Optional[np.ndarray] = None,
        prior_W: Optional[np.ndarray] = None,
    ) -> None:
        self.dim_x = 6
        self.dim_theta = 4
        self.prior_lambda = float(prior_lambda)
        self.obs_weight_direct = float(obs_weight_direct)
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
        self.L = [self.prior_lambda * np.eye(self.dim_x, dtype=np.float64) for _ in range(self.dim_theta)]
        self.H = [self.L[d] @ self.W0[:, d] for d in range(self.dim_theta)]
        self.W = self.W0.copy()
        self.direct_updates = 0
        self.listwise_updates = 0

    def predict(self, phi: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Return (theta_mean, theta_std) from independent per-DoF conjugate posteriors."""
        x = np.asarray(phi, dtype=np.float64).reshape(self.dim_x)
        theta_mean = _clamp_theta(x @ self.W)
        theta_std = np.empty(self.dim_theta, dtype=np.float64)
        for d in range(self.dim_theta):
            inv_lx = np.linalg.solve(self.L[d], x)
            var_d = max(float(x @ inv_lx), 1e-12)
            theta_std[d] = float(self.dof_scales[d]) * float(np.sqrt(var_d))
        return theta_mean, theta_std

    def propose_gallery(
        self,
        phi: np.ndarray,
        round_idx: int = 0,
        seed: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Synthesize 4 disentangled symmetric/orthogonal Bayesian Pareto gallery proposals."""
        m, s = self.predict(phi)
        rng = np.random.default_rng(seed)

        if int(round_idx) % 2 == 0:
            d0 = max(0.35, float(s[0]))
            s3_sign = 1.0 if (int(rng.integers(0, 2)) == 0) else -1.0
            d3 = max(0.65, float(s[3])) * s3_sign
            raw = [
                ("MAP_Mean", m.copy()),
                ("Dome_Plus", _clamp_theta(m + np.array([d0, 0.0, 0.0, 0.0]))),
                ("Dome_Minus", _clamp_theta(m + np.array([-d0, 0.0, 0.0, 0.0]))),
                ("Axis_Keep", _clamp_theta(m + np.array([0.0, 0.0, 0.0, d3]))),
            ]
        else:
            d3 = max(0.65, float(s[3]))
            z = np.clip(rng.normal(0.0, 1.0, size=self.dim_theta), -1.5, 1.5)
            z_step = z * np.maximum(s, 0.25 * self.dof_scales)
            raw = [
                ("MAP_Mean", m.copy()),
                ("Keep_Plus", _clamp_theta(m + np.array([0.0, 0.0, 0.0, d3]))),
                ("Keep_Minus", _clamp_theta(m + np.array([0.0, 0.0, 0.0, -d3]))),
                ("Thompson_Explore", _clamp_theta(m + z_step)),
            ]

        return [{"name": nm, "theta": th, "std": s.copy()} for nm, th in raw]

    def update_listwise(
        self,
        phi: np.ndarray,
        gallery_thetas: List[np.ndarray],
        win_idx: int,
        temp: float = 0.45,
        obs_weight: Optional[float] = None,
    ) -> Dict[str, Any]:
        """1-vs-(K-1) Plackett-Luce directional per-DoF Fisher-Laplace conjugate update."""
        x = np.asarray(phi, dtype=np.float64).reshape(self.dim_x)
        th_list = [_clamp_theta(np.asarray(t, dtype=np.float64).reshape(self.dim_theta)) for t in gallery_thetas]
        tw = th_list[int(win_idx)]
        th_hat, _ = self.predict(x)

        xx = np.outer(x, x)
        inv_s2 = 1.0 / (np.maximum(self.dof_scales, 1e-4) ** 2)
        updated_dofs = set()
        w_scale = 1.0 if obs_weight is None else float(obs_weight)

        for li, tl in enumerate(th_list):
            if li == int(win_idx):
                continue
            delta = tw - tl
            e2 = (delta ** 2) * inv_s2
            tot_e2 = float(np.sum(e2))
            if tot_e2 < 1e-10:
                continue
            rel = e2 / tot_e2
            mid = 0.5 * (tw + tl)
            score = float(np.sum((th_hat - mid) * delta * inv_s2))
            logit = float(np.clip(score / max(float(temp), 1e-6), -20.0, 20.0))
            p_win = 1.0 / (1.0 + float(np.exp(-logit)))
            surp = float(1.0 - p_win)

            for d in range(self.dim_theta):
                if float(rel[d]) < 0.08:
                    continue
                pseudo_d = float(np.clip(tw[d] + 0.30 * surp * delta[d], THETA_LOW[d], THETA_HIGH[d]))
                moved_d = abs(float(tw[d] - th_hat[d])) > 1e-8
                w_d = float(rel[d]) * (0.55 * (0.35 + 1.15 * surp) if moved_d else 0.18) * w_scale
                self.L[d] = self.L[d] + w_d * xx
                self.H[d] = self.H[d] + w_d * pseudo_d * x
                self.W[:, d] = np.linalg.solve(self.L[d], self.H[d])
                updated_dofs.add(d)

        self.listwise_updates += 1
        pred_after, std_after = self.predict(x)
        return {
            "mode": "listwise_1vsK",
            "updated_dofs": sorted(updated_dofs),
            "theta_mean_after": pred_after,
            "theta_std_after": std_after,
        }

    def update_direct(
        self,
        phi: np.ndarray,
        theta_target: np.ndarray,
        obs_weight: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Exact closed-form conjugate Bayesian update from direct parameter confirmation."""
        x = np.asarray(phi, dtype=np.float64).reshape(self.dim_x)
        y = _clamp_theta(np.asarray(theta_target, dtype=np.float64).reshape(self.dim_theta))
        w = float(self.obs_weight_direct if obs_weight is None else obs_weight)
        xx = w * np.outer(x, x)

        for d in range(self.dim_theta):
            self.L[d] = self.L[d] + xx
            self.H[d] = self.H[d] + (w * float(y[d])) * x
            self.W[:, d] = np.linalg.solve(self.L[d], self.H[d])

        self.direct_updates += 1
        pred_after, std_after = self.predict(x)
        return {
            "mode": "direct",
            "theta_mean_after": pred_after,
            "theta_std_after": std_after,
        }

    def to_dict(self) -> Dict[str, Any]:
        """Serialize per-DoF posterior state to JSON-compatible dictionary."""
        return {
            "dim_x": self.dim_x,
            "dim_theta": self.dim_theta,
            "prior_lambda": self.prior_lambda,
            "obs_weight_direct": self.obs_weight_direct,
            "dof_scales": self.dof_scales.tolist(),
            "W0": self.W0.tolist(),
            "L": [m.tolist() for m in self.L],
            "H": [v.tolist() for v in self.H],
            "W": self.W.tolist(),
            "direct_updates": self.direct_updates,
            "listwise_updates": self.listwise_updates,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ListwisePreferenceMemoryCell":
        """Reconstruct ListwisePreferenceMemoryCell from serialized dictionary."""
        cell = cls(
            prior_lambda=float(data["prior_lambda"]),
            obs_weight_direct=float(data["obs_weight_direct"]),
            dof_scales=np.asarray(data["dof_scales"], dtype=np.float64),
            prior_W=np.asarray(data["W0"], dtype=np.float64),
        )
        cell.L = [np.asarray(m, dtype=np.float64) for m in data["L"]]
        cell.H = [np.asarray(v, dtype=np.float64) for v in data["H"]]
        cell.W = np.asarray(data["W"], dtype=np.float64)
        cell.direct_updates = int(data.get("direct_updates", 0))
        cell.listwise_updates = int(data.get("listwise_updates", 0))
        return cell
