"""Exercise the real v1 resolver and the opt-in MCP session on small portable fixtures."""
import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from human_eye_plugin.live_service import LiveSpatialService
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer, run_stdio_mcp_server
from human_eye_plugin.registered_strip import ReferenceIntent, Unproved
from human_eye_plugin.registered_strip_live import RegisteredStripSession
from verification.test_reference_strip import specimen


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record(path, content):
    raw = content if type(content) is bytes else json.dumps(content).encode("ascii")
    path.write_bytes(raw)
    return dict(path=str(path), bytes=len(raw), sha256=sha(raw))


def array_info(value):
    return dict(shape=list(value.shape), dtype=value.dtype.str, sha256=sha(value.tobytes()))


def fixture(root):
    meshes, sources, _, request = specimen()
    meshes["historical"]["world"][:, 2] -= .0002
    captures, files, src = {}, {}, {}
    active = {}
    for side, mesh in meshes.items():
        path = root / (side + ".blend")
        source = record(path, side.encode("ascii"))
        archive = io.BytesIO()
        np.savez(archive, **mesh)
        native = record(root / (side + ".npz"), archive.getvalue())
        views = copy.deepcopy(sources[side]["views"])
        cams = []
        pictures = {}
        for name, view in views.items():
            buffer = io.BytesIO()
            Image.new("RGB", (200, 200), (1, 2, 3)).save(buffer, "PNG")
            png = pictures[name] = record(root / (side + name + ".png"), buffer.getvalue())
            view.update(file=png, image_ref="reference-image:" + png["sha256"],
                        crop=None, coordinates="top-left continuous pixel coordinates; x right, y down")
            cams.append(dict(name=name, world_camera=view["world_camera"], scale=view["scale"],
                             sensor_fit="AUTO", projection="ORTHO", shift=[0,0],
                             clip=[.01,.4], dof=False))
        common = dict(source=source, native=native, frame=[1,0], units_m=1,
                      object_name="surface", rendered_meshes=["surface"])
        src[side] = dict(common, views=views, geometry_sha256="a"*64,
                         appearance_sha256="b"*64, skin_material_slots=[0])
        files[side] = dict(source=source, native=native, views=pictures)
        arr = {key:array_info(value) for key,value in mesh.items()}
        cap = dict(common, schema="m4.reference_capture.v1", cameras=cams, edges="fixture",
                   matches=dict.fromkeys(arr, True), arrays=arr, scene="Scene", active_layer="Layer",
                   active_meshes=["surface"], engine="BLENDER_WORKBENCH", resolution=[200,200],
                   aspect=[1,1], view_layers=["Layer"], materials=[dict(rgba=[1,1,1,1], cull=False)],
                   object_matrix=np.eye(4).tolist(), pid=7, binary="fixture", percentage=100,
                   original_changed=False, writes=0, geometry_edit_authorized=False)
        cap.update(dict.fromkeys(("unexpected","excluded","instances","modifiers","animated",
                                 "override","cropped","xray","backface","sequencer","compositor",
                                 "film_transparent"), False))
        captures[side] = record(root / (side + ".json"), cap)
        if side == "current":
            active = dict(cap, schema="m4.live_registration.v1", active_camera="front",
                source_bytes=source["bytes"], source_sha256=source["sha256"], mesh_instance=8,
                identity=dict(schema_version="1.0", document_epoch="3"*64,
                              capture_scope="complete_scene_meshes", object_instances={"surface":"12"}),
                display="c"*64, execution_authority=False, read_only=True)
    pair = record(root / "pair.json", dict(cases=dict(registered=dict(sources=src))))
    info = record(root / "input.json", dict(case="fixture", sources=src, files=files, pair=pair))
    log = record(root / "closing.txt", b"Blender quit")
    closed = record(root / "closed.json", dict(pid=7,binary="fixture",returncode=0,log=log))
    reg = record(root / "registry.json", dict(schema="m4.reference_registration.v1",
                 case="fixture", capture=captures, input=info, closed=closed))
    return active, dict(registration=reg, pair_sha256=pair["sha256"],
                    intent=ReferenceIntent(pair["sha256"],"surface","same_index_from_owned_copy"),
                    request=request, current_file=root / "current.blend")


class Probe:
    def __init__(self, active):
        self.active = active
        self.calls = 0
        self.switch_at = None

    def capture_registered_strip_state(self, path_sha256, deadline_ns):
        self.calls += 1
        if self.switch_at == self.calls:
            self.active["identity"]["document_epoch"] = "0" * 64
        return copy.deepcopy(self.active)


def photo():
    return dict(include_image=True, query=dict(mode="reference_strip"))


def select(token, x=100, y=100):
    return dict(include_image=False,
                query=dict(mode="reference_strip", photo_ref=token, origin_xy_px=[x,y]))


