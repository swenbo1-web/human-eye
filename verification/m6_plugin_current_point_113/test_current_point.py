"""Current-only registration, pixel geometry and capability controls.

No Blender, external model, network, or saved evidence is required.
"""

from contextlib import nullcontext
from copy import deepcopy
from hashlib import sha256
from math import cos, sin
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys
import unittest
import zlib

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.blender_mcp_host import BlenderMCPHost
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
from human_eye_plugin.local_refine import LocalRefinement
from human_eye_plugin.local_refine_current_point import OP, CurrentPoint, in_region
from human_eye_plugin.local_refine_current_point_native import Unknown, _ray


def png(level=40):
    def chunk(name, data):
        return pack(">I", len(data)) + name + data + pack(">I", zlib.crc32(name + data))

    ihdr = chunk(b"IHDR", pack(">IIBBBBB", 16, 16, 8, 0, 0, 0, 0))
    pixels = chunk(b"IDAT", zlib.compress((b"\x00" + bytes([level]) * 16) * 16))
    return b"\x89PNG\r\n\x1a\n" + ihdr + pixels + chunk(b"IEND", b"")


def camera(angle=0):
    c, s = cos(angle), sin(angle)
    return dict(world_camera=[[c, 0, s, s], [0, 1, 0, 0], [-s, 0, c, c], [0, 0, 0, 1]],
                scale=2, full_resolution=[16, 16])


class Rays(unittest.TestCase):
    def setUp(self):
        self.mesh = np.array([[-1., -1., 0.], [1., -1., 0.], [0., 1., 0.]])
        self.faces = np.array([[0, 1, 2]])

    def hit(self, pixel=(8, 8), *, angle=0, target=None, clip=(.01, 10), view=None):
        return _ray(self.mesh, self.faces, view or camera(angle), clip, 1,
                    pixel=list(pixel), target=target)

    def test_fractional_pixel_and_oblique_reprojection(self):
        _, _, point, front = self.hit([8.25, 8.125])
        np.testing.assert_allclose(point, [.03125, -.015625, 0], atol=1e-14)
        _, _, side_point, side = self.hit(target=point, angle=np.pi / 4)
        np.testing.assert_allclose(point, side_point, atol=1e-14)
        np.testing.assert_allclose(front["barycentric"], side["barycentric"], atol=1e-14)
        self.assertNotEqual(front["pixel"], side["pixel"])
        nearby = self.hit([8.25, 8.375])[3]
        self.assertEqual(front["triangle"], nearby["triangle"])
        self.assertNotEqual(front["barycentric"], nearby["barycentric"])

    def test_shared_boundary_or_vertex_is_not_a_unique_surface(self):
        self.mesh = np.array([[-1., -1., 0.], [1., -1., 0.], [1., 1., 0.], [-1., 1., 0.]])
        self.faces = np.array([[0, 1, 2], [2, 3, 0]])
        for p in ([8, 8], [0, 0]):
            with self.subTest(pixel=p), self.assertRaisesRegex(Unknown, "ambiguous_first_surface"):
                self.hit(p)

    def test_depth_resolution_and_true_occlusion(self):
        self.mesh = np.vstack([self.mesh, self.mesh])
        self.faces = np.array([[0, 1, 2], [3, 4, 5]])
        for z in (0., .000004):
            self.mesh[3:, 2] = z
            with self.assertRaisesRegex(Unknown, "ambiguous_first_surface"):
                self.hit()
        self.mesh[3:, 2] = .004
        self.assertEqual(self.hit()[3]["triangle"], 1)
        self.assertEqual(self.hit(clip=(.998, 2))[3]["triangle"], 0)

    def test_back_face_and_tangent(self):
        self.faces = np.array([[2, 1, 0]])
        with self.assertRaisesRegex(Unknown, "back_facing"):
            self.hit()
        self.mesh[:, 2] = [10, -10, 0]
        self.faces = np.array([[0, 1, 2]])
        with self.assertRaisesRegex(Unknown, "grazing"):
            self.hit()

    def test_outside_camera_and_unresolved_geometry(self):
        for pixel in ([-.01, 8], [8, 16], [15, 1]):
            with self.subTest(pixel=pixel), self.assertRaises(Unknown):
                self.hit(pixel)
        self.mesh[:, 0] = 0
        with self.assertRaisesRegex(Unknown, "unresolved_projected_edge"):
            self.hit()

    def test_nonrigid_camera_is_rejected(self):
        view = camera()
        view["world_camera"][0][0] = 1.1
        with self.assertRaisesRegex(Unknown, "not_rigid"):
            self.hit(view=view)

    def test_half_open_region_requires_finite_numbers(self):
        region = [1, 2, 5, 6]
        for point in ([1, 2], [4.999, 5.999]):
            self.assertTrue(in_region(point, region))
        for point in ([5, 4], [1, 6], [0, 2], [True, 2], [3, float("nan")], ["3", 4], [1, 2, 3]):
            self.assertFalse(in_region(point, region))


