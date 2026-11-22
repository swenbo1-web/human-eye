"""Recompute 016 image, geometry and timing comparisons after the blind review."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def check_file(path, record):
    data = path.read_bytes()
    assert len(data) == record["bytes"], path
    assert hashlib.sha256(data).hexdigest() == record["sha256"], path


def pixels(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"), dtype=np.int16)


def stats(first, second):
    delta = np.abs(first - second)
    return dict(rgb_channel_mae=float(delta.mean()),
                pixels_with_max_channel_delta_at_least_8=int(np.count_nonzero(delta.max(axis=2) >= 8)),
                pixels=int(delta.shape[0] * delta.shape[1]))


def review(root):
    private = root / "private"
    index = read(root / "INDEX.json")
    expected = index["private_evidence_sha256"]
    assert hashlib.sha256((private / "SEALED.json").read_bytes()).hexdigest() == expected
    sealed = read(private / "SEALED.json")
    check_file(private / "INVENTORY.json", sealed["inventory"])
    inventory = read(private / "INVENTORY.json")["files"]
    for row in inventory + index["files"]:
        check_file(root / row["path"], row)
    presentation = read(private / "PRESENTATION.json")
    full_frame = pixels(root / "review/01.png")
    views = {}
    for role, (left, top, right, bottom) in presentation["crops"].items():
        panels = {}
        for row in presentation["boards"]["full_frame"]["panel_pixel_boxes"]:
            if row["role"] == role:
                x1, y1, x2, y2 = row["box"]
                panels[row["panel"]] = full_frame[y1:y2, x1:x2]
        local = {key: frame[top:bottom, left:right] for key, frame in panels.items()}
        views[role] = dict(
            between_candidates=stats(local["1"], local["2"]),
            local_reference_mae={key: stats(local[key], local["reference"])["rgb_channel_mae"]
                                 for key in ("before", "1", "2")},
            full_reference_absolute_dn={key: int(np.abs(panels[key]-panels["reference"]).sum())
                                        for key in ("before", "1", "2")})

    assignments = sealed["assignment"]
    routes, coords = {}, {}
    for number, method in assignments["presentation"].items():
        run = private / "runs" / assignments["run_ids"][method]
        wall = read(run / "WALL.json")
        result = sealed["results"][method]
        assert wall["returncode"] == 0 and wall["wall_s"] == result["T_wall_s"]
        with np.load(run / "final_read/readback.npz", allow_pickle=False) as endpoint:
            coords[number] = endpoint["vertices_world"]
        for role, errors in views.items():
            assert errors["full_reference_absolute_dn"][number] == result["per_view_descriptive_absolute_RGB_DN_sum"][role]
        routes[number] = dict(method=method, wall_s=wall["wall_s"], blender_launches=result["Blend_launches"],
                              extra_probe_frames=result["extra_probe_frames"])

    with np.load(private / "shared/geometry.npz", allow_pickle=False) as current:
        editable = current["I_ids"]
        start = current["vertices_world"]
        ell = np.linalg.norm(start[current["local_edges"][:, 0]]-start[current["local_edges"][:, 1]], axis=1).mean()
        displacements = np.linalg.norm(coords["2"]-coords["1"], axis=1) / ell
        assert not np.any(displacements[np.setdiff1d(np.arange(len(start)), editable)])
    route_two = private / "runs" / assignments["run_ids"]["response"]
    update = read(route_two / "UPDATE.json")["update"]
    image_before = update["image_objective_before"]
    image_after = sealed["results"]["response"]["final_local_signed_RGB_squared"]
    measurement = sealed["measurement"]
    shared = read(private / "PREPARED.json")["shared_wall_s"]
    assert shared == measurement["C_s"]
    for number, route in routes.items():
        route["standalone_hot_wall_s"] = shared + route["wall_s"]
        assert math.isclose(route["standalone_hot_wall_s"], measurement[f"C_plus_T{number}_s"])
    baseline = routes["1"]["standalone_hot_wall_s"]
    added = routes["2"]["standalone_hot_wall_s"] - baseline
    assert math.isclose(added, measurement["difference_T2_minus_T1_s"])
    return dict(inventory_members=len(inventory), views=views, routes=routes, shared_wall_s=shared,
                extra_wall_s=added, response_percent_slower=100*added/baseline,
                shared_plus_two_route_walls_s=shared + sum(route["wall_s"] for route in routes.values()),
                rms_between_configs_over_ell=float(np.sqrt(np.mean(displacements[editable]**2))),
                maximum_between_configs_over_ell=float(displacements.max()), editable_points=len(editable),
                final_amplitude=update["parameters_final"][-1],
                local_image_squared_error_before=image_before, local_image_squared_error_after=image_after,
                local_image_squared_error_improvement_fraction=1-image_after/image_before)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("experiment", type=Path)
    print(json.dumps(review(args.parse_args().experiment), indent=2, allow_nan=False))
