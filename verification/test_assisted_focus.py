"""Integrated synthetic channels for a single menu-bound M4 choice."""
import copy
from fractions import Fraction
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from human_eye_plugin import assisted_focus as guide
from human_eye_plugin._focus_geometry import focus_in_region
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.current_surface_focus import CurrentSurfaceFocus
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
from verification import test_current_surface_focus as base
from verification.m4_m6_current_point_113 import joint, commission_current

BOX = [28, 31, 181, 172]


def _method(ex, name, region=BOX):
    data = json.loads(Path(ex.binding["registration"]["path"]).read_bytes())
    data.update(schema=guide.REGISTRATION, focus_policy=guide.POLICY, region_xyxy_px=region)
    return base.record(ex.root / (name+".json"), data)


def _call(photo, col=1, row=1, **updates):
    args = base.focus(photo["photo_ref"], BOX)
    menu = photo["menu"]
    args["query"].update(menu_id=menu["menu_id"], choice=menu["rows"][row][col])
    args["query"].update(updates)
    return args


def _answer(args):
    return {k: args["query"][k] for k in ("menu_id", "choice")}


class Channel(unittest.TestCase):
    def setUp(self):
        self.ex = base.Channel()
        self.addCleanup(self.ex.doCleanups)
        self.ex.setUp()
        self.pin = _method(self.ex, "v3")
        self.open()

    def open(self):
        self.channel = CurrentSurfaceFocus(**dict(self.ex.binding, registration=self.pin))
        self.addCleanup(self.channel.close)
        self.server = LiveSpatialMCPServer(self.ex.service, "owner", current_surface_focus=self.channel)

    def call(self, args, error=False):
        return self.ex.call(args, error, server=self.server)

    def handoff(self, answer, args):
        return self.channel.handoff(answer["evidence_ref"], session_id="owner",
                                    region_xyxy_px=BOX, **_answer(args))["observation"]

    def test_actual_nine_labels_and_original_grid(self):
        for j in range(3):
            for i in range(3):
                self.open()
                photo = self.call(base.frame())
                menu = photo["menu"]
                self.assertEqual(sorted(sum(menu["rows"], [])), list("ABCDEFGHI"))
                args = _call(photo, i, j)
                public = self.call(args)
                self.assertEqual("observed", public["status"])
                obs = self.handoff(public, args)
                self.assertEqual(obs["request"], {"region_xyxy_px": BOX})
                self.assertEqual(obs["work"]["front_probes"], 5)
                self.assertEqual(obs["work"]["checked_profiles"], 1)
                self.assertEqual(obs["work"]["selection"], public["selection"])
                self.assertEqual(public["selection"]["grid_xy"], [4+2*i, 4+2*j])
                xy = [[float(Fraction(28*26+(9+4*i+2*k)*153, 26)),
                       float(Fraction(31*26+(9+4*j)*141, 26))] for k in range(-2, 3)]
                self.assertEqual(xy, [v["pixel"] for v in obs["profile"]["stations"]])
                self.assertEqual(xy[2], [menu["columns_x_px"][i], menu["rows_y_px"][j]])
                self.assertEqual(xy[2], public["point"]["pixel"])
                self.assertTrue(public["point"]["oblique"]["first_layer"])
                self.assertEqual(public["point"]["triangle"], obs["profile"]["stations"][2]["triangle"])

    def test_skip_has_no_geometry_or_ticket(self):
        photo = self.call(base.frame())
        with patch("human_eye_plugin.current_surface_focus.focus_in_region", side_effect=AssertionError):
            result = self.call(_call(photo, choice="skip"))
        self.assertEqual(("unknown", "agent_declined", 0, None),
                         (result["status"], result["reason"], result["work"]["front_probes"], result["point"]))
        self.assertNotIn("evidence_ref", result)
        self.call(_call(photo), True)
        self.call(base.frame(), True)

    def test_legacy_and_assisted_requests_are_disjoint(self):
        photo = self.call(base.frame())
        self.call(base.focus(photo["photo_ref"], BOX), True)
        self.ex.call(_call(photo), error=True)
        self.assertNotIn("menu", self.ex.call(base.frame()))
        self.assertEqual("observed", self.call(_call(photo))["status"])

    def test_strict_choice_rejects_commands_and_changes_before_host(self):
        frame = self.call(base.frame())
        for bad in [True, 1, None, "A ", "a", "1", ["A"], {}, "ALL", "skip\n"]:
            self.call(_call(frame, choice=bad), True)
        for key in ("amount_mm", "repair", "pixel", "path", "trial_authorized", "session_id",
                    "history", "anchor", "focus_policy", "depth", "steps"):
            self.call(_call(frame, **{key: True}), True)
        for bad in ([28,31,181,173], [28.,31,181,172], [True,31,181,172]):
            self.call(_call(frame, region_xyxy_px=bad), True)
        self.assertEqual(self.ex.probe.calls, 2)
        self.call(_call(frame))
        self.assertFalse((self.ex.root/"state.json").exists())

    def test_only_current_menu_can_be_selected(self):
        before = self.call(base.frame())
        after = self.call(base.frame())
        self.assertNotEqual(before["menu"]["menu_id"], after["menu"]["menu_id"])
        self.call(_call(before), True)
        self.call(_call(after, menu_id=before["menu"]["menu_id"]), True)
        photo = self.call(base.frame())
        args = _call(photo)
        answer = self.call(args)
        with self.assertRaises(Unproved):
            self.handoff(answer, _call(photo, 2, 0))
        self.handoff(answer, args)
        self.call(_call(photo, 0, 0), True)
        self.call(base.frame(), True)

    def test_same_source_reopened_after_photo_cannot_select(self):
        frame = self.call(base.frame())
        self.ex.probe.active["identity"]["document_epoch"] = "b"*64
        self.call(_call(frame), True)

    def test_drift_during_selection_invalidates_it(self):
        photo = self.call(base.frame())
        self.ex.probe.switch_at = self.ex.probe.calls+2
        self.call(_call(photo), True)
        self.call(_call(photo), True)

    def test_catalog_only_assisted_observation(self):
        tools = self.server.handle_jsonrpc_message(
            dict(jsonrpc="2.0", id=22, method="tools/list"))["result"]["tools"]
        self.assertEqual([r["name"] for r in tools], ["human_eye_scene_observe"])
        props = tools[0]["inputSchema"]["properties"]["query"]["properties"]
        self.assertEqual(props["region_xyxy_px"]["const"], BOX)
        self.assertEqual(props["choice"]["enum"], [*guide.LABELS, "skip"])

    def test_guide_binding_and_no_caller_supplied_coordinate(self):
        f = self.call(base.frame())
        args = _call(f)
        obs = self.handoff(self.call(args), args)
        menu = f["menu"]
        pick = guide.selection(menu, _answer(args))
        for false in [dict(_answer(args), x=10), dict(_answer(args), choice=False),
                      dict(_answer(args), menu_id="0"*64), dict(_answer(args), choice="skip ")]:
            with self.assertRaises(Unproved):
                guide.selection(menu, false)
        for change in ("movement", "order", "origin", "skip", "probes", "axis"):
            m = copy.deepcopy(obs)
            if change == "movement":
                m["profile"]["stations"][0]["pixel"][0] += 1e-10
            elif change == "order":
                m["profile"]["stations"].reverse()
            elif change == "origin":
                m["point"]["pixel"][0] += 0.01
            elif change == "skip":
                m["work"]["selection"]["choice"] = "skip"
            elif change == "probes":
                m["work"]["front_probes"] = 169
            else:
                m["profile"]["image_axis"] = "y"
            with self.assertRaises(Unproved):
                guide.check_line(menu, pick, m)

    def test_bad_owner_box(self):
        for region in (None, [True, 31, 181, 172], [28., 31, 181, 172], [0, 0, 999, 999]):
            p = _method(self.ex, "changed", region)
            with self.assertRaises(Unproved):
                CurrentSurfaceFocus(**dict(self.ex.binding, registration=p))
        for policy, region in [(guide.POLICY, None), (None, BOX), ("horizontal_center", BOX)]:
            with self.assertRaisesRegex(ValueError, "assisted_region"):
                commission_current.commission(self.ex.root/"no", {}, capture={}, closed={},
                    installation={}, focus_policy=policy, region_xyxy_px=region)
        self.assertFalse((self.ex.root/"no").exists())

    def test_private_owner_checks_the_box_and_opt_in_before_start(self):
        home = self.ex.root.resolve(strict=True)
        entry = base.record(home/"reader.py", b"# inert")
        owner = base.record(home/"BINDING.json", dict(schema="m4.current_focus_owner.v1",
            reader=entry, registration=self.pin, source_sha256=self.ex.binding["source_sha256"]))
        joint._method(owner, BOX, assisted=True)
        with self.assertRaisesRegex(ValueError, "selector_registration_mismatch"):
            joint._method(owner, BOX)
        with self.assertRaisesRegex(ValueError, "different_assisted_region"):
            joint._method(owner, [28,31,182,172], assisted=True)
        with self.assertRaisesRegex(ValueError, "bad_half_open_box"):
            joint._method(owner, [28,True,181,172], assisted=True)

    def test_spent_after_selection_even_when_confirmation_changes(self):
        f = self.call(base.frame())
        self.ex.probe.switch_at = self.ex.probe.calls+2
        self.call(_call(f), True)
        self.call(base.frame(), True)

    def test_unbound_choice_never_confirms_a_neighbour(self):
        p = self.call(base.frame())
        result = self.call(_call(p, col=0, row=0))
        with self.assertRaises(Unproved):
            self.channel.handoff(result["evidence_ref"], session_id="owner", region_xyxy_px=BOX)
        for args in (_call(p, col=0, row=1), _call(p, col=0, row=0, menu_id="a"*64)):
            with self.assertRaises(Unproved):
                self.handoff(result, args)
        obs = self.handoff(result, _call(p, col=0, row=0))
        self.assertEqual(obs["point"]["pixel"], result["point"]["pixel"])

    def test_replay_prompt_checks_actual_mcp_bytes_before_choosing(self):
        # Use a real synthetic server response, including the actual image block.
        import base64
        args = dict(jsonrpc="2.0", id=1, method="tools/call",
                    params=dict(name="human_eye_scene_observe", arguments=base.frame()))
        answer = self.server.handle_jsonrpc_message(args)
        blocks = answer["result"]["content"]
        raw = base64.b64decode(blocks[1]["data"], validate=True)
        image = self.ex.root/"delivered.png"
        image.write_bytes(raw)
        view = dict(file=dict(path=str(image), bytes=len(raw), sha256=joint._sha(raw)),
                    full_resolution=json.loads(blocks[0]["text"])["size_px"])
        row = dict(tx=args, text=blocks[0]["text"], isError=False,
                   canonical_reply_sha256=joint._sha(joint._encode(answer)))
        directory = self.ex.root.resolve(strict=True)
        def prompt():
            return joint._encode(dict(photo_rpc=base.record(directory/"RPC_01.json", row)))
        def callback(menu, png):
            self.assertEqual(png, raw)
            self.assertNotIn("photo_ref", menu)
            self.assertNotIn("path", json.dumps(menu))
            return dict(menu_id=menu["menu_id"], choice=menu["rows"][2][0])
        result = joint._choose(prompt(), directory, view, BOX, callback)
        self.assertEqual(result["pick"]["grid_xy"], [4, 8])
        def mutating_callback(menu, png):
            menu["rows"][2][0], menu["rows"][1][1] = menu["rows"][1][1], menu["rows"][2][0]
            return callback(menu, png)
        other = joint._choose(prompt(), directory, view, BOX, mutating_callback)
        self.assertEqual(other["pick"]["grid_xy"], [6, 6])
        with self.assertRaisesRegex(ValueError, "wrong_assisted_menu"):
            joint._choose(prompt(), directory, view, [28,31,182,172], self.fail)
        with self.assertRaises(Unproved):
            joint._choose(prompt(), directory, view, BOX, lambda m, b: dict(callback(m,b), delta=0.1))
        row["text"] += " "
        with self.assertRaisesRegex(ValueError, "changed_mcp_bytes"):
            joint._choose(prompt(), directory, view, BOX, self.fail)

    def test_no_write_or_general_tool_on_assisted_channel(self):
        with patch.object(self.ex.service, "transform") as transform:
            for name in ("human_eye_transform", "human_eye_local_refine",
                         "human_eye_surface_nearest", "human_eye_connection_status"):
                request = base.rpc({"op": "preview"})
                request["params"]["name"] = name
                result = self.server.handle_jsonrpc_message(request)
                self.assertTrue("error" in result or result["result"]["isError"])
            transform.assert_not_called()
        self.assertEqual(0, self.ex.probe.calls)

    def test_duplicate_replies_and_unsafe_types(self):
        with self.assertRaisesRegex(ValueError, "duplicate_key"):
            joint._decode(b'{"choice":"A","choice":"skip"}')
        with self.assertRaisesRegex(ValueError, "not_an_object"):
            joint._decode(b'[]')
        with self.assertRaises(ValueError):
            joint._decode(b'{"choice":NaN}')

    def test_deadline_on_the_local_owner_wait(self):
        from threading import Event
        event = Event()
        try:
            with self.assertRaises(TimeoutError):
                joint._bounded(event.wait, .01)
        finally:
            event.set()
        self.assertEqual("done", joint._bounded(lambda: "done", 1))
        with self.assertRaisesRegex(ValueError, "intent_missing"):
            joint._bounded(lambda: joint._require(False, "intent_missing"), 1)


class Geometry(unittest.TestCase):
    def setUp(self):
        mesh, src, cameras, _ = base.shapes()
        self.data = mesh["current"], src["current"], cameras["current"]

    def test_centre_equals_v2(self):
        centre = focus_in_region(*self.data, BOX, policy="horizontal_center")
        guided = focus_in_region(*self.data, BOX, policy=guide.POLICY, anchor=(6,6))
        centre["work"]["policy"] = guide.POLICY
        self.assertEqual(centre, guided)

    def test_no_silent_move_if_unavailable(self):
        self.data[0]["material_slots"][:] = 1
        result = focus_in_region(*self.data, BOX, policy=guide.POLICY, anchor=(4,4))
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["work"]["front_probes"], 5)
        self.assertEqual(result["work"]["ranked_profiles"], 0)

    def test_anchor_is_only_valid_in_opt_in(self):
        for policy, anchor in [("chord", (4,4)), ("horizontal_center", (6,6)), (guide.POLICY, None),
                               (guide.POLICY, (4,5)), (guide.POLICY, [4,6]), (guide.POLICY, (6.,8))]:
            with self.assertRaises(Unproved):
                focus_in_region(*self.data, BOX, policy=policy, anchor=anchor)


if __name__ == "__main__":
    unittest.main()
