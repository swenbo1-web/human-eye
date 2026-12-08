"""Unit tests for Phase 10 (M6-VARIATIONAL-MANIFOLD-010):
1. PreparedM6Session exact equivalence with Phase 9 unified solver + gallery speedup.
2. Lazy slip pre-filter skips isometric patches and triggers Harmonic UV on deep folds.
3. PDAS obstacle clearance eliminates penetration while keeping hard boundaries exact zero.
4. force_basin explicit artist brush repairs subtle micro-dents skipped by auto-gating.
5. Dirty mesh robustness: open socket holes + non-manifold fin triangles.
6. High-density 5,625-vertex (>2,500 active DOFs) sparse PCG stress test.
7. Production diagnostics schema v3 JSON serializability.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from time import perf_counter_ns

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
from m6_variational_lab.manifold_solver import expand_rings  # noqa: E402
from m6_variational_lab.production_m6_session import (  # noqa: E402
    ProductionM6Config,
    prepare_m6_session,
    propose_session_preference_gallery,
    solve_from_session,
    solve_production_m6,
)
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402
from m6_variational_lab.unified_manifold_engine import (  # noqa: E402
    UnifiedM6Config,
    propose_unified_preference_gallery,
)


class TestPhase10(unittest.TestCase):
    def test_session_cache_exact_equivalence_and_gallery_speedup(self):
        verts, faces = _make_grid_mesh(nx=21, ny=21, width=2.0, height=2.0)
        verts[:, 2] = 0.06 * (verts[:, 0] ** 2 - 0.5 * verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.72
        ring1, _ = expand_rings(licensed, faces, rings=1)
        hard = ring1 & ~licensed

        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.35, 0.14 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        mem = ListwisePreferenceMemoryCell()

        t0 = perf_counter_ns()
        uncached = propose_unified_preference_gallery(
            dented,
            faces,
            licensed,
            mem,
            hard_protected_mask=hard,
            ref_vertices=verts,
            ref_faces=faces,
            config=UnifiedM6Config(fold_increase_max_deg=12.0),
            round_idx=0,
            seed=7,
        )
        uncached_ms = (perf_counter_ns() - t0) / 1e6

        session = prepare_m6_session(
            dented,
            faces,
            licensed,
            hard_protected_mask=hard,
            ref_vertices=verts,
            ref_faces=faces,
            config=ProductionM6Config(fold_increase_max_deg=12.0),
        )
        cached = propose_session_preference_gallery(session, mem, round_idx=0, seed=7)

        for p_ref, p_new in zip(uncached["proposals"], cached["proposals"]):
            self.assertEqual(p_ref["label"], p_new["label"])
            diff = float(np.max(np.linalg.norm(p_ref["world"] - p_new["world"], axis=1)))
            self.assertLess(diff, 1e-11)

        speedup = uncached_ms / max(cached["gallery_solve_ms"], 1e-6)
        self.assertGreaterEqual(speedup, 2.0)

    def test_lazy_slip_prefilter_skips_isometric_and_triggers_deep_fold(self):
        # 1) Isometric curved dent -> skips harmonic UV disk
        v_iso, f_iso = _make_grid_mesh(19, 19, width=2.0, height=2.0)
        v_iso[:, 2] = 0.08 * (v_iso[:, 0] ** 2 - v_iso[:, 1] ** 2)
        r_iso = np.sqrt(v_iso[:, 0] ** 2 + v_iso[:, 1] ** 2)
        lic_iso = r_iso <= 0.72
        v_dent = v_iso.copy()
        v_dent[:, 2] -= np.where(r_iso <= 0.32, 0.12 * np.exp(-(r_iso ** 2) / (2.0 * 0.13 ** 2)), 0.0)

        res_iso = solve_production_m6(
            v_dent,
            f_iso,
            lic_iso,
            ref_vertices=v_iso,
            ref_faces=f_iso,
            config=ProductionM6Config(fold_increase_max_deg=12.0),
        )
        self.assertTrue(res_iso["diagnostics"]["lazy_slip_skipped"])
        self.assertEqual(res_iso["diagnostics"]["route_decision"], "euclidean")
        self.assertFalse(res_iso["diagnostics"]["used_harmonic_routing"])

        # 2) Sheared deep fold -> pre-filter detects distortion & triggers Harmonic UV
        vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
        u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
        vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)

        vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
        u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
        r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
        u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
        vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
        vt[:, 0] = u_t - 0.32 * r2
        r_mid = np.sqrt(u_t ** 2 + v_t ** 2)
        rim = (np.abs(u_t) > 0.85) | (np.abs(v_t) > 0.85)
        vt_dented = vt.copy()
        vt_dented[~rim, 2] -= 0.14 * np.exp(-6.0 * (r_mid[~rim] ** 2))

        res_fold = solve_production_m6(
            vt_dented,
            ft,
            ~rim,
            hard_protected_mask=rim,
            ref_vertices=vd,
            ref_faces=fd,
            config=ProductionM6Config(fold_increase_max_deg=12.0, icp_iters=0),
        )
        self.assertFalse(res_fold["diagnostics"]["lazy_slip_skipped"])
        self.assertTrue(res_fold["diagnostics"]["used_harmonic_routing"])
        self.assertIn(res_fold["diagnostics"]["route_decision"], ("harmonic_uv", "blended"))

    def test_pdas_obstacle_clears_penetration_and_locks_hard_boundary(self):
        # Smooth eyelid dome penetrating an eyeball sphere below
        v_lid, f_lid = _make_grid_mesh(17, 17, width=2.0, height=2.0)
        r2 = v_lid[:, 0] ** 2 + v_lid[:, 1] ** 2
        v_lid[:, 2] = 0.15 * np.exp(-1.2 * r2)
        r = np.sqrt(r2)
        licensed = r <= 0.72
        ring1, _ = expand_rings(licensed, f_lid, rings=1)
        hard = ring1 & ~licensed

        # Indent central eyelid down so it penetrates obstacle
        v_lid_pen = v_lid.copy()
        v_lid_pen[:, 2] -= np.where(r <= 0.35, 0.18 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        # Eyeball obstacle dome underneath: clear of collar at r>=0.45, protruding at center (z=0.17)
        obs_v, obs_f = _make_grid_mesh(21, 21, width=2.4, height=2.4)
        obs_r2 = obs_v[:, 0] ** 2 + obs_v[:, 1] ** 2
        obs_v[:, 2] = 0.17 - 0.35 * obs_r2

        res = solve_production_m6(
            v_lid_pen,
            f_lid,
            licensed,
            hard_protected_mask=hard,
            obstacle_vertices=obs_v,
            obstacle_faces=obs_f,
            config=ProductionM6Config(
                fold_increase_max_deg=25.0,
                obstacle_min_gap=0.004,
                obstacle_max_iters=12,
            ),
        )
        pdas = res["diagnostics"]["obstacle_pdas"]
        self.assertTrue(pdas["active"])
        self.assertGreater(pdas["initial_penetrating_count"], 0)
        self.assertEqual(pdas["final_penetrating_count"], 0)
        self.assertGreaterEqual(pdas["final_min_signed_dist"], 0.003)
        self.assertEqual(float(np.max(np.linalg.norm(res["world"][hard] - v_lid_pen[hard], axis=1))), 0.0)

    def test_force_basin_explicit_brush_repairs_subtle_micro_dent(self):
        verts, faces = _make_grid_mesh(nx=21, ny=21, width=2.0, height=2.0)
        verts[:, 2] = 0.05 * np.sin(1.2 * verts[:, 0]) * np.cos(1.2 * verts[:, 1])
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.65
        ring1, _ = expand_rings(licensed, faces, rings=1)
        hard = ring1 & ~licensed

        # Very subtle dent below automatic anomaly floor
        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.35, 0.012 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)
        rms_before = float(np.sqrt(np.mean(np.sum((dented[licensed] - verts[licensed]) ** 2, axis=1))))

        res_auto = solve_production_m6(
            dented,
            faces,
            licensed,
            hard_protected_mask=hard,
            config=ProductionM6Config(force_basin=False),
        )
        self.assertEqual(res_auto["diagnostics"]["recommended_mode"], "healthy_no_op")
        self.assertEqual(res_auto["diagnostics"]["basin"]["n_basin"], 0)
        self.assertEqual(float(np.max(np.linalg.norm(res_auto["world"] - dented, axis=1))), 0.0)

        res_brush = solve_production_m6(
            dented,
            faces,
            licensed,
            hard_protected_mask=hard,
            config=ProductionM6Config(force_basin=True, fold_increase_max_deg=12.0),
        )
        rms_after = float(np.sqrt(np.mean(np.sum((res_brush["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        self.assertGreater(res_brush["diagnostics"]["basin"]["n_basin"], 0)
        self.assertTrue(res_brush["diagnostics"]["force_basin"])
        self.assertLess(rms_after, 0.55 * rms_before)
        self.assertTrue(res_brush["safety"]["passed"])
        self.assertEqual(float(np.max(np.linalg.norm(res_brush["world"][hard] - dented[hard], axis=1))), 0.0)

    def test_dirty_mesh_open_hole_and_nonmanifold_edge_robustness(self):
        verts, faces = _make_grid_mesh(nx=19, ny=19, width=2.0, height=2.0)
        verts[:, 2] = 0.05 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)

        # Punch an open socket hole around (0.25, 0.25) by removing faces near hole
        face_centers = np.mean(verts[faces], axis=1)
        hole_dist = np.linalg.norm(face_centers[:, :2] - np.array([0.25, 0.25]), axis=1)
        faces_open = faces[hole_dist > 0.22]

        # Add a non-manifold fin triangle sharing an interior manifold edge + floating vertex
        extra_v = np.array([[0.0, 0.0, 0.25]], dtype=np.float64)
        verts_dirty = np.vstack([verts, extra_v])
        shared_edge = faces_open[0, :2]
        fin_tri = np.array([[shared_edge[0], shared_edge[1], len(verts)]], dtype=np.int64)
        faces_dirty = np.vstack([faces_open, fin_tri])

        r = np.sqrt(verts_dirty[:, 0] ** 2 + verts_dirty[:, 1] ** 2)
        # Keep licensed strictly away from extra fin tip and open mesh outer border
        licensed = (r <= 0.65) & (np.arange(len(verts_dirty)) < len(verts))
        hard = np.zeros(len(verts_dirty), dtype=bool)
        hard[-1] = True

        dented = verts_dirty.copy()
        dented[: len(verts), 2] -= np.where(
            r[: len(verts)] <= 0.35,
            0.12 * np.exp(-(r[: len(verts)] ** 2) / (2.0 * 0.14 ** 2)),
            0.0,
        )

        res = solve_production_m6(
            dented,
            faces_dirty,
            licensed,
            hard_protected_mask=hard,
            ref_vertices=verts_dirty,
            ref_faces=faces_dirty,
            config=ProductionM6Config(fold_increase_max_deg=12.0),
        )
        self.assertTrue(np.all(np.isfinite(res["world"])))
        self.assertEqual(float(np.linalg.norm(res["world"][-1] - dented[-1])), 0.0)
        self.assertTrue(res["safety"]["passed"])

    def test_high_density_5k_sparse_pcg_stress(self):
        # 81 x 81 = 6,561 vertices with wide crater -> >1,400 Stage-2 active DOFs triggering sparse_pcg
        verts, faces = _make_grid_mesh(nx=81, ny=81, width=2.0, height=2.0)
        verts[:, 2] = 0.06 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.78
        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.58, 0.14 * np.exp(-(r ** 2) / (2.0 * 0.25 ** 2)), 0.0)
        rms_before = float(np.sqrt(np.mean(np.sum((dented[licensed] - verts[licensed]) ** 2, axis=1))))

        res = solve_production_m6(
            dented,
            faces,
            licensed,
            ref_vertices=verts,
            ref_faces=faces,
            config=ProductionM6Config(fold_increase_max_deg=12.0, dense_threshold=1200),
        )
        self.assertEqual(res["diagnostics"]["solve_mode"], "sparse_pcg")
        self.assertTrue(res["safety"]["passed"])
        rms_after = float(np.sqrt(np.mean(np.sum((res["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        self.assertLess(rms_after, 0.45 * rms_before)

    def test_production_schema_v3_json_serialization(self):
        verts, faces = _make_grid_mesh(15, 15, width=2.0, height=2.0)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.65
        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.3, 0.10 * np.exp(-15.0 * r ** 2), 0.0)

        res = solve_production_m6(dented, faces, licensed, ref_vertices=verts, ref_faces=faces)
        diag = res["diagnostics"]
        self.assertEqual(diag["schema_version"], "m6_production_v3")
        for key in (
            "lazy_slip_skipped",
            "area_dist_euc_prefilter",
            "force_basin",
            "obstacle_pdas",
            "alignment",
            "basin",
            "spectral",
            "preference",
            "timings_ms",
        ):
            self.assertIn(key, diag)
        raw = json.dumps(diag)
        self.assertIn("m6_production_v3", raw)


if __name__ == "__main__":
    unittest.main()
