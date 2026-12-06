"""Select a second look using only registered witnesses in the fixed merged pool."""
from math import dist, isfinite, log, sqrt
from statistics import median

RECESS = "local_recess_of_visible_surface"
VISIBLE = "verified_visible_native_surface"
MAX_MERGED_GROUPS = 48
TIE = 1e-12


def _real(value):
    return type(value) in (int, float) and isfinite(value)


def _sequence(value, length):
    return isinstance(value, (list, tuple)) and len(value) == length


def _instance(point):
    return point["source_object_id"], point["source_uid"]


def _identity(point):
    return (*_instance(point), point["triangle"], point["polygon"], tuple(point["vertices"]),
            tuple(point["barycentric"]), tuple(point["xyz_world"]))


def _address(point):
    if not isinstance(point, dict):
        return None
    pixel = point.get("pixel_rc")
    yaw = point.get("yaw")
    if type(yaw) is int and _sequence(pixel, 2) and all(type(v) is int for v in pixel):
        return yaw, *pixel
    return None


def _valid_yaw_view(yaw, views):
    view = views.get(str(yaw))
    if (not isinstance(view, dict) or view.get("yaw_degrees", yaw) != yaw
            or not all(type(view.get(n)) is int and view[n] > 0 for n in ("width", "height"))
            or not _real(view.get("world_step_per_pixel")) or view["world_step_per_pixel"] <= 0):
        return None
    return view


def _point_valid(point, views):
    address = _address(point)
    if address is None or point.get("status") != VISIBLE:
        return False
    yaw, row, col = address
    view = _valid_yaw_view(yaw, views)
    if (view is None or not 0 <= row < view["height"] or not 0 <= col < view["width"]
            or any(type(point.get(n)) not in (str, int) or point[n] == "" for n in ("source_object_id", "source_uid"))
            or any(type(point.get(n)) is not int or point[n] < 0 for n in ("triangle", "polygon"))):
        return False
    pitch = view["world_step_per_pixel"]
    if "meters_per_pixel" in point and (not _real(point["meters_per_pixel"]) or point["meters_per_pixel"] != pitch):
        return False
    return (all(_sequence(point.get(n), 3) and all(_real(v) for v in point[n])
                for n in ("barycentric", "xyz_world"))
            and _sequence(point.get("vertices"), 3)
            and all(type(i) is int and i >= 0 for i in point["vertices"]))


def _witnesses(group):
    for name in ("witnesses", "cross_view_witnesses"):
        values = group.get(name)
        if isinstance(values, (tuple, list)):
            yield from values


def _measure(g, views):
    key = g.get("key")
    info = {"ordinal": g["ordinal"], "key": key, "status": None, "reference": None, "pitch": None,
            "D": None, "S": None, "extent_span_px": None, "peer_ordinals": [], "peers": [], "peer_medians": None,
            "score": None, "within_pool_rank": None, "protected_comparisons": [], "selection_status": None}

    def ended(status):
        return {**info, "status": status}

    if not isinstance(key, (tuple, list)) or len(key) < 4 or key[1] != RECESS:
        return ended("not_local_recess_kind")
    yaw, _, row, col = key[:4]
    if any(type(v) is not int for v in (yaw, row, col)):
        return ended("invalid_registered_group_key")
    camera = _valid_yaw_view(yaw, views)
    if camera is None or not 0 <= row < camera["height"] or not 0 <= col < camera["width"]:
        return ended("invalid_registered_group_key")
    centre = (yaw, row, col)
    witnesses = []
    for point in _witnesses(g):
        if _address(point) == centre and point.get("status") == VISIBLE and not any(point == p for p in witnesses):
            witnesses.append(point)
    info["unique_native_center_claims"] = len(witnesses)
    if not witnesses:
        return ended("no_native_center_witness_at_exact_key")
    if not all(_point_valid(point, views) for point in witnesses):
        return ended("invalid_native_center_witness")
    if len({_identity(point) for point in witnesses}) != 1:
        return ended("competing_native_center_source_identities")

    proposal = g.get("proposal")
    if not isinstance(proposal, dict):
        return ended("missing_original_proposal")
    h = proposal.get("amount_world")
    extent = proposal.get("extent_px")
    if not _real(h) or h <= 0:
        return ended("nonpositive_or_nonfinite_original_prominence")
    if (not _sequence(extent, 4) or any(type(v) is not int for v in extent)
            or extent[0] > extent[2] or extent[1] > extent[3]):
        return ended("malformed_inclusive_original_extent")
    width = extent[2] - extent[0] + 1
    height = extent[3] - extent[1] + 1
    pitch = camera["world_step_per_pixel"]
    try:
        d = 1 + h / pitch
        s = 1 + h / (pitch * sqrt(width * height))
    except (OverflowError, ZeroDivisionError):
        return ended("nonfinite_original_prominence_ratio")
    if not (isfinite(d) and isfinite(s)):
        return ended("nonfinite_original_prominence_ratio")
    info.update(reference=witnesses[0], pitch=pitch, amount_world=h, D=d, S=s, extent_span_px=[width, height])
    return ended("bound")


