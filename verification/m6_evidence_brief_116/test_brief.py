"""Public, generated checks of the optional M6 owner view. No saved sessions."""
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from human_eye_plugin import reference_brief as brief
from verification.m6_surface_numbers_115 import test_numbers as base


def owner_reply(numbers, calls):
    return dict(numbers=numbers, calls={"m4": 2, "m6": calls}, read_only=True,
                geometry_edit_authorized=False, writes=0, current={"private": "test-private-value"})


def invoke(reply, *, saved=None, profile=True):
    """Only stub the boundary between the original owner call and its consumer."""
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        raw = json.dumps(reply if saved is None else saved, allow_nan=True, sort_keys=True,
                         separators=(",", ":")).encode("ascii")
        (root / "REGION.json").write_bytes(raw)
        with patch.object(brief, "review_region", return_value=reply) as delegate:
            args = dict(owner_session=object(), binding_pin=object(), workspace=root, host_port=12345,
                        session_id="test", region_xyxy_px=[144,144,496,496], include_profile=profile, paired=None)
            view = brief.review_brief(**args)
            delegate.assert_called_once_with(**args, include_numbers=True)
        return view


class SnapshotViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.now = base.summary(base.vertical())
        calc = base.ReferenceReport("test_projection_matches_corner_motion")
        calc.setUp()
        cls.bounded = base.summary(calc.data, calc.study())
        cls.wrong = base.summary(calc.data, calc.study(signature="0" * 64))

    def pages(self, view, numbers):
        head = view.summary()
        here, ref, limits = [view.detail(k) for k in head["detail"]]
        self.assertEqual(here["current"], numbers["current"])
        self.assertEqual(ref["reference"], numbers["reference"])
        if numbers["estimate"] is not None:
            self.assertEqual({**ref["estimate"], **limits["estimate"]}, numbers["estimate"])
        else:
            self.assertIsNone(ref["estimate"])
            self.assertIsNone(limits["estimate"])
        for page in (head, here, ref, limits):
            self.assertEqual(page["source"], numbers["schema"])
            self.assertEqual(page["health"], "unknown")
            self.assertTrue(page["read_only"])
            self.assertFalse(page["trial_authorized"])
            self.assertFalse(page["geometry_edit_authorized"])
            self.assertEqual(page["writes"], 0)
            raw = json.dumps(page, allow_nan=False)
            self.assertNotIn("test-private-value", raw)
            self.assertNotRegex(raw, r"[a-f0-9]{64}|photo_ref|session_id|binding_pin|workspace")
        return head

    def test_actual_axis_without_target(self):
        head = self.pages(invoke(owner_reply(self.now, 10)), self.now)
        self.assertEqual(self.now["current"]["image_axis"], "y")
        self.assertEqual(head["primary"]["index"], 2)
        self.assertEqual(head["reason"], "no_designated_reference")
        self.assertIsNone(head["estimate"])
        self.assertIsNone(head["reference"])
        self.assertFalse(head["chord_is_target"])

    def test_single_no_chord(self):
        raw = base.summary(base.capture(base.mesh(), profile=False))
        s = self.pages(invoke(owner_reply(raw, 2), profile=False), raw)
        self.assertEqual(s["primary"]["index"], 0)
        self.assertIsNone(s["primary"]["minus_chord_mm"])
        self.assertIsNone(s["primary"]["relative_to_chord"])

    def test_unconfirmed_current(self):
        raw = base.summary(dict(base.capture(base.mesh()), live_sha256="0"*64))
        s = self.pages(invoke(owner_reply(raw, 0)), raw)
        self.assertEqual(s["status"], "unknown")
        for key in ("primary", "reference", "estimate"):
            self.assertIsNone(s[key])

    def test_changed_scope_is_not_a_zero_delta(self):
        s = self.pages(invoke(owner_reply(self.wrong, 10)), self.wrong)
        self.assertEqual(s["reason"], "missing_or_changed_scope")
        self.assertIsNone(s["reference"]["primary_current_minus_target_mm"])
        self.assertIsNone(s["estimate"])

    def test_budget_is_not_a_step(self):
        s = self.pages(invoke(owner_reply(self.bounded, 10)), self.bounded)
        e = s["estimate"]
        self.assertEqual(e["outcome"], "partial_only_under_limits")
        self.assertIn("peak_mm", e["insufficient_limits"])
        self.assertNotIn("necessary_minimum", e)
        self.assertEqual(e["kind"], "analytical_only")
        self.assertAlmostEqual(s["reference"]["primary_current_minus_target_mm"]
                               + e["primary_depth_change_mm"], e["primary_remaining_mm"], places=8)

    def test_neighbour_cannot_fill_missing_primary_projection(self):
        # A presentation-only variant. The live test also constructs this case physically.
        n = copy.deepcopy(self.bounded)
        n["reference"]["anchor_index"] = 3
        n["reference"]["stations"][2].update(current_minus_target_mm=0., reason="within_reference_tolerance")
        for field in ("station_depth_change_mm", "station_remaining_mm"):
            n["estimate"][field][2] = None
        s = self.pages(invoke(owner_reply(n, 10)), n)
        self.assertEqual(s["reference"]["primary_current_minus_target_mm"], 0.)
        self.assertEqual(s["primary"]["index"], 2)
        self.assertEqual(s["reference"]["anchor_index"], 3)
        self.assertIsNone(s["estimate"]["primary_depth_change_mm"])
        self.assertIsNone(s["estimate"]["primary_remaining_mm"])

    def test_detached_snapshot_even_after_owner_workspace_closes(self):
        source = owner_reply(copy.deepcopy(self.bounded), 10)
        one = invoke(source)
        two = invoke(owner_reply(self.now, 10))
        source["numbers"]["estimate"] = None
        one.detail("limits")["estimate"]["limits"].clear()
        one.detail("reference")["estimate"]["station_depth_change_mm"].clear()
        one.detail("stations")["current"]["stations"][2]["pixel"].clear()
        one.summary()["calls"].clear()
        self.pages(one, self.bounded)
        self.pages(two, self.now)
        self.assertEqual(one.summary()["calls"], dict(m4=2, m6=10))

    def test_only_named_topics(self):
        view = invoke(owner_reply(self.bounded, 10))
        for topic in [None, 2, "primary", "preview", "trial", "REGION.json", "../limits", {}, ["stations"]]:
            with self.assertRaisesRegex(ValueError, "unknown_brief_topic"):
                view.detail(topic)

    def test_swapped_receipt(self):
        with self.assertRaisesRegex(ValueError, "different_owner_report"):
            invoke(owner_reply(self.bounded, 10), saved=owner_reply(self.now, 10))

    def test_impossible_value(self):
        raw = copy.deepcopy(self.now)
        raw["current"]["stations"][2]["depth_mm"] = float("inf")
        with self.assertRaises(ValueError):
            invoke(owner_reply(raw, 10))

    def test_refuse_claimed_authority(self):
        for key, value in (("read_only", False), ("writes", 1), ("trial_authorized", True),
                           ("geometry_edit_authorized", True), ("health", "healthy")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "invalid_brief_source"):
                invoke(owner_reply(dict(self.bounded, **{key: value}), 10))


if __name__ == "__main__":
    unittest.main()
