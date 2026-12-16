"""Portable geometry, registration and session regressions for current-only focus."""
from fractions import Fraction as Q
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np

from human_eye_plugin._strip_geometry import Projection, Unproved, Work
from human_eye_plugin._focus_geometry import _profile, focus_in_region
from human_eye_plugin.current_surface_focus import CurrentSurfaceFocus, MODE, _box
from human_eye_plugin.live_service import LiveSpatialService
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer, run_stdio_mcp_server
from human_eye_plugin.registered_strip_live import RegisteredStripSession
from verification.test_reference_strip import specimen
from verification.test_registered_strip_live import Probe, fixture, record, rpc, photo, select


BOX = [28.25, 31.125, 181., 172.5]


def shapes():
    meshes, sources, cameras, req = specimen()
    coords = np.linspace(-.012, .012, 11)
    points = np.array([(x, y, .0008*np.exp(-((x-.001)**2+(y+.001)**2)/.000012))
                       for y in coords for x in coords], dtype="<f8")
    faces = []
    for i in range(10):
        for j in range(10):
            k = i * 11 + j
            faces.extend(([k, k+1, k+12], [k, k+12, k+11]))
    a = dict(world=points, triangles=np.array(faces, dtype="<i4"),
             triangle_loops=np.arange(600, dtype="<i4").reshape(-1, 3),
             polygons=np.arange(200, dtype="<i4"), material_slots=np.zeros(200, dtype="<i4"))
    meshes["current"] = a
    return meshes, sources, cameras, req


class Geometry(unittest.TestCase):
    def setUp(self):
        meshes, sources, cameras, _ = shapes()
        self.data = meshes["current"], sources["current"], cameras["current"]
        self.mesh = meshes["current"]

    def test_box_only_recovers_oblique_point(self):
        data = focus_in_region(*self.data, BOX)
        self.assertEqual(data["status"], "observed")
        point = data["point"]
        self.assertEqual(point["front"]["pixel"], point["pixel"])
        self.assertNotEqual(point["front"]["pixel"], point["oblique"]["pixel"])
        for k in ("front", "oblique"):
            self.assertLess(point[k]["projection_error_m"], 1e-12)
            self.assertEqual(point["triangle"], point[k]["triangle"])
        self.assertEqual(len(data["profile"]["stations"]), 5)
        self.assertTrue(point["world_m"][2] > .00045)
        self.assertTrue(all(s > 0 for s in data["profile"]["chord_departures_mm"]))
        self.assertEqual(169, data["work"]["front_probes"])
        self.assertLessEqual(data["work"]["checked_profiles"], 12)
        self.assertEqual(data, focus_in_region(*self.data, BOX))

    def test_signed_departure_respects_row_direction(self):
        p = self.mesh["world"]
        p[:, 2] = -.0008*np.exp(-((p[:, 1]+.001)**2)/.000012)
        answer = focus_in_region(*self.data, BOX)
        self.assertEqual(answer["profile"]["image_axis"], "y")
        self.assertTrue(all(s < 0 for s in answer["profile"]["chord_departures_mm"]))

    def test_plane_unknown_even_on_slope(self):
        p = self.mesh["world"]
        p[:, 2] = .3*p[:, 0] + .08*p[:, 1]
        data = focus_in_region(*self.data, BOX)
        self.assertIsNone(data["point"])
        self.assertEqual(data["reason"], "no_supported_profile")

    def test_occluded_in_second_image(self):
        # Offset in X moves the sheet clear of the front box. In the oblique
        # camera its shadow covers the complete field.
        m = self.mesh
        n = len(m["world"])
        m["world"] = np.vstack((m["world"], m["world"] + [.03, 0., .04]))
        m["triangles"] = np.vstack((m["triangles"], m["triangles"] + n))
        m["material_slots"] = np.r_[m["material_slots"], np.ones(200, dtype="<i4")]
        data = focus_in_region(*self.data, BOX)
        self.assertIsNone(data["point"])
        self.assertEqual(data["reason"], "no_verified_two_view_profile")
        self.assertEqual(data["work"]["checked_profiles"], 12)

    def test_no_permitted_material(self):
        self.mesh["material_slots"][:] = 1
        self.assertEqual(focus_in_region(*self.data, BOX)["reason"], "no_eligible_front")

    def test_blocker_between_stations(self):
        meshes, sources, cameras, _ = specimen()
        m = meshes["current"]
        view = sources["current"]["views"]["front"]
        clip = cameras["current"]["front"]["clip"]
        def check():
            p = Projection(m["world"], m["triangles"], view, clip, Work())
            return _profile(p, [(Q(-.005), Q(.00004)), (Q(.005), Q(.00004))], m["material_slots"], 0)
        self.assertEqual(len(check()), 2)
        # This covers no station at x = 0 or multiples of 2.5 mm.
        m["world"] = np.vstack((m["world"], [[.001, 0, .001], [.0011, 0, .001], [.001, .0001, .001]]))
        m["triangles"] = np.vstack((m["triangles"], [4, 5, 6]))
        m["material_slots"] = np.append(m["material_slots"], 0)
        with self.assertRaises(Unproved):
            check()

    def test_coincident_layers_unknown(self):
        self.mesh["triangles"] = np.tile(self.mesh["triangles"], (2, 1))
        data = focus_in_region(*self.data, BOX)
        self.assertIsNone(data["point"])
        self.assertEqual(data["work"]["sample_rejections"]["ambiguous_first_layer"], 169)

    def test_budget_is_hard(self):
        with self.assertRaisesRegex(Unproved, "budget_exceeded"):
            focus_in_region(*self.data, BOX, deadline=time.perf_counter()-1)

    def test_box_validation(self):
        for bad in ([3,2,3,4], [3,2,6,2.4], [0,0,0,0], [True,2,3,4],
                    [1,2,401,5], [-1,2,3,4], [0,0,40,float("nan")], [1,2], None):
            with self.assertRaises(Unproved):
                _box(bad, [400, 400])
        self.assertEqual(_box([0,0,400,400], [400,400]), (0,0,400,400))


