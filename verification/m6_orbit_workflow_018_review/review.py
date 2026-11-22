"""Recompute actual terminal edits, preview distortion and archived reference coverage."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def verify_file(path, identity):
    assert path.stat().st_size == identity["bytes"], path
    assert hashlib.sha256(path.read_bytes()).hexdigest() == identity["sha256"], path


def rgb(descriptor):
    path = Path(descriptor["path"])
    verify_file(path, descriptor)
    with Image.open(path) as image:
        return np.array(image.convert("RGB"), dtype=np.int16)


def preview_shape(receipt, original, triangles):
    ids = np.array(receipt["submitted_source_ids"])
    final = original.copy()
    final[ids] = np.array(receipt["actual_after_world"])
    moved = np.flatnonzero(np.any(final != original, axis=1))
    affected = np.flatnonzero(np.isin(triangles, moved).any(axis=1))
    topology = triangles[affected]
    initial_corners, final_corners = original[topology], final[topology]
    a = np.cross(initial_corners[:, 1] - initial_corners[:, 0], initial_corners[:, 2] - initial_corners[:, 0])
    b = np.cross(final_corners[:, 1] - final_corners[:, 0], final_corners[:, 2] - final_corners[:, 0])
    angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), np.sum(a*b, axis=1)))
    worst = int(np.argmax(angles))
    edges = np.unique(np.sort(np.concatenate([topology[:, [0, 1]], topology[:, [1, 2]], topology[:, [2, 0]]]), axis=1), axis=0)
    first, last = edges.T
    ratios = np.linalg.norm(final[last]-final[first], axis=1) / np.linalg.norm(original[last]-original[first], axis=1)
    return dict(moved=len(moved), triangles=len(angles), over_45_deg=int(np.sum(angles > 45)),
                over_90_deg=int(np.sum(angles > 90)), maximum_angle_deg=float(angles[worst]),
                worst_original_triangle=int(affected[worst]),
                worst_original_area=float(np.linalg.norm(a[worst])/2),
                median_original_area=float(np.median(np.linalg.norm(a, axis=1))/2),
                min_and_max_edge_length_ratio=[float(ratios.min()), float(ratios.max())])


def verify(root, historical_path):
    private = root / "private"
    index = read(root / "INDEX.json")
    for name, field in (("SEALED", "private_seal_sha256"), ("INVENTORY", "private_inventory_sha256")):
        assert hashlib.sha256((private / (name + ".json")).read_bytes()).hexdigest() == index[field]
    members = read(private / "INVENTORY.json")["files"]
    for member in members:
        verify_file(Path(member["path"]), member)
    for member in index["local_files"]:
        verify_file(root / member["path"], member)
    assert (private / "review/1.blend").read_bytes() == (private / "review/2.blend").read_bytes()

    with np.load(private / "acquisition/full.npz", allow_pickle=False) as initial, \
            np.load(private / "shared/input.npz", allow_pickle=False) as panel, \
            np.load(historical_path, allow_pickle=False) as historical:
        assert np.array_equal(panel["source_ids"], np.arange(len(initial["vertices_local"])))
        for key in ("poly_offsets", "poly_vertices", "matrix_world"):
            np.testing.assert_array_equal(initial[key], historical[key])
        raw_delta = historical["vertices_local"].astype(float) - initial["vertices_local"].astype(float)
        matrix = initial["matrix_world"][:3, :3].T
        distances = np.linalg.norm(raw_delta @ matrix, axis=1)
        editable = panel["I_ids"]
        outside = np.ones(len(raw_delta), dtype=bool)
        outside[editable] = False
        history = dict(changed=int(np.count_nonzero(distances)), changed_inside_I=int(np.count_nonzero(distances[editable])),
                       changed_outside_I=int(np.count_nonzero(distances[outside])),
                       squared_displacement_fraction_outside_I=float(np.sum(distances[outside]**2)/np.sum(distances**2)),
                       max_displacement_inside_I=float(max(distances[editable])))
        sealed = read(private / "SEALED.json")
        routes, actual_preview = {}, None
        for route, cell in sealed["assignment"]["opaque_cells"].items():
            session = private / "sessions" / cell
            with np.load(session / "final_read/v01/mesh.npz", allow_pickle=False) as final:
                for key in initial.files:
                    assert initial[key].tobytes() == final[key].tobytes(), (route, key)
            source = read(private / "consumers" / cell / "CONSUMER.json")
            lane = sealed["both_lanes"][route]
            cost = lane["cost"]
            wall = cost["endpoint_receipt_epoch"] - cost["model_dispatch_epoch"]
            assert math.isclose(wall, cost["prompt_to_artifacts_ready_wall_s"], abs_tol=1e-6)
            standalone = (wall + sealed["costs"]["C_measured_shared_s"] + sealed["costs"]["board_composition_s"]
                          + cost["isolated_session_preparation_wall_s"])
            assert math.isclose(standalone, cost["standalone_same_start_wall_s"], abs_tol=1e-6)
            routes[route] = dict(status=lane["outcome"]["status"], moves=0, tool_calls=source["tool_count"],
                                 completed_turns=source["model_turns_completed"], stream_retries=len(source["provider_retry_observations"]),
                                 lifecycle_pass=source["model_lifecycle_completed"], isolated_same_start_s=standalone,
                                 cli_completion_usage=source["usage"])
            registry = read(session / "payload_registry.json")
            for receipt_path in (session / "preview").glob("*/attempt00/draft/receipt.json"):
                receipt = read(receipt_path)
                payload_id = Path(receipt["submitted_payload"]["path"]).stem
                if registry[payload_id]["origin"] == "m6_preview":
                    assert actual_preview is None
                    actual_preview = preview_shape(receipt, initial["vertices_world"], initial["faces"])
        assert actual_preview is not None
    panels = read(private / "PRESENTATION_INPUT.json")["panels"]
    rendered = {label: {row["role"]: rgb(row["image"]) for row in items} for label, items in panels.items()}
    render_differences = {role: {label: int(np.count_nonzero(np.any(views[role] != before, axis=2)))
                                 for label, views in rendered.items() if label != "before"}
                          for role, before in rendered["before"].items()}
    return dict(inventory_members=len(members), terminal_geometry_equal_to_initial=True,
                terminal_blend_bytes_equal_between_samples=True, routes=routes, render_differences=render_differences,
                actual_m6_preview=actual_preview, historical_v23_geometry=history)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    parser.add_argument("historical_npz", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(verify(arguments.experiment, arguments.historical_npz), indent=2, allow_nan=False))
