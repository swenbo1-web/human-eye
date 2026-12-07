"""Unit tests for Phase 8 (M6-VARIATIONAL-MANIFOLD-008):
1. Cavity-filtered SE(3) point-to-plane collar ICP rejecting back-faces and locking rotation.
2. Regularized RBF/TPS collar non-rigid warp improving collar RMS & obeying clamp bound.
3. Slope-stopping hard-clamped active basin yielding exact 0.000000 clean-skin drift.
4. Multi-scale DoS auxiliary signal detecting wide dents while staying silent on smooth curves.
5. Wiener spectral macro-micro decoupling preserving high-frequency detail under macro shifts.
6. Dense Cholesky vs Sparse PCG branch consistency.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.clamped_basin_solver import (  # noqa: E402
    compute_multiscale_dos_signal,
    extract_slope_stopping_basin,
    solve_clamped_basin_spectral_hybrid,
    spectral_macro_micro_filter,
)
from m6_variational_lab.manifold_solver import compute_vertex_normals  # noqa: E402
from m6_variational_lab.nonrigid_collar_icp import (  # noqa: E402
    align_collar_point_to_plane_se3,
    fit_collar_nonrigid_warp,
)
from m6_variational_lab.sparse_variational import build_fast_submesh_context  # noqa: E402
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402


def _rot_z(deg: float) -> np.ndarray:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


class TestPhase8(unittest.TestCase):
    def test_se3_point_to_plane_icp_rejects_backface_cavity_and_locks_rotation(self):
        verts, faces = _make_grid_mesh(nx=19, ny=19, width=2.0, height=2.0)
        # Non-planar doubly curved surface so SE(3) point-to-plane has full rank
        verts[:, 2] = (
            0.28 * np.exp(-(verts[:, 0] ** 2 + verts[:, 1] ** 2))
            + 0.14 * np.sin(2.1 * verts[:, 0]) * np.cos(1.7 * verts[:, 1])
        )
        v_nrm = compute_vertex_normals(verts, faces)

        R_gt = _rot_z(8.0)
        t_gt = np.array([0.05, -0.04, 0.06], dtype=np.float64)
        front_verts = verts @ R_gt.T + t_gt
        # Inner cavity wall placed slightly behind front wall with flipped winding (-normal)
        back_verts = front_verts.copy()
        back_verts[:, 2] -= 0.035
        n_v = len(front_verts)
        ref_verts = np.vstack([front_verts, back_verts])
        ref_faces = np.vstack([faces, faces[:, ::-1] + n_v])

        r2 = verts[:, 0] ** 2 + verts[:, 1] ** 2
        collar_mask = (r2 >= 0.25) & (r2 <= 0.72)
        align = align_collar_point_to_plane_se3(
            verts[collar_mask],
            ref_verts,
            ref_faces,
            collar_normals=v_nrm[collar_mask],
            n_iter=20,
        )

        self.assertLess(align["n_front_faces"], align["n_raw_faces"])
        self.assertLess(align["collar_rms"], 2e-3)
        R_err = align["R"].T @ R_gt
        cos_theta = float(np.clip(0.5 * (np.trace(R_err) - 1.0), -1.0, 1.0))
        theta_err_deg = math.degrees(math.acos(cos_theta))
        self.assertLess(theta_err_deg, 1.0)
        self.assertLess(float(np.linalg.norm(align["t"] - t_gt)), 3e-3)

    def test_fit_collar_nonrigid_warp_improves_rms_and_respects_clamp(self):
        verts, faces = _make_grid_mesh(nx=19, ny=19, width=2.0, height=2.0)
        verts[:, 2] = 0.20 * (verts[:, 0] ** 2 - 0.5 * verts[:, 1] ** 2)
        v_nrm = compute_vertex_normals(verts, faces)

        # Apply subtle non-rigid stretch & parabolic bow to donor
        ref_verts = verts.copy()
        ref_verts[:, 0] *= 1.08
        ref_verts[:, 2] += 0.07 * (verts[:, 0] ** 2)

        r2 = verts[:, 0] ** 2 + verts[:, 1] ** 2
        collar_mask = (r2 >= 0.22) & (r2 <= 0.75)
        collar_pts = verts[collar_mask]

        align = align_collar_point_to_plane_se3(
            collar_pts, ref_verts, faces, collar_normals=v_nrm[collar_mask], n_iter=15
        )
        warp = fit_collar_nonrigid_warp(collar_pts, align, reg_lambda=1e-2, max_warp_frac=0.15)

        self.assertLess(warp["warped_collar_rms"], 0.4 * warp["rigid_collar_rms"])
        self.assertLess(warp["warped_collar_rms"], 2e-3)

        span = float(np.linalg.norm(collar_pts.max(axis=0) - collar_pts.min(axis=0)))
        far_pts = np.array([[5.0, 5.0, 5.0], [-5.0, 0.0, -5.0]], dtype=np.float64)
        warp_far = warp["warp_fn"](far_pts)
        self.assertLessEqual(float(np.max(np.linalg.norm(warp_far, axis=1))), 0.15 * span + 1e-9)

    def test_slope_stopping_basin_zero_leak_on_clean_skin(self):
        nx = ny = 21
        clean_verts, faces = _make_grid_mesh(nx=nx, ny=ny, width=2.0, height=2.0)
        clean_verts[:, 2] = 0.05 * np.sin(1.2 * clean_verts[:, 0]) * np.cos(1.2 * clean_verts[:, 1])

        r = np.sqrt(clean_verts[:, 0] ** 2 + clean_verts[:, 1] ** 2)
        licensed = r <= 0.72
        # Inject sharp localized crater ONLY in inner core (r <= 0.28)
        dented_verts = clean_verts.copy()
        dent = np.where(r <= 0.28, -0.16 * np.exp(-(r ** 2) / (2.0 * 0.12 ** 2)), 0.0)
        dented_verts[:, 2] += dent

        res_dmg = solve_clamped_basin_spectral_hybrid(
            dented_verts,
            faces,
            licensed_mask=licensed,
            ref_vertices=clean_verts,
            ref_faces=faces,
            trigger_thresh=0.25,
            stop_floor=0.08,
            max_rings=2,
        )
        outer_clean = licensed & (r >= 0.56)
        outer_drift = float(np.max(np.linalg.norm(res_dmg["world"][outer_clean] - dented_verts[outer_clean], axis=1)))
        self.assertEqual(outer_drift, 0.0)

        core_err_before = float(np.sqrt(np.mean(np.sum((dented_verts[licensed] - clean_verts[licensed]) ** 2, axis=1))))
        core_err_after = float(np.sqrt(np.mean(np.sum((res_dmg["world"][licensed] - clean_verts[licensed]) ** 2, axis=1))))
        self.assertLess(core_err_after, 0.45 * core_err_before)

        # Healthy surface must produce n_basin == 0 and exact zero drift
        res_hlth = solve_clamped_basin_spectral_hybrid(
            clean_verts,
            faces,
            licensed_mask=licensed,
            ref_vertices=clean_verts,
            ref_faces=faces,
            trigger_thresh=0.25,
        )
        self.assertEqual(res_hlth["n_basin"], 0)
        self.assertEqual(res_hlth["recommended_mode"], "healthy_no_op")
        self.assertEqual(float(np.max(np.linalg.norm(res_hlth["world"] - clean_verts, axis=1))), 0.0)

    def test_multiscale_dos_signal_detects_wide_dent_not_healthy_curve(self):
        verts, faces = _make_grid_mesh(nx=23, ny=23, width=2.0, height=2.0)
        verts[:, 2] = 0.12 * (verts[:, 0] ** 2 + verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.78

        ctx = build_fast_submesh_context(verts, faces, licensed)
        x0_sub = verts[ctx.sub_vertex_ids]
        dos_hlth = compute_multiscale_dos_signal(x0_sub, ctx)
        self.assertLess(dos_hlth["dos_max"], 0.20)

        # Wide smooth dent covering ~3-5 edges diameter
        dented = verts.copy()
        dented[:, 2] -= 0.09 * np.exp(-(r ** 2) / (2.0 * 0.22 ** 2))
        ctx_d = build_fast_submesh_context(dented, faces, licensed)
        x0_d = dented[ctx_d.sub_vertex_ids]
        dos_dmg = compute_multiscale_dos_signal(x0_d, ctx_d)
        self.assertGreater(dos_dmg["dos_max"], 0.45)

    def test_wiener_spectral_decoupling_preserves_hf_under_macro_shift(self):
        verts, faces = _make_grid_mesh(nx=21, ny=21, width=2.0, height=2.0)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.72
        ctx = build_fast_submesh_context(verts, faces, licensed)
        I = ctx.internal_local_mask
        sub_pts_I = verts[ctx.sub_vertex_ids[I]]

        # Constant DC shift -> should map 100% into macro, 0 into micro
        const_shift = np.tile(np.array([[0.02, -0.01, 0.05]], dtype=np.float64), (len(sub_pts_I), 1))
        spec_const = spectral_macro_micro_filter(const_shift, ctx, theta_collar_med_deg=0.0, g_fit=1.0, g_dsnr=1.0)
        self.assertLess(float(np.max(np.abs(spec_const["delta_micro_I"]))), 1e-10)

        # Macro + high-freq texture displacement under large collar angular discrepancy (35 deg)
        macro_sig = np.column_stack([
            np.zeros(len(sub_pts_I)),
            np.zeros(len(sub_pts_I)),
            0.05 * np.cos(1.2 * sub_pts_I[:, 0]),
        ])
        hf_sig = np.column_stack([
            np.zeros(len(sub_pts_I)),
            np.zeros(len(sub_pts_I)),
            0.025 * np.sin(14.0 * sub_pts_I[:, 0]) * np.cos(14.0 * sub_pts_I[:, 1]),
        ])
        delta_tot = macro_sig + hf_sig
        spec = spectral_macro_micro_filter(
            delta_tot, ctx, theta_collar_med_deg=35.0, g_fit=0.5, g_dsnr=0.95
        )
        recon_err = float(np.max(np.abs((spec["delta_macro_I"] + spec["delta_micro_I"]) - delta_tot)))
        self.assertLess(recon_err, 1e-12)
        self.assertLess(spec["w_macro"], 0.25)
        self.assertGreater(spec["w_micro"], 0.70)

    def test_sparse_pcg_branch_consistency(self):
        verts, faces = _make_grid_mesh(nx=25, ny=25, width=2.0, height=2.0)
        verts[:, 2] = 0.04 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.78

        ref = verts.copy()
        ref[:, 2] += 0.015 * np.sin(8.0 * ref[:, 0]) * np.sin(8.0 * ref[:, 1])

        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.35, 0.12 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        res_dense = solve_clamped_basin_spectral_hybrid(
            dented, faces, licensed, ref_vertices=ref, ref_faces=faces, dense_threshold=5000
        )
        res_sparse = solve_clamped_basin_spectral_hybrid(
            dented, faces, licensed, ref_vertices=ref, ref_faces=faces, dense_threshold=20
        )
        self.assertEqual(res_dense["solve_mode"], "dense_cholesky")
        self.assertEqual(res_sparse["solve_mode"], "sparse_pcg")
        diff = float(np.max(np.linalg.norm(res_dense["world"] - res_sparse["world"], axis=1)))
        self.assertLess(diff, 1e-5)


if __name__ == "__main__":
    unittest.main()