class ReadOnlyHost:
    def __init__(self):
        self.binding = "b" * 64
        self.calls = []

    def enable_local_refine(self, **settings):
        self.settings = settings

    def transaction(self):
        return nullcontext()

    def local_refine(self, spec):
        self.calls.append(spec)
        status = "photo_ready" if spec["pixel"] is None else "observed"
        return dict(status=status, pixel=spec["pixel"], binding_sha256=self.binding)


class Registration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.output = self.base / "out"
        self.output.mkdir()
        self.host = ReadOnlyHost()
        self.service = SimpleNamespace(host=self.host, production_mode=True, request_budget_s=5.,
                                       config_path=self.base / "owner.json",
                                       _read_source_identity=lambda: (None, None),
                                       _check_request_budget=lambda stage: None)
        src = self.base / "fixture.blend"
        src.write_bytes(b"fixture for configuration checks only")
        self.config = dict(object_name="Test", frame=[1, 0.], geometry_sha256="0" * 64,
                           appearance_sha256="1" * 64, units_m=1., skin_material_slots=[0],
                           region_xyxy_px=[2, 2, 14, 14], views={})
        for role, angle in (("front", 0.), ("oblique", .5)):
            p = self.base / (role + ".png")
            body = png(40 if role == "front" else 41)
            p.write_bytes(body)
            file = dict(path=str(p), bytes=len(body), sha256=sha256(body).hexdigest())
            self.config["views"][role] = dict(camera(angle), file=file)
        self.settings = dict(workspace=str(self.base), input_blend=str(src), output_root=str(self.output),
                             input_sha256=sha256(src.read_bytes()).hexdigest(), registration={},
                             session_id="read-test", current_reference=self.config)
        self.editor = LocalRefinement(self.service, self.settings)
        self.editor._deadline = lambda: 100
        self.service.local_refinement = self.editor
        self.args = dict(op=OP, session_id="read-test")

    def call(self, **extra):
        return self.editor.execute({**self.args, **extra}, "other")

    def test_no_combined_edit_profile(self):
        self.assertEqual(self.host.settings, {"current_reference": True})
        for extra in ({"registration": {"trial": True}}, {"trial_limits": {}}, {"guided_reference": {}}):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "dedicated_read_only"):
                LocalRefinement(self.service, {**self.settings, **extra})

    def test_owner_rejects_changed_pin_duplicate_camera_and_bad_frame(self):
        for change in ("wrong_bytes", "duplicate_pose", "wrong_frame", "unbounded_region", "output"):
            cfg = deepcopy(self.config)
            a, b = cfg["views"]["front"], cfg["views"]["oblique"]
            if change == "wrong_bytes":
                a["file"]["sha256"] = "2" * 64
            if change == "duplicate_pose":
                a["world_camera"] = b["world_camera"]
            if change == "wrong_frame":
                cfg["frame"] = [1, 1.]
            if change == "unbounded_region":
                cfg["region_xyxy_px"][2] = 17
            if change == "output":
                path = self.output / "dest.png"
                path.write_bytes(png())
                a["file"]["path"] = str(path)
            with self.subTest(change=change), self.assertRaises(ValueError):
                CurrentPoint(cfg, self.base, self.output)

    def test_same_session_exact_pixel_and_renewal(self):
        first = self.call()
        body, images = self.editor.image_content(first, self.args)
        self.assertEqual(len(images), 1)
        self.assertNotIn("_original", body)
        ref = body["photo_ref"]
        spot = self.call(photo_ref=ref, pixel=[7.5, 8.125])
        self.assertEqual(spot["pixel"], [7.5, 8.125])
        self.assertEqual(spot["writes"], 0)
        self.assertFalse(spot["geometry_edit_authorized"])
        self.assertEqual(spot["repair_direction"], "unknown")
        self.assertNotEqual(ref, self.call()["photo_ref"])
        with self.assertRaisesRegex(ValueError, "expired"):
            self.call(photo_ref=ref, pixel=[7.5, 8.125])

    def test_document_change_expires_ticket_permanently(self):
        args = dict(photo_ref=self.call()["photo_ref"], pixel=[8, 8])
        self.host.binding = "c" * 64
        self.assertEqual(self.call(**args)["reason"], "current_point_photo_expired")
        self.host.binding = "b" * 64
        with self.assertRaisesRegex(ValueError, "expired"):
            self.call(**args)

    def test_both_registered_photos_checked_before_reuse(self):
        for role in ("front", "oblique"):
            pin = Path(self.config["views"][role]["file"]["path"])
            ref = self.call()["photo_ref"]
            data = pin.read_bytes()
            pin.write_bytes(png(100))
            with self.assertRaisesRegex(ValueError, "photo_changed"):
                self.call(photo_ref=ref, pixel=[8, 8])
            pin.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "expired"):
                self.call(photo_ref=ref, pixel=[8, 8])

    def test_no_override_or_session_fallback_reaches_host(self):
        ref = self.call()["photo_ref"]
        for extra in (dict(pixel=[8, 8]), dict(photo_ref=ref), dict(path="input.png"), dict(op="preview"),
                      dict(session_id="stranger"), dict(pixel=[14, 7], photo_ref=ref),
                      dict(photo_ref="other", pixel=[8, 8]), dict(geometry_edit_authorized=True)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.call(**extra)
        self.assertEqual(len(self.host.calls), 1)

    def test_dedicated_tool_list_does_not_change_default(self):
        server = LiveSpatialMCPServer(self.service)
        default = LiveSpatialMCPServer(SimpleNamespace(local_refinement=None))

        def catalog(s):
            message = dict(jsonrpc="2.0", id=1, method="tools/list", params={})
            return {x["name"]: x["inputSchema"] for x in s.handle_jsonrpc_message(message)["result"]["tools"]}

        original = catalog(default)
        self.assertIn("human_eye_transform", original)
        tools = catalog(server)
        self.assertNotIn("human_eye_transform", tools)
        self.assertEqual(tools["human_eye_clearance_segment"]["properties"]["execute"]["const"], False)
        self.assertEqual(set(tools["human_eye_local_refine"]["properties"]),
                         {"op", "session_id", "photo_ref", "pixel"})
        for name, request in (("human_eye_transform", {}), ("human_eye_clearance_segment", {"execute": True}),
                              ("human_eye_clearance_segment", {"execute": 1})):
            with self.assertRaisesRegex(ValueError, "current_point_read_only_session"):
                server._dispatch_tool(name, request)
        self.assertEqual(original, catalog(default))

    def test_native_host_guard_precedes_any_transport(self):
        host = BlenderMCPHost.__new__(BlenderMCPHost)
        host._current_point_only = True
        host._local_refine_bundle = ()
        with self.assertRaisesRegex(ValueError, "read_only"):
            host.local_refine({"op": "preview"})
        with self.assertRaisesRegex(ValueError, "read_only"):
            host.apply_transform({}, 0)


if __name__ == "__main__":
    unittest.main()
