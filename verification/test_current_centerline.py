"""Owner policy, first-layer geometry, early topology and subpixel regressions."""
from fractions import Fraction
import json
from pathlib import Path
import unittest

import numpy as np

from human_eye_plugin._focus_geometry import focus_in_region
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.current_surface_focus import CurrentSurfaceFocus
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
from verification import test_current_surface_focus as base
from verification.m4_m6_current_point_113 import commission_current
from verification.m4_m6_current_point_113.profile_intervals import trace_profile
from verification.m4_m6_current_point_113.optics import Rays, audit


POLICY = "horizontal_center"


class Centerline(unittest.TestCase):
    def setUp(self):
        self.data = [d["current"] for d in base.shapes()[:3]]
        self.m, self.src, self.cameras = self.data
        for view in self.src["views"].values():
            view["crop"] = None

    def measure(self, box=base.BOX):
        return focus_in_region(*self.data, box, policy=POLICY)

    def test_only_five_matching_stations(self):
        for box in (base.BOX, [33.13,51.73,143.9,155.05], [30,30,181,172]):
            with self.subTest(box=box):
                value=self.measure(box)
                self.assertEqual(value["status"], "observed")
                self.assertEqual(value["work"]["front_probes"],5)
                self.assertEqual(value["work"]["policy"],POLICY)
                self.assertEqual(value["work"]["checked_profiles"],1)
                self.assertEqual(value["work"]["ranked_profiles"],1)
                self.assertEqual(value["profile"]["image_axis"], "x")
                xy = [Fraction(x) for x in box]
                expected = [[float(xy[0]+(xy[2]-xy[0])*(2*i+1)/26),
                             float((xy[1]+xy[3])/2)] for i in range(4,9)]
                self.assertEqual([s["pixel"] for s in value["profile"]["stations"]],expected)
                self.assertEqual(value["point"]["pixel"], expected[2])
                self.assertEqual(value["point"]["triangle"],value["point"]["oblique"]["triangle"])
                wrapped=dict(value,request=dict(region_xyxy_px=box))
                cameras=[dict(self.src["views"][name],**params) for name,params in self.cameras.items()]
                check=audit(wrapped,self.src,self.m,cameras)
                self.assertEqual(check["triangle"],value["point"]["triangle"])

    def test_plane_is_measurable_without_a_finding(self):
        self.m["world"][:,2]=0.
        primary=self.measure()
        self.assertEqual(primary["status"],"observed")
        self.assertEqual(primary["profile"]["chord_departures_mm"],[0.,0.])
        self.assertEqual(focus_in_region(*self.data,base.BOX)["status"],"unknown")

    def test_fixed_control_never_moves_on_failure(self):
        original=self.measure()
        face=original["point"]["triangle"]
        self.m["material_slots"][face]=1
        value=self.measure()
        self.assertIsNone(value["point"])
        self.assertEqual(value["work"]["front_probes"],5)
        self.assertEqual(value["work"]["checked_profiles"],0)
        self.assertEqual(focus_in_region(*self.data,base.BOX)["status"],"observed")

    def test_occluded_oblique_is_unknown(self):
        m=self.m
        vertices=len(m["world"])
        m["world"]=np.vstack([m["world"],m["world"]+[.03,0.,.04]])
        m["triangles"]=np.vstack([m["triangles"],m["triangles"]+vertices])
        m["material_slots"]=np.r_[m["material_slots"],np.ones(200,dtype="<i4")]
        r=self.measure()
        self.assertIsNone(r["point"])
        self.assertEqual(r["work"]["checked_profiles"],1)
        self.assertEqual(r["reason"],"no_verified_two_view_profile")

    def test_legacy_still_ranks_169(self):
        old=focus_in_region(*self.data,base.BOX)
        self.assertEqual(old,focus_in_region(*self.data,base.BOX,policy="chord"))
        self.assertNotIn("policy",old["work"])
        self.assertEqual(old["work"]["front_probes"],169)
        self.assertNotEqual(old["point"]["pixel"],self.measure()["point"]["pixel"])
        for value in ("compact_relief", "previous_profile", True, None):
            with self.assertRaises(Unproved):
                focus_in_region(*self.data,base.BOX,policy=value)


