"""Rank previously omitted, already witnessed regions with one extra opening."""
from collections import Counter
from math import dist
from statistics import median

VISIBLE = "verified_visible_native_surface"


def address(point):
    return (point["yaw"], *point["pixel_rc"])


def candidate_record(row, kind_counts):
    # Rank with existing observations only. Each camera/pixel is counted once.
    unique = {}
    for field in ("witnesses", "cross_view_witnesses"):
        for hit in row[field]:
            if hit["status"] == VISIBLE:
                unique.setdefault(address(hit), hit)
    if len(unique) < 3:
        return None
    support = sorted(unique.values(), key=address)
    by_direction = Counter(hit["yaw"] for hit in support)
    kind = row["key"][1]
    direction_count = sum(count >= 3 for count in by_direction.values())
    faces = {hit["triangle"] for hit in support}
    order = (kind_counts[kind], -direction_count, -len(faces), row["ordinal"])
    center = tuple(median(hit["xyz_world"][i] for hit in support) for i in range(3))
    primary = min(support, key=lambda hit: (dist(hit["xyz_world"], center), address(hit)))
    return {"original_ordinal": row["ordinal"], "original_key": row["key"],
            "kind_count_in_first_two": kind_counts[kind], "supported_directions": direction_count,
            "distinct_source_faces": len(faces), "sort_tuple": order,
            "primary": primary, "addresses": support}


def rank_omitted(body):
    retained = {tuple(row["key"]) for row in body["details"]}
    first_two = Counter(row["key"][1] for row in body["simulated_opens"])
    candidates = []
    for row in body["merged"]:
        if tuple(row["key"]) not in retained:
            item = candidate_record(row, first_two)
            if item is not None:
                candidates.append(item)
    return sorted(candidates, key=lambda row: row["sort_tuple"])
