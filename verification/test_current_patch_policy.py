"""Current-only relief ranking, fixed-cost location control and owner boundaries."""
import json
from pathlib import Path
import unittest

import numpy as np

from human_eye_plugin._focus_geometry import focus_in_region
from human_eye_plugin._focus_patch import _compact_score, _neighborhood
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.current_surface_focus import CurrentSurfaceFocus
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
from verification import test_current_surface_focus as original


def active():
    return [d["current"] for d in original.shapes()[:3]]


class Ranking(unittest.TestCase):
    def setUp(self):
        self.data = active()
        self.mesh = self.data[0]
        self.box = original.BOX

    def run_focus(self, mode="compact_relief"):
        return focus_in_region(*self.data, self.box, policy=mode)

    def test_two_signs_same_location(self):
        points = []
        for sign in (1, -1):
            self.mesh["world"][:, 2] *= sign
            data = self.run_focus()
            self.assertEqual(data["status"], "observed")
            p = data["point"]
            self.assertGreater(sign*p["world_m"][2], .0004)
            self.assertEqual(p["front"]["triangle"], p["oblique"]["triangle"])
            self.assertEqual(data["work"]["front_probes"], 169)
            self.assertLessEqual(data["work"]["checked_profiles"], 12)
            points.append(p["pixel"])
        self.assertEqual(*points)

    def test_tilt_and_exact_quadratic_reject(self):
        a,b,c = np.mgrid[-3:4,-3:4,0:1].reshape(3,-1)
        z = .0003*a-.0001*b+.0002*a*a-.0001*a*b+.00015*b*b
        self.assertIsNone(_compact_score(np.array([a,b,z])))
        p = self.mesh["world"]
        p[:,2] = .23*p[:,0]-.41*p[:,1]
        self.assertEqual(self.run_focus()["status"], "unknown")

    def test_one_dimensional_ridge(self):
        a,b=np.mgrid[-3:4,-3:4].reshape(2,-1)
        self.assertIsNone(_compact_score(np.array([a,b,.001*np.exp(-.5*(a/1.4)**2)])))

    def test_missing_quadrant_and_other_material(self):
        samples = {(x,y):dict(uv=(x,y),depth=1.,slot=int(x>0 and y>0))
                   for x in range(-4,5) for y in range(-4,5)}
        self.assertIsNone(_neighborhood(samples, 0, 0))
        for p in samples.values():
            p["slot"]=0
        self.assertIsNotNone(_neighborhood(samples, 0, 0))
        for key in list(samples):
            if key[0]<0 and key[1]>0:
                del samples[key]
        self.assertIsNone(_neighborhood(samples, 0, 0))

    def test_fixed_horizontal_is_sole_control_on_plane(self):
        self.mesh["world"][:, 2] = .0
        r = self.run_focus("horizontal_center")
        self.assertEqual(r["work"]["checked_profiles"], 1)
        self.assertEqual(r["work"]["ranked_profiles"], 1)
        self.assertEqual(r["profile"]["image_axis"], "x")
        self.assertEqual(r["point"]["pixel"], [(self.box[i]+self.box[i+2])/2 for i in (0,1)])
        self.assertEqual(r["profile"]["chord_departures_mm"], [0.,0.])
        self.assertIsNone(self.run_focus()["point"])

    def test_no_unproved_oblique(self):
        m = self.mesh
        count = len(m["world"])
        m["world"] = np.vstack((m["world"], m["world"] + [.03,0.,.04]))
        m["triangles"] = np.vstack((m["triangles"],m["triangles"]+count))
        m["material_slots"] = np.r_[m["material_slots"],np.ones(200,dtype="<i4")]
        for mode in ("compact_relief","horizontal_center"):
            r = self.run_focus(mode)
            self.assertIsNone(r["point"])
            self.assertEqual(r["reason"], "no_verified_two_view_profile")

    def test_default_is_unchanged(self):
        self.assertEqual(self.run_focus("chord"), focus_in_region(*self.data, self.box))
        with self.assertRaises(Unproved):
            self.run_focus("from_history")


class Operator(unittest.TestCase):
    def setUp(self):
        self.example = original.Channel()
        self.addCleanup(self.example.doCleanups)
        self.example.setUp()

    def owner(self, schema, **extra):
        ex = self.example
        manifest=json.loads(Path(ex.binding["registration"]["path"]).read_bytes())
        manifest.update(schema=schema, **extra)
        pin=original.record(ex.root/"new-owner.json", manifest)
        channel=CurrentSurfaceFocus(**dict(ex.binding, registration=pin))
        self.addCleanup(channel.close)
        return channel

    def test_owner_policy_and_no_model_override(self):
        ex=self.example
        ch=self.owner("m4.current_registration.v2",focus_policy="compact_relief")
        server=LiveSpatialMCPServer(ex.service,"owner",current_surface_focus=ch)
        token=ex.call(original.frame(),server=server)["photo_ref"]
        args=original.focus(token)
        args["query"]["focus_policy"]="horizontal_center"
        ex.call(args,server=server,error=True)
        value=ex.call(original.focus(token),server=server)
        self.assertEqual(value["status"],"observed")
        live=ch.handoff(value["evidence_ref"],session_id="owner",region_xyxy_px=original.BOX)
        self.assertEqual(live["observation"]["work"]["policy"],"compact_relief")
        self.assertFalse(live["observation"]["geometry_edit_authorized"])

    def test_legacy_manifest_cannot_smuggle_policy(self):
        with self.assertRaises(Unproved):
            self.owner("m4.current_registration.v1", focus_policy="compact_relief")

    def test_missing_owner_policy_rejected(self):
        with self.assertRaises(Unproved):
            self.owner("m4.current_registration.v2")

    def test_not_arbitrary_filter(self):
        with self.assertRaises(Unproved):
            self.owner("m4.current_registration.v2",focus_policy="copy_source")


if __name__ == "__main__":
    unittest.main()