def _distance_squared(left, right):
    deltas = (a - b for a, b in zip(left["xyz_world"], right["xyz_world"], strict=True))
    return sum(v * v for v in deltas)


def _score(bound):
    for row in bound:
        focus = row["reference"]
        neighbors = []
        for other in bound:
            peer = other["reference"]
            if row is other or _instance(focus) != _instance(peer) or focus["triangle"] == peer["triangle"]:
                continue
            squared = _distance_squared(focus, peer)
            threshold = 4 * max(row["pitch"], other["pitch"])
            # Use the Euclidean gate, then the squared metric for the specified ordering.
            if not isfinite(squared) or dist(focus["xyz_world"], peer["xyz_world"]) <= threshold:
                continue
            neighbors.append((squared, other["ordinal"], other))
        peers = sorted(neighbors)[:5]
        row["peer_ordinals"] = [peer["ordinal"] for _, _, peer in peers]
        row["peers"] = [{"ordinal": peer["ordinal"], "distance_squared": squared, "D": peer["D"], "S": peer["S"]}
                        for squared, _, peer in peers]
        if len(peers) < 3:
            row["selection_status"] = "fewer_than_three_distinct_bound_peers"
            continue
        first = median(peer["D"] for _, _, peer in peers)
        second = median(peer["S"] for _, _, peer in peers)
        row["peer_medians"] = {"D": first, "S": second}
        log_d, log_s = log(row["D"] / first), log(row["S"] / second)
        row["log_prominence_against_peers"] = {"D": log_d, "S": log_s}
        row["score"] = min(log_d, log_s)


def _by_score(rows):
    """Rank tolerance bands against their best value and then the archived ordinal."""
    ordered = sorted(rows, key=lambda v: (-v["score"], v["ordinal"]))
    ranked = []
    start = 0
    while start < len(ordered):
        best = ordered[start]["score"]
        end = start + 1
        while end < len(ordered) and best - ordered[end]["score"] <= TIE:
            end += 1
        ranked.extend(sorted(ordered[start:end], key=lambda v: v["ordinal"]))
        start = end
    return ranked


def _anchor(intent, views, step):
    ref = intent.get("reference")
    result = {"step": step, "key": intent.get("original_region_key"), "reference": ref, "pitch": None, "status": None}
    if "reference" not in intent:
        return {**result, "status": "unbound_original_reference"}
    if ref is None:
        return {**result, "status": "empty_original_reference"}
    if not _point_valid(ref, views):
        return {**result, "status": "unbound_original_reference"}
    view = _valid_yaw_view(ref["yaw"], views)
    if any(intent.get(field) is not None and intent[field] != view for field in ("view", "registered_view")):
        return {**result, "status": "unbound_original_reference"}
    return {**result, "status": "bound_original_reference", "pitch": view["world_step_per_pixel"]}


def _protected(reference, key, pitch, anchors):
    comparisons = []
    for protected in anchors:
        anchor = protected["reference"]
        if protected["status"] != "bound_original_reference":
            continue
        same_key = key is not None and protected["key"] is not None and key == protected["key"]
        same_face = _instance(reference) == _instance(anchor) and reference["triangle"] == anchor["triangle"]
        distance = dist(reference["xyz_world"], anchor["xyz_world"])
        radius = 4 * max(pitch, protected["pitch"])
        comparisons.append({"step": protected["step"], "same_group_key": same_key,
                            "same_instance_triangle": same_face, "distance_world": distance if isfinite(distance) else None,
                            "distance_cutoff": radius, "excluded": same_key or same_face or distance <= radius})
    return comparisons


