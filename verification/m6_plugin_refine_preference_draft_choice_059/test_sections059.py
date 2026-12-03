"""Check optional paired-section routing and the independently sourced deltas."""
from contextlib import nullcontext
from time import perf_counter_ns
import unittest
from unittest.mock import Mock, patch

from human_eye_plugin import local_refine_bilateral_change as change
from human_eye_plugin.local_refine import LocalRefinement


def line(sag, maximum):
    return {"status": "measured", "center_sag_mm": sag, "center_source": {},
            "nasal_half_maximum": {"status": "measured", "outward_above_own_chord_mm": maximum},
            "nasal_crest": {"status": "unknown"}}


class PairedSectionTests(unittest.TestCase):
    def comparison(self, before, current):
        def scene(target):
            return {"blocks": {0: line(-.250, .250), 1: target}, "masks": {"reference": None, "target": None},
                    "angles": {"reference": None, "target": None}, "adjacent": {}, "front": None,
                    "polygons": (), "materials": ()}

        def section(blocks, _mask, _frame, _side, seed, *_args):
            result = blocks[seed]
            if result is None:
                raise change._Unknown("foreign_first_layer")
            return result

        limit = change._Budget(perf_counter_ns() + 1_000_000_000)
        with patch.object(change, "_section_result", side_effect=section) as proof:
            report = change._paired_sections(scene(before), scene(current), None, {"source_triangle": 1},
                                             {"reference_registered_triangle": 0}, 100., limit)
        self.assertEqual(proof.call_count, 4)
        self.assertTrue(all(call.args[-1] is limit for call in proof.call_args_list))
        return report

    def test_deltas_change_sign_on_swap_and_leave_equal_center_neutral(self):
        lower, higher = line(.057, .140), line(.057, .256)
        forward = self.comparison(higher, lower)
        reverse = self.comparison(lower, higher)
        self.assertEqual(forward["current"], reverse["before"])
        self.assertEqual(forward["before"], reverse["current"])
        self.assertAlmostEqual(forward["current"]["target_excess_sag_mm"], .307)
        self.assertAlmostEqual(forward["before"]["nasal_maximum_absolute_gap_mm"], .006)
        delta = forward["current_minus_before"]
        self.assertAlmostEqual(delta["target_nasal_maximum_height_mm"], -.116)
        self.assertAlmostEqual(delta["nasal_maximum_absolute_gap_mm"], .104)
        self.assertEqual(delta["target_excess_sag_mm"], 0.)
        self.assertEqual(reverse["current_minus_before"], {key: -value for key, value in delta.items()})

    def test_same_draft_has_zero_deltas(self):
        draft = line(.057, .256)
        result = self.comparison(draft, draft)
        self.assertEqual(result["status"], "measured")
        self.assertEqual(len(result["current_minus_before"]), 3)
        self.assertTrue(all(value == 0. for value in result["current_minus_before"].values()))

    def test_occluded_saved_side_has_no_substituted_deltas(self):
        report = self.comparison(line(.057, .256), None)
        self.assertEqual(report["status"], "unknown")
        self.assertEqual(report["before"]["target"]["status"], "measured")
        self.assertEqual(report["current"]["reference"]["status"], "measured")
        self.assertEqual(report["current"]["target"], {"status": "unknown", "reason": "foreign_first_layer"})
        self.assertEqual(report["current_minus_before"], {})


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.refinement = LocalRefinement.__new__(LocalRefinement)
        self.refinement.opposite_eye_live = False
        self.refinement.opposite_eye_change = True
        self.refinement.opposite_eye_ref = "pinned"
        self.refinement.session_id = "scope"
        self.refinement.spec = {"expected_input_sha256": "private"}
        self.refinement._deadline = lambda: 1000
        self.refinement.service = Mock(config={"enabled": True})
        self.refinement.service.host.transaction.side_effect = nullcontext
        self.refinement.service._read_source_identity.return_value = (None, {})
        self.arguments = {"op": "review", "preview_ref": "current", "profile_detail": "opposite_eye_change",
                          "reference_ref": "pinned", "measurement_detail": "sections", "session_id": "scope"}

    def test_sections_reaches_existing_host_route_with_original_deadline_and_pins(self):
        self.refinement._review_opposite_eye(self.arguments, "scope")
        self.refinement.service.host.local_refine.assert_called_once_with(
            {**self.arguments, "expected_input_sha256": "private", "deadline_ns": 1000})

    def test_unregistered_selection_or_unrelated_single_stage_cannot_use_sections(self):
        for overrides in ({"profile_detail": "opposite_eye"}, {"compared_file": "unregistered"}):
            with self.assertRaisesRegex(ValueError, "local_refine_operation_arguments_invalid"):
                self.refinement._review_opposite_eye({**self.arguments, **overrides}, "scope")
        failed = self.refinement._review_opposite_eye({**self.arguments, "reference_ref": "different"}, "scope")
        self.assertEqual(failed["bilateral_change"]["reason"], "opposite_eye_reference_mismatch_or_expired")
        self.assertTrue(failed["read_only"])
        self.assertEqual(failed["writes"], 0)
        self.refinement.service.host.local_refine.assert_not_called()


if __name__ == "__main__":
    unittest.main()
