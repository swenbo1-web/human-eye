"""Current-source geometric layer witnesses; no mirror fit or depth correction.

Import ``audit_witnesses(arrays, cameras, markers)`` after marker freeze. ``cameras``
accepts role -> camera dictionaries, or the published ``images`` list. Markers
retain their human semantic status. Visibility here means triangle ray ordering;
material alpha, textures and appearance visibility are explicitly unevaluated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


MAIN_COMPONENT = 4598
THIN_COMPONENTS = (5221, 27638)
LAYER_NAMES = ("full", "main", "thin")


def _digest(array: np.ndarray) -> str:
    a = np.ascontiguousarray(array)
    header = json.dumps([a.dtype.str, list(a.shape)], separators=(",", ":"))
    return hashlib.sha256(header.encode("ascii") + b"\0" + a.tobytes()).hexdigest()


def connected_components(faces: np.ndarray, source_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Label native vertex/triangle components by minimum original source ID."""
    faces = np.asarray(faces, dtype=np.int64)
    ids = np.asarray(source_ids, dtype=np.int64)
    if ids.ndim != 1 or len(np.unique(ids)) != len(ids):
        raise ValueError("source_ids must be a one-dimensional unique native identity")
    if faces.ndim != 2 or faces.shape[1] != 3:
        raise ValueError("faces must contain original triangle rows")
    if faces.size and (faces.min() < 0 or faces.max() >= len(ids)):
        raise ValueError("face vertex index outside source array")
    parent = np.arange(len(ids))
    size = np.ones(len(ids), dtype=np.int64)

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = int(parent[x])
        return x

    for tri in faces:
        root = find(int(tri[0]))
        for value in tri[1:]:
            other = find(int(value))
            if root != other:
                if size[root] < size[other]:
                    root, other = other, root
                parent[other] = root
                size[root] += size[other]
    roots = np.asarray([find(i) for i in range(len(ids))])
    minimum = np.full(len(ids), np.iinfo(np.int64).max, dtype=np.int64)
    np.minimum.at(minimum, roots, ids)
    vertex_components = minimum[roots]
    triangle_components = vertex_components[faces[:, 0]]
    if faces.size and not np.all(vertex_components[faces] == triangle_components[:, None]):
        raise AssertionError("triangle crosses computed connected components")
    return vertex_components, triangle_components


def normalize_cameras(cameras: Any) -> dict[str, dict[str, Any]]:
    """Accept a public task, its images list, or role -> camera mapping."""
    if isinstance(cameras, Mapping) and "images" in cameras:
        cameras = cameras["images"]
    if isinstance(cameras, Sequence) and not isinstance(cameras, (str, bytes)):
        cameras = {row["role"]: row for row in cameras}
    if not isinstance(cameras, Mapping):
        raise ValueError("cameras must be role mapping or published image list")
    result = {}
    for role, entry in cameras.items():
        camera = dict(entry.get("camera", entry))
        a = np.asarray(camera["world_to_image_affine_2_by_3"], dtype=np.float64)
        b = np.asarray(camera["world_to_image_offset"], dtype=np.float64)
        matrix = np.asarray(camera["camera_matrix_world"], dtype=np.float64)
        if a.shape != (2, 3) or b.shape != (2,) or matrix.shape != (4, 4):
            raise ValueError(f"invalid affine camera shape: {role}")
        if not all(np.all(np.isfinite(x)) for x in (a, b, matrix)):
            raise ValueError(f"nonfinite camera: {role}")
        back = matrix[:3, 2]
        back_length = float(np.linalg.norm(back))
        if back_length == 0 or np.linalg.matrix_rank(a) != 2:
            raise ValueError(f"degenerate camera: {role}")
        back = back / back_length
        relative_null_error = float(np.linalg.norm(a @ back) / np.linalg.norm(a))
        if relative_null_error > 1e-6:
            raise ValueError(f"camera back inconsistent with orthographic affine: {role}")
        specification = camera.get("specification", {})
        resolution = specification.get("resolution", [720, 720])
        result[str(role)] = {
            "world_to_image_affine_2_by_3": a.tolist(),
            "world_to_image_offset": b.tolist(),
            "camera_matrix_world": matrix.tolist(),
            "pixel_convention": camera.get("pixel_convention", "continuous top-left pixel edges"),
            "width": int(entry.get("width", camera.get("width", resolution[0]))),
            "height": int(entry.get("height", camera.get("height", resolution[1]))),
            "specification": specification,
            "normalized_camera_back": back.tolist(),
            "affine_back_relative_null_error": relative_null_error,
            "projection_model": "orthographic_affine",
        }
    return result


