from copy import deepcopy
from time import perf_counter_ns
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from human_eye_plugin.blender_host import BlenderSceneHost
from human_eye_plugin.contour_rank import exchange_first_look_outline


def _region(kind, triangle, *, source_uid="current", support=True):
    witness = {"yaw": 0, "pixel_rc": [20, triangle], "triangle": triangle, "polygon": triangle,
               "source_object_id": "object", "source_uid": source_uid, "xyz_world": [1., 0., .5]}
    return {"kind": kind, "status": "suggested_review", "artistic_defect_confirmed": False,
            "witnesses": [witness], "same_surface_other_views": [], "unavailable_samples": [],
            "_independent_detection_yaws": [0, 25], "_surface_support": {
                "comparisons": [{"yaw": 25, "supported": support}]}}


def _contract():
    outline = "localized_outline_turn"
    recess = "local_recess_of_visible_surface"
    old = [_region(kind, i) for i, kind in enumerate((outline, recess, outline, outline), 1)]
    supplied = _region(outline, 9)
    merged = [*old, supplied]
    additional = {key: value for key, value in supplied.items() if not key.startswith("_")}
    audit = {"selected_pool": "supplemental", "selected_merged_ordinal": 5,
             "selected_drop_reason": "per_kind_detail_limit", "nearest_issued_row_gap": 2,
             "opposing_contour": {"decision": "adopted", "selected_pool": "supplemental",
                                  "retained_decision": "no_proven_opposite_contour",
                                  "selected_merged_ordinal": 5,
                                  "qualified_merged_ordinals": [5], "qualified_detail_ordinals": [],
                                  "selected_rows": [16, 19, 25], "path_attempts": 3}}
    return merged, old.copy(), old, additional, audit


