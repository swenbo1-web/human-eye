"""Exercise the single extra check and the fail-closed attempt order."""
from unittest.mock import patch

import numpy as np

from human_eye_plugin import local_refine_continuous as stroke


POINTS = np.array(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)))
FACES = np.array(((0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)))
AXIS = np.array((0., 0., 1.))
RADIAL = np.array((0., .2, .3, .4))
ELIGIBLE = np.ones(4, bool)
SEEDS = np.array((.4, .2, .2, .2))
FIXED = np.zeros(4, bool)


def pass_at(degrees):
    return {"status": "pass", "max_increase_deg": degrees}


def fail_at(degrees):
    return {"status": "fail", "max_increase_deg": degrees}


UNKNOWN = {"status": "unknown", "reason": "native_neighbour_degenerate"}


def run(proofs, scales, expected, is_midpoint=False):
    with patch.object(stroke, "fold_evidence", side_effect=proofs) as verify:
        movement, trace = stroke.continuous_stroke(
            POINTS, FACES, AXIS, RADIAL, ELIGIBLE, SEEDS, FIXED,
            match="total", total_limit=1., peak_limit=.4, slope_limit=1., guard=lambda: None,
        )
    assert verify.call_count == len(scales)
    assert [row["scale"] for row in trace["attempts"]] == scales
    assert ("midpoint" in trace) is is_midpoint
    if expected is None:
        assert movement is None
        return None
    assert trace["selected_scale"] == expected
    assert np.isclose(movement.sum(), expected)
    assert movement.max() <= .4
    assert np.all(movement >= 0.)
    return movement


def check_deadline():
    class Expired(Exception):
        pass

    def guard():
        nonlocal checkpoints
        checkpoints += 1
        if checkpoints == 5:
            raise Expired

    checkpoints = 0
    with patch.object(stroke, "fold_evidence", side_effect=[fail_at(9.), pass_at(5.), pass_at(7.)]) as verify:
        try:
            stroke.continuous_stroke(
                POINTS, FACES, AXIS, RADIAL, ELIGIBLE, SEEDS, FIXED, match="total",
                total_limit=1., peak_limit=.4, slope_limit=1., guard=guard,
            )
        except Expired:
            assert verify.call_count == 3
        else:
            raise AssertionError("Deadline after the extra check must propagate")


if __name__ == "__main__":
    full = run([pass_at(2.)], [1.], 1.)
    middle = run([fail_at(13.), fail_at(8.75), pass_at(4.3), pass_at(6.5)],
                 [1., .5, .25, .375], .375, True)
    assert np.allclose(middle, full * .375)
    for outcome in (fail_at(9.8), pass_at(7.998), UNKNOWN):
        kept = run([fail_at(13.), pass_at(6.2), outcome], [1., .5, .75], .5, True)
        assert np.array_equal(kept, full * .5)
    # The original 0.005-degree reserve can itself prove the upper rejection.
    run([pass_at(7.998), pass_at(5.), pass_at(7.)], [1., .5, .75], .75, True)
    run([{"status": "fail", "reason": "native_neighbour_flipped"}, pass_at(5.)], [1., .5], .5)
    run([fail_at(10.), UNKNOWN], [1., .5], None)
    run([fail_at(10.)] * 4, [1., .5, .25, .125], None)
    check_deadline()
    print("One midpoint at most, original limit and reserve, lower fallback, unknown/flip, and deadline verified")
