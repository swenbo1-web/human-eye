"""Bounded, same-trace M4 reobservation. No host or model required."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import math
from pathlib import Path
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from human_eye_plugin import _reobserve as follow
from human_eye_plugin.blender_host import BlenderHostError, BlenderSceneHost
from human_eye_plugin.blender_mcp_host import BlenderMCPHost
from human_eye_plugin._observation_line import verify_trace
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.reference_snapshot import Image, Surface, digest
from verification.m4_observation_118 import test_session as initial
from verification.m4_observation_118.independent import audit
from verification.m4_observation_118.test_line import plate


def scene(turns=(), extra=(), width=.000021):
    """The original side misses one narrow part, front remains clear."""
    base, obs = plate(x=.0006023)
    m = base.mesh
    traps = [(d, -.001394) for d in turns]+[(0, x) for x in extra]
    for i,(d,x) in enumerate(traps):
        t = math.radians(d)
        z = .011
        position = np.asarray([x+.75*z*math.cos(t), -.0009+.75*z*math.sin(t), z])
        for k, row in (("world", position + np.array([[-1,-1,0],[1,-1,0],[0,1,0]])*width),
                       ("triangles", np.arange(7,10)+3*i), ("triangle_loops", np.arange(10,13)+3*i)):
            m[k] = np.vstack([m[k],row])
        m["polygons"] = np.append(m["polygons"], 7+i)
        m["material_slots"] = np.append(m["material_slots"], 1)
    s = Surface(m,base.source,base.cameras)
    return s, obs, verify_trace(s,obs,deadline=None)


def perfect(samples, binding):
    hits = [{k:s[k] for k in ("world_m","vertices","loops","polygon","material")} for s in samples]
    return dict(schema="m4.trace_hits.v1", binding_sha256=binding,
                rays_sha256=digest([s["ray"] for s in samples]), hits=hits,
                state_checks=2, read_only=True, execution_authority=False, writes=0)


class AlternateDirection(TestCase):
    def test_first_choice_misses_original_foreground_but_covers_another_gap(self):
        s,obs,proof = scene([45])
        self.assertEqual(proof["intervals"], ["visible"]*2+["occluded","visible"])
        first = follow._alternate(s,np.array(obs["point"]["world_m"]),45)
        fixed = Image(s.mesh, first, first)
        # All five stations AND the old gap centre pass a point-only strategy.
        probes = obs["profile"]["stations"] + [proof["witnesses"][0]["trace_front"]]
        for p in probes:
            face,w,_ = s.front.first(p["pixel"])
            self.assertEqual(fixed.first(w@fixed.xy[s.faces[face]])[0],face)
        answer = follow.plan(s,obs,proof,deadline=None)
        self.assertEqual([row["turn_degrees"] for row in answer["attempts"]],[45,-45])
        for item in answer["attempts"]:
            v = follow._alternate(s,np.array(obs["point"]["world_m"]),item["turn_degrees"])
            oracle = audit(s.mesh,dict(s.source["views"],oblique=v),s.cameras,obs)
            self.assertEqual(item["intervals"],oracle["intervals"])
        self.assertEqual(answer["attempts"][0]["intervals"], ["occluded"]+["visible"]*3)
        self.assertEqual(answer["attempts"][1]["intervals"], ["visible"]*4)
        samples = answer["samples"]
        self.assertEqual(len(samples),8)
        self.assertEqual(samples[0]["world_m"],samples[-1]["world_m"])
        self.assertNotEqual(samples[1]["world_m"],samples[-1]["world_m"])
        self.assertEqual(samples[4]["world_m"],obs["point"]["world_m"])

    def test_no_legal_view_never_dispatches(self):
        result = follow.plan(*scene([45,-45,90,-90,135,-135,180]),deadline=None)
        self.assertEqual(len(result["attempts"]),7)
        self.assertEqual(result["reason"],"no_supported_direction")
        self.assertFalse(result["samples"])
        self.assertIsNone(result["alternative"])

    def test_multiple_gaps_share_one_new_direction(self):
        result = follow.plan(*scene(extra=[-.00163,-.000408,.00124]),deadline=None)
        self.assertEqual(result["gaps"],[0,1,2,3])
        self.assertEqual(len(result["samples"]),17)
        for gap, last in enumerate(result["samples"][-4:]):
            self.assertEqual(last["index"],gap)
            self.assertEqual(last["world_m"],result["samples"][gap*2]["world_m"])

    def test_unsupported_ambiguous_expired_or_clipped(self):
        s,obs,p = scene()
        self.assertEqual(follow.plan(s,obs,p,deadline=0)["reason"],"budget_exceeded")
        for check in ["unknown","unconfirmed","shifted","lead"]:
            q = deepcopy(p)
            w = q["witnesses"][0]
            if check=="unknown":
                q["intervals"][0] = "unknown"
            elif check=="unconfirmed":
                w["status"] = "unconfirmed_witness"
            elif check=="lead":
                w["oblique_depth_lead_m"] = 0.
            else:
                w["obstacle_oblique"]["triangle"] = 0
            self.assertIsNone(follow.plan(s,obs,q,deadline=None)["alternative"])
        # A new camera cannot trim a blocker to gain apparent visibility.
        orig = follow._alternate
        with patch.object(follow,"_alternate",side_effect=lambda *a:dict(orig(*a),clip=[.199,.21])):
            result = follow.plan(s,obs,p,deadline=None)
        self.assertTrue(all(r["reason"]=="scene_clipped" for r in result["attempts"]))
        self.assertFalse(result["samples"])

    def test_reply_identity_and_exact_roles(self):
        samples = follow.plan(*scene(),deadline=None)["samples"]
        data = perfect(samples,"target")
        self.assertTrue(follow.validate_hits(samples,"target", data)["confirmed"])
        for key,val in [("read_only",1),("execution_authority",0),("writes",False),
                        ("rays_sha256",""),("binding_sha256",""),("hits", []),("state_checks",1)]:
            with self.assertRaises(Unproved):
                follow.validate_hits(samples,"target",dict(data,**{key:val}))
        for key,val in [("polygon",True),("polygon",7),("vertices",[3,2,1]),
                        ("loops",[2,3,1]),("material",1),("world_m",[0.,0.,.1])]:
            wrong = deepcopy(data)
            wrong["hits"][-1][key] = val
            self.assertFalse(follow.validate_hits(samples,"target",wrong)["confirmed"])
        wrong = deepcopy(data)
        wrong["hits"][0]["world_m"][0] = float("nan")
        with self.assertRaises(Unproved):
            follow.validate_hits(samples,"target",wrong)
        self.assertFalse(follow.validate_hits(samples,"target",dict(data,hits=data["hits"][::-1]))["confirmed"])


class OneFollowUp(TestCase):
    ready = initial.SessionTests.ready
    open = initial.SessionTests.open
    run_owner = initial.SessionTests.run_owner

    def setUp(self):
        initial.SessionTests.setUp(self)
        inputs = self.host.surface, self.host.obs
        samples = follow.plan(*inputs, verify_trace(*inputs,deadline=None), deadline=None)["samples"]
        self.reply = perfect(samples,digest(self.host.binding))
        channel = patch.object(follow,"observe_native",return_value=self.reply)
        self.probe = channel.start()
        self.addCleanup(channel.stop)

    def test_only_explicit_once_no_other_changes(self):
        with self.open() as obs:
            with self.assertRaisesRegex(Unproved,"not_ready"):
                obs.reobserve()
            self.run_owner(obs)
            prior = obs.facts(check_line=True)
            original = obs.model_input(check_line=True).messages
            with self.assertRaisesRegex(Unproved,"not_requested"):
                obs.model_input(check_line=True,include_recheck=True)
            self.probe.assert_not_called()
            view = obs.reobserve()
            self.assertEqual(view["status"],"alternate_visible")
            self.assertEqual(view["original_gap_indices"],[2])
            self.assertEqual(view["host_requests"],1)
            view["status"]="bad"
            note = obs.model_input(check_line=True, include_recheck=True)
            info = json.loads(note.content[0]["text"])
            self.assertEqual(info["recheck"],obs.reobserve())
            self.assertNotEqual(info["recheck"],view)
            self.assertEqual(info["line"]["status"],"occluded")
            self.assertFalse(info["recheck"]["new_photo"])
            self.assertLess(note.input_bytes,1024)
            self.assertEqual(note.image_pixels,0)
            for key in ("world_m","pixel","sha256","triangle","binding","ray","path","host_port"):
                self.assertNotIn(key,str(info))
            self.assertEqual(obs.facts(check_line=True),prior)
            self.assertEqual(obs.model_input(check_line=True).messages,original)
            with self.assertRaisesRegex(Unproved,"too_large"):
                obs.model_input(check_line=True,include_recheck=True,max_bytes=8)
            self.assertEqual(self.probe.call_count,1)
            self.assertEqual(self.host.calls,1)
        with self.assertRaisesRegex(Unproved,"expired"):
            obs.reobserve()

    def test_skip_has_no_rays(self):
        with self.open(self.ready("skip")) as obs:
            self.run_owner(obs)
            self.assertEqual(obs.reobserve()["reason"],"no_confirmed_profile")
            self.assertEqual(obs.facts()["focus"]["outcome"],"choice_skipped")
        self.probe.assert_not_called()

    def test_one_station_cannot_request_replacement_view(self):
        with self.open(include_profile=False) as obs:
            self.run_owner(obs)
            self.assertEqual(obs.reobserve()["reason"],"requires_five_confirmed_stations")
            self.assertEqual(obs.facts()["verified_stations"],1)
        self.probe.assert_not_called()

    def test_native_miss_keeps_original_and_no_retry(self):
        self.reply["hits"][0] = None
        with self.open() as obs:
            self.run_owner(obs)
            self.assertEqual(obs.reobserve()["status"],"unknown")
            self.assertEqual(obs.reobserve()["reason"],"native_miss")
            self.assertEqual(obs.facts(check_line=True)["line"]["status"],"occluded")
        self.assertEqual(self.probe.call_count,1)

    def test_changed_receipt_revokes_before_probing(self):
        with self.open() as obs:
            self.run_owner(obs)
            obs.facts(check_line=True)
            (self.work/"M4_LINE.json").write_bytes(b"{}")
            with self.assertRaisesRegex(Unproved,"different_trace"):
                obs.reobserve()
            self.probe.assert_not_called()
            with self.assertRaisesRegex(Unproved,"expired"):
                obs.facts()

    def test_changed_source_during_native_read(self):
        def change(*a):
            self.token[0] = object()
            return self.reply
        self.probe.side_effect = change
        with self.open() as obs:
            self.run_owner(obs)
            with self.assertRaisesRegex(Unproved,"expired"):
                obs.reobserve()
            self.assertFalse((self.work/"M4_REOBSERVED.json").exists())
            with self.assertRaisesRegex(Unproved,"expired"):
                obs.reobserve()

    def test_observation_receipt_switched_during_native_read(self):
        def change(*args):
            (self.work/"PROFILE.json").write_bytes(b"{}")
            return self.reply
        self.probe.side_effect = change
        with self.open() as obs:
            self.run_owner(obs)
            with self.assertRaisesRegex(Unproved,"different_trace"):
                obs.reobserve()
            self.assertFalse((self.work/"M4_REOBSERVED.json").exists())
            with self.assertRaisesRegex(Unproved,"expired"):
                obs.facts()

    def test_registered_oblique_file_changed_before_probe(self):
        with self.open() as obs:
            self.run_owner(obs)
            Path(self.host.source["views"]["oblique"]["file"]["path"]).write_bytes(b"changed")
            with self.assertRaisesRegex(Unproved,"registration_mismatch"):
                obs.reobserve()
            self.probe.assert_not_called()

    def test_concurrent_read_never_issues_twice(self):
        entered,release = Event(),Event()
        def wait(*args):
            entered.set()
            self.assertTrue(release.wait(6))
            return self.reply
        self.probe.side_effect = wait
        with self.open() as obs, ThreadPoolExecutor(max_workers=1) as pool:
            self.run_owner(obs)
            first = pool.submit(obs.reobserve)
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaisesRegex(Unproved,"busy"):
                    obs.reobserve()
            finally:
                release.set()
            self.assertEqual(first.result(timeout=5),obs.reobserve())
            self.assertEqual(self.probe.call_count,1)

    def test_transport_failure_does_not_retry(self):
        self.probe.side_effect = TimeoutError()
        with self.open() as obs:
            self.run_owner(obs)
            with self.assertRaises(TimeoutError):
                obs.reobserve()
            with self.assertRaisesRegex(Unproved,"expired"):
                obs.reobserve()
        self.assertEqual(self.probe.call_count,1)


class HostBoundary(TestCase):
    def test_no_loader_or_arbitrary_fields(self):
        host = BlenderMCPHost(Path(__file__).resolve().parents[2])
        self.addCleanup(host.close)
        params = dict(binding_sha256="a"*64,document_path_sha256="b"*64,deadline_ns=10,
                      rays=[[0.,0.,.1,0.,0.,-1.,.2]]*17)
        src = host._code("reobserve_registered_trace",params,"a"*32)
        self.assertNotIn("zlib",src)
        self.assertNotIn("exec(",src)
        self.assertIn("Resident Blender host unavailable",src)
        with self.assertRaises(ValueError):
            host._code("reobserve_registered_trace",dict(params,path="file"),"a"*32)

    def test_bounded_validated_before_scene_read(self):
        fake = Mock()
        rays = [[0.,0.,.1,0.,0.,-1.,.2]]*8
        for bad in [rays[:7],rays*3,[[False]+rays[0][1:]]*8,
                    [[0.,0.,0.,0.,0.,0.,1.]]*8,[[math.nan]*7]*8]:
            with self.assertRaises(BlenderHostError):
                BlenderSceneHost.reobserve_registered_trace(fake,"a"*64,"b"*64,bad,10**20)
        fake.capture_registered_strip_state.assert_not_called()
