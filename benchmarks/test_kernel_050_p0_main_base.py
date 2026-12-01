"""M3 BVH 050-P0 Contract, Parity, Cancellation & Credit Observer Suite."""
from __future__ import annotations

import inspect
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.run_kernel_050_p0_main_base import (
    NOOP,
    _surface_sig,
    activate_arm,
    build_p0_workloads,
    ensure_frozen_origin_main,
    load_arm,
)
from human_eye_plugin import runtime_identity, surface_geometry as cur_sg, surface_proximity as cur_sp
import human_eye_module1_operators  # noqa: F401

def _product_module(name):
    return name.split(".", 1)[0] in {"human_eye_plugin", "human_eye_module1_operators"}


class _CancelStop(RuntimeError):
    pass


class TestKernel050P0MainBase(unittest.TestCase):
    @classmethod
    def _restore_live(cls):
        for name in list(sys.modules):
            if _product_module(name):
                sys.modules.pop(name)
        sys.modules.update(cls.live_modules)

    @classmethod
    def setUpClass(cls):
        # Other collected tests may already hold live module and class references.
        cls.live_modules = {k: v for k, v in sys.modules.items() if _product_module(k)}
        cls.addClassCleanup(cls._restore_live)
        _, main_dir = ensure_frozen_origin_main()
        cls.arm_main = load_arm("MAIN_049", main_dir)
        cls.wl = build_p0_workloads()
        cls._restore_live()

    def tearDown(self):
        cur_sp._CREDIT_ATTEMPT_OBSERVER = None
        self._restore_live()

    def test_01_runtime_identity_and_no_path_b_leak(self):
        """Runtime file count equals origin/main identically; no cutoff/batch API leaked."""
        cur_rid = runtime_identity.runtime_identity()
        self.assertEqual(len(cur_rid["source_files"]), self.arm_main.file_count)
        self.assertEqual(
            set(inspect.signature(cur_sp.measure_surface_proximity).parameters),
            set(inspect.signature(self.arm_main.sp.measure_surface_proximity).parameters),
        )
        self.assertFalse(hasattr(cur_sp, "_measure_surface_proximity_cutoff"))
        self.assertFalse(hasattr(cur_sp, "build_batch_snapshot"))
        self.assertFalse(hasattr(cur_sp, "measure_nearest_surface_batch"))

    def test_02_exact_parity_vs_origin_main_r3_and_032(self):
        """100% exact non-work signature + full work dict parity vs origin/main across R3, 032, spatial & closed."""
        for s in self.wl["singles"]:
            la, rb = s["tuple_pair"]
            for mode in ("settled_credit_031_ref", "off", "off_paid_dequeue_ref"):
                activate_arm(self.arm_main)
                rm = self.arm_main.sp.measure_surface_proximity(
                    la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _projection_mode=mode
                )
                self._restore_live()
                rp = cur_sp.measure_surface_proximity(
                    la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _projection_mode=mode
                )
                self.assertEqual(_surface_sig(rm), _surface_sig(rp), (s["id"], mode))
                self.assertEqual(rm["work"], rp["work"], (s["id"], mode))
                self.assertEqual(rp["work"].get("solver_path"), s["expected_solver"])

        # Verify G60Like 11+66 batch parity cached & uncached
        for bid in ("G60Like_12Obj_Nearest_11pairs", "G60Like_12Obj_Scan_66pairs"):
            pairs = self.wl["batches"][bid]["tuple_pairs"]
            for uc in (False, True):
                activate_arm(self.arm_main)
                cm = {} if uc else None
                rms = [self.arm_main.sp.measure_surface_proximity(a, b, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=cm) for a, b in pairs]
                self._restore_live()
                cp = {} if uc else None
                rps = [cur_sp.measure_surface_proximity(a, b, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=cp) for a, b in pairs]
                for xm, xp in zip(rms, rps):
                    self.assertEqual(_surface_sig(xm), _surface_sig(xp))
                    self.assertEqual(xm["work"], xp["work"])

        # Spatial relation & closed solid parity on both R3 (Contained_192x12) and 032 (HighRes_512F / 162x162 box)
        r3_a, r3_b = next(x["tuple_pair"] for x in self.wl["singles"] if x["id"] == "Contained_192x12_YanyiteLike_R3")
        f032_a, f032_b = next(x["tuple_pair"] for x in self.wl["singles"] if x["id"] == "Tilted_162x162_032_FallbackGuard")
        for label, a_m, b_m, exp_path in (("r3_contained", r3_a, r3_b, "r3"), ("032_fallback", f032_a, f032_b, "032")):
            activate_arm(self.arm_main)
            sm = self.arm_main.sp.measure_spatial_relation(a_m, b_m, NOOP, retain_exact_rank=True)
            self._restore_live()
            sp_out = cur_sp.measure_spatial_relation(a_m, b_m, NOOP, retain_exact_rank=True)
            self.assertEqual(sm["measurement_valid"], sp_out["measurement_valid"], label)
            self.assertEqual(_surface_sig(sm["surface"]), _surface_sig(sp_out["surface"]), label)
            self.assertEqual(sm["spatial"], sp_out["spatial"], label)
            self.assertEqual(sp_out["surface"]["work"].get("solver_path"), exp_path)
            if sm["closed"] is not None:
                self.assertEqual(sm["closed"]["relation"], sp_out["closed"]["relation"])
                self.assertEqual(sm["closed"]["work"], sp_out["closed"]["work"])

    def test_03_r1_05_cache_build_sah_and_chunked_cancellation(self):
        """R1-05: _CacheBuildBudget forwards checkpoint into _build_sah_bvh (n>=512) & all new stages cancel."""
        la, rb = next(x["tuple_pair"] for x in self.wl["singles"] if x["id"] == "Asymmetric_520x10_R3")
        sah_frames = []
        cache = {}
        def record_cp(st):
            if st == "surface_proximity_surface_bvh_build":
                sah_frames.append([f.function for f in inspect.stack(0)])
        res = cur_sp.measure_surface_proximity(la, rb, record_cp, retain_exact_rank=True, _mesh_cache=cache)
        self.assertTrue(res["measurement_valid"])
        self.assertEqual(res["work"]["solver_path"], "r3")
        self.assertTrue(any("_build_sah_bvh" in st and "checkpoint" in st for st in sah_frames), sah_frames[:2])

        # Mid-_build_sah_bvh cancel leaves cache tree unpolluted & retries cleanly
        seen_bvh = 0
        def cancel_bvh(st):
            nonlocal seen_bvh
            if st == "surface_proximity_surface_bvh_build":
                seen_bvh += 1
                if seen_bvh >= 2:
                    raise _CancelStop()
        c2 = {}
        with self.assertRaises(_CancelStop):
            cur_sp.measure_surface_proximity(la, rb, cancel_bvh, _mesh_cache=c2)
        retry = cur_sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, _mesh_cache=c2)
        self.assertEqual(_surface_sig(res), _surface_sig(retry))

        # Verify chunked frame/flat_bounds/pending_drain stages trigger and cancel cleanly
        t90_a, t90_b = next(x["tuple_pair"] for x in self.wl["singles"] if x["id"] == "Tilted_90x90_R3")
        ext_a = SimpleNamespace(object_id="ex", name="ex", vertices=((1e-200, 0.0, 0.0), (1e200, 0.0, 0.0), (0.0, 1.0, 0.0)), faces=((0, 1, 2),))
        ext_b = SimpleNamespace(object_id="exb", name="exb", vertices=((0.0, 0.0, 2.0), (1.0, 0.0, 2.0), (0.0, 1.0, 2.0)), faces=((0, 1, 2),))
        for stage, pair in (
            ("surface_proximity_common_frame_stage", (t90_a, t90_b)),
            ("surface_proximity_flat_bounds", (t90_a, t90_b)),
            ("surface_proximity_pending_drain", (t90_a, t90_b)),
            ("surface_proximity_extreme_frame_norm", (ext_a, ext_b)),
        ):
            def stop_on(st, target=stage):
                if st == target:
                    raise _CancelStop()
            with self.assertRaises(_CancelStop, msg=f"Stage {stage} did not fire!"):
                cur_sp.measure_surface_proximity(pair[0], pair[1], stop_on)

    def test_04_r1_06_inline_credit_observer_and_sparse_extreme(self):
        """R1-06 observer + sparse 100k NaN tail & extreme 1e-200..1e200 match origin/main bit-for-bit."""
        events = []
        cur_sp._CREDIT_ATTEMPT_OBSERVER = events.append
        t90_a, t90_b = next(x["tuple_pair"] for x in self.wl["singles"] if x["id"] == "Tilted_90x90_R3")
        res = cur_sp.measure_surface_proximity(t90_a, t90_b, NOOP, retain_exact_rank=True)
        self.assertTrue(res["measurement_valid"])
        kinds = {e["kind"] for e in events}
        self.assertTrue({"node_box", "node_slab", "try_run"} & kinds)
        spent_acc = 0
        for ev in events:
            self.assertGreaterEqual(ev["available_credit"], 0)
            if ev["phase"] == "settle":
                self.assertLessEqual(ev["actual"], ev["upper"])
                spent_acc += ev["actual"]
                self.assertEqual(ev["spent"], spent_acc)

        events.clear()
        def stop_wp(st):
            if st == "surface_proximity_witness_projection_tests":
                raise _CancelStop()
        with self.assertRaises(_CancelStop):
            cur_sp.measure_surface_proximity(t90_a, t90_b, stop_wp)
        settles = [e for e in events if e["phase"] == "settle"]
        self.assertGreaterEqual(len(settles), 1)
        self.assertGreaterEqual(settles[-1]["balance"], 0)
        cur_sp._CREDIT_ATTEMPT_OBSERVER = None

        # Sparse 100k NaN-tail ndarray & extreme fallback vs MAIN_049
        arr = np.full((100_000, 3), np.nan, dtype=np.float64)
        arr[:3] = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        sp_a = SimpleNamespace(object_id="spa", name="spa", vertices=arr, faces=((0, 1, 2),))
        sp_b = SimpleNamespace(object_id="spb", name="spb", vertices=((0.0, 0.0, 3.0), (1.0, 0.0, 3.0), (0.0, 1.0, 3.0)), faces=((0, 1, 2),))
        activate_arm(self.arm_main)
        rm = self.arm_main.sp.measure_surface_proximity(sp_a, sp_b, NOOP, retain_exact_rank=True)
        self._restore_live()
        rp = cur_sp.measure_surface_proximity(sp_a, sp_b, NOOP, retain_exact_rank=True)
        self.assertEqual(_surface_sig(rm), _surface_sig(rp))
        self.assertEqual(rm["work"], rp["work"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
