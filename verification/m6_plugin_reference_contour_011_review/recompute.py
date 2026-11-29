"""Read the sealed 011 files without Blender. Run from any checkout with NumPy and Pillow."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def alpha(path):
    with Image.open(path) as image:
        assert image.mode == "RGBA"
        return np.asarray(image)[:, :, 3] >= 128


def outer_pixels(image, rows, clip, side):
    left, _, right, _ = clip
    band = image[rows, left:right]
    assert band.any(axis=1).all()
    if side == 1:
        return right - 1 - np.argmax(band[:, ::-1], axis=1)
    return left + np.argmax(band, axis=1)


def screen_coordinates(world, camera):
    width, height = camera["resolution"]
    transform = np.asarray(camera["matrix_clip"]) @ np.linalg.inv(camera["matrix_world"])
    homogeneous = np.column_stack((world, np.ones(len(world)))) @ transform.T
    xy = homogeneous[:, :2] / homogeneous[:, 3, None]
    return (xy[:, 0] + 1) * width / 2, (1 - xy[:, 1]) * height / 2


def edge_envelope(x, y, edges, rows, side):
    a, b = edges.T
    low, high = np.minimum(y[a], y[b]), np.maximum(y[a], y[b])
    values = []
    for row in rows + .5:
        hit = (low <= row) & (row < high)
        start, end = a[hit], b[hit]
        t = (row - y[start]) / (y[end] - y[start])
        hits = x[start] + t * (x[end] - x[start])
        values.append(hits.max() if side == 1 else hits.min())
    return np.asarray(values)


def projected_contour(world, triangles, camera, rows, side):
    """Compute projected triangle/row intersections without rasterization."""
    edges = np.vstack([triangles[:, (0, 1)], triangles[:, (1, 2)], triangles[:, (2, 0)]])
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    return edge_envelope(*screen_coordinates(world, camera), edges, rows, side)


def exposed_vertex_diagnostic(before, camera, info, reference, rows, target, allowed):
    """Public single-pixel test, then independently score its support without producing an edit."""
    candidate = info["top_candidates"][0]
    side = candidate["edge"]
    outward = 1 if side else -1
    assert candidate["correction_sign"] == -outward
    x, y = screen_coordinates(before["world"], camera)
    x0, y0, x1, y1 = candidate["window"]
    in_window = (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
    ids = np.flatnonzero(in_window)
    raster_rows = np.floor(y[ids]).astype(int)
    band = reference[raster_rows]
    assert band.any(axis=1).all()
    boundary = band.shape[1] - np.argmax(band[:, ::-1], axis=1) if side else np.argmax(band, axis=1)
    public_set = np.zeros(len(x), dtype=bool)
    public_set[ids[outward * (x[ids] - boundary) > 1]] = True
    edges = before["edges"]
    fixed_edges = edges[~public_set[edges].any(axis=1)]
    fixed = edge_envelope(x, y, fixed_edges, rows, side)
    return {"public_support_vertices": int(public_set.sum()),
            "support_outside_scoring_domain": int((public_set & ~allowed).sum()),
            "pinned_native_edge_residual_lower_bound_px": float(np.maximum(outward * (fixed-target), 0).sum())}


def witness_vertices(before, focus):
    vertices = set()
    for item in focus["witnesses"]:
        face = item["source_triangle"]
        ids = before["triangles"][face]
        np.testing.assert_array_equal(ids, item["vertex_ids"])
        assert before["polygon_ids"][face] == item["source_polygon"]
        weights = np.asarray(item["barycentric"])
        assert abs(weights.sum() - 1) < 2e-5 and weights.min() >= -2e-5
        assert np.linalg.norm(weights @ before["world"][ids] - item["xyz_world"]) <= 2e-5
        vertices.update(ids.tolist())
    return sorted(vertices)


def cases(root):
    engineering = root / "engineering"
    truth = read(root / "fixtures/gen_002/private/TRUTH.json")
    allowed = np.load(truth["domain"]["path"])["permitted"]
    reference = alpha(Path(truth["reference"]["path"]))
    rows = np.asarray(truth["visible_deviation_rows"])
    clip, side = truth["evaluation_clip"], truth["plotting_side_column"]
    ref = outer_pixels(reference, rows, clip, side)
    points = np.asarray(truth["deviation_points_xy"])
    left, top, right, bottom = truth["normal_projection_bbox"]
    results = {}
    for version in ("original_001", "optimized_001"):
        slots = {}
        for name, slot in truth["slots"].items():
            path = engineering / version / name
            info = read(path / "analyze/ANALYSIS.json")
            wall = read(path / "CASE.json")["complete_ns"]
            result = {"status": info["status"], "wall_s": wall / 1e9,
                      "projection_s": info["timings_ns"]["project_and_compare_ns"] / 1e9}
            slots[name] = result
            if slot["occlusion"]:
                assert not (path / "analyze/result.blend").exists()
                result["saved"] = False
                continue
            with np.load(Path(slot["fixture_native"]["path"])) as before, np.load(path / "saved_readback/NATIVE.npz") as after:
                changed = np.flatnonzero(np.any(before["local"].view(np.uint32) != after["local"].view(np.uint32), axis=1))
                leaks = changed[~allowed[changed]]
                result.update(saved=True, changed=len(changed), outside=leaks.tolist())
                for key in ("loops", "polys", "edges"):
                    np.testing.assert_array_equal(before[key], after[key])
                if not slot["changed"]:
                    assert not len(changed)
                    continue
                now = alpha(path / "current_readback/FRONT.png")
                final = alpha(path / "saved_readback/FRONT.png")
                initial_edge = outer_pixels(now, rows, clip, side)
                final_edge = outer_pixels(final, rows, clip, side)
                distances = np.linalg.norm(after["world"][leaks] - before["world"][leaks], axis=1) * 1000
                focus = info["focus"]
                x0, y0, x1, y1 = focus["window"]
                covered = ((points[:, 0] >= x0) & (points[:, 0] < x1) &
                           (points[:, 1] >= y0) & (points[:, 1] < y1))
                direct = witness_vertices(before, focus)
                result.update(render_l1_before=int(abs(initial_edge - ref).sum()),
                              render_l1_after=int(abs(final_edge - ref).sum()),
                              covered=int(covered.sum()), total=len(points),
                              box_fraction=(x1-x0)*(y1-y0)/((right-left)*(bottom-top)),
                              witness_count=len(focus["witnesses"]), witness_vertices=len(direct),
                              moved_witness_vertices=len(set(direct).intersection(changed)),
                              outside_on_witness_faces=len(set(direct).intersection(leaks)),
                              outside_movement_mm=[float(distances.min()), float(distances.max())])
                if "frozen_witness_clip_diagnostic" not in results:
                    # One post-hoc counterfactual, defined from public witness IDs and the landed displacement.
                    # No private allowed mask or private healthy coordinates enter the positions.
                    hybrid = before["world"].copy()
                    hybrid[direct] = after["world"][direct]
                    camera = read(path / "current_readback/NATIVE.json")["camera"]
                    # Outer pixel edges use integer pixel boundaries. For right silhouette use rightmost+1.
                    target = ref + int(side == 1)
                    values = [projected_contour(w, triangles, camera, rows, side) for w, triangles in
                              ((before["world"], before["triangles"]), (hybrid, before["triangles"]),
                               (after["world"], after["triangles"]))]
                    results["frozen_witness_clip_diagnostic"] = {
                        "case": name, "method": "Witness-face vertices take their old landed shifts; all other vertices fixed. Original triangulation for counterfactual.",
                        "projected_l1_px_before_clip_original_after": [float(abs(v-target).sum()) for v in values],
                        "blender_save_render": False}
                    results["public_exterior_support_diagnostic"] = exposed_vertex_diagnostic(
                        before, camera, info, reference, rows, target, allowed)
        processes = [read(p) for p in (engineering / version).glob("*/*/PROCESS.json")]
        assert all(p["reaped"] and p["exit_code"] == 0 for p in processes)
        results[version] = {"cases": slots, "processes_exited": len(processes),
                            "wall_s": read(engineering / version / "RESULT.json")["complete_ns"] / 1e9,
                            "median_case_s": median(v["wall_s"] for v in slots.values()),
                            "median_projection_s": median(v["projection_s"] for v in slots.values())}
    return results


def catalog(root):
    result = {}
    for arm in ("A", "B"):
        path = root / "runtime/preflight_001" / arm
        received = [json.loads(s) for s in (path / "app_protocol/RX.jsonl").read_text("utf-8").splitlines()]
        listing = next(s for s in received if s.get("id") == 6)
        server = next(s for s in listing["result"]["data"] if s["name"] == "current_scene")
        configured = next(s for s in received if s.get("id") == 2)["result"]["config"]["mcp_servers"]["current_scene"]
        names = [t["name"] for t in read(path / "server/CATALOG.json")]
        assert sorted(names) == sorted(configured["enabled_tools"])
        result[arm] = {"local_names": len(names), "client_status": server["runtimeStatus"],
                       "visible_names": len(server["tools"]),
                       "turn_start": sum(json.loads(s).get("method") == "turn/start" for s in
                                         (path / "app_protocol/TX.jsonl").read_text("utf-8").splitlines())}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    index = args.run / "RAW_INVENTORY.json"
    entries = read(index)["files"]
    assert len({e["relative"] for e in entries}) == len(entries)
    for entry in entries:
        path = args.run / entry["relative"]
        assert path.stat().st_size == entry["bytes"] and digest(path) == entry["sha256"], path
    report = {"source_index_sha256": digest(index), "verified_files": len(entries),
              "verified_bytes": sum(e["bytes"] for e in entries),
              "geometry": cases(args.run), "app_preflight": catalog(args.run)}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
