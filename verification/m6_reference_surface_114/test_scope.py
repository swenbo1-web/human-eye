"""Structural and geometric conditions for an owner-only analytical comparison."""
from dataclasses import asdict, replace
from pathlib import Path
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_context import capture, mesh
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.reference_footprint import Scope, visible_faces
from human_eye_plugin.reference_snapshot import digest, open_snapshot
from human_eye_plugin.reference_surface_plan import _study, study_registered_surface


def generated():
    old = mesh(curve=1., subdivisions=20)
    now = {k:a.copy() for k,a in old.items()}
    r2 = np.linalg.norm(now["world"][:,:2],axis=1)**2
    now["world"][:,2] -= .00093*np.maximum(0., 1-r2/.009**2)**2
    history, _ = open_snapshot(**capture(old, source_id="b"))
    inputs = capture(now)
    current, points = open_snapshot(**inputs)
    scope = Scope(pair_sha256="a"*64, current_sha256=current.source["source"]["sha256"],
                  historical_sha256=history.source["source"]["sha256"],
                  region=tuple(inputs["region_xyxy_px"]), licensed=tuple(np.flatnonzero(r2<.012**2).tolist()),
                  held=(0, 20, 420, 440), radius_mm=12., peak_mm=.6, total_mm=16., repeat_mm=.021)
    return inputs, current, history, scope, points


class Plan(unittest.TestCase):
    def setUp(self):
        self.inputs, self.now, self.old, self.scope, self.points = generated()
        self.stats = {}

    def run_plan(self, scope=None, points=None):
        return _study(self.now, self.old, self.points if points is None else points, scope or self.scope,
                      self.scope.region, time.perf_counter()+12, self.stats)

    def test_closed_loop(self):
        original = self.now.world.copy()
        result = self.run_plan()
        self.assertLessEqual(result["max_added_bend_deg"],8)
        self.assertLessEqual(result["peak_mm"],self.scope.peak_mm+1e-9)
        self.assertLess(result["after_rms_mm"],self.stats["before_rms_mm"])
        self.assertEqual(self.stats["outside_mm2"], 0.)
        self.assertFalse(set(self.stats["vertices"]) & set(self.stats["fixed_boundary"]))
        self.assertTrue(np.array_equal(original,self.now.world))
        self.assertEqual(set(self.stats["proof"]),{"current","historical","estimated"})

    def test_total_cap(self):
        r = self.run_plan(replace(self.scope,total_mm=.35))
        self.assertLessEqual(r["total_mm"],.35+1e-9)
        self.assertGreater(r["total_mm"],0.)

    def test_wrong_hold(self):
        self.old.world = self.old.mesh["world"] = self.old.world.copy()
        self.old.world[0,2] += .001
        with self.assertRaisesRegex(Unproved,"changed_anchors"):
            self.run_plan()

    def test_wrong_lateral(self):
        self.old.front.xy[150,0] += .1
        with self.assertRaisesRegex(Unproved,"lateral_displacement"):
            self.run_plan()

    def test_nonidentical_mesh(self):
        self.old.faces = self.old.mesh["triangles"] = self.old.faces.copy()
        self.old.faces[0] = self.old.faces[0][::-1]
        with self.assertRaisesRegex(Unproved, "topology_or_material_changed"):
            self.run_plan()

    def test_radius(self):
        with self.assertRaisesRegex(Unproved,"radius_exceeded"):
            self.run_plan(replace(self.scope,radius_mm=1.))

    def test_missing_corner(self):
        body = [p["triangle"] for p in self.points]
        avoid = set(self.now.faces[body].ravel().tolist())
        first = next(v for v in self.scope.licensed if v not in avoid
                     and abs(self.now.world[v,2]-self.old.world[v,2]) > .00003)
        with self.assertRaisesRegex(Unproved,"unlicensed_continuation"):
            self.run_plan(replace(self.scope,licensed=tuple(v for v in self.scope.licensed if v!=first)))

    def test_normal_current(self):
        self.old = self.now
        with self.assertRaisesRegex(Unproved,"no_supported_anchor"):
            self.run_plan(replace(self.scope,historical_sha256=self.scope.current_sha256))

    def test_protected_overlap(self):
        with self.assertRaisesRegex(Unproved, "missing_independent_anchors"):
            self.run_plan(replace(self.scope,licensed=(*self.scope.licensed, 0)))

    def test_wrong_box(self):
        with self.assertRaisesRegex(Unproved, "different_scope"):
            self.run_plan(replace(self.scope, region=(1,1,639,639)))

    def test_wrong_intent_and_limit(self):
        args = dict(snapshot=self.inputs, registration=None, intent=None, scope=self.scope,
                    scope_sha256=digest(asdict(self.scope)), deadline=time.perf_counter()+10.)
        for replacement, why in ((dict(scope_sha256="f"*64),"missing_or_changed_scope"),
                                 (dict(deadline=0.),"budget_exceeded"),({},"unconfirmed_reference_intent")):
            out = study_registered_surface(**dict(args,**replacement))
            self.assertEqual(out["reason"],why)
            self.assertFalse(out["geometry_edit_authorized"] or out["trial_authorized"])
            self.assertIsNone(out["candidate"])
            self.assertEqual(out["writes"],0)

    def test_hidden_corner(self):
        # A separate, tiny foreground triangle covers an interior point of one
        # full face. None of the five measured pixels overlaps it.
        from human_eye_plugin.reference_snapshot import Surface
        data = self.now.mesh
        i = self.points[2]["triangle"]
        t = self.now.world[self.now.faces[i]]
        p = np.array([.48,.48,.04]) @ t + [0.,0.,.003]
        xyz = np.vstack([self.now.world,p+np.array([[0.,0.,0.],[.000003,0.,0.],[0.,.000003,0.]])])
        f = np.vstack([self.now.faces, np.arange(len(xyz)-3,len(xyz))])
        hidden = Surface(dict(data,world=xyz,triangles=f),self.now.source,self.now.cameras)
        with self.assertRaisesRegex(Unproved,"front_occluded"):
            visible_faces(hidden,[i],time.perf_counter()+5)


if __name__ == "__main__":
    unittest.main()
