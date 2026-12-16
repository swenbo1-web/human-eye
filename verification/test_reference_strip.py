"""Portable analytic checks for the registered material strip kernel."""
from copy import deepcopy
from math import nextafter
import time
import unittest

import numpy as np

from human_eye_plugin._strip_geometry import Projection, Unproved, Work
from human_eye_plugin.reference_strip import _measure


def specimen():
    # The diagonal is deliberately offset from the anchor at the image centre.
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype="<i4")
    scene = {"world": np.array([[-.010,-.004,0.], [.010,-.004,0.],
                                [.010,.002,0.], [-.010,.002,0.]], dtype="<f8"),
             "triangles": faces, "polygons": np.array([4, 5],dtype="<i4"),
             "triangle_loops": np.array([[1,2,3],[4,5,6]],dtype="<i4"),
             "material_slots": np.array([0, 0],dtype="<i4")}
    mesh = dict(current=scene, historical=deepcopy(scene))
    front = dict(full_resolution=[200,200], scale=.02,
                 world_camera=[[1,0,0,0],[0,1,0,0],[0,0,1,.2],[0,0,0,1]])
    slant = dict(front,world_camera=[[.8,0,.6,.12],[0,1,0,0],[-.6,0,.8,.16],[0,0,0,1]])
    src = dict(views=dict(front=front,oblique=slant),skin_material_slots=[0])
    sources = dict(current=src, historical=deepcopy(src))
    cameras = {k:{v:{"clip":[.01,.4]} for v in src["views"]} for k in mesh}
    request = dict(origin_xy_px=[100.,100.],direction_xy=[0,1],half_width_mm=.25,
                   starts_mm=[0.,.5,1.,1.5,2.],length_mm=1.)
    return mesh,sources,cameras,request


def extra(scenes, *, at=.00075, x=.0001, z=.001):
    for name, scene in scenes.items():
        depth = z if name=="current" else -.002
        scene["world"] = np.concatenate((scene["world"], [
            [x-.00005,-at-.00005,depth],[x+.00005,-at-.00005,depth],[x,-at+.00005,depth]]))
        scene["triangles"] = np.append(scene["triangles"],[[4,5,6]],axis=0)
        scene["triangle_loops"] = np.append(scene["triangle_loops"],[[7,8,9]],axis=0)
        scene["polygons"] = np.append(scene["polygons"],6)
        scene["material_slots"] = np.append(scene["material_slots"],0)


