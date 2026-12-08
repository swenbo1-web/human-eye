"""Unit tests for Phase 9 (M6-VARIATIONAL-MANIFOLD-009):
1. Diffused spatial fold damping eliminates abrupt damping cascades while satisfying strict guard.
2. Unfold-aware safety guard permits unfolding crushed creases while protecting healthy faces.
3. Spatial coherence noise gate rejects white scanner noise and passes coherent wrinkles.
4. Unified engine guarantees exact 0.0 drift on healthy anatomy & valid m6_unified_v2 schema.
5. Unified engine routes tangentially sheared deep folds through Harmonic UV disk.
6. Unified preference gallery & Plackett-Luce listwise update loop shifts posterior consistently.
7. Dense Cholesky vs Sparse PCG branch consistency inside solve_unified_m6_manifold.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.adaptive_basin_critic import apply_local_fold_damping_projection  # noqa: E402
from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
from m6_variational_lab.manifold_solver import evaluate_safety_guard, expand_rings  # noqa: E402
from m6_variational_lab.smooth_safety_guard import (  # noqa: E402
    apply_diffused_fold_damping_projection,
    compute_spatial_coherence_noise_gate,
    evaluate_unfold_aware_safety_guard,
)
from m6_variational_lab.sparse_variational import build_fast_submesh_context  # noqa: E402
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402
from m6_variational_lab.unified_manifold_engine import (  # noqa: E402
    UnifiedM6Config,
    propose_unified_preference_gallery,
    solve_unified_m6_manifold,
)


class TestPhase9(unittest.TestCase):
    def test_diffused_fold_damping_beats_cascade_and_satisfies_strict_guard(self):
        verts, faces = _make_grid_mesh(nx=19, ny=19, width=2.0, height=2.0)
        verts[:, 2] = 0.08 * (verts[:, 0] ** 2 - 0.5 * verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        movable = r <= 0.72

        cand = verts.copy()
        # Smooth broad dome plus one sharp localized edge spike that triggers local fold limit
        cand[movable, 2] += 0.08 * np.exp(-2.5 * r[movable] ** 2)
        spike_idx = int(np.argmin(np.linalg.norm(verts[:, :2] - np.array([0.42, 0.0]), axis=1)))
        cand[spike_idx, 2] += 0.16

        s_loc, _, g_loc = apply_local_fold_damping_projection(
            verts, cand, faces, movable, fold_increase_max_deg=8.0
        )
        s_dif, _, g_dif = apply_diffused_fold_damping_projection(
            verts, cand, faces, movable, fold_increase_max_deg=8.0, unfold_aware=False
        )

        strict_check = evaluate_safety_guard(verts, s_dif, faces, movable, fold_increase_max_deg=8.0)
        self.assertTrue(strict_check["passed"])
        self.assertEqual(strict_check["flipped_faces"], 0)
        self.assertEqual(strict_check["extra_folds_above_limit"], 0)
        self.assertTrue(g_dif["passed"])

        rms_loc = float(np.sqrt(np.mean(np.sum((s_loc[movable] - verts[movable]) ** 2, axis=1))))
        rms_dif = float(np.sqrt(np.mean(np.sum((s_dif[movable] - verts[movable]) ** 2, axis=1))))
        self.assertGreaterEqual(rms_dif, rms_loc - 1e-12)
        self.assertTrue(g_loc["passed"])

    def test_unfold_aware_guard_unfolds_crushed_faces_while_protecting_healthy(self):
        verts_ref, faces = _make_grid_mesh(nx=13, ny=13, width=2.0, height=2.0)
        r = np.sqrt(verts_ref[:, 0] ** 2 + verts_ref[:, 1] ** 2)
        movable = r <= 0.65

        # Create crushed self-folded crease in the center by shifting a central vertex past its neighbor
        verts_crushed = verts_ref.copy()
        c_idx = int(np.argmin(r))
        # Shift center vertex > 1 grid step (dx=0.167) and down so incident faces invert against +Z
        verts_crushed[c_idx, 0] += 0.24
        verts_crushed[c_idx, 2] -= 0.12

        # Pulling back to verts_ref unfolds the crushed faces; strict guard sees a flip relative to crushed state
        g_strict = evaluate_safety_guard(verts_crushed, verts_ref, faces, movable, fold_increase_max_deg=8.0)
        self.assertFalse(g_strict["passed"])

        g_unfold = evaluate_unfold_aware_safety_guard(
            verts_crushed,
            verts_ref,
            faces,
            movable,
            fold_increase_max_deg=8.0,
            smooth_ref_sub=verts_ref,
        )
        self.assertTrue(g_unfold["passed"])
        self.assertGreater(g_unfold["pre_folded_faces"], 0)
        self.assertGreater(g_unfold["unfolded_faces"], 0)
        self.assertEqual(g_unfold["healthy_flipped_faces"], 0)

        # Flipping an originally healthy vertex outside the crease must still be blocked cleanly
        verts_bad_healthy = verts_ref.copy()
        edge_v = int(np.argmin(np.linalg.norm(verts_ref[:, :2] - np.array([-0.50, 0.35]), axis=1)))
        verts_bad_healthy[edge_v, 0] += 0.32
        verts_bad_healthy[edge_v, 2] -= 0.08
        g_bad = evaluate_unfold_aware_safety_guard(
            verts_crushed,
            verts_bad_healthy,
            faces,
            movable,
            fold_increase_max_deg=8.0,
            smooth_ref_sub=verts_ref,
        )
        self.assertFalse(g_bad["passed"])
        self.assertGreater(g_bad["healthy_flipped_faces"], 0)

    def test_spatial_coherence_gate_rejects_white_noise_preserves_coherent_wrinkles(self):
        verts, faces = _make_grid_mesh(nx=21, ny=21, width=2.0, height=2.0)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.72
        ctx = build_fast_submesh_context(verts, faces, licensed)
        I = ctx.internal_local_mask
        pts_I = verts[ctx.sub_vertex_ids[I]]

        # 1) Unstructured white noise at low-trust donor g_global=0.12 -> must reject
        rng = np.random.default_rng(7)
        dm_noise = rng.normal(0.0, 0.03, size=(len(pts_I), 3))
        qn_noise = np.tile(np.array([[0.0, 0.0, 1.0]]), (len(pts_I), 1)) + rng.normal(0.0, 0.45, size=(len(pts_I), 3))
        gate_noise = compute_spatial_coherence_noise_gate(dm_noise, qn_noise, ctx, g_global=0.12)
        self.assertLess(gate_noise["corr_dm"], 0.35)
        self.assertEqual(gate_noise["w_micro_gate"], 0.0)
        self.assertTrue(gate_noise["donor_rejected"])

        # 2) Coherent sinusoidal micro wrinkle at trusted / borderline g_global -> must pass
        dm_coh = np.column_stack([
            np.zeros(len(pts_I)),
            np.zeros(len(pts_I)),
            0.02 * np.sin(5.0 * pts_I[:, 0]) * np.cos(5.0 * pts_I[:, 1]),
        ])
        qn_coh = np.tile(np.array([[0.0, 0.0, 1.0]]), (len(pts_I), 1))
        gate_coh = compute_spatial_coherence_noise_gate(dm_coh, qn_coh, ctx, g_global=0.22)
        self.assertGreater(gate_coh["corr_dm"], 0.65)
        self.assertGreater(gate_coh["w_micro_gate"], 0.70)
        self.assertFalse(gate_coh["donor_rejected"])

    def test_unified_engine_healthy_exact_zero_drift_and_schema(self):
        verts, faces = _make_grid_mesh(nx=21, ny=21, width=2.0, height=2.0)
        verts[:, 2] = 0.08 * (verts[:, 0] ** 2 + verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.72
        ring1, _ = expand_rings(licensed, faces, rings=1)
        hard = ring1 & ~licensed

        res = solve_unified_m6_manifold(
            verts, faces, licensed, hard_protected_mask=hard, ref_vertices=verts, ref_faces=faces
        )
        drift = float(np.max(np.linalg.norm(res["world"] - verts, axis=1)))
        self.assertEqual(drift, 0.0)
        self.assertEqual(res["diagnostics"]["recommended_mode"], "healthy_no_op")
        self.assertEqual(res["diagnostics"]["basin"]["n_basin"], 0)
        self.assertEqual(res["diagnostics"]["schema_version"], "m6_unified_v2")
        # Must serialize cleanly to JSON
        dumped = json.dumps(res["diagnostics"])
        self.assertIn("m6_unified_v2", dumped)

    def test_unified_engine_routes_deep_fold_to_harmonic_uv(self):
        vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
        u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
        vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)

        vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
        u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
        r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
        u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
        vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
        vt[:, 0] = u_t - 0.32 * r2

        # Apply interior dent on top of sheared fold so active basin opens inside licensed interior
        r_mid = np.sqrt(u_t ** 2 + v_t ** 2)
        vt_dented = vt.copy()
        rim = (np.abs(u_t) > 0.85) | (np.abs(v_t) > 0.85)
        licensed = ~rim
        vt_dented[licensed, 2] -= 0.14 * np.exp(-6.0 * (r_mid[licensed] ** 2))

        res = solve_unified_m6_manifold(
            vt_dented,
            ft,
            licensed,
            hard_protected_mask=rim,
            ref_vertices=vd,
            ref_faces=fd,
            config=UnifiedM6Config(fold_increase_max_deg=12.0, enable_slip_routing=True, icp_iters=0),
        )
        diag = res["diagnostics"]
        self.assertIn(diag["route_decision"], ("harmonic_uv", "blended"))
        self.assertTrue(diag["used_harmonic_routing"])
        self.assertTrue(res["safety"]["passed"])
        self.assertEqual(float(np.max(np.linalg.norm(res["world"][rim] - vt_dented[rim], axis=1))), 0.0)

    def test_unified_engine_preference_gallery_and_listwise_feedback_loop(self):
        verts, faces = _make_grid_mesh(nx=19, ny=19, width=2.0, height=2.0)
        verts[:, 2] = 0.05 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.72
        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.35, 0.15 * np.exp(-(r ** 2) / (2.0 * 0.15 ** 2)), 0.0)

        mem = ListwisePreferenceMemoryCell()
        theta_target = np.array([1.70, 0.0, 0.0, 0.25], dtype=np.float64)
        theta_init = None

        for rnd in range(4):
            gal = propose_unified_preference_gallery(
                dented,
                faces,
                licensed,
                mem,
                ref_vertices=verts,
                ref_faces=faces,
                config=UnifiedM6Config(fold_increase_max_deg=12.0),
                round_idx=rnd,
                seed=10 + rnd,
            )
            if theta_init is None:
                theta_init, _ = mem.predict(gal["phi"])
            self.assertEqual(len(gal["proposals"]), 4)
            for p in gal["proposals"]:
                self.assertTrue(p["safety"]["passed"])

            thetas = [p["theta"] for p in gal["proposals"]]
            dists = [float(np.linalg.norm((th - theta_target) / np.array([0.55, 0.35, 0.35, 0.70]))) for th in thetas]
            win_idx = int(np.argmin(dists))
            mem.update_listwise(gal["phi"], thetas, win_idx=win_idx)

        theta_after, _ = mem.predict(gal["phi"])
        self.assertGreater(theta_after[0], theta_init[0])
        self.assertLess(theta_after[3], theta_init[3])

    def test_unified_engine_sparse_pcg_consistency(self):
        verts, faces = _make_grid_mesh(nx=25, ny=25, width=2.0, height=2.0)
        verts[:, 2] = 0.04 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.78

        ref = verts.copy()
        ref[:, 2] += 0.015 * np.sin(8.0 * ref[:, 0]) * np.sin(8.0 * ref[:, 1])

        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.35, 0.12 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        res_dense = solve_unified_m6_manifold(
            dented,
            faces,
            licensed,
            ref_vertices=ref,
            ref_faces=faces,
            config=UnifiedM6Config(dense_threshold=5000),
        )
        res_sparse = solve_unified_m6_manifold(
            dented,
            faces,
            licensed,
            ref_vertices=ref,
            ref_faces=faces,
            config=UnifiedM6Config(dense_threshold=20),
        )
        self.assertEqual(res_dense["diagnostics"]["solve_mode"], "dense_cholesky")
        self.assertEqual(res_sparse["diagnostics"]["solve_mode"], "sparse_pcg")
        diff = float(np.max(np.linalg.norm(res_dense["world"] - res_sparse["world"], axis=1)))
        self.assertLess(diff, 1e-5)


if __name__ == "__main__":
    unittest.main()