class FirstLookOutlineExchangeTests(unittest.TestCase):
    def test_swap_keeps_real_prompt_and_pending_material_at_same_budget(self):
        for reverse in (False, True):
            with self.subTest(outline_second=reverse):
                merged, details, first, old_extra, audit = _contract()
                if reverse:
                    first[0], first[1] = first[1], first[0]
                prior = first.copy()
                positional = int(reverse)
                proof = deepcopy(audit["opposing_contour"])
                actual, pending = exchange_first_look_outline(merged, details, first, old_extra, audit)
                self.assertEqual(first, prior)
                self.assertEqual(len(actual), 4)
                self.assertIs(actual[positional], old_extra)
                for slot in set(range(4)) - {positional}:
                    self.assertIs(actual[slot], first[slot])
                self.assertIs(pending["witnesses"], first[positional]["witnesses"])
                self.assertIs(pending["same_surface_other_views"], first[positional]["same_surface_other_views"])
                self.assertTrue(all(not key.startswith("_") for key in pending))
                self.assertEqual(audit["selected_pool"], "displaced_first_look")
                self.assertEqual(audit["selected_detail_ordinal"], 1)
                self.assertNotIn("selected_merged_ordinal", audit)
                self.assertEqual(audit["opposing_contour"], proof)
                decision = audit["first_look_exchange"]
                self.assertEqual(decision["promoted_merged_ordinal"], 5)
                self.assertIsNone(decision["promoted_detail_ordinal"])
                self.assertEqual(decision["displaced_merged_ordinal"], 1)
                self.assertEqual(decision["first_reply_ordinal"], positional + 1)
                self.assertEqual(decision["promoted_anchor"]["triangle"], 9)
                self.assertEqual(decision["displaced_anchor"]["triangle"], 1)

    def test_unproved_ambiguous_exhausted_or_priority_retained_leave_original_roles(self):
        for reason, delta in (
            ("no_proven_opposite_contour", {}),
            ("multiple_proven_regions", {"qualified_merged_ordinals": [5, 6]}),
            ("row_attempt_limit", {"path_attempts": 32}),
            ("adopted", {"retained_decision": "adopted", "qualified_detail_ordinals": [3]}),
            ("adopted", {"selected_rows": [16, 16, 19]}),
        ):
            with self.subTest(reason=reason, delta=delta):
                merged, details, first, extra, audit = _contract()
                audit["opposing_contour"].update(decision=reason, **delta)
                raw = deepcopy(audit)
                actual, pending = exchange_first_look_outline(merged, details, first, extra, audit)
                self.assertIs(actual, first)
                self.assertIs(pending, extra)
                self.assertEqual(audit, raw)

    def test_incomplete_roster_single_kind_or_uncorroborated_recess_cannot_exchange(self):
        for condition in ("incomplete", "single_kind", "unsupported", "one_view", "already_retained", "wrong_source"):
            with self.subTest(condition=condition):
                merged, details, first, extra, audit = _contract()
                if condition == "incomplete":
                    first.pop()
                elif condition == "single_kind":
                    first[1]["kind"] = first[0]["kind"]
                elif condition == "unsupported":
                    first[1]["_surface_support"]["comparisons"][0]["supported"] = False
                elif condition == "one_view":
                    first[1]["_independent_detection_yaws"] = [0]
                elif condition == "already_retained":
                    details.append(merged[-1])
                else:
                    extra["witnesses"][0]["source_uid"] = "another-instance"
                actual, pending = exchange_first_look_outline(merged, details, first, extra, audit)
                self.assertIs(actual, first)
                self.assertIs(pending, extra)
                self.assertNotIn("first_look_exchange", audit)

    def test_cancelled_exchange_keeps_original_selection_and_audit(self):
        merged, details, first, extra, audit = _contract()
        raw = deepcopy(audit)

        def expired():
            raise TimeoutError("expired")

        with self.assertRaises(TimeoutError):
            exchange_first_look_outline(merged, details, first, extra, audit, expired)
        self.assertEqual(audit, raw)

    def test_normal_lease_signs_only_four_and_follows_current_pending_material_once(self):
        merged, details, first, extra, audit = _contract()
        actual, pending = exchange_first_look_outline(merged, details, first, extra, audit)
        fixture = [{key: value for key, value in row.items() if not key.startswith("_")} for row in actual]
        _, native = BlenderSceneHost.__new__(BlenderSceneHost)._whole_shape_modules()
        issued = native._sign_regions(fixture, "same-source")
        refs = tuple(row["evidence_ref"] for row in issued)
        self.assertEqual(len(set(refs)), 4)
        self.assertEqual(issued[0]["witnesses"][0]["triangle"], 9)
        visible = [SimpleNamespace(session_uid="current")]
        binding = {"generation": 3}
        lease = {"initial_refs": refs, "regions": dict(zip(refs, issued, strict=True)),
                 "pending_continuation": pending, "first_look_source": binding, "binding": binding,
                 "source_object_id": "object", "source_uid": "current", "scene_units_to_m": 1.}
        host = SimpleNamespace(_whole_shape_lease=lease, object_id=lambda obj: "object")
        deadline = perf_counter_ns() + 8_000_000_000
        with patch.object(native, "_current_source", return_value=(None, 1., visible, {"generation": 4})):
            with self.assertRaisesRegex(ValueError, "whole_shape_continuation_reference_not_current"):
                native._continue(host, deadline, refs[0])
        self.assertEqual(set(lease["regions"]), set(refs))
        with self.assertRaises(TimeoutError):
            native._continue(host, perf_counter_ns() - 1, refs[0])
        self.assertIn("pending_continuation", lease)
        with patch.object(native, "_current_source", return_value=(None, 1., visible, binding)):
            returned = native._continue(host, deadline, refs[0])
            again = native._continue(host, deadline, refs[1])
            fifth, = returned["candidates"]
            self.assertEqual(again["candidates"], [fifth])
            with self.assertRaisesRegex(ValueError, "whole_shape_continuation_reference_not_current"):
                native._continue(host, deadline, fifth["evidence_ref"])
        self.assertEqual(len(lease["regions"]), 5)
        self.assertEqual(fifth["first_surface"]["source_triangle_index"], 1)
        self.assertIs(lease["regions"][fifth["evidence_ref"]]["witnesses"], pending["witnesses"])
        self.assertNotIn("pending_continuation", lease)
        for result in (returned, again):
            self.assertFalse(any(result["work"][key] for key in (
                "new_grid_rays", "reread_scene_rays", "new_render_count")))


if __name__ == "__main__":
    unittest.main()