def rpc(args):
    return dict(jsonrpc="2.0", id=1, method="tools/call",
                params=dict(name="human_eye_scene_observe", arguments=args))


class RegisteredStripMCPTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        active, self.binding = fixture(self.path)
        self.probe = Probe(active)
        config = self.path / "settings.json"
        record(config, dict(project_root=str(self.path), schema_version="1.0",
                            enabled=True,state_file="state.json",audit_file="audit.log"))
        self.service = LiveSpatialService(config, host=self.probe)
        self.channel = RegisteredStripSession(**self.binding)
        self.server = LiveSpatialMCPServer(self.service, "viewer", registered_strip=self.channel)

    def call(self, args, error=False):
        raw = self.server.handle_jsonrpc_message(rpc(args))["result"]
        self.assertEqual(raw["isError"], error, str(raw)[:300])
        blocks = raw["content"]
        result = json.loads(blocks[0]["text"])
        self.assertNotIn(str(self.path), blocks[0]["text"])
        if not error:
            self.assertEqual(result["writes"], 0)
            self.assertIs(result["geometry_edit_authorized"], False)
            self.assertIs(result["execution_authority"], False)
        if error or args.get("include_image") is False:
            self.assertEqual(len(blocks), 1)
        else:
            self.assertEqual([b["type"] for b in blocks], ["text","image"])
            self.assertEqual(base64.b64decode(blocks[1]["data"]),(self.path/"currentfront.png").read_bytes())
        return result

    def snap(self):
        return self.call(photo())["photo_ref"]

    def owner(self, receipt, xy=(100,100), who="viewer"):
        return self.channel.evidence(receipt["evidence_ref"], session_id=who, origin_xy_px=list(xy))

    def test_disabled_keeps_original_refusal_and_schema(self):
        spec = dict(jsonrpc="2.0",id=1,method="tools/list")
        plain = LiveSpatialMCPServer(self.service)
        before = plain.handle_jsonrpc_message(spec)
        self.assertNotIn("reference_strip", json.dumps(before))
        self.assertTrue(plain.handle_jsonrpc_message(rpc(photo()))["result"]["isError"])
        after = self.server.handle_jsonrpc_message(spec)
        self.assertIn("reference_strip", json.dumps(after))
        self.assertEqual([t["name"] for t in before["result"]["tools"]],
                         [t["name"] for t in after["result"]["tools"]])
        self.assertEqual(before, plain.handle_jsonrpc_message(spec))
        self.assertEqual(self.probe.calls, 0)

    def test_private_owner_digest_and_continuous_pixels(self):
        frame = self.snap()
        point = self.call(select(frame))
        full = self.owner(point)
        transfer = self.channel.handoff(point["evidence_ref"],session_id="viewer",origin_xy_px=[100,100])
        self.assertEqual(transfer["binding"], self.probe.active)
        self.assertEqual(transfer["observation"],full)
        self.assertEqual(transfer["evidence_sha256"],point["evidence_sha256"])
        self.assertNotIn("binding",point)
        digest = sha(json.dumps(full, sort_keys=True, separators=(",",":")).encode("ascii"))
        self.assertEqual(digest, point["evidence_sha256"])
        self.assertEqual(point["observed_segments"], 5)
        self.assertNotIn("pieces", point["segments"][0])
        self.assertIn("pieces", full["segments"][0])
        self.assertFalse((self.path/"state.json").exists())
        other = self.call(select(frame, y=100.25))
        self.assertNotEqual(point["evidence_ref"], other["evidence_ref"])
        self.assertEqual(point["anchor"]["triangle_index"], other["anchor"]["triangle_index"])
        self.assertNotEqual(point["anchor"]["barycentric"], other["anchor"]["barycentric"])
        with self.assertRaises(Unproved):
            self.owner(point)
        with self.assertRaises(Unproved):
            self.owner(other, who="another", xy=(100,100.25))
        with self.assertRaises(Unproved):
            self.owner(other)
        self.assertEqual(self.owner(other, xy=(100,100.25))["request"]["origin_xy_px"],[100,100.25])

    def test_no_path_contact_authority_or_policy_from_caller(self):
        frame = self.snap()
        initial = self.probe.calls
        for key in ("path", "pair", "file", "registration", "source", "direction_xy",
                    "starts_mm", "geometry_edit_authorized", "deadline_ns", "session_id"):
            args = select(frame)
            args["query"][key] = "spoof"
            self.call(args, error=True)
        for args in [dict(photo(), registration={}), dict(photo(), include_image=1),
                     dict(photo(), goal={}), dict(photo(), task_instruction="write"),
                     dict(select(frame), include_image=True), dict(photo(),session_id=" "),
                     select("strip-photo:" + "g"*32), select(frame, True), select(frame, 200),
                     select(frame, float("nan")), select(frame, -1), select(frame, y=float("inf"))]:
            self.call(args, error=True)
        self.assertEqual(self.probe.calls, initial)
        self.call(dict(select(frame), session_id="elsewhere"), error=True)
        self.assertEqual(self.call(select(frame))["status"],"complete")

    def test_session_can_never_be_rebound(self):
        for candidate in (True, self.binding, self.channel):
            with self.assertRaises(ValueError):
                LiveSpatialMCPServer(self.service,registered_strip=candidate)
        with self.assertRaises(ValueError):
            LiveSpatialMCPServer(self.service,registered_strip=self.channel,spatial_task_only=True)
        self.channel.close()
        self.call(photo(), error=True)
        with self.assertRaises(ValueError):
            LiveSpatialMCPServer(self.service,registered_strip=self.channel)

    def test_document_reopened_and_old_pixels(self):
        frame = self.snap()
        receipt = self.call(select(frame))
        self.probe.active["identity"]["document_epoch"] = "1" * 64
        self.call(select(frame), error=True)
        with self.assertRaises(Unproved):
            self.owner(receipt)
        self.probe.active["identity"]["document_epoch"] = "3" * 64
        self.call(select(frame), error=True)
        new = self.snap()
        self.assertNotEqual(new,frame)
        self.call(select(new))

    def test_unknown_never_grants_receipt(self):
        frame = self.snap()
        receipt = self.call(select(frame))
        empty = self.call(select(frame, y=0))
        self.assertEqual(empty["status"], "unknown")
        self.assertNotIn("evidence_ref",empty)
        self.assertTrue(all(s["bounds"] is None for s in empty["segments"]))
        with self.assertRaises(Unproved):
            self.owner(receipt)

    def test_document_changed_before_publication(self):
        frame = self.snap()
        receipt = self.call(select(frame))
        self.probe.switch_at = self.probe.calls + 2
        self.call(select(frame, x=99), error=True)
        with self.assertRaises(Unproved):
            self.owner(receipt)
        self.probe.active["identity"]["document_epoch"] = "3" * 64
        self.call(select(frame), error=True)

    def test_refuse_each_wrong_live_capture(self):
        good = self.probe.active
        for field, value in (
            ("object_name","wrong"), ("identity",dict(good["identity"],object_instances={})),
            ("source_sha256","1"*64), ("source_bytes",1), ("active_camera","oblique"),
            ("object_matrix",[]), ("resolution",[100,200]), ("arrays",{}), ("edges","wrong"),
            ("units_m",.001), ("active_layer","hidden"), ("display",""), ("materials",[]),
            ("frame",[2,0]), ("cameras",[]), ("scene","other"), ("execution_authority",True)
        ):
            with self.subTest(key=field):
                self.probe.active = dict(good, **{field:value})
                self.call(photo(), error=True)
        self.probe.active = good
        self.snap()

    def test_forged_pair_and_binding(self):
        with self.assertRaises(Unproved):
            RegisteredStripSession(**dict(self.binding, pair_sha256="1"*64))
        with self.assertRaises(Unproved):
            RegisteredStripSession(**dict(self.binding, registration=dict(
                self.binding["registration"],sha256="1"*64)))
        (self.path/"pair.json").write_bytes(b"{}")
        self.call(photo(), error=True)
        self.assertEqual(self.probe.calls,0)

    def test_file_tamper_blocks_owner_readback(self):
        frame = self.snap()
        point = self.call(select(frame))
        (self.path / "historicaloblique.png").write_bytes(b"not a picture")
        with self.assertRaises(Unproved):
            self.owner(point)
        self.call(select(frame), error=True)

    def test_measured_values_are_not_mutable_permits(self):
        data = self.call(select(self.snap()))
        mutated = self.owner(data)
        mutated["segments"].clear()
        mutated["geometry_edit_authorized"] = True
        second = self.owner(data)
        self.assertEqual(len(second["segments"]),5)
        self.assertIs(second["geometry_edit_authorized"],False)

    def test_disabled_configuration(self):
        frame = self.snap()
        self.service.config["enabled"] = False
        self.call(select(frame), error=True)
        self.service.config["enabled"] = True
        self.call(select(frame), error=True)

    def test_stdio_closes_private_session(self):
        bound = RegisteredStripSession(**self.binding)
        stream = io.StringIO()
        run_stdio_mcp_server(self.service,io.StringIO(json.dumps(rpc(photo()))+"\n"),
                             stream, registered_strip=bound)
        self.assertFalse(json.loads(stream.getvalue())["result"]["isError"])
        with self.assertRaises(Unproved):
            LiveSpatialMCPServer(self.service,registered_strip=bound)

if __name__ == "__main__":
    unittest.main()