class Authority(unittest.TestCase):
    def setUp(self):
        self.ex=base.Channel()
        self.addCleanup(self.ex.doCleanups)
        self.ex.setUp()
        self.path=Path(self.ex.binding["registration"]["path"])
        self.base=json.loads(self.path.read_bytes())

    def owner(self,schema,**fields):
        reg=dict(self.base,schema=schema,**fields)
        pin=base.record(self.ex.root/"modified.json",reg)
        channel=CurrentSurfaceFocus(**dict(self.ex.binding,registration=pin))
        self.addCleanup(channel.close)
        return channel

    def test_legacy_rejects_extra_policy(self):
        with self.assertRaises(Unproved):
            self.owner("m4.current_registration.v1",focus_policy=POLICY)

    def test_missing_pinned_policy(self):
        with self.assertRaises(Unproved):
            self.owner("m4.current_registration.v2")

    def test_private_prototype_not_in_delivered_package(self):
        with self.assertRaises(Unproved):
            self.owner("m4.current_registration.v2",focus_policy="compact_relief")

    def test_owner_only_policy_and_original_token(self):
        channel=self.owner("m4.current_registration.v2",focus_policy=POLICY)
        server=LiveSpatialMCPServer(self.ex.service,"fixed",current_surface_focus=channel)
        token=self.ex.call(base.frame(),server=server)["photo_ref"]
        invalid=base.focus(token)
        invalid["query"]["focus_policy"]="chord"
        self.ex.call(invalid,error=True,server=server)
        r=self.ex.call(base.focus(token),server=server)
        self.assertEqual(r["focus_policy"],POLICY)
        self.assertEqual(r["selection_basis"],"fixed_box_center_not_a_diagnosis")
        self.assertFalse(r["geometry_edit_authorized"])
        live=channel.handoff(r["evidence_ref"],session_id="fixed",region_xyxy_px=base.BOX)
        self.assertEqual(live["observation"]["work"]["policy"],POLICY)
        self.assertEqual(live["observation"]["work"]["front_probes"],5)

    def test_unknown_owner_policy_creates_nothing(self):
        parent=self.ex.root/"never"
        for policy in (True,"chord",["x"],"compact_relief",""):
            with self.assertRaisesRegex(ValueError,"invalid_owner_policy"):
                commission_current.commission(parent,{},capture={},closed={},installation={},
                                              focus_policy=policy)
            self.assertFalse(parent.exists())


class Topology(unittest.TestCase):
    def test_non_mutating(self):
        ids=np.array([[0,1,2],[2,3,0]],dtype="<i4")
        raw=ids.tobytes()
        self.assertEqual(commission_current.preflight_current_mesh(4,ids),dict(vertex_count=4,triangle_count=2))
        self.assertEqual(raw,ids.tobytes())

    def test_duplicates_and_degenerate(self):
        for other in ([0,1,2],[1,2,0],[0,2,1],[0,1,0]):
            with self.assertRaisesRegex(ValueError,"topology_mismatch"):
                commission_current.preflight_current_mesh(4,[[0,1,2],other])

    def test_limits_and_types(self):
        for n,tri in [(True,[[0,1,2]]),(16385,[[0,1,2]]),(4,[[0,2,4]]),(4,[[-1,1,2]]),
                      (4,[]),(4,[[False,1,2]]),(4,[[0.,1.,2.]]),(4,[[True,False,True]]),(4,[[0,1,2]]*32769)]:
            with self.assertRaises(ValueError):
                commission_current.preflight_current_mesh(n,tri)


class ThinCoverage(unittest.TestCase):
    def setUp(self):
        xs=[-.15,.00021,.00027,.15]
        vertices=[[x,y,0.] for x in xs for y in (-.2,.2)]
        faces=[]
        for a in range(0,6,2):
            faces.extend([[a,a+2,a+3],[a,a+3,a+1]])
        self.arrays=dict(world=np.array(vertices),triangles=np.array(faces),
                         material_slots=np.zeros(len(faces),dtype=int))
        self.view=dict(world_camera=[[1.,0.,0.,0.],[0.,1.,0.,0.],[0.,0.,1.,1.],[0.,0.,0.,1.]],
                       full_resolution=[100,100],scale=1.,crop=None)
        self.ends=[[40.,50.],[60.,50.]]
        self.expected=[1,0,3,2,5,4]

    def trace(self):
        return trace_profile(self.arrays,self.view,[.1,2.],self.ends,0,self.expected)

    def test_subpixel_triangle_and_midpoint(self):
        r=Rays(self.arrays,self.view,[.1,2.])
        legacy={r.hit(xy)["face"] for xy in np.linspace(*self.ends,513)}
        self.assertFalse({2,3}&legacy)
        spans=self.trace()
        self.assertEqual([r.hit(xy)["face"] for _,xy in spans],self.expected)

    def test_omitted_face_stays_rejected(self):
        self.expected.remove(2)
        with self.assertRaisesRegex(ValueError,"unsupported_path"):
            self.trace()

    def test_tiny_blocker_is_not_ignored(self):
        a=self.arrays
        a["world"]=np.vstack([a["world"],[[.00022,-.1,.1],[.00026,-.1,.1],[.00024,.1,.1]]])
        a["triangles"]=np.vstack([a["triangles"],[8,9,10]])
        a["material_slots"]=np.r_[a["material_slots"],0]
        with self.assertRaisesRegex(ValueError,"interior_occlusion"):
            self.trace()

    def test_wrong_material_and_orientation(self):
        self.arrays["material_slots"][2]=1
        with self.assertRaisesRegex(ValueError,"wrong_front_material"):
            self.trace()
        self.arrays["material_slots"][2]=0
        self.arrays["triangles"][2]=self.arrays["triangles"][2,::-1]
        with self.assertRaisesRegex(ValueError,"no_oriented_shared_edge"):
            self.trace()


if __name__=="__main__":
    unittest.main()
