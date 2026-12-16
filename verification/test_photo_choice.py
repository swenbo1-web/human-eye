"""One photo, one bounded choice, exact station identity, no model-supplied pins."""
import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

from human_eye_plugin import assisted_focus as guide
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.agent_adapters import SUPPORTED_FORMATS
from human_eye_plugin.photo_choice import photo_choice
from verification import test_assisted_focus as legacy, test_current_surface_focus as base


class Grid(unittest.TestCase):
    def setUp(self):
        self.c = c = legacy.Channel()
        self.addCleanup(c.doCleanups)
        c.setUp()
        self.old_pin = c.pin
        self.data = json.loads(Path(c.pin["path"]).read_bytes())
        self.data.update(schema=guide.GRID_REGISTRATION, focus_policy=guide.GRID_POLICY)
        c.pin = base.record(c.ex.root/"v4.json", self.data)
        self.new_pin = c.pin
        c.open()

    def test_entire_catalogue_uses_original_rational_stations(self):
        for row in range(5):
            for col in range(5):
                with self.subTest(row=row, col=col):
                    self.c.open()
                    photo = self.c.call(base.frame())
                    args = legacy._call(photo, col, row)
                    public = self.c.call(args)
                    menu = photo["menu"]
                    self.assertEqual(args["query"]["choice"], "ABCDE"[row]+str(col+1))
                    self.assertEqual([2+col*2, 2+row*2], public["selection"]["grid_xy"])
                    self.assertEqual("observed", public["status"])
                    obs = self.c.handoff(public, args)
                    self.assertEqual((5, 1), (obs["work"]["front_probes"], obs["work"]["checked_profiles"]))
                    xy = [[float(Fraction(28*26+(1+4*col+2*i)*153, 26)),
                           float(Fraction(31*26+(5+4*row)*141, 26))] for i in range(5)]
                    self.assertEqual(xy, [s["pixel"] for s in obs["profile"]["stations"]])
                    self.assertEqual(xy[2], public["point"]["pixel"])
                    self.assertEqual(dict(region_xyxy_px=legacy.BOX), obs["request"])
                    guide.check_line(menu, public["selection"], obs)
                    self.c.call(args, True)

    def test_all_nine_retained_locations_have_equal_optics(self):
        for row in range(3):
            for col in range(3):
                outcomes = []
                for pin, d in ((self.old_pin, 0), (self.new_pin, 1)):
                    self.c.pin = pin
                    self.c.open()
                    args = legacy._call(self.c.call(base.frame()), col+d, row+d)
                    obs = self.c.handoff(self.c.call(args), args)
                    outcomes.append((obs["profile"], obs["point"]))
                self.assertEqual(*outcomes)

    def test_catalogue_matches_registration(self):
        tool = self.c.channel.observation_tool()
        query = tool["inputSchema"]["properties"]["query"]
        self.assertEqual([*guide.GRID_LABELS, "skip"], query["properties"]["choice"]["enum"])
        self.assertEqual(legacy.BOX, query["properties"]["region_xyxy_px"]["const"])
        photo = self.c.call(base.frame())
        for bad in ("C", "C3 ", "c3", "skip\n", "C0", {}, True, [2, 2]):
            self.c.call(legacy._call(photo, choice=bad), True)
        for key in ("amount_mm", "pixel", "history", "autofix", "profile", "target", "path"):
            self.c.call(legacy._call(photo, **{key: True}), True)
        self.assertEqual(2, self.c.ex.probe.calls)
        self.assertEqual("observed", self.c.call(legacy._call(photo))["status"])

    def test_wrong_policy_for_registration_rejected(self):
        for policy in (guide.POLICY, "unknown", "center", False):
            self.c.pin = base.record(self.c.ex.root/f"mixed-{policy}.json",
                                     dict(self.data, focus_policy=policy))
            with self.assertRaises(Unproved):
                self.c.open()

    def test_same_label_has_no_authority_on_reopen(self):
        stale = self.c.call(base.frame())
        fresh = self.c.call(base.frame())
        self.assertEqual(stale["menu"]["rows"], fresh["menu"]["rows"])
        self.assertNotEqual(stale["menu"]["menu_id"], fresh["menu"]["menu_id"])
        self.c.call(legacy._call(fresh, menu_id=stale["menu"]["menu_id"]), True)
        self.c.ex.probe.active["identity"]["document_epoch"] = "b"*64
        self.c.call(legacy._call(fresh), True)

    def test_skip_does_no_geometry(self):
        photo = self.c.call(base.frame())
        with patch("human_eye_plugin.current_surface_focus.focus_in_region", side_effect=AssertionError):
            reply = self.c.call(legacy._call(photo, choice="skip"))
        self.assertEqual("agent_declined", reply["reason"])
        self.assertEqual(0, reply["work"]["front_probes"])
        self.assertNotIn("evidence_ref", reply)


