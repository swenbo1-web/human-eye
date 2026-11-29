"""Native source bindings for the current shape-key-evaluated eye surface."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


PRIOR = Path(__file__).resolve().parents[2] / "m6_plugin_fengchi_native_refine_016"
sys.path.insert(0, str(PRIOR))
from native016 import components, context_facts, live_mesh
from render_common import EYES, FRAMES, SIZE


def rows(source, getter, width, dtype):
    result = np.empty((len(source), width), dtype=dtype)
    source.foreach_get(getter, result.ravel())
    return result[:, 0] if width == 1 else result


@dataclass
class Mesh:
    points: np.ndarray
    basis: np.ndarray
    matrix: np.ndarray
    faces: np.ndarray
    loops: np.ndarray
    polygons: np.ndarray
    materials: np.ndarray
    corner_normals: np.ndarray
    packed_corner_normals: np.ndarray | None
    digest: str
    version: str

    @property
    def world(self):
        return self.points @ self.matrix[:3, :3].T + self.matrix[:3, 3]


def current(obj):
    if list(obj.modifiers) or obj.mode != "OBJECT":
        raise ValueError("native_source_topology_or_edit_mode_unconfirmed")
    mesh = obj.data
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    surface = evaluated.data
    if (len(surface.vertices), len(surface.loops), len(surface.polygons)) != (
            len(mesh.vertices), len(mesh.loops), len(mesh.polygons)):
        raise ValueError("evaluated_source_indices_do_not_match_the_current_native_mesh")
    source_loops = rows(mesh.loops, "vertex_index", 1, np.int32)
    resolved_loops = rows(surface.loops, "vertex_index", 1, np.int32)
    if not np.array_equal(source_loops, resolved_loops):
        raise ValueError("evaluated_native_loop_order_changed")
    surface.calc_loop_triangles()
    points = rows(surface.vertices, "co", 3, np.float32)
    basis = rows(mesh.vertices, "co", 3, np.float32)
    triangles = rows(surface.loop_triangles, "vertices", 3, np.int32)
    loops = rows(surface.loop_triangles, "loops", 3, np.int32)
    polygons = rows(surface.loop_triangles, "polygon_index", 1, np.int32)
    materials = rows(surface.polygons, "material_index", 1, np.int32)[polygons]
    if not np.array_equal(resolved_loops[loops], triangles):
        raise ValueError("evaluated_triangle_corner_source_proof_failed")
    normals = rows(surface.corner_normals, "vector", 3, np.float32)
    matrix = np.asarray(obj.matrix_world, dtype=np.float64)
    attr = mesh.attributes.get("custom_normal")
    authored = np.asarray([tuple(word.value) for word in attr.data], dtype=np.int16) if attr else None
    digest = sha256()
    for array in (points, triangles, loops, polygons, materials, normals, matrix):
        digest.update(array.tobytes())
    identity = digest.hexdigest()
    version = sha256(json.dumps([str(obj.session_uid), identity]).encode("utf8")).hexdigest()
    return Mesh(points, basis, matrix, triangles, loops, polygons, materials, normals, authored, identity, version)


def camera(view):
    frame = FRAMES[view]
    back = np.asarray(frame["back"], dtype=np.float64)
    back /= np.linalg.norm(back)
    right = np.cross((0, 0, 1), back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    target = np.asarray(frame["target"], dtype=np.float64)
    return target, right, up, back, frame["scale"] / SIZE


def image_xy(positions, view):
    target, right, up, _, scale = camera(view)
    coords = np.asarray(positions) - target
    return np.column_stack((SIZE / 2 + coords @ right / scale, SIZE / 2 - coords @ up / scale))


def transition_positions(positions):
    target = image_xy([EYES["target"]], "front")[0]
    local = image_xy(positions, "front") - target
    # Keep the aperture band and the opposite eye outside the pilot's writable
    # transition. This is a coarse image-space bound, not an anatomy label.
    return (abs(local[:, 0]) <= 72) & (local[:, 1] >= 28) & (local[:, 1] <= 97)


def barycentric(triangle, location):
    a, b, c = triangle.astype(np.float64)
    recipe = np.stack([b-a, c-a], axis=-1)
    v, w = np.linalg.lstsq(recipe, location-a, rcond=None)[0]
    return np.asarray([1-v-w, v, w])


class SourceRays:
    def __init__(self, mesh):
        self.mesh = mesh
        self.points = mesh.world
        self.groups = components(mesh.faces, len(mesh.points))
        ids, counts = np.unique(self.groups, return_counts=True)
        sort = np.argsort(counts)
        self.primary = int(ids[sort[-1]])
        if len(sort) > 1 and counts[sort[-1]] < 3 * counts[sort[-2]]:
            raise ValueError("principal_connected_surface_is_ambiguous")
        self.primary_rows, = np.nonzero(self.groups == self.primary)
        vertices = self.points.tolist()
        self.whole = BVHTree.FromPolygons(vertices, mesh.faces.tolist(), all_triangles=True)
        self.body = BVHTree.FromPolygons(vertices, mesh.faces[self.primary_rows].tolist(), all_triangles=True)

    def surface(self, index, location, depth):
        ids = self.mesh.faces[index]
        v = np.asarray(location, dtype=np.float64)
        weights = barycentric(self.points[ids], v)
        if (np.min(weights) < -1e-4 or np.linalg.norm(weights @ self.points[ids] - v) > 2.0e-6):
            raise ValueError("actual_ray_and_triangle_source_are_inconsistent")
        return {"source_triangle": int(index), "source_polygon": int(self.mesh.polygons[index]),
                "source_vertices": ids.tolist(), "source_corner_loops": self.mesh.loops[index].tolist(),
                "material_slot": int(self.mesh.materials[index]),
                "barycentric": weights.tolist(), "point_world": v.tolist(), "depth": depth}

    def at(self, view, pixel):
        target, right, up, back, scale = camera(view)
        x, y = pixel
        origin = target + 3 * back + (x + .5 - SIZE / 2) * scale * right + (SIZE / 2 - y - .5) * scale * up
        location, normal, index, depth = self.whole.ray_cast(origin, -back, 8.0)
        skin, _, primary, second_depth = self.body.ray_cast(origin, -back, 8.0)
        sample = {"view": view, "pixel": list(pixel), "live_version_sha256": self.mesh.version}
        if index is None:
            return {**sample, "status": "unknown", "reason": "misses_current_surface"}
        first = self.surface(index, location, depth)
        sample["visible_source"] = first
        if primary is not None:
            sample["principal_source"] = self.surface(self.primary_rows[primary], skin, second_depth)
        if self.groups[index] != self.primary or primary is None or second_depth - depth > 2.0e-5:
            return {**sample, "status": "unknown", "reason": "separate_visible_geometry_before_or_instead_of_principal_surface"}
        if not transition_positions([first["point_world"]])[0] or -np.dot(normal, -back) < 0.25:
            return {**sample, "status": "unknown", "reason": "native_face_observed_but_eyelid_or_outside_conservative_transition"}
        token = sha256(json.dumps([self.mesh.version, view, pixel, first], sort_keys=True).encode("utf8")).hexdigest()[:24]
        return {**sample, "status": "principal_transition_observed", "witness": "surface-" + token}
