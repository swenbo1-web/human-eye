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
GRID_REGISTRATION = "m4.current_registration.v4"
GRID_POLICY = "assisted_grid"
GRID_INDICES = (2, 4, 6, 8, 10)
GRID_LABELS = tuple(f"{row}{col}" for row in "ABCDE" for col in range(1, 6))
MENUS = {POLICY: "m4.profile_menu.v1", GRID_POLICY: "m4.profile_menu.v2"}
REGISTRATIONS = {REGISTRATION: POLICY, GRID_REGISTRATION: GRID_POLICY}
DECLINE = "skip"


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode("ascii")).hexdigest()


def _axis(box, axis, index):
    return float(box[axis] + Fraction((2 * index + 1) * (box[axis+2] - box[axis]), 26))


def indices(policy):
    require(policy in MENUS, "invalid_assisted_policy")
    return GRID_INDICES if policy == GRID_POLICY else INDICES


def labels(policy):
    require(policy in MENUS, "invalid_assisted_policy")
    return GRID_LABELS if policy == GRID_POLICY else LABELS


def menu_policy(menu):
    for policy, schema in MENUS.items():
        if menu.get("schema") == schema:
            return policy
    require(False, "unknown_assisted_menu")


def menu_for(photo_ref, image_sha256, region, *, policy=POLICY):
    """Derive the menu from the random photo ticket and the owner-pinned box."""
    box = list(region)
    require(len(box) == 4 and all(type(v) is int for v in box)
            and all(0 <= box[k] < box[k+2] <= 4096 for k in (0, 1)), "invalid_assisted_region")
    steps = indices(policy)
    side = len(steps)
    # v3 keeps the exact historical randomized menu. In v4 the model only
    # needs a row and a column. The underlying ticket still changes per photo.
    ordered = (sorted(LABELS, key=lambda letter: _digest([photo_ref, letter]))
               if policy == POLICY else GRID_LABELS)
    body = dict(schema=MENUS[policy], region_xyxy_px=box,
                image_sha256=image_sha256, axis="x", decline=DECLINE,
                columns_x_px=[_axis(box, 0, i) for i in steps],
                rows_y_px=[_axis(box, 1, i) for i in steps],
                span_px=float(Fraction(4 * (box[2]-box[0]), 13)),
                rows=[list(ordered[i:i+side]) for i in range(0, len(ordered), side)])
    return dict(body, menu_id=_digest([photo_ref, body]))


def selection(menu, reply):
    """Return only a resolved grid address, never a model-supplied pixel."""
    policy = menu_policy(menu)
    require(type(reply) is dict and set(reply) == {"menu_id", "choice"}
            and type(reply["menu_id"]) is str and reply["menu_id"] == menu["menu_id"]
            and type(reply["choice"]) is str and reply["choice"] in (*labels(policy), DECLINE),
            "invalid_assisted_choice")
    letter = reply["choice"]
    grid = None
    if letter != DECLINE:
        flat = [item for row in menu["rows"] for item in row]
        steps = indices(policy)
        y, x = divmod(flat.index(letter), len(steps))
        grid = [steps[x], steps[y]]
    return dict(menu_id=menu["menu_id"], choice=letter, grid_xy=grid)


def check_line(menu, pick, observation):
    """Verify the selected station sequence independently of geometric ranking."""
    work = observation["work"]
    grid = pick["grid_xy"]
    require(work["policy"] == menu_policy(menu) and work["selection"] == pick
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