class Formats(unittest.TestCase):
    def setUp(self):
        out = BytesIO()
        Image.new("RGB", (256, 256), (54, 23, 10)).save(out, "PNG")
        self.raw = out.getvalue()
        self.ticket = "private-ticket-value"
        self.menu = guide.menu_for(self.ticket, sha256(self.raw).hexdigest(), legacy.BOX,
                                   policy=guide.GRID_POLICY)

    def select(self, callback, **kw):
        return photo_choice(callback, intent="Look within the selected area", **kw)

    def test_original_png_in_each_adapter(self):
        for name in SUPPORTED_FORMATS:
            def ask(q):
                self.assertEqual(len(q.content), 2)
                self.assertEqual(len(q.messages), 1)
                packed = json.dumps([q.messages, q.output_schema], allow_nan=False)
                for k in ("ticket", "menu_id", self.ticket, self.menu["menu_id"], self.menu["image_sha256"],
                          "world_m", "angle", "live_binding", "session_id", "region_xyxy_px"):
                    self.assertNotIn(k, packed)
                self.assertFalse(q.output_schema["additionalProperties"])
                keys = q.output_schema["properties"]["choice"]["enum"]
                self.assertEqual([*guide.GRID_LABELS, "skip"], keys)
                text, im = q.content
                prompt = json.loads(text["text"])
                self.assertEqual(len(prompt["from_left_percent"]), 5)
                self.assertEqual(len(prompt["from_top_percent"]), 5)
                if name == "openai_responses":
                    data = im["image_url"].split(",")[1]
                elif name == "openai_chat":
                    data = im["image_url"]["url"].split(",")[1]
                elif name == "anthropic":
                    data = im["source"]["data"]
                elif name == "gemini":
                    data = im["inline_data"]["data"]
                else:
                    data = im["data"]
                self.assertEqual(base64.b64decode(data, validate=True), self.raw)
                return q.answer(dict(choice="A5"))
            with self.subTest(name=name):
                answer = self.select(ask, format=name)(self.menu, self.raw)
                self.assertEqual([10, 2], guide.selection(self.menu, answer)["grid_xy"])

    def test_v3_random_menu_retained(self):
        menu = guide.menu_for(self.ticket, self.menu["image_sha256"], legacy.BOX)
        def ask(q):
            self.assertEqual(json.loads(q.content[0]["text"])["rows_top_to_bottom"], menu["rows"])
            return q.answer({"choice": menu["rows"][0][1]})
        answer = self.select(ask)(menu, self.raw)
        self.assertEqual([6, 4], guide.selection(menu, answer)["grid_xy"])

    def test_plain_token_channel_and_decline(self):
        for key in (*guide.GRID_LABELS, "skip"):
            def ask(q):
                self.assertIsNone(q.output_schema)
                return q.answer(key)
            answer = self.select(ask, structured=False)(self.menu, self.raw)
            self.assertEqual(answer["choice"], key)

    def test_unexpected_or_missing_vision_fails_before_request(self):
        for kw in (dict(supports_images=False), dict(supports_images=1), dict(structured=None)):
            with self.assertRaises(Unproved):
                self.select(self.fail, **kw)
        with self.assertRaises(ValueError):
            self.select(self.fail, format="random_model")
        with self.assertRaises(Unproved):
            self.select(self.fail)(self.menu, self.raw + b"x")

    def test_different_layout_rejected_before_request(self):
        for field in ("rows", "rows_y_px", "columns_x_px"):
            m = deepcopy(self.menu)
            m[field].reverse()
            with self.assertRaises(Unproved):
                self.select(self.fail)(m, self.raw)

    def test_extraneous_fields_cannot_expand_request(self):
        for obj in (dict(choice="A1", amount=1), dict(choice="C3", source="demo"), dict(choice=None),
                    dict(choice=True), "A1", dict(choice="A1\n"), dict(choice="A2,A3"),
                    {"choice": ["B4"]}, {}, None, dict(choice="Ａ1")):
            with self.assertRaises(Unproved):
                self.select(lambda q: q.answer(obj))(self.menu, self.raw)
        with self.assertRaises(Unproved):
            self.select(lambda q: q.answer(" A1"), structured=False)(self.menu, self.raw)

    def test_schema_mutation_does_not_enable_new_action(self):
        def ask(q):
            q.output_schema["properties"]["choice"]["enum"].append("edit")
            return q.answer(dict(choice="edit"))
        with self.assertRaises(Unproved):
            self.select(ask)(self.menu, self.raw)

    def test_duplicate_and_mixed_transactions_are_rejected(self):
        receipts = []
        def ask(q):
            receipts.append(q.answer({"choice": "C3"}))
            with self.assertRaises(Unproved):
                q.answer({"choice": "C3"})
            return receipts[0]
        once = self.select(ask)
        once(self.menu, self.raw)
        with self.assertRaises(Unproved):
            once(self.menu, self.raw)
        with self.assertRaises(Unproved):
            self.select(ask)(self.menu, self.raw)
        with self.assertRaises(Unproved):
            self.select(lambda q: {"choice": "C3"})(self.menu, self.raw)

    def test_no_late_answers_or_default(self):
        deferred = []
        with self.assertRaises(Unproved):
            self.select(lambda q: deferred.append(q))(self.menu, self.raw)
        with self.assertRaises(Unproved):
            deferred[0].answer({"choice": "skip"})

    def test_concurrent_callbacks_only_one_proceeds(self):
        once = self.select(lambda q: q.answer({"choice": "A3"}))
        def run(_):
            try:
                return once(self.menu, self.raw)["choice"]
            except Unproved:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(run, range(20))).count("A3"), 1)
