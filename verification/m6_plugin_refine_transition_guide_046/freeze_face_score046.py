"""Bind the prewritten independent controlled Face fixture to the private scorer."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

import score046 as score


def edge_connected_counts(faces):
    by_edge = defaultdict(set)
    for index, (a, b, c) in enumerate(np.sort(faces, axis=1)):
        for edge in ((a, b), (a, c), (b, c)):
            by_edge[edge].add(index)
    adjacent = defaultdict(set)
    for uses in by_edge.values():
        for index in uses:
            adjacent[index].update(uses)
    pending, sizes = set(range(len(faces))), []
    while pending:
        stack, size = [pending.pop()], 0
        while stack:
            cell = stack.pop()
            size += 1
            next_cells = adjacent[cell] & pending
            pending.difference_update(next_cells)
            stack.extend(next_cells)
        sizes.append(size)
    return sorted(sizes, reverse=True)


def bind(root, destination):
    qualified_file = root / "QUALIFIED.json"
    qualified = score.read(qualified_file)
    score.check(qualified["status"] == "pass" and qualified["candidate_runs"] == 0,
                "Scoring requires the controlled fixture independent of candidate work")
    prewrite_file = score.verified(qualified["private_preregistration"])
    prewrite = score.read(prewrite_file)
    public_file = score.verified(qualified["public_config"])
    public = score.read(public_file)
    # Both source captures are tied to the same damaged mesh. Only one is the
    # saved-file reopen. The untouched healthy instance remains score-side.
    captures = []
    for number, stage in enumerate(("write_and_read", "independent_reopen")):
        capture = root / "private" / stage / "NATIVE.json"
        row = score.read(capture)
        process = score.read(score.verified(qualified["process_receipts"][("writer", "reopen")[number]]))
        score.check(row["pid"] == process["pid"] == qualified["separate_pids"][number]
                    and process["exit_code"] == 0 and process["completed"] and process["source_unchanged"]
                    and row["geometry_sha256"] == public["base_geometry_sha256"]
                    and row["damaged_blend"] == qualified["damaged_blend"],
                    "Fixture write and native reread do not share the declared source or pose")
        captures.append((score.pin(capture), score.pin(score.verified(row["array_file"]))))
    score.check(len(set(qualified["separate_pids"])) == 2
                and captures[1][0] == qualified["private_endpoint"],
                "Separate saved-file readback was not independently witnessed")
    _, truth = score.native(prewrite["pristine_native_array"])
    triangles = truth["triangles"]
    guide_file = score.verified(public["transition_guide"])
    guide = score.read(guide_file)
    public_support = score.line_faces(guide, triangles)
    frozen_line = prewrite["guide_line"]
    score.check(guide["vertices"] == frozen_line["vertex_ids"], "Public guide moved from the prewritten line")
    adjacent = set()
    for edge, incident in zip(frozen_line["edges"], frozen_line["edge_faces"], strict=True):
        actual = np.flatnonzero(np.isin(triangles, edge).sum(axis=1) == 2).tolist()
        score.check(actual == incident, "Private source-face witness no longer matches its full mesh edge")
        adjacent.update(actual)
    score.check(set(public_support) <= adjacent, "Public support tags do not belong to the evaluated guide")
    marks = [{**row, "target_world": (np.asarray(row["barycentric"]) @ truth["world"][triangles[row["triangle"]]]).tolist()}
             for row in prewrite["markers"]]
    registration_file = score.verified(public["registration"])
    registration = score.read(registration_file)
    allowed = set(registration["transition_vertices"])
    hard = set().union(*[set(rows) for rows in registration["hard_regions"].values()])
    fixed = sorted((set(range(len(truth["world"]))) - allowed) | hard)
    seed = prewrite["score_seed_face_ids"]
    score.check(np.isin(triangles[seed], prewrite["scoring_rows"]).all(),
                "A scoring face crosses the independently preregistered scoring footprint")
    retained = score.denominator(triangles, truth["world"], seed, [m["triangle"] for m in marks],
                                 sorted(adjacent), registration["units_m"] * 1000)["face_ids"]
    spec = {
        "id": "controlled_face_046", "before": captures[1][1], "truth": prewrite["pristine_native_array"],
        "score_seed_face_ids": seed, "marks": marks, "guide_face_ids": sorted(adjacent),
        "fixed_vertices": fixed, "units_m": registration["units_m"],
        "outward_world": registration["view_direction_outward"],
        "same_state_repeat_groups": [[captures[0][1], captures[1][1]]],
        "source_process_pins": {"fixture": score.pin(qualified_file), "before_capture_pair": [x[0] for x in captures],
                                "process_receipts": qualified["process_receipts"]},
        "private_prewrite": score.pin(prewrite_file), "public_guide_receipt": score.pin(guide_file),
        "public_support_rows": public_support, "independent_registered_pose": score.pin(registration_file),
        "retained_edge_connected_component_sizes": edge_connected_counts(triangles[retained]),
        "preregistration_adapter": score.pin(__file__),
        "deduction": "Both original native faces incident to every guide edge, all their corners, and mark faces/corners.",
    }
    destination.mkdir(parents=True, exist_ok=False)
    spec_path = destination / "PRIVATE_SCORE_SPEC.json"
    score.put(spec_path, spec)
    frozen = destination / "PRIVATE_SCORE_FREEZE.json"
    score.freeze(spec_path, frozen)
    return score.pin(frozen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_root", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    print(bind(options.fixture_root, options.output))
