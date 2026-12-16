"""No Blender required. Real layout, wire image, one-shot checks and full optical rays."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import pickle
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from human_eye_plugin import prepared_review as pr
from human_eye_plugin._strip_geometry import Unproved
from human_eye_plugin.assisted_focus import menu_for, GRID_POLICY, selection
from human_eye_plugin.reference_locations import compare_centres, load_designated
from human_eye_plugin.reference_snapshot import Surface
from human_eye_plugin.surface_reference import ReferenceIntent
from verification.test_reference_strip import specimen


BOX = [65, 88, 135, 134]


def pair(corner=0, dz=.0004, block=False):
    meshes, sources, _, _ = specimen()
    meshes["historical"]["world"][corner, 2] += dz
    output = []
    for name in ("current", "historical"):
        mesh = meshes[name]
        source = sources[name]
        source.update(frame=[1, 0], units_m=1, object_name="test", rendered_meshes=["test"])
        cams = {}
        for v, camera in source["views"].items():
            camera["file"] = dict(sha256="1"*64)
            cams[v] = dict(camera, clip=[.01, .4])
        if block:
            # Along the oblique ray to front pixel (100, 100). Its projection
            # does not cover that pixel in front. Only the second copy blocks.
            z = .002 if name == "historical" else -.002
            mesh["world"] = np.vstack((mesh["world"], [[.0014, -.0001, z],
                                       [.0016, -.0001, z], [.0015, .0001, z]]))
            mesh["triangles"] = np.vstack((mesh["triangles"], [4, 5, 6]))
            mesh["triangle_loops"] = np.vstack((mesh["triangle_loops"], [7, 8, 9]))
            mesh["polygons"] = np.append(mesh["polygons"], 6)
            mesh["material_slots"] = np.append(mesh["material_slots"], 0)
        output.append(Surface(mesh, source, cams))
    return output


class LocationTests(unittest.TestCase):
    def test_different_designations_same_current(self):
        now, before = pair(3)
        current, other = pair(1)
        self.assertTrue(np.array_equal(now.world, current.world))
        a = compare_centres(now, before, BOX)
        b = compare_centres(current, other, BOX)
        self.assertNotEqual(a["suggested"], b["suggested"])
        for report in (a, b):
            self.assertNotEqual(report["suggested"], "skip")
            self.assertEqual(report["eligible"], 25)
            self.assertEqual(report["rays"], [25]*4)
            row = max(report["rows"], key=lambda r: abs(r["current_minus_reference_mm"]))
            self.assertEqual(row["label"], report["suggested"])
            self.assertGreater(row["current_minus_reference_mm"], .008)
            self.assertNotEqual(row["current_oblique_px"], row["reference_oblique_px"])
            self.assertFalse(report["geometry_edit_authorized"])

    def test_opposite_history_same_magnitude(self):
        a = compare_centres(*pair(1), BOX)
        b = compare_centres(*pair(1, -.0004), BOX)
        self.assertEqual(a["suggested"], b["suggested"])
        for x, y in zip(a["rows"], b["rows"]):
            self.assertAlmostEqual(x["current_minus_reference_mm"], -y["current_minus_reference_mm"])

    def test_resolution_and_ties_abstain(self):
        self.assertEqual(compare_centres(*pair(0), BOX)["reason"], "tied_peak")
        for d in [0., 1e-6]:
            self.assertEqual(compare_centres(*pair(dz=d), BOX)["suggested"], "skip")
        now, old = pair(dz=0.)
        mesh = deepcopy(old.mesh)
        mesh["world"][:, 2] += .00025
        self.assertEqual(compare_centres(now, Surface(mesh, old.source, old.cameras), BOX)["reason"],
                         "tied_peak")

    def test_one_lateral_vertex_or_reordered_face(self):
        for lateral in (True, False):
            now, old = pair()
            mesh = deepcopy(old.mesh)
            if lateral:
                mesh["world"][1, 0] += 1.e-9
            else:
                mesh["triangles"][0] = [1, 2, 0]
            with self.assertRaisesRegex(Unproved, "lateral_displacement|topology_or_material_changed"):
                compare_centres(now, Surface(mesh, old.source, old.cameras), BOX)

    def test_previous_oblique_blocker(self):
        now, old = pair(dz=0., block=True)
        self.assertEqual(now.dual_hit([100, 100])[0], old.front.first([100, 100])[0])
        record = compare_centres(now, old, [74, 74, 126, 126])
        self.assertEqual(record["rows"][12], dict(label="C3", unknown="historical/oblique_disagrees"))
        self.assertTrue(all(n <= 25 for n in record["rays"]))

    def test_owner_only(self):
        with self.assertRaisesRegex(Unproved, "explicit_designation_required"):
            load_designated({}, None)


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        f = BytesIO()
        Image.new("RGB", (200, 200)).save(f, "PNG")
        self.image = f.getvalue()
        self.sha = sha256(self.image).hexdigest()
        self.menu = menu_for("fresh-photo-only", self.sha, BOX, policy=GRID_POLICY)
        self.calls = []
        self.args = dict(binding_pin={"sha256": "1"*64}, region_xyxy_px=BOX[:], intent="inspect")
        self.live = dict(workspace=self.root, host_port=7777)
        self.pair = dict(registration={"sha256": "2"*64},
                         intent=ReferenceIntent("3"*64, "test", "same_index_from_owned_copy"))

    def registered_preview(self, pin, box):
        return dict(views=dict(front=dict(file=dict(sha256=self.sha)))), self.image

    def assisted(self, choose):
        return choose

    def fake_live(self, *, owner_session, **kwargs):
        answer = owner_session(deepcopy(self.menu), self.image)
        self.calls.append(answer)
        pick = selection(self.menu, answer)
        (self.root/"m4_actual").mkdir()
        path = self.root/"m4_actual"/"OBSERVATION.json"
        decline = pick["choice"]=="skip"
        data = dict(work=dict(selection=pick), status="unknown" if decline else "observed")
        if decline:
            data["reason"] = "agent_declined"
        raw = json.dumps(data).encode()
        path.write_bytes(raw)
        ref = dict(path=str(path),bytes=len(raw),sha256=sha256(raw).hexdigest())
        (path.parent/"OWNER_STDOUT.json").write_text(json.dumps(dict(observation=ref)))
        return self

    def summary(self):
        decline = self.calls[0]["choice"] == "skip"
        return dict(calls=dict(m4=2, m6=0 if decline else 10), estimate=None,
                    status="unknown" if decline else "measured",
                    primary=None if decline else dict(index=2))

    def prepare(self, **kw):
        return pr.prepare_review(**self.args, owner_session=self, **kw)

    def ready(self):
        return self.prepare(ask=lambda q:q.answer({"choice":"C2"}))

    def execute(self, prepared, **kw):
        args = dict(self.args, **self.live)
        args.update(kw)
        with patch.object(pr, "review_brief", self.fake_live):
            prepared.review_brief(**args)

    def test_detached_and_new_ticket(self):
        prepared = self.ready()
        self.assertEqual(self.calls, [])
        receipt = prepared.receipt()
        self.assertNotIn("menu_id", str(receipt))
        self.assertIsNone(receipt["comparison"])
        receipt["choice"] = "E5"
        with self.assertRaises(TypeError):
            pickle.dumps(prepared)
        self.execute(prepared)
        self.assertEqual(self.calls, [dict(menu_id=self.menu["menu_id"], choice="C2")])
        self.assertEqual(json.loads((self.root/"INTENT.json").read_bytes())["choice"], "C2")
        with self.assertRaisesRegex(Unproved, "spent"):
            self.execute(prepared)

    def test_text_choice_skip(self):
        p = self.prepare(ask=lambda q:q.answer("skip"), structured=False, format="mcp")
        self.execute(p)
        self.assertEqual(self.summary()["calls"]["m6"], 0)
        self.assertEqual(p.summary()["focus"],dict(choice="skip", selected_by="callback",
                                                   outcome="choice_skipped"))

    def test_context_only_after_closure_and_copied(self):
        p = self.ready()
        with self.assertRaisesRegex(Unproved, "review_not_completed"):
            p.summary()
        self.execute(p)
        item = p.summary()
        focus = item.pop("focus")
        self.assertEqual(focus, dict(choice="C2",selected_by="callback",outcome="measured"))
        self.assertEqual(item,self.summary())
        item["calls"]["m6"] = 800
        focus["choice"] = "E5"
        record = json.loads((self.root/"REVIEWED.json").read_bytes())
        self.assertEqual(record["summary_sha256"],pr.digest(p.summary()))
        self.assertEqual(p.summary()["focus"]["choice"],"C2")
        with patch.object(pr.os, "getpid", return_value=-1), self.assertRaisesRegex(Unproved, "different_owner"):
            p.summary()
        self.assertEqual(len(self.calls),1)

    def test_declined_by_registered_comparison(self):
        with patch.object(pr,"load_designated",return_value=pair(dz=0.)):
            p=self.prepare(strategy="largest_registered_change",designated=self.pair)
            self.execute(p,designated=self.pair)
        note = p.summary()["focus"]
        self.assertEqual(note["outcome"],"within_recheck_resolution")
        self.assertEqual(note["selected_by"],"registered_comparison")
        self.assertEqual(note["choice"],"skip")
        self.assertNotIn("sha256",str(note))
        self.assertNotIn("triangle",str(note))

    def test_changed_observation_produces_no_summary(self):
        p = self.ready()
        def wrong_file(**kw):
            value = self.fake_live(**kw)
            f = self.root/"m4_actual"/"OBSERVATION.json"
            f.write_bytes(f.read_bytes().replace(b"observed", b"observeD"))
            return value
        with patch.object(pr, "review_brief",wrong_file), self.assertRaises(Unproved):
            p.review_brief(**self.args, **self.live)
        with self.assertRaisesRegex(Unproved,"review_not_completed"):
            p.summary()
        self.assertFalse((self.root/"REVIEWED.json").exists())

    def test_different_stops_and_suppressed_internal_text(self):
        m = dict(method="ask",choice="C3",comparison=None)
        o = dict(status="unknown",reason="no_verified_two_view_profile",
                 work=dict(selection=dict(choice="C3"),profile_rejections={"profile_occlusion":1}))
        h = dict(calls=dict(m4=2,m6=0),status="unknown",primary=None,estimate=None)
        for reason,expected in [("profile_occlusion","profile_occlusion"),
                                ("private/path","no_verified_two_view_profile")]:
            o["work"]["profile_rejections"] = {reason: 1}
            note = pr._contextual_summary(m,o,h)["focus"]
            self.assertEqual(note["outcome"],expected)
            self.assertNotIn("private",str(note))
        o["status"]="observed"
        self.assertEqual(pr._contextual_summary(m,o,h)["focus"]["outcome"],"recheck_unconfirmed")
        with self.assertRaisesRegex(Unproved,"different_observation_choice"):
            pr._contextual_summary(dict(m,choice="C4"),o,h)

    def test_decline_contradictions_are_not_summarised(self):
        m = dict(method="largest_registered_change",choice="skip",
                 comparison=dict(reason="tied_peak",eligible=10,suggested="skip"))
        o = dict(status="unknown",reason="agent_declined",work=dict(selection=dict(choice="skip")))
        h = dict(calls=dict(m4=2,m6=0),status="unknown",primary=None,estimate=None)
        for reason,n in (("tied_peak",10),("no_correspondence",0)):
            m["comparison"].update(reason=reason,eligible=n)
            self.assertEqual(pr._contextual_summary(m,o,h)["focus"]["outcome"],reason)
        with self.assertRaisesRegex(Unproved,"unexpected_measurement"):
            pr._contextual_summary(m,o,dict(h,calls=dict(m4=2,m6=10)))
        m["comparison"]["suggested"]="B2"
        with self.assertRaisesRegex(Unproved,"inconsistent_comparison"):
            pr._contextual_summary(m,o,h)

    def test_identity_burned_on_error(self):
        for changed in [dict(binding_pin=dict(self.args["binding_pin"], path="elsewhere")),
                        dict(region_xyxy_px=[66,88,135,134]), dict(intent="different"),
                        dict(designated=self.pair), dict(paired={})]:
            p = self.ready()
            with self.assertRaisesRegex(Unproved, "different_prepared_target|different_estimate_target"):
                self.execute(p, **changed)
            with self.assertRaisesRegex(Unproved, "spent"):
                self.execute(p)
        self.assertFalse(self.calls)

    def test_different_layout(self):
        p = self.ready()
        self.menu["rows"].reverse()
        with self.assertRaisesRegex(Unproved, "different_live_grid"):
            self.execute(p)
        self.assertFalse(self.calls)

    def test_different_picture(self):
        p = self.ready()
        self.image += b"\0"
        with self.assertRaisesRegex(Unproved, "different_live_grid"):
            self.execute(p)
        self.assertFalse(self.calls)

    def test_process_and_expiry(self):
        with patch.object(pr.time, "monotonic", return_value=1.):
            p = self.ready()
        with patch.object(pr.os, "getpid", return_value=-1):
            with self.assertRaisesRegex(Unproved, "different_owner_process"):
                self.execute(p)
        with patch.object(pr.time, "monotonic", return_value=901.):
            with self.assertRaisesRegex(Unproved, "expired"):
                self.execute(p)
        self.assertFalse(self.calls)

    def test_no_implicit_strategy_or_coercion(self):
        for kw in [dict(), dict(strategy="largest_registered_change"),
                   dict(ask=lambda q:q.answer({"pixel":[1,2]})),
                   dict(ask=lambda q:q.answer({"choice":"C2","scope":"write"})),
                   dict(ttl_seconds=True, ask=lambda q:q.answer({"choice":"C3"}))]:
            with self.assertRaises(Unproved):
                self.prepare(**kw)

    def test_explicit_selection_and_changed_history(self):
        with patch.object(pr, "load_designated", return_value=pair(1)):
            p = self.prepare(strategy="largest_registered_change", designated=self.pair)
            self.assertNotEqual(p.receipt()["choice"], "skip")
            with self.assertRaisesRegex(Unproved, "different_prepared_target"):
                self.execute(p, designated=dict(self.pair, registration={"sha256": "7"*64}))
        self.assertFalse(self.calls)

    def test_no_path_to_agent_override_proposed_location(self):
        def ask(question):
            raw = str(question.messages)
            self.assertIn("designated earlier surface", raw)
            self.assertNotIn("current_minus_reference_mm", raw)
            self.assertNotIn("3"*64, raw)
            return question.answer(dict(choice="skip"))
        with patch.object(pr, "load_designated", return_value=pair(1)):
            p = self.prepare(ask=ask, designated=self.pair)
            self.assertNotEqual(p.receipt()["comparison"]["suggested"], "skip")
            self.execute(p, designated=self.pair)
        self.assertEqual(self.calls[0]["choice"], "skip")
        self.assertEqual(p.summary()["focus"]["outcome"],"choice_skipped")
        self.assertEqual(p.summary()["focus"]["comparison"]["reason"],"remeasure")

    def test_single_dispatch_even_concurrently(self):
        p = self.ready()
        def attempt(_):
            try:
                p.review_brief(**self.args, **self.live)
                return True
            except Unproved as exc:
                self.assertIn("spent", str(exc))
                return False
        with patch.object(pr, "review_brief", self.fake_live), ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)
        self.assertEqual(len(self.calls), 1)
