"""Publication uses the verified order of the retained surface details."""

import unittest

from human_eye_plugin.blender_host import BlenderSceneHost
from human_eye_plugin.contour_rank import MAX_PUBLIC_REGIONS, _VISIBLE, _common_view_witnesses, _select_public


RECESS = "local_recess_of_visible_surface"
OUTLINE = "localized_outline_turn"


def detail(x, *, kind=RECESS, footprint=None, detections=3):
    center = [x, 0., 0.]
    return {"kind": kind, "sign": -1, "representative_world": center,
            "_footprint": [center if footprint is None else [footprint, 0., 0.]],
            "_priority": (1, 1, detections, .03)}


def recess(x, strength, *view_yaws):
    return {**detail(x), "sign": "behind_wider_local_surface", "status": "suggested_review",
            "artistic_defect_confirmed": False, "amount_world": strength, "mirror_local_contrast_world": strength,
            "checks": {"blocked_addresses": 0, "partly_obstructed": False},
            "_independent_detection_yaws": [0, 25],
            "_surface_support": {"comparisons": [{"supported": True, "yaw": 25}]},
            "_common_view_witnesses": dict.fromkeys(view_yaws)}


def hit(yaw, triangle=4, instance="current", vertices=(1, 2, 3)):
    return {"yaw": yaw, "status": _VISIBLE, "source_object_id": "subject", "source_uid": instance,
            "triangle": triangle, "vertices": list(vertices)}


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


class TestCurrentViewCoverage(unittest.TestCase):
    def test_later_recess_cannot_cross_an_uncovered_earlier_row_indirectly(self):
        first = recess(0., 1., -25, 0)
        middle = recess(.2, 2., 0)
        last = recess(.4, 3., 0, 25)
        self.assertEqual(_select_public([first, middle, last], 1.), [first, last, middle])

    def test_equal_coverage_keeps_metric_dominance_and_stable_ties(self):
        first = recess(0., 1., -25, 0)
        middle = recess(.2, 2., -25, 0)
        last = recess(.4, 2., -25, 0)
        self.assertEqual(_select_public([first, middle, last], 1.), [middle, last, first])

    def test_unverified_coverage_blocks_promotion(self):
        details = [recess(0., 1., 0), recess(.2, 2.), recess(.4, 3., -25, 0, 25)]
        self.assertEqual(_select_public(details, 1.), details)

    def test_reprojected_first_hit_needs_the_same_ordered_current_triangle(self):
        front = hit(0)
        right = hit(25, triangle=9)
        reobserved = hit(-25, triangle=9)
        votes = [{"direct": [front, hit(0, triangle=5)],
                  "alternate": [hit(-25, instance="old"), hit(-25, triangle=5), hit(-25, vertices=(2, 3, 1))]},
                 {"direct": [right], "alternate": [reobserved]}]
        evidence = _common_view_witnesses(votes, ("subject", "current"))
        self.assertEqual(evidence, {0: {"witness": front}, 25: {"witness": right},
                                    -25: {"witness": reobserved, "direct_anchor": right}})

    def test_production_host_loads_the_checked_ranker_and_producer(self):
        host = BlenderSceneHost.__new__(BlenderSceneHost)
        rank, producer = host._whole_shape_modules()
        self.assertTrue(callable(rank.select))
        self.assertTrue(callable(producer.observe))
        self.assertEqual(host._whole_shape_modules(), [rank, producer])


if __name__ == "__main__":
    unittest.main()