def frame():
    return dict(query=dict(mode=MODE), include_image=True)


def focus(token, box=BOX):
    return dict(query=dict(mode=MODE, photo_ref=token, region_xyxy_px=box), include_image=False)


class Channel(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        with patch("verification.test_registered_strip_live.specimen", shapes):
            active, self.strip = fixture(self.root)
        self.probe = Probe(active)
        config = self.root / "settings.json"
        record(config, dict(project_root=str(self.root), schema_version="1.0",
                            enabled=True, state_file="state.json", audit_file="audit.log"))
        self.service = LiveSpatialService(config, host=self.probe)
        info = json.loads((self.root/"input.json").read_bytes())
        reg = json.loads((self.root/"registry.json").read_bytes())
        src = info["sources"]["current"]
        meta = dict(schema="m4.current_registration.v1", current=src,
                    files=info["files"]["current"], capture=reg["capture"]["current"],
                    closed=reg["closed"])
        self.binding = dict(registration=record(self.root/"registration.current.json", meta),
                            source_sha256=src["source"]["sha256"], current_file=self.root/"current.blend")
        self.channel = CurrentSurfaceFocus(**self.binding)
        self.server = LiveSpatialMCPServer(self.service, "box", current_surface_focus=self.channel)
        self.addCleanup(self.channel.close)

    def call(self, args, error=False, server=None):
        value = (server or self.server).handle_jsonrpc_message(rpc(args))["result"]
        self.assertIs(value["isError"], error, value["content"][0]["text"][:400])
        text = value["content"][0]["text"]
        self.assertNotIn("current.blend", text)
        self.assertNotIn("historical", text)
        if not error:
            self.assertEqual(json.loads(text)["writes"], 0)
            self.assertIs(json.loads(text)["geometry_edit_authorized"], False)
        return json.loads(text)

    def handoff(self, result, session="box", region=BOX):
        return self.channel.handoff(result["evidence_ref"], session_id=session, region_xyxy_px=region)

    def start(self):
        return self.call(frame())["photo_ref"]

    def test_no_history_required(self):
        for name in ("historical.blend", "historical.npz", "pair.json", "input.json", "registry.json"):
            (self.root/name).unlink()
        result = self.call(focus(self.start()))
        self.assertEqual(result["status"], "observed")
        raw = self.handoff(result)
        self.assertEqual(raw["observation"]["point"], result["point"])
        self.assertEqual(self.probe.calls, 5)
        self.assertFalse((self.root/"state.json").exists())
        raw["observation"]["point"]["triangle"] = -1
        self.assertEqual(self.handoff(result)["observation"]["point"], result["point"])

    def test_strict_inputs(self):
        f = self.start()
        args = focus(f)
        for bad in [dict(args, path="x"), dict(args, goal="move"), dict(args, include_image=True),
                    dict(args, session_id=False), dict(args, include_image=0), focus("x"), focus(f, [1,1]),
                    dict(args, query=dict(args["query"], origin_xy_px=[100,100])),
                    dict(args, query=dict(args["query"], file="x")),
                    dict(args, query=dict(args["query"], history=True))]:
            self.call(bad, error=True)
        self.assertEqual(self.probe.calls, 2)

    def test_session_and_box_scope(self):
        f = self.start()
        row = self.call(focus(f))
        self.call(dict(focus(f), session_id="different"), error=True)
        with self.assertRaises(Unproved):
            self.handoff(row, region=[29, 31, 181, 172])
        with self.assertRaises(Unproved):
            self.handoff(row, session="other")
        self.handoff(row)
        self.call(focus(f))
        with self.assertRaises(Unproved):
            self.handoff(row)
        self.start()
        self.call(focus(f), error=True)

    def test_occlusion_and_epoch(self):
        f = self.start()
        row = self.call(focus(f))
        self.probe.active["identity"]["document_epoch"] = "4"*64
        with self.assertRaises(Unproved):
            self.handoff(row)
        self.call(focus(f), error=True)
        self.probe.active["identity"]["document_epoch"] = "3"*64
        self.call(focus(f), error=True)
        self.call(focus(self.start()))

    def test_change_before_publication(self):
        f = self.start()
        self.probe.switch_at = self.probe.calls+2
        self.call(focus(f), error=True)
        self.call(focus(f), error=True)

    def test_default_unchanged_and_opt_in(self):
        before = LiveSpatialMCPServer(self.service)
        request = dict(jsonrpc="2.0", id=4, method="tools/list")
        def show(server):
            return json.dumps(server.handle_jsonrpc_message(request))
        self.assertNotIn(MODE, show(before))
        self.call(frame(), True, before)
        self.assertIn(MODE, show(self.server))
        with self.assertRaises(ValueError):
            LiveSpatialMCPServer(self.service, current_surface_focus=True)
        with self.assertRaises(ValueError):
            LiveSpatialMCPServer(self.service, current_surface_focus=self.channel, spatial_task_only=True)
        self.assertNotIn(MODE, show(before))

    def test_owner_only_advertises_registered_observation(self):
        request = dict(jsonrpc="2.0", id=7, method="tools/list")
        tools = self.server.handle_jsonrpc_message(request)["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["human_eye_scene_observe"])
        query = tools[0]["inputSchema"]["properties"]["query"]
        self.assertEqual(query["properties"]["mode"]["const"], MODE)
        self.assertNotIn("transform", json.dumps(tools))
        tools[0]["name"] = "mutated"
        again = self.server.handle_jsonrpc_message(request)["result"]["tools"]
        self.assertEqual(again[0]["name"], "human_eye_scene_observe")
        default = LiveSpatialMCPServer(self.service)
        original = default.handle_jsonrpc_message(request)["result"]["tools"]
        self.assertIn("human_eye_transform", [t["name"] for t in original])

    def test_direct_non_registered_calls_cannot_dispatch(self):
        calls = self.probe.calls
        with patch.object(self.service, "transform") as transform:
            for name, args in [
                ("human_eye_transform", {"action": {}}),
                ("human_eye_connection_status", {}),
                ("human_eye_scene_observe", {}),
                ("human_eye_scene_observe", {"query": {"mode": "native_appearance"}}),
                ("human_eye_scene_observe", {"query": {"mode": "reference_strip"}}),
                ("human_eye_surface_nearest", {}),
            ]:
                req = rpc(args)
                req["params"]["name"] = name
                result = self.server.handle_jsonrpc_message(req)["result"]
                self.assertTrue(result["isError"])
                self.assertIn("current_focus_registered_observation_only", result["content"][0]["text"])
            transform.assert_not_called()
        self.assertEqual(self.probe.calls, calls)
        self.start()

    def test_combined_endpoint_and_disjoint_tickets(self):
        other = LiveSpatialMCPServer(self.service, "two", current_surface_focus=CurrentSurfaceFocus(**self.binding),
                                     registered_strip=RegisteredStripSession(**self.strip))
        tools = other.handle_jsonrpc_message(dict(jsonrpc="2.0", id=4, method="tools/list"))["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["human_eye_scene_observe"])
        modes = [opt["properties"]["mode"]["const"]
                 for opt in tools[0]["inputSchema"]["properties"]["query"]["oneOf"]]
        self.assertEqual(set(modes), {MODE, "reference_strip"})
        strip = self.call(photo(), server=other)["photo_ref"]
        token = self.call(frame(), server=other)["photo_ref"]
        self.call(select(token), True, other)
        self.call(focus(strip), True, other)
        self.call(focus(token), server=other)
        self.call(focus(token), True)

    def test_corrupted_photo_and_source(self):
        with self.assertRaises(Unproved):
            CurrentSurfaceFocus(**dict(self.binding, source_sha256="b"*64))
        f = self.start()
        (self.root/"currentoblique.png").write_bytes(b"x")
        self.call(focus(f), True)

    def test_no_ticket_for_flat_region_and_invalidates_old(self):
        token = self.start()
        row = self.call(focus(token))
        blank = self.call(focus(token, [65.5, 54.25, 66.5, 55.25]))
        self.assertEqual(blank["status"], "unknown")
        self.assertNotIn("evidence_ref", blank)
        with self.assertRaises(Unproved):
            self.handoff(row)

    def test_stdio_detaches_owner(self):
        session = CurrentSurfaceFocus(**self.binding)
        output = io.StringIO()
        run_stdio_mcp_server(self.service, io.StringIO(json.dumps(rpc(frame()))+"\n"),
                             output, current_surface_focus=session)
        self.assertFalse(json.loads(output.getvalue())["result"]["isError"])
        with self.assertRaises(Unproved):
            LiveSpatialMCPServer(self.service, current_surface_focus=session)


if __name__ == "__main__":
    unittest.main()