class StripTest(unittest.TestCase):
    def setUp(self):
        self.mesh,self.sources,self.cameras,self.req = specimen()

    def measure(self,**kw):
        return _measure(self.mesh,self.sources,self.cameras,self.req,**kw)

    def test_area_and_nonrepeated_cycle(self):
        anchor, rows, _ = self.measure()
        self.assertEqual(anchor["status"],"observed")
        self.assertTrue(all(q["continuous_from_origin"] for q in rows))
        for q in rows:
            self.assertEqual(q["projected_area_mm2"],.5)
            self.assertEqual(q["bounds"]["max_norm_mm"],0.)
            for p in q["pieces"]:
                self.assertNotEqual(p["corners"][0],p["corners"][-1])
                for c in p["corners"]:
                    self.assertAlmostEqual(sum(c["barycentric"]),1,14)

    def test_current_deeper_is_positive(self):
        self.mesh["current"]["world"][:,2] = -.0000625
        _,rows,_ = self.measure()
        for q in rows:
            self.assertAlmostEqual(q["bounds"]["front_depth_min_mm"],.0625)
            self.assertAlmostEqual(q["bounds"]["front_depth_max_mm"],.0625)
            self.assertGreaterEqual(q["bounds"]["max_norm_mm"],.0625)

    def test_newer_shallower(self):
        self.mesh["current"]["world"][:,2] = .00025
        q = self.measure()[1][0]["bounds"]
        self.assertLess(q["front_depth_max_mm"],0.)
        self.assertAlmostEqual(q["max_norm_mm"],.25)

    def test_exact_vertex_extrema(self):
        self.mesh["current"]["world"][:,2] = self.mesh["current"]["world"][:,1]/8
        q = self.measure()[1][0]["bounds"]
        self.assertAlmostEqual(q["front_depth_min_mm"],0.)
        self.assertAlmostEqual(q["front_depth_max_mm"],.125)
        self.assertAlmostEqual(q["max_abs_front_depth_mm"],.125)

    def test_one_ulp_shift_is_not_a_match(self):
        world=self.mesh["historical"]["world"]
        world[3,0]=nextafter(world[3,0],1.)
        anchor,rows,_ = self.measure()
        self.assertIn("projection_mismatch",anchor["reasons"])
        self.assertTrue(all(s["bounds"] is None for s in rows))

    def test_material_mismatch(self):
        for m in self.mesh.values():
            m["material_slots"][:]=1
        self.assertEqual(self.measure()[0]["reasons"],["material_mismatch"])

    def test_order_must_match(self):
        for k in ("triangle_loops","polygons","triangles","material_slots"):
            with self.subTest(k=k):
                item=deepcopy(self.mesh)
                item["historical"][k][0]+=1
                a,rows,_=_measure(item,self.sources,self.cameras,self.req)
                self.assertEqual(a["reasons"],["topology_mismatch"])
                self.assertTrue(all(s["bounds"] is None for s in rows))

    def test_unrelated_foreground_inside(self):
        extra(self.mesh)
        rows=self.measure()[1]
        self.assertEqual([r["start_mm"] for r in rows if r["bounds"] is None],[0.,.5])
        self.assertEqual(rows[0]["visibility"]["current"]["front"]["reasons"],["occluded"])
        self.assertEqual(rows[-1]["status"],"observed")
        self.assertFalse(rows[-1]["continuous_from_origin"])

    def test_oblique_only_occluder(self):
        extra(self.mesh,x=.00085)
        q=self.measure()[1][0]
        self.assertEqual(q["visibility"]["current"]["front"]["status"],"observed")
        self.assertEqual(q["visibility"]["current"]["oblique"]["reasons"],["occluded"])
        self.assertIsNone(q["bounds"])

    def test_historical_only_occluder(self):
        extra(self.mesh)
        self.mesh["current"],self.mesh["historical"]=self.mesh["historical"],self.mesh["current"]
        q=self.measure()[1][0]
        self.assertTrue(q["visibility"]["historical"]["front"]["reasons"])
        self.assertFalse(q["visibility"]["current"]["front"]["reasons"])
        self.assertIsNone(q["bounds"])

    def test_coplanar_foreign_tie(self):
        extra(self.mesh,z=0.)
        self.assertIn("ambiguous_first_layer",self.measure()[1][0]["reasons"])

    def test_entering_near_clip(self):
        self.cameras["current"]["front"]["clip"]=[.21,.3]
        a,rows,_=self.measure()
        self.assertEqual(a["reasons"],["anchor_missing"])
        self.assertTrue(all(r["bounds"] is None for r in rows))

    def test_behind_far_clip(self):
        extra(self.mesh,z=.195)
        self.assertEqual(self.measure()[1][0]["status"],"observed")

    def test_anchor_background(self):
        self.req["origin_xy_px"]=[100.,190.]
        self.assertEqual(self.measure()[0]["reasons"],["anchor_missing"])

    def test_edge_anchor_ambiguous(self):
        for mesh in self.mesh.values():
            mesh["world"][2:,1]=.004
        self.assertEqual(self.measure()[0]["reasons"],["ambiguous_first_layer"])

    def test_coverage_boundary(self):
        self.req["starts_mm"]=[0.,3.5,4.]
        rows=self.measure()[1]
        self.assertIn("incomplete_coverage",rows[1]["reasons"])
        self.assertIsNone(rows[2]["bounds"])

    def test_no_unsampled_connection(self):
        self.req["starts_mm"]=[0.,2.]
        a,b=self.measure()[1]
        self.assertTrue(a["continuous_from_origin"])
        self.assertFalse(b["continuous_from_origin"])

    def test_fractions_not_pixel_centres(self):
        self.req["origin_xy_px"]=[100.125,100.25]
        p=self.measure()[0]
        np.testing.assert_allclose(p["current_world_m"],[.0000125,-.000025,0.],rtol=1.e-14)

    def test_horizontal(self):
        self.req["direction_xy"]=[1,0]
        rows=self.measure()[1]
        self.assertTrue(all(r["status"]=="observed" for r in rows))

    def test_time_failure(self):
        a,rows,_=self.measure(deadline=time.perf_counter()-1)
        self.assertEqual(a["reasons"],["budget_exceeded"])
        self.assertTrue(all(r["bounds"] is None for r in rows))

    def test_bad_shapes(self):
        for change in ({"origin_xy_px":[True,12]}, {"half_width_mm":0},
                       {"starts_mm":[-.1]}, {"starts_mm":[0.,0.]}, {"length_mm":float("inf")},
                       {"direction_xy":[1,1]}, {"filename":"ignored"}):
            with self.subTest(change=change), self.assertRaises(Unproved):
                _measure(self.mesh,self.sources,self.cameras,dict(self.req,**change))

    def test_exact_broad_phase_boundary(self):
        m=self.mesh["current"]
        p=Projection(m["world"],m["triangles"],self.sources["current"]["views"]["front"],[.01,.4],Work())
        self.assertEqual(p.candidates([p.vertex(0)[:2]]),[0,1])


if __name__=="__main__":
    unittest.main()
