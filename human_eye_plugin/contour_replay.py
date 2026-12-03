"""Re-run production contour nomination from a current source and its registered ray grids.

NPZ input columns: world (N by 3), triangles (M by 3), polygon_by_triangle (M),
registered_views (scalar JSON in the published View.public format), depth_<yaw>
and normal_<yaw> for all eight yaws. Use --isolated-source only when the supplied
mesh is the entire visible scene. Otherwise supply foreground_world and
foreground_triangles representing all other visible meshes. Evidence produced
here is an offline re-evaluation, not a live observation reference.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .contour_rank import ANGLES, HEIGHT_PIXELS, MAX_GRID_WIDTH, View, scan, select


def _points(rows, name):
    points = np.asarray(rows, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3 or len(points) > 150_000 or not np.isfinite(points).all():
        raise ValueError(f"invalid_contour_{name}_vertices")
    return points


def _triangles(rows, world, name):
    faces = np.asarray(rows)
    if faces.ndim != 2 or faces.shape[1] != 3 or len(faces) > 250_000 or faces.dtype.kind not in "iu":
        raise ValueError(f"invalid_contour_{name}_triangles")
    if len(faces) and (min(faces.flat) < 0 or int(faces.max()) >= len(world)):
        raise ValueError(f"out_of_range_contour_{name}_source_index")
    return faces


def registered_views(value):
    if not isinstance(value, dict) or set(value) != set(map(str, ANGLES)):
        raise ValueError("eight_registered_contour_views_required")
    result = {}
    for angle in ANGLES:
        record = value[str(angle)]
        view = View(angle, tuple(record["world_center"]), float(record["camera_range_before_aim_point"]),
                    float(record["world_step_per_pixel"]), record["width"], record["height"])
        if (record["yaw_degrees"] != angle or view.height != HEIGHT_PIXELS + 16
                or type(view.width) is not int or not 1 <= view.width <= MAX_GRID_WIDTH
                or view.step <= 0 or view.near <= 0
                or not np.isfinite((*view.pivot, view.step, view.near)).all()
                or len(view.pivot) != 3 or not np.allclose(record["camera_right"], view.right, rtol=0, atol=1e-14)
                or not np.allclose(record["camera_back"], view.back, rtol=0, atol=1e-14)):
            raise ValueError("invalid_registered_contour_camera")
        result[angle] = view
    return result


class Surface:
    """Indexed source rows used solely by the local offline proof adapter."""

    def __init__(self, world, faces):
        self.xyz = world[faces]
        self.edges_a = self.xyz[:, 1] - self.xyz[:, 0]
        self.edges_b = self.xyz[:, 2] - self.xyz[:, 0]
        self.address_bounds = {}

    def first(self, view, row, col, scale):
        origin, ray = view.ray(row, col)
        if view.yaw not in self.address_bounds:
            relative = self.xyz - view.center
            horizontal = relative @ view.right
            vertical = relative[:, :, 2]
            self.address_bounds[view.yaw] = (
                horizontal.min(axis=1), horizontal.max(axis=1),
                vertical.min(axis=1), vertical.max(axis=1))
        left, right, bottom, top = self.address_bounds[view.yaw]
        x = float((origin-view.center) @ view.right)
        z = float(origin[2]-view.center[2])
        eps = scale * 1e-10
        ids = np.flatnonzero((left-eps <= x) & (x <= right+eps) & (bottom-eps <= z) & (z <= top+eps))
        if not len(ids):
            return None
        vertices = self.xyz[ids]
        edge_a, edge_b = self.edges_a[ids], self.edges_b[ids]
        p = np.cross(ray, edge_b)
        det = np.einsum("ij,ij->i", edge_a, p)
        nondegenerate = abs(det) > scale**2 * 1e-15
        inv = np.divide(1., det, out=np.zeros_like(det), where=nondegenerate)
        offset = origin - vertices[:,0]
        u = (offset*p).sum(axis=1)*inv
        q = np.cross(offset, edge_a)
        v = (q @ ray)*inv
        distance = (edge_b*q).sum(axis=1)*inv
        rows = np.flatnonzero(nondegenerate & (u >= -1e-9) & (v >= -1e-9) &
                              (u+v <= 1+1e-9) & (distance >= 0))
        if not len(rows):
            return None
        hit = rows[np.argmin(distance[rows])]
        tied = sum(abs(distance[rows] - distance[hit]) <= eps) > 1
        return int(ids[hit]), float(distance[hit]), [float(1-u[hit]-v[hit]), float(u[hit]), float(v[hit])], tied


def evaluate(world, triangles, polygon_by_triangle, cameras, depths, normals, *,
             foreground_world=None, foreground_triangles=None, isolated_source=False, profile="ranked"):
    world = _points(world,"subject")
    triangles = _triangles(triangles,world,"subject")
    polygons = np.asarray(polygon_by_triangle)
    if polygons.shape != (len(triangles),) or polygons.dtype.kind not in "iu" or np.any(polygons < 0):
        raise ValueError("invalid_ordered_contour_polygon_map")
    if not len(world) or not len(triangles):
        raise ValueError("contour_subject_empty")
    height = float(np.ptp(world[:,2]))
    if height <= 0:
        raise ValueError("contour_subject_height_required")
    if isolated_source:
        if foreground_world is not None or foreground_triangles is not None:
            raise ValueError("foreground_is_not_an_isolated_source")
        foreground = None
    else:
        if foreground_world is None or foreground_triangles is None:
            raise ValueError("scene_first_surface_scope_required")
        fg_world = _points(foreground_world,"foreground")
        fg_triangles = _triangles(foreground_triangles,fg_world,"foreground")
        foreground = Surface(fg_world,fg_triangles) if len(fg_triangles) else None
    cameras = registered_views(cameras)
    alignments = {}
    for angle, view in cameras.items():
        d, n = depths[angle], normals[angle]
        if d.shape != (view.height,view.width) or n.shape != (*d.shape,3):
            raise ValueError("registered_contour_depth_normal_grid_shape_mismatch")
        occupied = np.isfinite(d)
        if (np.isnan(d).any() or np.isneginf(d).any() or (d[occupied] < 0).any()
                or not np.isfinite(n[occupied]).all()
                or not np.allclose(np.linalg.norm(n[occupied],axis=1), 1., atol=2e-4,rtol=0)):
            raise ValueError("invalid_current_contour_depth_normal_grid")
        if not np.isclose(view.step,height/HEIGHT_PIXELS,rtol=1e-6,atol=0):
            raise ValueError("current_geometry_and_registered_contour_scale_differ")
        alignments[angle]=np.abs(n @ view.back)
    nomination = {}
    raw = scan(depths, alignments, cameras, height, profile=profile, diagnostics=nomination)
    subject = Surface(world,triangles)
    tolerance = max(1e-7, height*2e-5)

    def verify(yaw, row, col):
        view = cameras[yaw]
        result = subject.first(view,row,col,height)
        if result is None:
            return {"status":"missing_subject_surface"}
        tri,distance,bary,tied = result
        if tied or abs(distance-depths[yaw][row,col]) > tolerance:
            return {"status":"nearest_hit_not_bound_to_source_triangle"}
        if foreground is not None:
            first = foreground.first(view,row,col,height)
            if first is not None:
                gap = distance-first[1]
                if abs(gap) <= tolerance:
                    return {"status":"nearest_hit_not_bound_to_source_triangle"}
                if gap > tolerance:
                    return {"status":"blocked_by_other_scene_geometry","distance_before_subject_world":gap}
        return {"status":"verified_visible_native_surface","xyz_world":(np.asarray(bary) @ subject.xyz[tri]).tolist(),
                "triangle":tri,"polygon":int(polygons[tri]),"vertices":triangles[tri].tolist(),
                "barycentric":bary,"camera_ray_distance_world":distance}

    result = select(raw, cameras, height, verify, world=world, triangles=triangles)
    result["_local_peak_work"].update(nomination)
    return {"profile": profile, "source_scope": "asserted_isolated_source" if isolated_source else "supplied_full_scene",
            "registered_views": {str(k): v.public() for k, v in cameras.items()},
            "raw_nominations": raw, **result}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--profile", choices=("legacy","wide","ranked"),default="ranked")
    cli.add_argument("--isolated-source",action="store_true")
    opt = cli.parse_args()
    with np.load(opt.input,allow_pickle=False) as data:
        result = evaluate(data["world"],data["triangles"],data["polygon_by_triangle"],
                          json.loads(data["registered_views"].item()),
                          {a:data[f"depth_{a}"] for a in ANGLES},
                          {a:data[f"normal_{a}"] for a in ANGLES},
                          foreground_world=data.get("foreground_world"),
                          foreground_triangles=data.get("foreground_triangles"),
                          isolated_source=opt.isolated_source,profile=opt.profile)
    with opt.output.open("x",encoding="utf8",newline="\n") as output:
        json.dump(result,output,ensure_ascii=False,sort_keys=True,allow_nan=False)
        output.write("\n")


if __name__=="__main__":
    main()

