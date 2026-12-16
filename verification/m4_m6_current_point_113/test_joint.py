"""Portable negative controls for the owner example. No Blender, service or images on disk."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from verification.m6_plugin_current_point_113 import test_handoff as fixture
from verification.m4_m6_current_point_113 import joint


def write(path, obj):
    raw = obj if isinstance(obj, bytes) else fixture.encode(obj)
    path.write_bytes(raw)
    return dict(path=str(path), bytes=len(raw), sha256=fixture.digest(raw))


class Joint(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        owner = self.home / "owner"
        owner.mkdir()
        self.out = self.home / "observation"
        self.source = self.home / "working.blend"
        self.f = fixture.Handoff()
        self.f.setUp()
        self.obs, self.live = self.f.obs, self.f.live
        current = self.obs["current"]
        current["source"] = write(self.home / "registered.blend", b"fixture")
        self.f.fields["source_sha256"] = current["source"]["sha256"]
        photo = current["views"]["front"]["file"]
        photo.update(bytes=len(self.f.image))
        self.live.update(source=write(self.source, b"fixture"), new_render=False, tool_calls=2,
                         request_mode="in_process_live_spatial_mcp")
        self.live["binding"].update(mesh_instance=20, source_sha256=current["source"]["sha256"],
                                    source_bytes=current["source"]["bytes"])
        self.live["binding"]["identity"]["object_instances"] = {"fixture": "18"}
        binding = self.live["binding_sha256"] = fixture.digest(fixture.encode(self.live["binding"]))
        self.f.fields["binding_sha256"] = binding
        self.obs["registration"] = write(owner / "CURRENT.json", dict(current=current))
        self.pin = write(owner / "BINDING.json", dict(schema="m4.current_focus_owner.v1",
                         reader=write(owner / "reader.py", b"# synthetic"),
                         registration=self.obs["registration"], source_sha256=current["source"]["sha256"]))
        self.args = dict(binding_pin=self.pin, current_file=self.source, host_port=self.live["host_port"],
                         session_id="owner", call_tool=self.f.service, out=self.out,
                         region_xyxy_px=self.f.region)
        self.mutate = lambda pins: None

    def reader(self, cmd, **kw):
        self.assertEqual(cmd[1], "-IB")
        self.assertTrue(kw["capture_output"])
        self.assertEqual(cmd[cmd.index("--binding-sha256")+1], self.pin["sha256"])
        self.assertEqual(json.loads(kw["input"]), {"region_xyxy_px": self.f.region})
        self.out.mkdir()
        observation = write(self.out / "OBSERVATION.json", self.obs)
        read = dict(fixture.READ, execution_authority=False, new_render=False,
                    result_kind="current_surface_focus", photo_ref="unused-by-receiver")
        note = dict(read, status=self.obs["status"], point=self.obs["point"],
                    region_xyxy_px=self.f.region)
        if self.obs["point"] is None:
            note["reason"] = self.obs["reason"]
            self.live.update(binding=None, binding_sha256=None, evidence_sha256=None)
        else:
            note.update(evidence_sha256=observation["sha256"], evidence_ref="owner-only")
            self.live.update(evidence_sha256=observation["sha256"])
        self.live["rpc"] = []
        for i in (1, 2):
            query = dict(mode="current_surface_focus")
            if i == 2:
                query.update(photo_ref=read["photo_ref"], region_xyxy_px=self.f.region)
            tx = dict(jsonrpc="2.0", id=i, method="tools/call", params=dict(name="human_eye_scene_observe",
                      arguments=dict(query=query, include_image=i == 1)))
            body = note if i == 2 else dict(read, image_sha256=self.f.fields["image_sha256"])
            images = [] if i == 2 else [self.live["registered_photo"]]
            self.live["rpc"].append(write(self.out / ("RPC_%02d.json" % i),
                                    dict(tx=tx, isError=False, text=json.dumps(body), images=images)))
        live = write(self.out / "LIVE.json", self.live)
        pins = dict(fixture.READ, observation=observation, live=live, status=self.obs["status"])
        pins["seal"] = write(self.out / "SEAL.json", dict(pins, method=self.pin,
                             registration=self.obs["registration"], schema="m4.current_surface_focus.seal.v1"))
        self.mutate(pins)
        return subprocess.CompletedProcess(cmd, 0, fixture.encode(pins))

    def run_owner(self, **overrides):
        with patch.object(joint, "_check_site"), patch.object(joint.subprocess, "run", self.reader):
            return joint.review_current(**dict(self.args, **overrides))

    def test_only_box_sent_to_owner_and_full_five_rechecked(self):
        value = self.run_owner(include_profile=True)
        self.assertEqual(value["status"], "confirmed_current_point")
        self.assertEqual(len(self.f.calls), 10)
        self.assertEqual(self.f.calls[1]["pixel"], [8.25, 8.0])
        self.assertNotIn("owner-only", str(self.f.calls))
        self.assertTrue((self.out/"OWNER_STDOUT.json").is_file())
        with self.assertRaisesRegex(ValueError, "fresh_output"):
            self.run_owner()
        self.assertEqual(len(self.f.calls), 10)

    def test_unknown_is_terminal(self):
        self.obs.update(point=None, status="unknown", reason="no_supported_profile")
        self.assertEqual(self.run_owner()["reason"], "no_current_primary")
        self.assertFalse(self.f.calls)

    def test_invalid_box_and_nonprivate_copy_abort_before_read(self):
        for kwargs in (dict(region_xyxy_px=[True, 2, 14, 14]), dict(host_port=True),
                       dict(region_xyxy_px=[1, 1, 17, 4]), dict(include_profile=1),
                       dict(current_file=self.obs["current"]["source"]["path"])):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.run_owner(**kwargs)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.f.calls)

    def test_changed_source(self):
        self.source.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "pin_changed"):
            self.run_owner()
        self.assertFalse(self.f.calls)

    def test_cross_port(self):
        with self.assertRaisesRegex(ValueError, "wrong_context"):
            self.run_owner(host_port=17002)
        self.assertFalse(self.f.calls)

    def test_another_file_with_identical_bytes(self):
        def switch(pins):
            old = pins["seal"]
            pins["seal"] = write(self.home / "SEAL.json", Path(old["path"]).read_bytes())
        self.mutate = switch
        with self.assertRaisesRegex(ValueError, "wrong_pin_path"):
            self.run_owner()
        self.assertFalse(self.f.calls)

    def test_live_truncated_after_seal(self):
        self.mutate = lambda pins: (self.out / "LIVE.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "pin_changed"):
            self.run_owner()
        self.assertFalse(self.f.calls)

    def test_foreign_binding_even_when_digest_matches_record(self):
        self.live["binding"]["source_sha256"] = "0"*64
        self.live["binding_sha256"] = fixture.digest(fixture.encode(self.live["binding"]))
        with self.assertRaisesRegex(ValueError, "unbound_observation"):
            self.run_owner()
        self.assertFalse(self.f.calls)

    def test_mixed_stdout(self):
        self.mutate = lambda pins: pins.update(observation=pins["live"])
        with self.assertRaisesRegex(ValueError, "wrong_seal"):
            self.run_owner()
        self.assertFalse(self.f.calls)

    def test_duplicate_field_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate_key"):
            joint._decode(b'{"status":"observed","status":"unknown"}')

    def test_reopened_service_never_receives_the_old_coordinate(self):
        self.f.fields.update(binding_sha256="0"*64)
        self.assertEqual(self.run_owner()["reason"], "different_live_document")
        self.assertEqual(len(self.f.calls), 1)
        self.assertNotIn("pixel", self.f.calls[0])
