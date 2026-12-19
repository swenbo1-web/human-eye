"""Simulated owner, real PNG, mesh, pins, current front and oblique optics."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import pickle
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from human_eye_plugin import observation_session as session
from human_eye_plugin import prepared_review as pr
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.assisted_focus import GRID_POLICY, menu_for, selection
from human_eye_plugin.reference_snapshot import digest
from verification.m4_observation_118.test_line import BOX, plate


def store(file, data):
    if not isinstance(data, bytes):
        data = json.dumps(data, allow_nan=False).encode()
    with file.open("xb") as f:
        f.write(data)
    return dict(path=str(file), bytes=len(data), sha256=sha256(data).hexdigest())


class Fixture:
    """Only the application callback is simulated. Consumers see the normal owner protocol."""

    def __init__(self, root):
        self.calls = 0
        self.surface, self.obs = plate(x=.0006023)
        self.fault = None
        self.before_return = None
        picture = BytesIO()
        Image.new("RGB", (200, 200)).save(picture, "PNG")
        self.image = picture.getvalue()
        self.source = s = self.surface.source
        native = BytesIO()
        mesh = {k:v.astype("<f8" if k == "world" else "<i4") for k,v in self.surface.mesh.items()}
        np.savez(native, **mesh)
        s.update(source=store(root/"source", b"sample"), native=store(root/"n.npz", native.getvalue()),
                 object_name="plate", frame=[1, 0], rendered_meshes=["plate"])
        cameras = []
        for name, view in s["views"].items():
            view.update(crop=None, file=store(root/(name+".png"), self.image))
            cameras.append(dict(view, name=name, projection="ORTHO", dof=False, shift=[0,0], clip=[.01,.4]))
        self.binding = dict(schema="m4.live_registration.v1", read_only=True, execution_authority=False,
                            source_sha256=s["source"]["sha256"], source_bytes=s["source"]["bytes"],
                            object_name="plate", frame=[1,0], units_m=1, materials=["body","other"],
                            cameras=cameras, resolution=[200,200], active_camera="front",
                            mesh_instance=970, identity={"document_epoch":"epoch 1"},
                            arrays={k: dict(shape=list(v.shape), dtype=v.dtype.str,
                                          sha256=sha256(v.tobytes()).hexdigest()) for k,v in mesh.items()})
        self.reg = store(root/"current.json", dict(current=s, region_xyxy_px=BOX))
        self.pin = store(root/"method.json", dict(schema="m4.current_focus_owner.v1",
                         registration=self.reg, source_sha256=s["source"]["sha256"]))
        self.menu = menu_for("fresh", sha256(self.image).hexdigest(), BOX, policy=GRID_POLICY)

    def registered_preview(self, pin, region):
        return self.source, self.image

    def assisted(self, callback):
        self.callback = callback
        return self

    def receiver_point(self, station):
        i,w,d,uv,z = self.surface.dual_hit(station["pixel"])
        face = self.surface.faces[i]
        return dict(pixel=station["pixel"], triangle=int(i),
                    polygon=int(self.surface.mesh["polygons"][i]), material_slot=0,
                    ordered_vertices=face.tolist(), loop_indices=self.surface.mesh["triangle_loops"][i].tolist(),
                    world_m=(w @ self.surface.world[face]).tolist(), barycentric=w.tolist(),
                    front=dict(pixel=station["pixel"],triangle=int(i),depth_m=float(d),
                               barycentric=w.tolist(),native_hit_error_mm=0.),
                    oblique=dict(pixel=uv.tolist(),triangle=int(i),depth_m=float(z),
                                 barycentric=w.tolist(),native_hit_error_mm=0.))

    def review(self, *, binding_pin, workspace, host_port, region_xyxy_px, session_id, include_profile):
        self.calls += 1
        reply = self.callback(self.menu, self.image)
        if self.fault == "twice":
            self.callback(self.menu, self.image)
        pick = selection(self.menu, reply)
        folder = workspace/"m4_actual"
        folder.mkdir()
        common = dict(read_only=True, geometry_edit_authorized=False, writes=0)
        obs = dict(common, schema="m4.current_surface_focus.v1", current=self.source, execution_authority=False,
                   request=dict(region_xyxy_px=region_xyxy_px), registration=self.reg)
        if pick["choice"] == "skip" or self.fault == "no_front":
            decline = pick["choice"] == "skip"
            obs.update(status="unknown", reason="agent_declined" if decline else "no_eligible_front", point=None,
                       work=dict(front_probes=0 if decline else 5, checked_profiles=0, policy=GRID_POLICY))
            binding = None
        else:
            obs.update(**self.obs, purpose="reinspect_current_only")
            binding = deepcopy(self.binding)
        obs["work"]["selection"] = deepcopy(pick)
        if self.fault == "wrong_pick":
            obs["work"]["selection"]["choice"] = "D1"
        if self.fault == "source":
            binding["source_sha256"] = "0"*64
        if self.fault == "write":
            obs["writes"] = 1
        if self.fault == "epoch":
            binding["identity"]["document_epoch"] = None
        o = store(folder/"OBSERVATION.json", obs)
        live = dict(common, selection=region_xyxy_px, host_port=host_port, selection_receipt=pick,
                    registered_photo=self.source["views"]["front"]["file"], binding=binding,
                    tool_calls=2, new_render=False, evidence_sha256=o["sha256"] if binding else None,
                    binding_sha256=digest(binding) if binding else None,
                    source=dict(self.source["source"], path=str(workspace/"input.blend")))
        l = store(folder/"LIVE.json", live)
        links = dict(status=obs["status"], observation=o, live=l)
        seal = store(folder/"SEAL.json", dict(common, **links, method=binding_pin, registration=self.reg,
                                               schema="m4.current_surface_focus.seal.v1"))
        store(folder/"OWNER_STDOUT.json", dict(links,seal=seal))
        result = dict(common, historical_correspondence="unknown", repair_direction="unknown")
        if binding and self.fault != "no_point":
            points = [self.receiver_point(p) for p in obs["profile"]["stations"]]
            result.update(status="confirmed_current_point", point=points[2], binding_sha256=digest(binding))
            if include_profile:
                result["profile"] = dict(image_axis="x", status="five_current_points", stations=[
                    dict(point=p, origin="primary" if i==2 else "front_station") for i,p in enumerate(points)])
        else:
            result.update(status="unknown", point=None, reason="fixture reason must stay private")
        store(workspace/"PROFILE.json", result)
        if self.before_return:
            self.before_return()
        return result


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work = self.root/"live"
        self.work.mkdir()
        self.host = Fixture(self.root)
        self.target = dict(binding_pin=self.host.pin, region_xyxy_px=BOX[:], intent="review the area")
        self.token = [object()]
        self.opts = dict(workspace=self.work,host_port=9411,session_id="same",
                         generation=lambda:self.token[0])

    def ready(self, label="C3"):
        return pr.prepare_review(owner_session=self.host, **self.target,
                                 ask=lambda q:q.answer({"choice":label}), format="mcp")

    def open(self, prepared=None, **opts):
        return session.open_observation(prepared or self.ready(),**{**self.opts,**self.target,**opts})

    def run_owner(self, obs, **change):
        args = obs.owner_args()
        args.pop("paired")
        owner = args.pop("owner_session")
        return owner.review(**dict(args,**change))

    def test_only_first_consumer_reads(self):
        with self.open() as obs:
            obs.owner_args()
            with self.assertRaisesRegex(Unproved,"not_ready"):
                obs.facts(check_line=True)
            self.assertFalse(list(self.work.iterdir()))
            self.assertEqual(self.host.calls, 0)
            self.run_owner(obs)
            self.assertEqual(obs.facts()["verified_stations"], 5)
            self.assertFalse((self.work/"M4_LINE.json").exists())
            with self.assertRaisesRegex(Unproved, "spent"):
                self.run_owner(obs)
            self.assertEqual(self.host.calls, 1)
        with self.assertRaisesRegex(Unproved, "expired"):
            obs.facts()

    def test_line_is_lazy_detached_and_cached(self):
        with self.open() as obs:
            result = self.run_owner(obs)
            result["point"]["pixel"][0] = 1
            with patch.object(session,"verify_trace",wraps=session.verify_trace) as calls:
                a = obs.facts(check_line=True)
                a["focus"]["choice"] = "skip"
                a["line"]["status"] = "visible"
                Path(self.host.source["native"]["path"]).write_bytes(b"changed since first read")
                b = obs.facts(check_line=True)
                self.assertEqual(calls.call_count, 1)
            self.assertEqual(b["line"]["status"],"occluded")
            self.assertEqual(b["focus"]["choice"],"C3")
            self.assertNotIn("line", obs.facts())
            record = json.loads((self.work/"M4_LINE.json").read_bytes())
            self.assertEqual(record["observed_sha256"],sha256((self.work/"M4_OBSERVED.json").read_bytes()).hexdigest())

    def test_request_bound_skip(self):
        with self.open(self.ready("skip")) as obs:
            self.run_owner(obs)
            facts = obs.facts(check_line=True)
            self.assertIsNone(facts["line"])
            self.assertEqual(facts["focus"]["outcome"],"choice_skipped")
            self.assertFalse((self.work/"M4_LINE.json").exists())

    def test_no_front_stays_distinct(self):
        self.host.fault = "no_front"
        with self.open() as obs:
            self.run_owner(obs)
            facts = obs.facts(check_line=True)
            self.assertIsNone(facts["line"])
            self.assertEqual(facts["focus"]["outcome"],"no_eligible_front")

    def test_receiver_missing_stays_distinct(self):
        self.host.fault = "no_point"
        with self.open() as obs:
            self.run_owner(obs)
            facts = obs.facts(check_line=True)
            self.assertEqual(facts["verified_stations"],0)
            self.assertIsNone(facts["line"])
            self.assertEqual(facts["focus"]["outcome"],"recheck_unconfirmed")

    def test_single_station_does_not_become_five(self):
        with self.open(include_profile=False) as obs:
            self.run_owner(obs)
            self.assertEqual(obs.facts(check_line=True)["verified_stations"],1)

    def test_model_gets_detached_text_only(self):
        with self.open() as obs:
            self.run_owner(obs)
            reply = obs.model_input(check_line=True)
            self.assertEqual(reply.image_pixels,0)
            self.assertEqual(len(reply.content),1)
            public = json.loads(reply.content[0]["text"])
            self.assertEqual(public,obs.facts(check_line=True))
            for term in ("sha256", "epoch", "pixel", "port", "file", "path", "permission", "ticket"):
                self.assertNotIn(term,str(public))
            with self.assertRaisesRegex(Unproved, "too_large"):
                obs.model_input(max_bytes=1)
            self.assertEqual(self.host.calls,1)

    def test_rotation_permanent(self):
        obs = self.open()
        self.run_owner(obs)
        first, self.token[0] = self.token[0], object()
        with self.assertRaisesRegex(Unproved,"expired"):
            obs.model_input()
        self.token[0] = first
        with self.assertRaisesRegex(Unproved,"expired"):
            obs.facts(check_line=True)

    def test_changed_region_cancels_cached_facts(self):
        obs = self.open()
        self.run_owner(obs)
        obs.facts(check_line=True)
        self.target["region_xyxy_px"][2] += 1
        with self.assertRaisesRegex(Unproved, "different_prepared_target"):
            obs.model_input()
        self.target["region_xyxy_px"][2] -= 1
        with self.assertRaisesRegex(Unproved, "expired"):
            obs.facts()

    def test_unconfirmed_reason_preserved(self):
        obs = self.open()
        self.run_owner(obs)
        with patch.object(session, "verify_trace", return_value=dict(
                    status="unknown", intervals=["visible"]*3+["unknown"],
                    reasons=["visible"]*3+["profile_complexity"])):
            facts = obs.facts(check_line=True)
        self.assertEqual(facts["line"]["unconfirmed"],[dict(gap=3,reason="profile_complexity")])
        self.assertEqual(self.host.calls,1)

    def test_rotation_during_call(self):
        obs = self.open()
        self.host.before_return = lambda:self.token.clear()
        with self.assertRaisesRegex(Unproved, "generation_unavailable"):
            self.run_owner(obs)
        self.assertFalse((self.work/"M4_OBSERVED.json").exists())
        with self.assertRaisesRegex(Unproved,"expired"):
            obs.facts()

    def test_unavailable_native_is_not_new_measurement(self):
        obs = self.open()
        self.run_owner(obs)
        Path(self.host.source["native"]["path"]).write_bytes(b"new")
        with self.assertRaises(Unproved):
            obs.facts(check_line=True)
        self.assertEqual(self.host.calls,1)
        with self.assertRaisesRegex(Unproved,"expired"):
            obs.facts()

    def test_no_replay_even_after_failure(self):
        prepared = self.ready()
        obs = self.open(prepared)
        with self.assertRaisesRegex(Unproved,"different_observation_request"):
            self.run_owner(obs,host_port=9412)
        with self.assertRaisesRegex(Unproved,"expired"):
            self.run_owner(obs)
        with self.assertRaisesRegex(Unproved,"spent"):
            self.open(prepared)
        self.assertEqual(self.host.calls,0)

    def test_time_limit_through_dispatch(self):
        prepared = self.ready()
        obs = self.open(prepared)
        with patch.object(pr.time, "monotonic",return_value=prepared._start+901):
            with self.assertRaisesRegex(Unproved,"prepared_intent_expired"):
                self.run_owner(obs)
        self.assertEqual(self.host.calls,0)

    def test_only_one_dispatch_race(self):
        obs = self.open()
        def use(_):
            try:
                self.run_owner(obs)
                return True
            except Unproved:
                return False
        with ThreadPoolExecutor(5) as executor:
            self.assertEqual(sum(executor.map(use, range(10))),1)
        self.assertEqual(self.host.calls,1)

    def test_old_workspace(self):
        (self.work/"M4_OBSERVED.json").write_text("{}")
        with self.assertRaisesRegex(Unproved, "fresh_workspace"):
            self.run_owner(self.open())
        self.assertEqual(self.host.calls,0)

    def test_process_only(self):
        obs = self.open()
        with self.assertRaises(TypeError):
            pickle.dumps(obs)
        with patch.object(session.os, "getpid",return_value=-8):
            with self.assertRaisesRegex(Unproved, "different_owner_process"):
                obs.owner_args()

    def test_nonopaque_epoch(self):
        with self.assertRaisesRegex(Unproved, "opaque_generation"):
            self.open(generation=lambda:"epoch1")

    def test_issued_args_do_not_modify_bound_request(self):
        obs = self.open()
        args = obs.owner_args()
        args["region_xyxy_px"][0] += 1
        args["binding_pin"].clear()
        self.run_owner(obs)
        self.assertEqual(obs.facts()["verified_stations"],5)

    def test_interchanged_frame_or_identity(self):
        for key, value in [("session_id","other"),("include_profile",1),("region_xyxy_px",[35,57,165,162]),
                           ("workspace",self.root),("binding_pin",{"sha256":"0"*64})]:
            with self.subTest(key=key),self.assertRaisesRegex(Unproved,"different_observation_request"):
                self.run_owner(self.open(), **{key:value})
        self.assertEqual(self.host.calls,0)

    def test_source_mutation_before_dispatch(self):
        obs = self.open()
        self.target["region_xyxy_px"][0] += 1
        with self.assertRaisesRegex(Unproved, "different_prepared_target"):
            self.run_owner(obs)
        self.assertEqual(self.host.calls,0)

    def test_faults_do_not_issue_observations(self):
        for name in ("wrong_pick","twice","source","epoch","write"):
            with self.subTest(fault=name):
                work = self.work/name
                work.mkdir()
                self.host.fault = name
                obs = self.open(workspace=work)
                with self.assertRaises(Unproved):
                    self.run_owner(obs)
                self.assertFalse((work/"M4_OBSERVED.json").exists())
                with self.assertRaisesRegex(Unproved,"expired"):
                    obs.facts()


if __name__ == "__main__":
    unittest.main()
