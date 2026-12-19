"""Analytic counterexamples. All measurements in metres on the original mesh."""
from copy import deepcopy
from fractions import Fraction as Q
import unittest

import numpy as np

from human_eye_plugin._focus_geometry import focus_in_region
from human_eye_plugin._observation_line import _piece, verify_trace
from human_eye_plugin._strip_geometry import Projection, Unproved, Work
from human_eye_plugin.assisted_focus import GRID_POLICY
from human_eye_plugin.reference_snapshot import Surface
from verification.test_reference_strip import specimen
from verification.m4_observation_118.independent import audit


BOX = [35, 57, 165, 161]


def plate(*, x=None, z=.006, radius=2e-7):
    """Pitch .1 mm. At y=-.9 mm the indexed diagonal crosses one station gap."""
    meshes, sources, cams, _ = specimen()
    mesh, src = meshes["current"], sources["current"]
    src["units_m"] = 1
    if x is not None:
        # Shift the blocker along the oblique ray. Its front image is outside the line.
        xc = x+.75*z
        yc = -.0009
        mesh["world"] = np.vstack((mesh["world"], [
            [xc-radius, yc-radius, z], [xc+radius, yc-radius, z], [xc, yc+radius, z]]))
        mesh["triangles"] = np.vstack((mesh["triangles"], [4, 5, 6]))
        mesh["triangle_loops"] = np.vstack((mesh["triangle_loops"], [7, 8, 9]))
        mesh["polygons"] = np.append(mesh["polygons"], 6)
        mesh["material_slots"] = np.append(mesh["material_slots"], 1)
    surface = Surface(mesh, src, {k: dict(v, **cams["current"][k]) for k, v in src["views"].items()})
    obs = focus_in_region(mesh, src, cams["current"], BOX, policy=GRID_POLICY, anchor=(6, 6))
    return surface, obs


class ContinuousLine(unittest.TestCase):
    def test_closed_indexed_edge_is_one_surface(self):
        surface, obs = plate()
        self.assertEqual(len(obs["profile"]["front_path"]), 2)
        before = deepcopy(obs)
        result = verify_trace(surface, obs, deadline=None)
        self.assertEqual(result["intervals"], ["visible"]*4)
        self.assertEqual(obs, before)

    def test_five_points_and_513_samples_all_miss_a_visible_break(self):
        surface, obs = plate(x=.0006023)
        self.assertEqual(obs["status"], "observed")
        for p in obs["profile"]["stations"]:
            self.assertEqual(surface.dual_hit(p["pixel"])[0], p["triangle"])
        for x in np.linspace(80, 120, 513):
            self.assertLess(surface.dual_hit([x, 109])[0], 2)
        # At the exact offending location the competing material actually wins.
        i, w, _ = surface.front.first([106.023, 109])
        q = w @ surface.side.xy[surface.faces[i]]
        self.assertEqual(surface.side.first(q)[0], 2)
        result = verify_trace(surface, obs, deadline=None)
        self.assertEqual(result["intervals"], ["visible","visible","occluded","visible"])
        self.assertEqual(result["status"], "occluded")
        check = audit(surface.mesh, surface.source["views"], surface.cameras, obs)
        self.assertEqual(result["intervals"], check["intervals"])
        witness, = result["witnesses"]
        self.assertEqual(witness["gap"], 2)
        self.assertAlmostEqual(witness["overlap_px"], .002)
        self.assertAlmostEqual(witness["oblique_depth_lead_m"], .0075)
        self.assertAlmostEqual(witness["trace_front"]["pixel"][0], 106.023)
        self.assertEqual(witness["obstacle_oblique"]["triangle"], 2)

    def test_nearest_is_not_necessarily_the_first_competitor(self):
        surface, obs = plate(x=.0006023)
        mesh = surface.mesh
        mesh["triangles"] = np.vstack((mesh["triangles"], [7,8,9]))
        mesh["world"] = np.vstack((mesh["world"], mesh["world"][-3:] + [.0015,0,.002]))
        mark, = verify_trace(surface, obs, deadline=None)["witnesses"]
        self.assertEqual(mark["competing_face"], 2)
        self.assertEqual(mark["obstacle_oblique"]["triangle"], 3)
        self.assertAlmostEqual(mark["oblique_depth_lead_m"], .01)

    def test_ambiguous_foreground_still_blocks_without_an_identified_hit(self):
        surface, obs = plate(x=.0006023)
        mesh = surface.mesh
        mesh["triangles"] = np.vstack((mesh["triangles"], [7,8,9]))
        mesh["world"] = np.vstack((mesh["world"], mesh["world"][-3:]))
        answer = verify_trace(surface, obs, deadline=None)
        self.assertEqual(answer["status"],"occluded")
        mark, = answer["witnesses"]
        self.assertEqual(mark["status"],"unconfirmed_witness")
        self.assertNotIn("obstacle_oblique", mark)

    def test_occlusion_crosses_the_trace_mid_face(self):
        surface, _ = plate()
        v = surface.source["views"]["front"]
        face = [[-.005,-.001,0],[.005,-.001,0],[0,.001,0]]
        crossing = [[-.002,-.001,-.002],[.002,-.001,.002],[0,.001,0]]
        view = Projection(np.asarray(face+crossing), np.array([[0,1,2],[3,4,5]]), v, [.01,.4], Work())
        ends = [(Q(1,2),0,Q(1,2)),(0,Q(1,2),Q(1,2))]
        mark = {}
        self.assertEqual(_piece(view,0,ends,mark),"occluded")
        x = np.array(mark["weights"],float) @ np.array(face)
        self.assertAlmostEqual(x[0], .0005)

    def test_all_gaps_and_near_endpoint(self):
        for i, x in enumerate([-.0019999, -.000001, .000039, .00168]):
            with self.subTest(index=i):
                result = verify_trace(*plate(x=x, radius=1e-8), deadline=None)
                self.assertEqual(result["intervals"],
                                 ["occluded" if i == j else "visible" for j in range(4)])

    def test_other_material_behind_and_outside_clip(self):
        for z in (-.006, .18):
            with self.subTest(depth=z):
                self.assertEqual(verify_trace(*plate(x=.0006023, z=z), deadline=None)["status"],
                                 "visible")

    def test_other_face_coplanar_and_point_touch(self):
        surface, _ = plate()
        v = surface.source["views"]["front"]
        own = [[-.005,-.001,0],[.005,-.001,0],[0,.001,0]]
        for z, reason in [(0, "ambiguous_first_layer"), (.002, "occluded"), (-.002, "visible")]:
            # A competitor touches the line at exactly one vertex.
            world = np.asarray(own+[[0,0,z],[.001,.001,z],[-.001,.001,z]])
            view = Projection(world, np.asarray([[0,1,2],[3,4,5]]), v, [.01,.4], Work())
            ends = [(Q(1,2),0,Q(1,2)),(0,Q(1,2),Q(1,2))]
            self.assertEqual(_piece(view, 0, ends), reason)

    def test_budget_cannot_upgrade_to_visible(self):
        result = verify_trace(*plate(), deadline=0)
        self.assertEqual(result["intervals"], ["unknown"]*4)
        self.assertEqual(result["reasons"], ["budget_exceeded"]*4)

    def test_path_and_station_identity(self):
        surface, obs = plate()
        for key, error in [("front_path","different_front_path"), ("stations","different_front_hit")]:
            bad = deepcopy(obs)
            if key == "front_path":
                bad["profile"][key].reverse()
            else:
                bad["profile"][key][0]["triangle"] = 12
            with self.assertRaisesRegex(Unproved,error):
                verify_trace(surface,bad,deadline=None)
