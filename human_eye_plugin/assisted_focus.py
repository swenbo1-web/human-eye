"""One optional choice of a horizontal profile on a registered photograph.

The public menu contains no geometry, scores, file names, edit parameters or
historical data. A choice has meaning only in its original live photo session.
"""
from fractions import Fraction
from hashlib import sha256
import json

from ._strip_geometry import require

REGISTRATION = "m4.current_registration.v3"
POLICY = "assisted_horizontal"
INDICES = (4, 6, 8)
LABELS = tuple("ABCDEFGHI")
DECLINE = "skip"


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode("ascii")).hexdigest()


def _axis(box, axis, index):
    return float(box[axis] + Fraction((2 * index + 1) * (box[axis+2] - box[axis]), 26))


def menu_for(photo_ref, image_sha256, region):
    """Derive the menu from the random photo ticket and the owner-pinned box."""
    box = list(region)
    require(len(box) == 4 and all(type(v) is int for v in box)
            and all(0 <= box[k] < box[k+2] <= 4096 for k in (0, 1)), "invalid_assisted_region")
    labels = sorted(LABELS, key=lambda letter: _digest([photo_ref, letter]))
    body = dict(schema="m4.profile_menu.v1", region_xyxy_px=box,
                image_sha256=image_sha256, axis="x", decline=DECLINE,
                columns_x_px=[_axis(box, 0, i) for i in INDICES],
                rows_y_px=[_axis(box, 1, i) for i in INDICES],
                span_px=float(Fraction(4 * (box[2]-box[0]), 13)),
                rows=[labels[i:i+3] for i in range(0, 9, 3)])
    return dict(body, menu_id=_digest([photo_ref, body]))


def selection(menu, reply):
    """Return only a resolved grid address, never a model-supplied pixel."""
    require(type(reply) is dict and set(reply) == {"menu_id", "choice"}
            and type(reply["menu_id"]) is str and reply["menu_id"] == menu["menu_id"]
            and type(reply["choice"]) is str and reply["choice"] in (*LABELS, DECLINE),
            "invalid_assisted_choice")
    letter = reply["choice"]
    grid = None
    if letter != DECLINE:
        flat = [item for row in menu["rows"] for item in row]
        y, x = divmod(flat.index(letter), 3)
        grid = [INDICES[x], INDICES[y]]
    return dict(menu_id=menu["menu_id"], choice=letter, grid_xy=grid)


def check_line(menu, pick, observation):
    """Verify the selected station sequence independently of geometric ranking."""
    work = observation["work"]
    grid = pick["grid_xy"]
    require(work["policy"] == POLICY and work["selection"] == pick
            and work["front_probes"] == (0 if grid is None else 5), "wrong_assisted_work")
    if grid is None:
        require(observation["status"] == "unknown" and observation["reason"] == "agent_declined"
                and observation["point"] is None and work["checked_profiles"] == 0, "wrong_decline")
    elif observation["status"] == "observed":
        x, y = grid
        box = menu["region_xyxy_px"]
        pixels = [[_axis(box, 0, i), _axis(box, 1, y)] for i in range(x-2, x+3)]
        line = observation["profile"]
        require(line["image_axis"] == "x" and work["checked_profiles"] == 1
                and _digest([s["pixel"] for s in line["stations"]]) == _digest(pixels)
                and _digest(observation["point"]["pixel"]) == _digest(pixels[2]),
                "wrong_assisted_profile")
    else:
        require(observation["status"] == "unknown" and observation["point"] is None
                and observation["reason"] in ("no_eligible_front", "no_supported_profile",
                                              "no_verified_two_view_profile"), "wrong_assisted_unknown")