def project_world(points: Any, camera: Mapping[str, Any]) -> np.ndarray:
    """Project original world coordinates to continuous top-left pixel edges."""
    camera = camera.get("camera", camera)
    a = np.asarray(camera["world_to_image_affine_2_by_3"], dtype=np.float64)
    b = np.asarray(camera["world_to_image_offset"], dtype=np.float64)
    return np.asarray(points, dtype=np.float64) @ a.T + b


def native_identity(arrays: Mapping[str, Any]) -> dict[str, Any]:
    """Check original array row identity, polygon membership and world binding."""
    v = np.asarray(arrays["vertices_world"], dtype=np.float64)
    f = np.asarray(arrays["faces"])
    source_ids = np.asarray(arrays["source_ids"])
    if v.ndim != 2 or v.shape[1] != 3 or not np.all(np.isfinite(v)):
        raise ValueError("finite native vertices_world (N,3) required")
    if not np.issubdtype(f.dtype, np.integer) or f.ndim != 2 or f.shape[1] != 3:
        raise ValueError("integer native faces (M,3) required")
    if not np.issubdtype(source_ids.dtype, np.integer) or source_ids.shape != (len(v),):
        raise ValueError("one integer native source ID per vertex required")
    if len(np.unique(source_ids)) != len(source_ids):
        raise ValueError("native source IDs are not unique")
    if f.size and (f.min() < 0 or f.max() >= len(v)):
        raise ValueError("native face index outside vertices")
    polygon_keys = ("triangle_polygon_ids", "poly_offsets", "poly_vertices")
    present = [key in arrays for key in polygon_keys]
    if any(present) and not all(present):
        raise ValueError("partial native polygon mapping")
    polygon = {"available": all(present), "membership_verified": False}
    if all(present):
        tri_poly, offsets, poly_v = [np.asarray(arrays[key]) for key in polygon_keys]
        if not all(np.issubdtype(x.dtype, np.integer) for x in (tri_poly, offsets, poly_v)):
            raise ValueError("native polygon arrays must be integer")
        if (offsets.ndim != 1 or len(offsets) < 1 or offsets[0] != 0
                or np.any(np.diff(offsets) < 0) or offsets[-1] != len(poly_v)):
            raise ValueError("invalid native polygon offsets")
        if poly_v.ndim != 1 or (poly_v.size and (poly_v.min() < 0 or poly_v.max() >= len(v))):
            raise ValueError("native polygon vertex index outside source")
        if tri_poly.shape != (len(f),) or (tri_poly.size and
                (tri_poly.min() < 0 or tri_poly.max() >= len(offsets) - 1)):
            raise ValueError("native triangle-to-polygon mapping outside source")
        for fid, pid in enumerate(tri_poly):
            if not np.isin(f[fid], poly_v[offsets[pid]:offsets[pid + 1]]).all():
                raise ValueError(f"native triangle {fid} not in native polygon {pid}")
        polygon.update(membership_verified=True, polygon_count=len(offsets) - 1,
                       array_sha256={key: _digest(np.asarray(arrays[key])) for key in polygon_keys})
    binding = {"available": "vertices_local" in arrays and "matrix_world" in arrays}
    if binding["available"]:
        local = np.asarray(arrays["vertices_local"], dtype=np.float64)
        matrix = np.asarray(arrays["matrix_world"], dtype=np.float64)
        if local.shape != v.shape or matrix.shape != (4, 4):
            raise ValueError("invalid native local/world binding shapes")
        if not np.all(np.isfinite(local)) or not np.all(np.isfinite(matrix)):
            raise ValueError("nonfinite native local/world binding")
        residual = np.linalg.norm(local @ matrix[:3, :3].T + matrix[:3, 3] - v, axis=1)
        binding.update(max_world_reconstruction_residual=float(residual.max(initial=0)),
                       mean_world_reconstruction_residual=float(residual.mean()) if len(v) else 0.0,
                       tolerance_not_inferred=True)
    return {"vertex_count": len(v), "triangle_count": len(f), "source_ids_unique": True,
            "row_identity": "unchanged source arrays; no display mesh row substitution",
            "array_sha256": {key: _digest(np.asarray(arrays[key])) for key in
                             ("vertices_world", "faces", "source_ids")},
            "native_polygons": polygon, "local_to_world_binding": binding}


