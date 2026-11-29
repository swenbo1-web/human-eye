"""Independent RGBA, camera, source-face and visibility checks for 014 archives."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_originals import OUT, checked, pin, read, select, write_new

SIDES = ("image_left", "image_right")
WORLD_TOL = 2e-5
PIXEL_TOL = 0.002
PROJECTION_DEPTH_TOL = 2e-5


def rgba(path):
    with Image.open(path) as image:
        assert image.format == "PNG" and image.mode == "RGBA"
        return np.asarray(image).copy()


def png_edge(pixel_array, side, row, left, right):
    if not 0 <= row < pixel_array.shape[0]:
        return None
    # Find a complete outside-to-inside transition using the exact archived alpha.
    line = pixel_array[row, left:right, 3] >= 128
    if not np.any(line):
        return None
    if side == "image_left":
        start = int(np.argmax(line))
        return left + start if start > 0 else None
    end = len(line) - int(np.argmax(line[::-1]))
    return left + end if end < len(line) else None


class NativeSurface:
    def __init__(self, geometry, facts):
        self.geometry = geometry
        self.facts = facts
        metadata = read(checked(facts))
        assert metadata["native_evaluated_exact"] is True
        self.camera = metadata["camera"]
        self.body = metadata["body"]
        self.scene = metadata["scene"]
        self.matrix = np.asarray(select(metadata["objects"], lambda row: row["name"] == self.body)["matrix"])
        with np.load(checked(geometry), allow_pickle=False) as mesh:
            self.arrays = {key: mesh[key] for key in mesh.files}
        self.world = self.arrays["world"]
        self.faces = self.arrays["triangles"]
        self.polygons = self.arrays["polygon_ids"]
        self.polygon_rows = self.arrays["polys"]
        self.loops = self.arrays["loops"]
        expanded = self.arrays["local"].astype(np.float64) @ self.matrix[:3, :3].T + self.matrix[:3, 3]
        assert np.max(np.abs(expanded - self.world)) <= 1e-7
        payload = sha256()
        for value in (self.arrays["local"], self.faces, self.polygons, self.matrix):
            payload.update(np.ascontiguousarray(value).tobytes())
        self.digest = payload.hexdigest()
        self.width, self.height = self.camera["resolution"]
        self.camera_world = np.asarray(self.camera["matrix_world"])
        self.inverse = np.linalg.inv(self.camera_world)
        self.clip = np.asarray(self.camera["matrix_clip"])
        assert self.camera["type"] == "ORTHO" and self.camera["percent"] == 100
        self.clip_vertices, self.depth = self.project(self.world)
        self.tris_xy = self.clip_vertices[self.faces]
        self.tris_depth = self.depth[self.faces]
        self.box_min = self.tris_xy.min(axis=1)
        self.box_max = self.tris_xy.max(axis=1)
        self.e1 = self.tris_xy[:, 1] - self.tris_xy[:, 0]
        self.e2 = self.tris_xy[:, 2] - self.tris_xy[:, 0]
        self.den = self.e1[:, 0] * self.e2[:, 1] - self.e1[:, 1] * self.e2[:, 0]

    def project(self, xyz):
        # Independent camera replay using the saved clip matrix, not FrontView.
        homogenized = np.column_stack((xyz, np.ones(len(xyz))))
        camera_space = homogenized @ self.inverse.T
        clip_space = camera_space @ self.clip.T
        normalized = clip_space[:, :2] / clip_space[:, 3, None]
        return np.column_stack(((normalized[:, 0] + 1) * self.width / 2,
                                (1 - normalized[:, 1]) * self.height / 2)), -camera_space[:, 2]

    def extent(self, center, side):
        active = self.tris_xy[(self.box_min[:, 1] <= center) & (self.box_max[:, 1] > center)]
        other = np.roll(active, -1, axis=1)
        use = (np.minimum(active[..., 1], other[..., 1]) <= center) & (
            np.maximum(active[..., 1], other[..., 1]) > center)
        left, right = active[use], other[use]
        assert len(left)
        crosses = left[:, 0] + (center - left[:, 1]) * (right[:, 0] - left[:, 0]) / (right[:, 1] - left[:, 1])
        return float(min(crosses) if side == "image_left" else max(crosses))

    def first_subject_depth(self, point):
        # Raster-plane barycentrics select every intersecting nondegenerate triangle of this mesh.
        which = np.flatnonzero(np.all((self.box_min - 1e-7 <= point) & (point <= self.box_max + 1e-7), axis=1)
                               & (np.abs(self.den) > 1e-10))
        diff = point - self.tris_xy[which, 0]
        b = (diff[:, 0] * self.e2[which, 1] - diff[:, 1] * self.e2[which, 0]) / self.den[which]
        c = (self.e1[which, 0] * diff[:, 1] - self.e1[which, 1] * diff[:, 0]) / self.den[which]
        weights = np.column_stack((1 - b - c, b, c))
        inside = np.all(weights >= -1e-6, axis=1)
        depths = np.einsum("ij,ij->i", weights[inside], self.tris_depth[which[inside]])
        assert len(depths), f"no independent source ray intersection: {point}"
        return float(np.min(depths))

    def witness(self, item, side, exact_inset=True):
        marker = item["witness"]
        triangle, polygon = marker["source_triangle"], marker["source_polygon"]
        ids = np.asarray(marker["vertex_ids"])
        bary = np.asarray(marker["barycentric"])
        xyz = np.asarray(marker["xyz_world"])
        nominal = np.asarray(marker["pixel"])
        assert 0 <= triangle < len(self.faces) and 0 <= polygon < len(self.polygon_rows)
        assert np.array_equal(ids, self.faces[triangle]) and polygon == self.polygons[triangle]
        offset, loop_count = self.polygon_rows[polygon, :2]
        assert set(ids) <= set(self.loops[offset:offset + loop_count])
        assert np.all(np.isfinite(bary)) and np.min(bary) >= -1e-3 and np.max(bary) <= 1.001
        assert abs(bary.sum() - 1.0) < 1e-8
        world_error = float(np.linalg.norm(bary @ self.world[ids] - xyz))
        projected, depth = self.project(xyz.reshape(1, 3))
        pixel_error = float(np.max(np.abs(projected[0] - nominal)))
        assert world_error <= WORLD_TOL and pixel_error <= PIXEL_TOL and nominal[1] == item["row"] + .5
        assert self.camera["clip"][0] <= float(depth[0]) <= self.camera["clip"][1]
        nearest_depth_error = abs(self.first_subject_depth(projected[0]) - float(depth[0]))
        assert nearest_depth_error <= PROJECTION_DEPTH_TOL, (item["row"], nearest_depth_error)
        outline_error = abs(self.extent(nominal[1], side) - item["outline_x"]) if exact_inset else 0.0
        assert outline_error <= PIXEL_TOL
        if exact_inset:
            inset = (nominal[0] - item["outline_x"]) * (1 if side == "image_left" else -1)
            assert min(abs(inset - allowed) for allowed in (1.25, 2.5, 4.0)) <= 1e-8
        return {"point_world_error": world_error, "source_ray_depth_error": nearest_depth_error,
                "camera_pixel_error": pixel_error, "geometry_outline_pixel_error": outline_error}


def surface_from_reopen(result, live_pid):
    assert result["status"] == "independently_reopened" and result["background"] is True
    job = checked(result["geometry"]).parent
    proc_path = job / "PROCESS.json"
    process = read(proc_path)
    assert process["pid"] != live_pid and process["reaped"] and process["exit_code"] == 0
    assert process["unchanged_input"] and process["status"] == "exited"
    native = NativeSurface(result["geometry"], result["source_metadata"])
    assert native.camera == result["camera"] and native.scene == result["scene_name"]
    if "exact_digest" in result:
        assert native.digest == result["exact_digest"]
    checked(result["front"])
    checked(result["input"])
    return native, pin(proc_path)


def difference_metrics(values, name):
    return max((abs(row["delta_px"][name]) for row in values), default=None)


def visible_region(region, native_rows, frames, surface):
    summary = region["summary"]
    side = summary["side"]
    assert side in SIDES and summary["unit"] == "px"
    left, top, right, bottom = summary["window"]
    assert 0 <= left < right <= surface.width and 0 <= top < bottom <= surface.height
    requested = region["requested_row_indices"]
    assert requested == sorted(set(requested))
    rows = {point["row"]: point for point in native_rows}
    assert set(rows) <= set(requested) and len(rows) == len(native_rows)
    metrics = [surface.witness(row, side) for row in native_rows]
    output, unbound, clipped = [], [], []
    live = next(reversed(frames))
    for row in requested:
        if row not in rows or not top <= row < bottom:
            unbound.append(row)
            continue
        edges = {role: png_edge(array, side, row, left, right) for role, array in frames.items()}
        if None in edges.values():
            clipped.append(row)
        elif abs(edges[live] - rows[row]["outline_x"]) > 2:
            unbound.append(row)
        else:
            output.append({**rows[row], "x_px": edges,
                           "delta_px": {key: edges[key] - edges["reference"] for key in frames if key != "reference"}})
    assert region["rows"] == output
    assert region["unbound_or_unverified_rows"] == unbound
    assert region["clipped_or_missing_edge_rows"] == clipped
    counts = {"requested_rows": len(requested), "source_owned_rows": len(rows), "comparable_rows": len(output),
              "unknown_rows": len(unbound) + len(clipped),
              "matching_rows": sum(point["delta_px"][live] == 0 for point in output),
              "max_abs_difference_px": difference_metrics(output, live)}
    assert all(summary[key] == value for key, value in counts.items())
    if "before" in frames:
        counts["before_max_abs_difference_px"] = difference_metrics(output, "before")
        assert summary["before_max_abs_difference_px"] == counts["before_max_abs_difference_px"]
    assert len(output) >= math.ceil(.80 * len(requested))
    assert summary["finding"] == ("measured_residual" if counts["max_abs_difference_px"] else
                                  "matches_on_comparable_rows_only" if counts["unknown_rows"] else
                                  "matches_on_all_checked_rows")
    return {"side": side, "window": summary["window"], **counts, "unbound": unbound, "clipped": clipped,
            "source_witnesses_checked": len(metrics), "different_row_indices": [
                row["row"] for row in output if row["delta_px"][live] != 0],
            "max_witness_errors": {key: max(row[key] for row in metrics) for key in metrics[0]}}


def exact_crops(content, body, frames):
    definitions = body["crops"]
    images = [item for item in content if item["type"] == "image"]
    assert len(images) == len(definitions)
    result = []
    for image, row in zip(images, definitions, strict=True):
        role = row["role"]
        source = checked(frames[role])
        plane = rgba(source)
        assert row["source_image_sha256"] == frames[role]["sha256"]
        window, = [region["summary"]["window"] for region in body["local_regions"]
                   if region["summary"]["side"] == row["side"]]
        assert window == row["registered_pixel_window"]
        x0, y0, x1, y1 = window
        assert 0 <= x0 < x1 <= plane.shape[1] and 0 <= y0 < y1 <= plane.shape[0]
        wire = b64decode(image["data"], validate=True)
        observed = rgba(BytesIO(wire))
        assert np.array_equal(observed, plane[y0:y1, x0:x1])
        result.append({"role": role, "side": row["side"], "size": [x1-x0, y1-y0], "window": window,
                       "mcp_png_sha256": sha256(wire).hexdigest(), "source": frames[role],
                       "mcp_rgba_sha256": sha256(observed.tobytes()).hexdigest(),
                       "rgba_values_compared": int(observed.size)})
    expected = [(r["summary"]["side"], role) for r in body["local_regions"] for role in frames]
    assert [(crop["side"], crop["role"]) for crop in result] == expected
    return result


def historical(case):
    prior_owner = Path(case["broker_owner"]["path"]).parent
    live_pid = read(checked(case["attempt"]))["owned_blender_pid"]
    original = case["independently_reopened_initial_fixture"]
    prior_obs = read(checked(case["initial_observation"]))
    initial, initial_process = surface_from_reopen(read(checked(original["NATIVE_RESULT.json"])), live_pid)
    assert initial.digest == prior_obs["source_sha256"] and initial.body == prior_obs["mesh"]
    assert initial.camera["matrix_world"] == prior_obs["metrics"]["view"]["camera_world"]
    assert prior_owner.is_dir()
    old = case["independently_reopened_result"]
    reopened, old_process = surface_from_reopen(read(checked(old["receipt"]))["readback"], live_pid)
    assert reopened.digest == old["geometry_digest"] and reopened.camera == initial.camera
    assert reopened.body == initial.body and reopened.scene == initial.scene
    changed = np.flatnonzero(np.any(initial.arrays["local"] != reopened.arrays["local"], axis=1)).tolist()
    window = (prior_obs.get("focus") or {}).get("window")
    historical_rows = []
    if window:
        before = rgba(checked(case["initial_images"]["current"]))
        reference = rgba(checked(case["initial_images"]["reference"]))
        after = rgba(checked(old["front"]))
        focus = prior_obs["focus"]
        assert len(changed) == focus["editable_vertex_count"] and changed
        for item in focus["witnesses"]:
            initial.witness({"row": int(item["pixel"][1]), "witness": item}, focus["side"], exact_inset=False)
        for y in range(window[1], window[3]):
            xs = [png_edge(frame, focus["side"], y, window[0], window[2]) for frame in (reference, before, after)]
            if None not in xs:
                historical_rows.append({"row": y, "reference": xs[0], "before": xs[1], "after": xs[2]})
    else:
        assert not changed
    return {"slot": case["slot"], "fixture": case["fixture"], "archived_live_blender_pid": live_pid,
            "same_native_topology": all(np.array_equal(initial.arrays[key], reopened.arrays[key])
                for key in ("triangles", "polygon_ids", "loops", "polys", "edges")),
            "same_camera": initial.camera == reopened.camera, "initial_digest": initial.digest,
            "result_digest": reopened.digest, "initial_reopen_process": initial_process,
            "result_reopen_process": old_process, "native_changed_vertices": changed, "initial_window": window,
            "native_initial_witnesses_checked": len((prior_obs.get("focus") or {}).get("witnesses", [])),
            "direct_png_comparable_rows": len(historical_rows), "direct_png_rows": historical_rows,
            "direct_before_max_abs_px": max((abs(row["before"]-row["reference"]) for row in historical_rows), default=None),
            "direct_after_max_abs_px": max((abs(row["after"]-row["reference"]) for row in historical_rows), default=None)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", type=Path, default=OUT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter_ns()
    record = read(args.originals)
    assert record["status"] == "pass" and len(record["cases"]) == 4
    rows = [historical(case) for case in record["cases"]]
    assert all(row["same_native_topology"] and row["same_camera"] for row in rows)
    write_new(args.output, {"status": "pass", "mode": "historical_native_baseline",
                           "source": pin(__file__), "originals": pin(args.originals),
                           "historic_source_is_not_a_current_014_result": True,
                           "rows": rows, "wall_ns": perf_counter_ns()-started})
    print(pin(args.output))


if __name__ == "__main__":
    main()
