"""Synthetic M4 and M6 receipts test the current-only consumer without private assets."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from test_current_point import png
from human_eye_plugin.current_point_handoff import recheck_current_point
from human_eye_plugin.local_refine_current_point import OP


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(raw):
    return sha256(raw).hexdigest()


READ = dict(read_only=True, geometry_edit_authorized=False, writes=0)


def sample(x, producer):
    weights = [.25 - (x - 8) / 32, .25 + (x - 8) / 32, .5]
    proof = dict(barycentric=weights, triangle=10, depth_m=1.)
    if producer:
        proof.update(first_layer=True, projection_error_m=0.)
    else:
        proof.update(native_hit_error_mm=0.)
    return dict(pixel=[x, 8.], triangle=10, polygon=5, ordered_vertices=[11, 3, 4],
                loop_indices=[0, 1, 2], barycentric=weights, material_slot=0,
                world_m=[(x - 8) / 8, 0, 0], front=dict(proof, pixel=[x, 8.]),
                oblique=dict(proof, pixel=[x - .5, 8.]))


class Handoff(unittest.TestCase):
    def setUp(self):
        self.region = [2, 2, 14, 14]
        self.x = 8.25
        self.image = png()
        front = dict(file=dict(sha256=digest(self.image)), full_resolution=[16, 16])
        side = dict(file=dict(sha256=digest(png(41))))
        src = dict(sha256="a" * 64)
        current = dict(object_name="Fixture", source=src, views=dict(front=front, oblique=side),
                       geometry_sha256="c" * 64, units_m=1., frame=[1, 0.])
        coords = [dict(pixel=[self.x + i, 8.], triangle=10, depth_m=1.) for i in range(-2, 3)]
        self.obs = dict(READ, schema="m4.current_surface_focus.v1", execution_authority=False,
                        request=dict(region_xyxy_px=self.region), current=current, status="observed",
                        purpose="reinspect_current_only", point=dict(sample(self.x, True), role="primary"),
                        profile=dict(stations=coords, image_axis="x"))
        binding = dict(schema="m4.live_registration.v1", read_only=True, execution_authority=False,
                       identity=dict(document_epoch="generation-a"), object_name=current["object_name"])
        self.live = dict(READ, binding=binding, binding_sha256=digest(encode(binding)), host_port=17001,
                         selection=self.region, source=src, registered_photo=front["file"])
        self.fields = dict(READ, binding_sha256=self.live["binding_sha256"], source_sha256=src["sha256"],
                           geometry_sha256=current["geometry_sha256"], image_sha256=front["file"]["sha256"],
                           oblique_sha256=side["file"]["sha256"], full_resolution=front["full_resolution"],
                           region_xyxy_px=self.region, frame=current["frame"], units_m=1.)
        self.calls = []
        self.fault = lambda data: None

    def service(self, name, args):
        self.assertEqual(name, "human_eye_local_refine")
        self.calls.append(deepcopy(args))
        content = []
        if "pixel" in args:
            self.assertEqual(args["photo_ref"], self.last)
            data = dict(self.fields, status="observed", **sample(args["pixel"][0], False))
        else:
            self.assertEqual(args, {"op": OP, "session_id": "owner"})
            self.last = "m6-current:" + format(len(self.calls), "032x")
            data = dict(self.fields, status="photo_ready", photo_ref=self.last)
            content.append(dict(type="image", mimeType="image/png", data=b64encode(self.image).decode("ascii")))
        self.fault(data)
        content.insert(0, dict(type="text", text=encode(data).decode("ascii")))
        return dict(isError=False, content=content)

    def receive(self, **overrides):
        obs = encode(self.obs)
        data = encode(dict(self.live, evidence_sha256=digest(obs)))
        args = dict(observation_sha256=digest(obs), live_sha256=digest(data), host_port=17001,
                    region_xyxy_px=self.region, session_id="owner", call_tool=self.service)
        result = recheck_current_point(obs, data, **{**args, **overrides})
        self.assertEqual(result["writes"], 0)
        self.assertFalse(result["geometry_edit_authorized"])
        self.assertEqual(result["repair_direction"], "unknown")
        self.assertEqual(result["historical_correspondence"], "unknown")
        return result

    def test_only_unmodified_current_pixel_is_forwarded(self):
        reply = self.receive()
        self.assertEqual(reply["status"], "confirmed_current_point")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[-1], dict(op=OP, session_id="owner", photo_ref=self.last, pixel=[8.25, 8.]))
        self.assertNotIn("photo_ref", reply)
        self.assertNotIn("profile", reply)

    def test_no_point_means_no_calls_even_if_support_is_present(self):
        self.obs.update(status="unknown", point=None)
        self.assertEqual(self.receive(include_profile=True)["reason"], "no_current_primary")
        self.assertFalse(self.calls)

    def test_no_call_for_foreign_context_or_wrong_digest(self):
        for change in [dict(live_sha256="d" * 64), dict(observation_sha256="f" * 64),
                       dict(region_xyxy_px=[0, 0, 16, 16]), dict(host_port=17002),
                       dict(include_profile=1)]:
            with self.subTest(change=change):
                self.assertEqual(self.receive(**change)["status"], "unknown")
        self.live["binding"]["identity"]["document_epoch"] = "generation-b"
        self.assertEqual(self.receive()["reason"], "invalid_live_binding")
        self.assertFalse(self.calls)

    def test_invalid_producer_points_do_not_start_a_measurement(self):
        for change in [dict(role="support"), dict(triangle=False), dict(ordered_vertices=[2, 2, 3]),
                       dict(barycentric=[.2, .5, .4]), dict(pixel=[14, 8]),
                       dict(oblique=dict(self.obs["point"]["oblique"], first_layer=False))]:
            with self.subTest(change=change):
                self.obs["point"] = {**sample(self.x, True), "role": "primary", **change}
                self.assertEqual(self.receive()["status"], "unknown")
        self.assertFalse(self.calls)

    def test_different_document_or_registered_image_cannot_issue_point_call(self):
        for key in ("binding_sha256", "image_sha256", "oblique_sha256", "geometry_sha256", "source_sha256"):
            with self.subTest(key=key):
                self.calls.clear()
                self.fault = lambda row: row.update({key: "e" * 64})
                self.assertEqual(self.receive()["status"], "unknown")
                self.assertEqual(len(self.calls), 1)

    def test_wrong_bytes_for_same_size_image(self):
        self.image = png(45)
        self.assertEqual(self.receive()["reason"], "wrong_current_photo")
        self.assertEqual(len(self.calls), 1)

    def test_same_triangle_different_pixel_is_not_a_match(self):
        def replace(data):
            if data["status"] == "observed":
                data.update(sample(self.x + .25, False))
        self.fault = replace
        self.assertEqual(self.receive()["reason"], "point_identity_mismatch")
        self.assertEqual(len(self.calls), 2)

    def test_reject_source_order_numerical_and_first_hit_errors(self):
        bad = [dict(ordered_vertices=[11, 4, 3]), dict(loop_indices=[2, 1, 0]), dict(material_slot=1),
               dict(world_m=[0., 0., 0.]), dict(polygon=2), dict(writes=1), dict(geometry_edit_authorized=True),
               dict(oblique=dict(sample(self.x, False)["oblique"], native_hit_error_mm=.009)),
               dict(oblique=dict(sample(self.x, False)["oblique"], pixel=[7.77, 8.])),
               dict(front=dict(sample(self.x, False)["front"], depth_m=.99999))]
        for override in bad:
            with self.subTest(override=override):
                self.fault = lambda row: row.update(override) if row["status"] == "observed" else None
                self.assertEqual(self.receive()["status"], "unknown")

    def test_rejection_and_invalid_json_are_not_measurements(self):
        for response in ({"isError": True}, {}, {"isError": False, "content": []},
                         {"isError": False, "content": [{"type": "text", "text": "{}"}, {}]},
                         {"isError": False, "content": [{"type": "text", "text": '{"a":0,"a":1}'}, {}]}):
            with self.subTest(response=response):
                self.assertEqual(self.receive(call_tool=lambda *_: response)["status"], "unknown")

    def test_all_five_stations_require_own_read_and_ticket(self):
        result = self.receive(include_profile=True)
        self.assertEqual(result["profile"]["status"], "five_current_points")
        stations = result["profile"]["stations"]
        self.assertEqual([s["point"]["pixel"] for s in stations],
                         [p["pixel"] for p in self.obs["profile"]["stations"]])
        self.assertEqual([s["origin"] for s in stations].count("primary"), 1)
        self.assertEqual(len(self.calls), 10)
        self.assertEqual(len({c["photo_ref"] for c in self.calls[1::2]}), 5)

    def test_profile_never_bridges_unknown_or_repeated_stations(self):
        def damage(data):
            if len(self.calls) == 4:
                data.update(status="unknown")
        self.fault = damage
        result = self.receive(include_profile=True)
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("profile", result)
        self.assertEqual(len(self.calls), 4)
        self.calls.clear()
        coords = self.obs["profile"]["stations"]
        coords[1] = deepcopy(coords[0])
        self.assertEqual(self.receive(include_profile=True)["reason"], "invalid_profile_station")
        self.assertEqual(len(self.calls), 2)


if __name__ == "__main__":
    unittest.main()