def pixel_disk(center: Any, radius: float, step: float = 1.0) -> np.ndarray:
    """Finite reproducible disk probes, including the center and 16 boundary rays."""
    center = np.asarray(center, dtype=np.float64)
    if center.shape != (2,) or not np.all(np.isfinite(center)):
        raise ValueError("finite pixel center required")
    if not math.isfinite(radius) or radius < 0 or not math.isfinite(step) or step <= 0:
        raise ValueError("finite nonnegative uncertainty and positive pixel step required")
    if radius == 0:
        return center[None, :]
    extent = int(math.floor(radius / step))
    if (2 * extent + 1) ** 2 > 10000:
        raise ValueError("uncertainty probe grid exceeds 10000 positions")
    positions = [center]
    for i in range(-extent, extent + 1):
        for j in range(-extent, extent + 1):
            if (i * step) ** 2 + (j * step) ** 2 <= radius ** 2 + 1e-12:
                positions.append(center + np.array([i, j]) * step)
    positions.extend(center + radius * np.array([math.cos(t), math.sin(t)])
                     for t in np.linspace(0, 2 * math.pi, 16, endpoint=False))
    return np.unique(np.asarray(positions), axis=0)


class WitnessRays:
    def __init__(self, arrays: Mapping[str, Any], cameras: Any, *, main_component: int = MAIN_COMPONENT,
                 thin_components: Sequence[int] = THIN_COMPONENTS, barycentric_tolerance: float = 1e-9,
                 world_tolerance: float = 1e-9):
        self.arrays = arrays
        self.identity = native_identity(arrays)
        self.vertices = np.asarray(arrays["vertices_world"], dtype=np.float64)
        self.faces = np.asarray(arrays["faces"], dtype=np.int64)
        self.source_ids = np.asarray(arrays["source_ids"], dtype=np.int64)
        self.vertex_components, self.face_components = connected_components(self.faces, self.source_ids)
        self.cameras = normalize_cameras(cameras)
        self.main_component = int(main_component)
        self.thin_components = tuple(int(x) for x in thin_components)
        self.barycentric_tolerance = float(barycentric_tolerance)
        self.world_tolerance = float(world_tolerance)
        if self.barycentric_tolerance < 0 or self.world_tolerance <= 0:
            raise ValueError("invalid ray tolerances")
        self.layer_masks = {"full": np.ones(len(self.faces), dtype=bool),
                            "main": self.face_components == self.main_component,
                            "thin": np.isin(self.face_components, self.thin_components)}
        self.cache = {}
        self._hits_cache = {}
        for role, camera in self.cameras.items():
            q = project_world(self.vertices, camera)[self.faces]
            e, g = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
            determinant = e[:, 0] * g[:, 1] - e[:, 1] * g[:, 0]
            # Scale-aware rejection of projections numerically parallel to the ray.
            scale = np.linalg.norm(e, axis=1) * np.linalg.norm(g, axis=1)
            good = np.abs(determinant) > np.maximum(1e-12, scale * 1e-12)
            self.cache[role] = (q[:, 0], e, g, determinant, good)

    def hits(self, pixel: Any, role: str, layer: str = "full") -> list[dict[str, Any]]:
        pixel = np.asarray(pixel, dtype=np.float64)
        if pixel.shape != (2,) or not np.all(np.isfinite(pixel)):
            raise ValueError("finite ray pixel required")
        if role not in self.cameras or layer not in self.layer_masks:
            raise ValueError("unknown camera or layer")
        key = (role, float(pixel[0]), float(pixel[1]))
        if key not in self._hits_cache:
            q, e, g, det, good = self.cache[role]
            delta = pixel - q
            u = np.divide(delta[:, 0] * g[:, 1] - delta[:, 1] * g[:, 0], det,
                          out=np.full(len(det), -np.inf), where=good)
            w = np.divide(e[:, 0] * delta[:, 1] - e[:, 1] * delta[:, 0], det,
                          out=np.full(len(det), -np.inf), where=good)
            slack = self.barycentric_tolerance
            selected = np.flatnonzero(good & (u >= -slack) & (w >= -slack) & (u + w <= 1 + slack))
            weights = np.column_stack([1 - u[selected] - w[selected], u[selected], w[selected]])
            xyz = np.sum(self.vertices[self.faces[selected]] * weights[:, :, None], axis=1)
            back = np.asarray(self.cameras[role]["normalized_camera_back"])
            depth = xyz @ back
            order = np.lexsort((selected, -depth))
            self._hits_cache[key] = [{"triangle_row": int(selected[i]), "barycentric": weights[i],
                                      "world": xyz[i], "camera_depth": float(depth[i])}
                                     for i in order]
        return [hit for hit in self._hits_cache[key] if self.layer_masks[layer][hit["triangle_row"]]]

    def strata(self, hits: Sequence[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
        """Group coincident shared-edge hits; preserve every original source face."""
        groups: list[list[Mapping[str, Any]]] = []
        for hit in hits:
            if groups and np.linalg.norm(hit["world"] - groups[-1][0]["world"]) <= self.world_tolerance:
                groups[-1].append(hit)
            else:
                groups.append([hit])
        return groups

    def _native_hit(self, hit: Mapping[str, Any]) -> dict[str, Any]:
        fid = hit["triangle_row"]
        ids = self.faces[fid]
        xyz = np.asarray(hit["world"])
        tri = self.vertices[ids]
        normal = np.cross(tri[1] - tri[0], tri[2] - tri[0])
        length = float(np.linalg.norm(normal))
        polygon = int(self.arrays["triangle_polygon_ids"][fid]) if "triangle_polygon_ids" in self.arrays else None
        material = (int(self.arrays["polygon_materials"][polygon])
                    if polygon is not None and "polygon_materials" in self.arrays else None)
        return {"triangle_row_zero_based": fid, "native_polygon_row_zero_based": polygon,
                "vertex_rows_zero_based": ids.tolist(), "source_vertex_ids": self.source_ids[ids].tolist(),
                "component_min_source_id": int(self.face_components[fid]), "material_slot": material,
                "barycentric": np.asarray(hit["barycentric"]).tolist(), "world": xyz.tolist(),
                "camera_depth_source_units": hit["camera_depth"],
                "normal_from_original_winding": (normal / length).tolist() if length else None,
                "source_triangle_degenerate": length == 0,
                "on_projected_triangle_boundary": bool(np.min(hit["barycentric"]) <= self.barycentric_tolerance),
                "reprojection": {role: project_world(xyz, camera).tolist()
                                 for role, camera in self.cameras.items()}}

    def visibility(self, world: Any) -> dict[str, Any]:
        xyz = np.asarray(world, dtype=np.float64)
        result = {}
        for role, camera in self.cameras.items():
            pixel = project_world(xyz, camera)
            back = np.asarray(camera["normalized_camera_back"])
            depth = float(xyz @ back)
            layers = {}
            for name in LAYER_NAMES:
                hh = self.hits(pixel, role, name)
                groups = self.strata(hh)
                ranks = [i for i, group in enumerate(groups)
                         if np.linalg.norm(group[0]["world"] - xyz) <= self.world_tolerance]
                foremost = groups[0] if groups else []
                layers[name] = {
                    "matching_stratum_rank_zero_based": ranks[0] if ranks else None,
                    "geometric_frontmost": bool(ranks and ranks[0] == 0),
                    "point_on_this_displayed_layer": bool(ranks),
                    "frontmost_triangle_rows": [x["triangle_row"] for x in foremost],
                    "frontmost_components": sorted(set(int(self.face_components[x["triangle_row"]]) for x in foremost)),
                    "frontmost_depth_minus_point_source_units": float(foremost[0]["camera_depth"] - depth) if foremost else None,
                }
            result[role] = {"pixel": pixel.tolist(),
                            "in_image": bool(0 <= pixel[0] < camera["width"] and 0 <= pixel[1] < camera["height"]),
                            "layers": layers, "appearance_visibility": "unknown_material_alpha_not_evaluated"}
        return result

    def ray_report(self, pixel: Any, role: str) -> dict[str, Any]:
        pixel = np.asarray(pixel, dtype=np.float64)
        camera = self.cameras[role]
        layers = {}
        for name in LAYER_NAMES:
            hh = self.hits(pixel, role, name)
            groups = self.strata(hh)
            selected = groups[0] if groups else []
            # Only a deterministic replay representative, never a semantic choice.
            representative = min(selected, key=lambda x: x["triangle_row"]) if selected else None
            layers[name] = {"source_triangle_hit_count": len(hh), "geometric_stratum_count": len(groups),
                            "hits_near_to_far": [self._native_hit(x) for x in hh],
                            "frontmost_triangle_rows": [x["triangle_row"] for x in selected],
                            "frontmost_components": sorted(set(int(self.face_components[x["triangle_row"]]) for x in selected)),
                            "frontmost_representative": self._native_hit(representative) if representative else None,
                            "frontmost_visibility_all_cameras": self.visibility(representative["world"]) if representative else None}
        full = layers["full"]["frontmost_components"]
        return {"camera_role": role, "pixel": pixel.tolist(),
                "in_image": bool(0 <= pixel[0] < camera["width"] and 0 <= pixel[1] < camera["height"]),
                "separate_thin_component_is_geometric_foremost": bool(set(full) & set(self.thin_components)),
                "layers": layers, "appearance_visibility": "unknown_material_alpha_not_evaluated"}

    def perturbation(self, pixel: Any, radius: float, role: str, step: float = 1.0) -> dict[str, Any]:
        positions = pixel_disk(pixel, radius, step)
        layer_summary = {}
        thin_foremost = 0
        main_foremost = 0
        camera = self.cameras[role]
        outside = 0
        samples = {layer: [] for layer in LAYER_NAMES}
        for px in positions:
            outside += not (0 <= px[0] < camera["width"] and 0 <= px[1] < camera["height"])
            full = self.strata(self.hits(px, role, "full"))
            front_components = {int(self.face_components[x["triangle_row"]]) for x in full[0]} if full else set()
            thin_foremost += bool(front_components.intersection(self.thin_components))
            main_foremost += self.main_component in front_components
            for name in LAYER_NAMES:
                hh = self.hits(px, role, name)
                if hh:
                    samples[name].append(hh[0])
        for name, hh in samples.items():
            xyz = np.asarray([x["world"] for x in hh])
            depths = [x["camera_depth"] for x in hh]
            layer_summary[name] = {
                "samples_with_hit": len(hh), "samples_without_hit": len(positions) - len(hh),
                "frontmost_component_ids": sorted(set(int(self.face_components[x["triangle_row"]]) for x in hh)),
                "frontmost_triangle_rows": sorted(set(x["triangle_row"] for x in hh)),
                "camera_depth_range_source_units": [min(depths), max(depths)] if hh else None,
                "world_bbox": [xyz.min(0).tolist(), xyz.max(0).tolist()] if hh else None,
                "reprojection_bounds": {r: [project_world(xyz, c).min(0).tolist(), project_world(xyz, c).max(0).tolist()]
                                         for r, c in self.cameras.items()} if hh else {},
            }
        return {"radius_px": float(radius), "step_px": float(step),
                "sampling": "center, integer-step disk lattice, 16 boundary directions; finite probes, not continuum guarantee",
                "sample_count": len(positions), "sample_pixels": positions.tolist(),
                "samples_outside_image": int(outside), "layers": layer_summary,
                "main_present_at_every_probe": layer_summary["main"]["samples_without_hit"] == 0,
                "main_geometric_foremost_sample_count": int(main_foremost),
                "thin_geometric_foremost_sample_count": int(thin_foremost),
                "same_layer_semantic_correspondence": "unconfirmed"}


def audit_witnesses(arrays: Mapping[str, Any], cameras: Any, markers: Any, *,
                    main_component: int = MAIN_COMPONENT, thin_components: Sequence[int] = THIN_COMPONENTS,
                    front_view: str = "front", oblique_view: str = "angled", pixel_step: float = 1.0,
                    input_identity: Any = None) -> dict[str, Any]:
    """Audit frozen A/B L/R marks without selecting or accepting correspondences.

    A marker has name, side, front_pixel, uncertainty_px, optional oblique_pixel,
    oblique_uncertainty_px, semantic_status and reason. Markers may be supplied as
    a list or {"markers": [...], ...freeze_metadata}. No signed bilateral result
    or symmetry-derived match is computed.
    """
    metadata = {k: v for k, v in markers.items() if k != "markers"} if isinstance(markers, Mapping) else {}
    markers = markers["markers"] if isinstance(markers, Mapping) else markers
    engine = WitnessRays(arrays, cameras, main_component=main_component, thin_components=thin_components)
    if front_view not in engine.cameras or oblique_view not in engine.cameras:
        raise ValueError("front and oblique cameras must both exist")
    reports = []
    seen = set()
    for marker in markers:
        marker = dict(marker)
        key = (marker["name"], marker["side"])
        if key in seen:
            raise ValueError(f"duplicate marker {key}")
        seen.add(key)
        if marker.get("semantic_status", "uncertain") not in ("suggested", "uncertain"):
            raise ValueError("ray audit may not promote a suggested marker to accepted")
        front = engine.ray_report(marker["front_pixel"], front_view)
        result = {"marker": marker, "semantic_correspondence_accepted": False, "front": front,
                  "front_pixel_perturbation": engine.perturbation(marker["front_pixel"],
                                                                  float(marker["uncertainty_px"]), front_view, pixel_step)}
        if marker.get("oblique_pixel") is not None:
            result["oblique"] = engine.ray_report(marker["oblique_pixel"], oblique_view)
            radius = float(marker["oblique_uncertainty_px"])
            result["oblique_pixel_perturbation"] = engine.perturbation(marker["oblique_pixel"], radius, oblique_view, pixel_step)
            cross_view = {}
            for layer in LAYER_NAMES:
                selected = front["layers"][layer]["frontmost_representative"]
                independently_observed = result["oblique"]["layers"][layer]["frontmost_representative"]
                if selected:
                    expected = np.asarray(selected["reprojection"][oblique_view])
                    residual = float(np.linalg.norm(expected - marker["oblique_pixel"]))
                    cross_view[layer] = {"front_selected_world_reprojected": expected.tolist(),
                                         "distance_to_oblique_mark_px": residual,
                                         "in_oblique_mark_disk_center_only": residual <= radius,
                                         "front_uncertainty_not_combined_with_this_center_test": True,
                                         "independent_oblique_ray_world_distance": float(np.linalg.norm(
                                             np.asarray(selected["world"]) - independently_observed["world"]))
                                         if independently_observed else None,
                                         "semantic_match_implied": False}
            result["cross_view_center_diagnostics"] = cross_view
        reports.append(result)
    components = []
    for component in sorted(set([main_component, *thin_components])):
        vv = engine.vertex_components == component
        ff = engine.face_components == component
        components.append({"component_min_source_id": int(component), "vertex_count": int(vv.sum()),
                           "triangle_count": int(ff.sum()), "native_triangle_rows": np.flatnonzero(ff).tolist(),
                           "native_source_vertex_ids": engine.source_ids[vv].tolist(),
                           "world_bbox": [engine.vertices[vv].min(0).tolist(), engine.vertices[vv].max(0).tolist()] if vv.any() else None})
    result = {"schema": "m6-layer-witness-rays-020-v1", "status": "geometric_observations_only",
              "native_identity": engine.identity, "input_identity": input_identity,
              "marker_freeze_metadata": metadata, "cameras": engine.cameras,
              "components": components, "markers": reports,
              "ray_rules": {"barycentric_slack": engine.barycentric_tolerance,
                            "world_stratum_tolerance_source_units": engine.world_tolerance,
                            "depth_order": "descending dot(original_world, normalized_camera_back)",
                            "coincident_hits": "all native triangles retained; min triangle row is replay representative only",
                            "projected_degeneracy_counts": {role: int((~data[4]).sum()) for role, data in engine.cache.items()},
                            "projected_degenerate_faces": "skipped as non-unique/tangent projected triangles; counts disclosed",
                            "material_alpha_evaluated": False},
              "conclusions": {"semantic_correspondences_accepted": 0, "mirror_plane_refit": False,
                              "signed_bilateral_depth_computed": False,
                              "appearance_visibility": "unknown_material_alpha_not_evaluated",
                              "geometry_written": False}}
    # Reject accidental numpy scalars/NaN at the public JSON boundary.
    json.dumps(result, allow_nan=False)
    return result


def self_test() -> dict[str, Any]:
    """Small synthetic original polygons with two disconnected foreground layers."""
    vertices = np.array([[0, 0, 0], [0, 1, 0], [0, 1, 1], [0, 0, 1],
                         [1, 0, 0], [1, .45, 0], [1, 0, .45],
                         [2, .55, .55], [2, 1, .55], [2, .55, 1]], dtype=float)
    faces = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [7, 8, 9]], dtype=np.int64)
    arrays = dict(vertices_world=vertices, vertices_local=vertices.copy(), matrix_world=np.eye(4),
                  faces=faces, source_ids=np.array([4598, 4599, 4600, 4601, 5221, 5222, 5223, 27638, 27639, 27640]),
                  triangle_polygon_ids=np.array([0, 0, 1, 2]), poly_offsets=np.array([0, 4, 7, 10]),
                  poly_vertices=np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]), polygon_materials=np.array([0, 0, 0]))
    matrix = np.eye(4)
    matrix[:3, :3] = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]])
    front = dict(world_to_image_affine_2_by_3=[[0, 1, 0], [0, 0, -1]], world_to_image_offset=[10, 10], camera_matrix_world=matrix.tolist())
    angled_matrix = np.eye(4)
    angled_matrix[:3, :3] = np.column_stack([np.array([-.5, 1, 0]) / math.sqrt(1.25), [0, 0, 1], np.array([1, .5, 0]) / math.sqrt(1.25)])
    angled = dict(world_to_image_affine_2_by_3=[[-.5, 1, 0], [0, 0, -1]], world_to_image_offset=[10, 10], camera_matrix_world=angled_matrix.tolist())
    markers = [{"name": "A", "side": "left", "front_pixel": [10.1, 9.9], "uncertainty_px": .01,
                "oblique_pixel": [9.6, 9.9], "oblique_uncertainty_px": .01, "semantic_status": "suggested"},
               {"name": "B", "side": "right", "front_pixel": [10.7, 9.3], "uncertainty_px": 0,
                "semantic_status": "uncertain"}]
    report = audit_witnesses(arrays, {"front": front, "angled": angled}, markers)
    assert report["native_identity"]["native_polygons"]["membership_verified"]
    for marker, thin_id in zip(report["markers"], THIN_COMPONENTS):
        ray = marker["front"]
        assert ray["layers"]["full"]["frontmost_components"] == [thin_id]
        assert ray["layers"]["main"]["frontmost_components"] == [MAIN_COMPONENT]
        assert ray["separate_thin_component_is_geometric_foremost"]
        assert not marker["semantic_correspondence_accepted"]
        main = ray["layers"]["main"]["frontmost_representative"]
        assert main["native_polygon_row_zero_based"] == 0
        assert not ray["layers"]["main"]["frontmost_visibility_all_cameras"]["front"]["layers"]["full"]["geometric_frontmost"]
        for layer in ray["layers"].values():
            for hit in layer["hits_near_to_far"]:
                reconstructed = np.asarray(hit["barycentric"]) @ vertices[hit["vertex_rows_zero_based"]]
                assert np.linalg.norm(reconstructed - hit["world"]) < 1e-14
    assert report["markers"][0]["cross_view_center_diagnostics"]["full"]["distance_to_oblique_mark_px"] < 1e-13
    bad = dict(arrays, triangle_polygon_ids=np.array([1, 0, 1, 2]))
    try:
        native_identity(bad)
    except ValueError:
        pass
    else:
        raise AssertionError("incorrect native polygon identity accepted")
    # An exact common edge retains both source triangles within one stratum.
    engine = WitnessRays(arrays, {"front": front, "angled": angled})
    edge = engine.ray_report([10.5, 9.5], "front")["layers"]["main"]
    assert edge["frontmost_triangle_rows"] == [0, 1] and edge["geometric_stratum_count"] == 1
    assert not engine.hits([20, 20], "front")
    return {"status": "pass", "synthetic_only": True,
            "checks": ["native IDs and polygon membership", "component minimum source IDs",
                       "full/main/thin ordering", "barycentric world reconstruction",
                       "cross-view reprojection", "shared-edge hit preservation",
                       "pixel perturbation", "occlusion separate from alpha", "no semantic promotion"]}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--run-real", action="store_true", help="only after root marker freeze authorization")
    parser.add_argument("--initial", type=Path)
    parser.add_argument("--cameras", type=Path)
    parser.add_argument("--markers", type=Path)
    parser.add_argument("--marker-sha256", help="exact SHA256 of frozen marker bytes")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--front-view", default="front")
    parser.add_argument("--oblique-view", default="angled")
    parser.add_argument("--pixel-step", type=float, default=1.0)
    args = parser.parse_args(argv)
    if args.self_test:
        print(json.dumps(self_test(), ensure_ascii=False, allow_nan=False))
        return
    if not args.run_real or not all((args.initial, args.cameras, args.markers, args.output, args.marker_sha256)):
        parser.error("real execution requires --run-real, initial/cameras/markers/output and frozen --marker-sha256")
    marker_bytes = args.markers.read_bytes()
    marker_sha = hashlib.sha256(marker_bytes).hexdigest()
    if marker_sha.lower() != args.marker_sha256.lower():
        raise ValueError("frozen marker bytes do not match required SHA256")
    camera_bytes = args.cameras.read_bytes()
    initial_bytes_sha = hashlib.sha256(args.initial.read_bytes()).hexdigest()
    markers = json.loads(marker_bytes.decode("utf-8-sig"))
    cameras = json.loads(camera_bytes.decode("utf-8-sig"))
    with np.load(args.initial, allow_pickle=False) as packet:
        arrays = {key: packet[key] for key in packet.files}
    identity = {"initial": {"path": str(args.initial.resolve()), "sha256": initial_bytes_sha},
                "cameras": {"path": str(args.cameras.resolve()), "sha256": hashlib.sha256(camera_bytes).hexdigest()},
                "markers": {"path": str(args.markers.resolve()), "sha256": marker_sha},
                "execution": "explicit post-freeze invocation"}
    report = audit_witnesses(arrays, cameras, markers, front_view=args.front_view,
                             oblique_view=args.oblique_view, pixel_step=args.pixel_step, input_identity=identity)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    with args.output.open("xb") as stream:
        stream.write(payload)
    print(json.dumps({"path": str(args.output.resolve()), "sha256": hashlib.sha256(payload).hexdigest(),
                      "bytes": len(payload), "status": report["status"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
