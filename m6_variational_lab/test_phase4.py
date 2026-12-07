"""Unit tests for Phase 4 Topology-Invariant Context Critic & Hybrid Solver."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.context_critic import (  # noqa: E402
    compute_zebra_continuity_score,
    solve_critic_gated_hybrid,
)
from m6_variational_lab.cross_topology_transfer import (  # noqa: E402
    transfer_differential_detail_cross_topology,
)


def _make_grid_mesh(nx: int, ny: int, width: float = 2.0, height_fn=None):
    xs = np.linspace(-0.5 * width, 0.5 * width, nx, dtype=np.float64)
    ys = np.linspace(-0.5 * width, 0.5 * width, ny, dtype=np.float64)
    gx, gy = np.meshgrid(xs, ys, indexing="xy")
    if height_fn is None:
        gz = np.zeros_like(gx)
    else:
        gz = height_fn(gx, gy)
    verts = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], axis=1)

    faces = []
    for r in range(ny - 1):
        for c in range(nx - 1):
            i0 = r * nx + c
            i1 = i0 + 1
            i2 = i0 + nx
            i3 = i2 + 1
            faces.append([i0, i1, i3])
            faces.append([i0, i3, i2])
    return verts, np.asarray(faces, dtype=np.int64)


def _cheek_shape(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    # Smooth curved dome + intrinsic cheekbone ridge (non-biharmonic smooth physiological feature)
    return 0.18 * (1.0 - 0.35 * (x ** 2 + y ** 2)) + 0.08 * np.exp(-((x - 0.05) ** 2 / 0.18 + y ** 2 / 0.08))


class TestPhase4ContextCritic(unittest.TestCase):
    def test_healthy_curved_surface_non_interference(self) -> None:
        verts, faces = _make_grid_mesh(25, 25, width=2.0, height_fn=_cheek_shape)
        ref_v, ref_f = _make_grid_mesh(
            21,
            21,
            width=2.0,
            height_fn=lambda x, y: _cheek_shape(x, y) + 0.06 * np.exp(-(x ** 2 + y ** 2) / 0.06),
        )
        r = np.linalg.norm(verts[:, :2], axis=1)
        licensed = r <= 0.45
        hard = (verts[:, 0] > 0.55) | (verts[:, 1] < -0.55)
        licensed &= ~hard

        uncond = transfer_differential_detail_cross_topology(
            verts, faces, ref_v, ref_f, licensed, hard, fold_increase_max_deg=15.0, run_icp=False
        )
        hybrid = solve_critic_gated_hybrid(
            verts, faces, licensed, hard, ref_vertices=ref_v, ref_faces=ref_f, fold_increase_max_deg=15.0, run_icp=False
        )

        uncond_drift = float(np.sqrt(np.mean(np.sum((uncond["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        hybrid_drift = float(np.sqrt(np.mean(np.sum((hybrid["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        hard_drift = float(np.max(np.linalg.norm(hybrid["world"][hard] - verts[hard], axis=1)))

        self.assertLess(hybrid["anomaly_critic"]["mean_anomaly"], 0.20)
        self.assertLess(hybrid_drift, 0.35 * uncond_drift)
        self.assertEqual(hard_drift, 0.0)

    def test_corrupted_donor_rejected_and_falls_back_to_zero_ref(self) -> None:
        healthy_v, faces = _make_grid_mesh(27, 27, width=2.0, height_fn=_cheek_shape)
        r = np.linalg.norm(healthy_v[:, :2], axis=1)
        licensed = r <= 0.45
        hard = np.zeros(len(healthy_v), dtype=bool)

        # Apply sharp localized dent
        dented_v = healthy_v.copy()
        dented_v[:, 2] -= np.where(r <= 0.42, 0.14 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        # (a) Clean heterogeneous donor (different resolution, matches true geometry)
        clean_ref_v, clean_ref_f = _make_grid_mesh(21, 21, width=2.0, height_fn=_cheek_shape)
        res_clean = solve_critic_gated_hybrid(
            dented_v,
            faces,
            licensed,
            hard,
            ref_vertices=clean_ref_v,
            ref_faces=clean_ref_f,
            fold_increase_max_deg=20.0,
            run_icp=False,
        )

        # (b) Corrupted noisy mismatched donor
        rng = np.random.default_rng(42)
        bad_ref_v, bad_ref_f = _make_grid_mesh(17, 17, width=2.0, height_fn=_cheek_shape)
        bad_ref_v[:, 2] += rng.normal(0.0, 0.06, size=len(bad_ref_v))

        uncond_bad = transfer_differential_detail_cross_topology(
            dented_v,
            faces,
            bad_ref_v,
            bad_ref_f,
            licensed,
            hard,
            fold_increase_max_deg=25.0,
            run_icp=False,
        )
        hybrid_bad = solve_critic_gated_hybrid(
            dented_v,
            faces,
            licensed,
            hard,
            ref_vertices=bad_ref_v,
            ref_faces=bad_ref_f,
            fold_increase_max_deg=25.0,
            run_icp=False,
        )

        rms_uncond_bad = float(np.sqrt(np.mean(np.sum((uncond_bad["world"][licensed] - healthy_v[licensed]) ** 2, axis=1))))
        rms_hybrid_bad = float(np.sqrt(np.mean(np.sum((hybrid_bad["world"][licensed] - healthy_v[licensed]) ** 2, axis=1))))

        self.assertGreater(res_clean["trust_critic"]["g_global"], 0.45)
        self.assertLess(hybrid_bad["trust_critic"]["g_global"], 0.25)
        self.assertEqual(hybrid_bad["recommended_mode"], "zero_ref_fallback")
        self.assertLess(rms_hybrid_bad, 0.70 * rms_uncond_bad)

    def test_sparse_pcg_matches_dense_cholesky_hybrid(self) -> None:
        healthy_v, faces = _make_grid_mesh(25, 25, width=2.0, height_fn=_cheek_shape)
        r = np.linalg.norm(healthy_v[:, :2], axis=1)
        licensed = r <= 0.45
        dented_v = healthy_v.copy()
        dented_v[:, 2] -= np.where(r <= 0.42, 0.10 * np.exp(-(r ** 2) / (2.0 * 0.16 ** 2)), 0.0)
        ref_v, ref_f = _make_grid_mesh(19, 19, width=2.0, height_fn=_cheek_shape)

        res_dense = solve_critic_gated_hybrid(
            dented_v,
            faces,
            licensed,
            ref_vertices=ref_v,
            ref_faces=ref_f,
            fold_increase_max_deg=20.0,
            run_icp=False,
            dense_threshold=5000,
        )
        res_pcg = solve_critic_gated_hybrid(
            dented_v,
            faces,
            licensed,
            ref_vertices=ref_v,
            ref_faces=ref_f,
            fold_increase_max_deg=20.0,
            run_icp=False,
            dense_threshold=0,
        )

        self.assertEqual(res_dense["solve_mode"], "dense_cholesky")
        self.assertEqual(res_pcg["solve_mode"], "sparse_pcg")
        max_diff = float(np.max(np.linalg.norm(res_dense["world"] - res_pcg["world"], axis=1)))
        self.assertLess(max_diff, 1e-4)

    def test_zebra_structure_tensor_critic_distinguishes_smooth_vs_kinked(self) -> None:
        yy, xx = np.mgrid[0:128, 0:128].astype(np.float64)
        phase_smooth = 0.25 * xx + 0.12 * yy
        zebra_smooth = 0.5 + 0.5 * np.sin(phase_smooth)

        rng = np.random.default_rng(7)
        bump = 2.8 * np.exp(-((xx - 64.0) ** 2 + (yy - 64.0) ** 2) / (2.0 * 14.0 ** 2))
        jitter = rng.normal(0.0, 0.85, size=xx.shape) * np.exp(-((xx - 64.0) ** 2 + (yy - 64.0) ** 2) / (2.0 * 22.0 ** 2))
        zebra_kinked = 0.5 + 0.5 * np.sin(phase_smooth + bump + jitter)

        score_smooth = compute_zebra_continuity_score(np.repeat(zebra_smooth[:, :, None], 3, axis=2))
        score_kinked = compute_zebra_continuity_score(np.repeat(zebra_kinked[:, :, None], 3, axis=2))

        self.assertGreater(score_smooth["coherency_mean"], score_kinked["coherency_mean"])
        self.assertLess(score_smooth["kink_energy"], score_kinked["kink_energy"])


if __name__ == "__main__":
    unittest.main()