def rank(pool, a_choices):
    """Return the one proposal or an exact keep-A instruction, without running optics."""
    groups = pool["groups"]
    views = pool["registered_views"]
    if (not isinstance(groups, list) or len(groups) > MAX_MERGED_GROUPS
            or any(type(group.get("ordinal")) is not int or group["ordinal"] != i for i, group in enumerate(groups, 1))
            or not isinstance(a_choices, (list, tuple)) or len(a_choices) != 3
            or not all(isinstance(intent, dict) for intent in a_choices)
            or not isinstance(views, dict)):
        raise ValueError("original bounded ordered pool or pre-open three choices are unavailable")
    rows = [_measure(group, views) for group in groups]
    measured = [row for row in rows if row["status"] == "bound"]
    _score(measured)
    full = _by_score([row for row in measured if row["score"] is not None])
    for position, row in enumerate(full, 1):
        row["within_pool_rank"] = position

    protected = [_anchor(a_choices[i], views, i + 1) for i in (0, 2)]
    incumbent = _anchor(a_choices[1], views, 2)
    incumbent.update(bound_ordinal=None, score=None, matching_ordinals=[], protected_comparisons=[])
    out = {"reason": None, "rows": rows, "protected": protected, "incumbent": incumbent, "selected": None,
           "eligible_ordinals": [], "threshold": None,
           "work": {"groups": len(groups), "bound_rows": len(measured), "scorable_rows": len(full),
                    "preselection_native_rays": 0}}

    def keep(reason):
        return {**out, "reason": reason}

    if any(anchor["status"] == "unbound_original_reference" for anchor in protected):
        for row in measured:
            row["selection_status"] = "unbound_protected_original_reference"
        return keep("unbound_protected_original_reference")
    eligible = []
    for row in measured:
        comparisons = _protected(row["reference"], row["key"], row["pitch"], protected)
        row["protected_comparisons"] = comparisons
        if any(c["excluded"] for c in comparisons):
            row["selection_status"] = "overlaps_protected_first_or_third"
        elif row["score"] is not None:
            row["selection_status"] = "eligible_distinct_scorable_group"
            eligible.append(row)
    out["eligible_ordinals"] = [row["ordinal"] for row in _by_score(eligible)]

    if incumbent["status"] == "unbound_original_reference":
        return keep("unbound_nonempty_original_second_reference")
    if incumbent["status"] == "empty_original_reference":
        if incumbent["key"] is not None:
            return keep("original_second_names_group_without_bound_reference")
        original_score = 0.
    else:
        key, ref = incumbent["key"], incumbent["reference"]
        if key is not None:
            matches = [row for row in rows if row["key"] == key]
            incumbent["binding"] = "original_region_key"
        else:
            matches = [row for row, group in zip(rows, groups, strict=True)
                       if any(_address(point) == _address(ref) and _point_valid(point, views)
                              and _identity(point) == _identity(ref) for point in _witnesses(group))]
            incumbent["binding"] = "unique_original_point_address_and_identity"
        incumbent["matching_ordinals"] = [row["ordinal"] for row in matches]
        if len(matches) != 1:
            return keep("incumbent_has_no_unique_original_recess_group")
        row, = matches
        incumbent["bound_ordinal"] = row["ordinal"]
        incumbent["score"] = row["score"]
        if row["score"] is None or row["status"] != "bound" or _instance(ref) != _instance(row["reference"]):
            return keep("incumbent_group_unscorable_or_unbound")
        comparisons = _protected(ref, row["key"], incumbent["pitch"], protected)
        incumbent["protected_comparisons"] = comparisons
        if any(c["excluded"] for c in comparisons) or row["selection_status"] == "overlaps_protected_first_or_third":
            return keep("incumbent_overlaps_protected_first_or_third")
        original_score = row["score"]

    threshold = max(0., original_score) + TIE
    out["threshold"] = threshold
    winners = _by_score([row for row in eligible if row["ordinal"] != incumbent["bound_ordinal"] and row["score"] > threshold])
    if not winners:
        return keep("no_strict_challenger_above_zero_and_incumbent")
    new = winners[0]
    new["selection_status"] = "selected_local_peer_challenger"
    return {**out, "reason": "strict_local_peer_challenger_selected",
            "selected": {"group": groups[new["ordinal"] - 1], "reference": new["reference"],
                         "score": new["score"], "pitch": new["pitch"]}}

