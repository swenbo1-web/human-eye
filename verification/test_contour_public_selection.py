"""Publication uses the verified order of the retained surface details."""

import unittest

from human_eye_plugin.contour_rank import MAX_PUBLIC_REGIONS, _select_public


RECESS = "local_recess_of_visible_surface"
OUTLINE = "localized_outline_turn"


def detail(x, *, kind=RECESS, footprint=None, detections=3):
    center = [x, 0., 0.]
    return {"kind": kind, "sign": -1, "representative_world": center,
            "_footprint": [center if footprint is None else [footprint, 0., 0.]],
            "_priority": (1, 1, detections, .03)}


class TestContourPublicSelection(unittest.TestCase):
    def test_keep_stronger_retained_details_ahead_of_another_supported_kind(self):
        details = [detail(i / 5, detections=2 if i == 3 else 3) for i in range(4)]
        details.append(detail(.8, kind=OUTLINE, detections=2))
        self.assertEqual(_select_public(details, 1.), details[:4])

    def test_keep_outline_when_evidence_ranks_it_in_the_first_four(self):
        details = [detail(0.), detail(.2, kind=OUTLINE), detail(.4), detail(.6)]
        selected = _select_public(details, 1.)
        self.assertEqual(selected, details)
        self.assertIs(selected[1], details[1])

    def test_suppress_near_anchor_and_overlapping_footprint_and_backfill(self):
        first = detail(0., footprint=.03)
        near_anchor = detail(.02, kind=OUTLINE)
        overlapping_footprint = detail(.08, footprint=.031)
        regions = [detail(x) for x in (.2, .4, .6, .8)]
        self.assertEqual(
            _select_public([first, near_anchor, overlapping_footprint, *regions], 1.),
            [first, *regions[:3]],
        )

    def test_keep_empty_short_and_tied_lists_in_existing_order(self):
        details = [detail(i / 5) for i in range(MAX_PUBLIC_REGIONS + 1)]
        for count in range(len(details) + 1):
            with self.subTest(retained_count=count):
                self.assertEqual(_select_public(details[:count], 1.), details[:min(count, MAX_PUBLIC_REGIONS)])


if __name__ == "__main__":
    unittest.main()
