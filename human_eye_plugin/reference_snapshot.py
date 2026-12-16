"""Owner-only reinspection of one sealed R3 snapshot. No file or tool access.

The caller pins the *actual* M6 profile and the M4 live receipt separately.
The latter binds the observation and the five ordered native arrays. An
archive can establish a past reading only. It can never refresh a live ticket.
"""
from collections import defaultdict
from hashlib import sha256
import json
from math import dist
from zipfile import BadZipFile

import numpy as np

from ._strip_geometry import Unproved, require
from .current_point_handoff import _Reject, _record, _validate_point
from .registered_strip import _load_mesh

RESOLUTION_MM = 0.008
VIEWS = ("front", "oblique")
INVALID = (Unproved, _Reject, BadZipFile, KeyError, TypeError, ArithmeticError,
           IndexError, ValueError, RuntimeError, EOFError, RecursionError, np.linalg.LinAlgError)


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode("ascii")).hexdigest()


def _camera(view, binding):
    size = view["full_resolution"]
    matrix = np.asarray(view["world_camera"], dtype=float)
    matches = [c for c in binding["cameras"] if c["world_camera"] == view["world_camera"]
               and c["scale"] == view["scale"]]
    require(len(matches) == 1 and view["crop"] is None and size == binding["resolution"]
            and len(size) == 2 and 2 <= size[0] == size[1] <= 4096 and matrix.shape == (4, 4)
            and np.isfinite(matrix).all() and np.array_equal(matrix[3], [0, 0, 0, 1]), "view_mismatch")
    cam = matches[0]
    rotation = matrix[:3, :3]
    require(cam["projection"] == "ORTHO" and cam["shift"] == [0, 0] and not cam["dof"]
            and 0 < cam["clip"][0] < cam["clip"][1] < 1e6 and 0 < cam["scale"] < 1000
            and np.linalg.det(rotation) > 0
            and np.allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=2e-7), "unsupported_view")
    return cam


def _area(u, v):
    return u[..., 0]*v[..., 1] - u[..., 1]*v[..., 0]


class Image:
    """All scene triangles participate, including back faces and other slots."""
    def __init__(self, mesh, view, cam):
        transform = np.asarray(cam["world_camera"], dtype=float)
        rot = transform[:3, :3]
        self.axis = rot[:, 2].copy()
        self.axis /= np.linalg.norm(self.axis)
        self.n = view["full_resolution"][0]
        self.step = cam["scale"] / self.n
        self.clip = cam["clip"]
        self.mesh = mesh
        camera = (mesh["world"] - transform[:3, 3]) @ np.linalg.inv(rot).T
        self.xy = camera[:, :2] * np.array([1, -1]) / self.step + self.n/2
        self.depth = -camera[:, 2] * np.linalg.norm(rot[:, 2])
        self.tri = self.xy[mesh["triangles"]]
        self.low = self.tri.min(axis=1) - 1e-9
        self.high = self.tri.max(axis=1) + 1e-9
        self.rays = 0

    def first(self, xy):
        self.rays += 1
        require(all(0 <= v < self.n for v in xy), "outside_view")
        u, v = xy
        ids = np.flatnonzero((self.low[:, 0] <= u) & (self.high[:, 0] >= u)
                             & (self.low[:, 1] <= v) & (self.high[:, 1] >= v))
        a, b, c = (self.tri[ids] - xy).transpose(1, 0, 2)
        det = _area(b-a, c-a)
        require(not np.any(np.abs(det) * self.step**2 <= 1e-18), "projected_edge")
        w = np.column_stack((_area(b, c), _area(c, a), _area(a, b))) / det[:, None]
        z = np.sum(w * self.depth[self.mesh["triangles"][ids]], axis=1)
        good = np.flatnonzero((w >= -1e-10).all(axis=1) & (z >= self.clip[0]) & (z <= self.clip[1]))
        require(len(good), "missing_first_layer")
        i = good[np.argmin(z[good])]
        require(np.count_nonzero((z[good]-z[i])*1000 <= RESOLUTION_MM) == 1
                and min(w[i]) > 1e-10, "ambiguous_first_layer")
        return int(ids[i]), w[i], float(z[i])


class Surface:
    def __init__(self, mesh, source, cameras):
        self.mesh = mesh
        self.source = source
        self.cameras = cameras
        self.faces = mesh["triangles"]
        self.world = mesh["world"]
        self.slots = mesh["material_slots"]
        self.views = {k: Image(mesh, source["views"][k], cameras[k]) for k in VIEWS}
        self.front, self.side = self.views.values()
        require(source["units_m"] == 1 and np.linalg.norm(np.cross(
            self.front.axis, self.side.axis)) > 1e-6, "unsupported_units_or_camera")
        a, b, c = self.world[self.faces].transpose(1, 0, 2)
        normals = np.cross(b-a, c-a)
        length = np.linalg.norm(normals, axis=1)
        self.facing = np.logical_and.reduce([normals @ v.axis > 0.15*length for v in self.views.values()])
        self._adjacent = None

    @property
    def adjacent(self):
        if self._adjacent is None:
            edges = defaultdict(list)
            for i, (a, b, c) in enumerate(self.faces.tolist()):
                for u, v in ((a, b), (b, c), (c, a)):
                    edges[min(u, v), max(u, v)].append((i, u, v))
            adj = [[] for _ in self.faces]
            for rows in edges.values():
                if len(rows) == 2:
                    (i, a, b), (j, u, v) = rows
                    if a == v and b == u and self.slots[i] == self.slots[j]:
                        adj[i].append(j)
                        adj[j].append(i)
            self._adjacent = adj
        return self._adjacent

    def connected(self, seed, low, high):
        front = self.front
        eligible = self.facing & (front.high >= low).all(axis=1) & (front.low <= high).all(axis=1)
        require(eligible[seed], "seed_not_local")
        queue = [seed]
        visited = {seed}
        for i in queue:
            for j in self.adjacent[i]:
                if eligible[j] and j not in visited:
                    visited.add(j)
                    queue.append(j)
        return visited

    def dual_hit(self, pixel):
        i, w, depth = self.front.first(pixel)
        require(self.facing[i] and int(self.slots[i]) in self.source["skin_material_slots"],
                "unsupported_first_layer")
        side_xy = w @ self.side.xy[self.faces[i]]
        j, v, oblique_depth = self.side.first(side_xy)
        require(j == i and dist(w, v) <= 1e-7, "oblique_disagrees")
        return i, w, depth, side_xy, oblique_depth

    def recheck(self, p, region):
        _validate_point(p, region, producer=False)
        i, w, depth, side_xy, side_z = self.dual_hit(p["pixel"])
        require(i == p["triangle"] and p["polygon"] == self.mesh["polygons"][i]
                and p["ordered_vertices"] == self.faces[i].tolist()
                and p["loop_indices"] == self.mesh["triangle_loops"][i].tolist()
                and p["material_slot"] == self.slots[i] and dist(w, p["barycentric"]) <= 1e-7
                and 1000 * dist(w @ self.world[self.faces[i]], p["world_m"]) <= RESOLUTION_MM
                and dist(side_xy, p["oblique"]["pixel"]) <= 1e-5
                and 1000 * abs(side_z - p["oblique"]["depth_m"]) <= RESOLUTION_MM
                and 1000 * abs(depth - p["front"]["depth_m"]) <= RESOLUTION_MM,
                "station_disagrees_with_array")


def _stations(profile, obs, region):
    primary = profile["point"]
    _validate_point(obs["point"], region, producer=True)
    _validate_point(primary, region, producer=False)
    q = obs["point"]
    require(all(primary[k] == q[k] for k in ("pixel", "triangle", "polygon", "material_slot",
                                             "ordered_vertices", "loop_indices"))
            and dist(primary["world_m"], q["world_m"]) * 1000 <= RESOLUTION_MM
            and dist(primary["barycentric"], q["barycentric"]) <= 1e-7
            and all(dist(q[k]["pixel"], primary[k]["pixel"]) <= 1e-5 and
                    abs(q[k]["depth_m"] - primary[k]["depth_m"]) * 1000 <= RESOLUTION_MM
                    for k in VIEWS), "wrong_primary")
    if "profile" not in profile:
        return [primary]
    line = profile["profile"]
    stations = line["stations"]
    axis = line["image_axis"]
    probes = obs["profile"]["stations"]
    require(line["status"] == "five_current_points" and len(stations) == len(probes) == 5
            and stations[2]["point"] == primary and axis == obs["profile"]["image_axis"]
            and axis in ("x", "y"), "incomplete_profile")
    along = int(axis == "y")
    for i, (station, probe) in enumerate(zip(stations, probes)):
        p = station["point"]
        require(station["origin"] == ("primary" if i == 2 else "front_station")
                and p["pixel"] == probe["pixel"] and p["triangle"] == probe["triangle"]
                and p["pixel"][1-along] == primary["pixel"][1-along]
                and (not i or p["pixel"][along] > probes[i-1]["pixel"][along])
                and abs(p["front"]["depth_m"] - probe["depth_m"]) * 1000 <= RESOLUTION_MM,
                "different_profile")
    return [s["point"] for s in stations]


def open_snapshot(*, profile, observation, live, native, profile_sha256, live_sha256,
                  region_xyxy_px, binding_sha256):
    """Consume trusted bytes. Neither tokens nor paths are accepted as evidence."""
    receipt = _record(profile, profile_sha256)
    evidence = _record(live, live_sha256)
    if evidence["binding"] is None:
        require(receipt["status"] == "unknown" and receipt["point"] is None
                and evidence["evidence_sha256"] is None
                and binding_sha256 is None and evidence["binding_sha256"] is None,
                "different_snapshot")
        raise Unproved("no_confirmed_primary")
    obs = _record(observation, evidence["evidence_sha256"])
    region = region_xyxy_px
    binding = evidence["binding"]
    require(digest(binding) == binding_sha256 == evidence["binding_sha256"]
            and binding["schema"] == "m4.live_registration.v1"
            and binding["read_only"] is True and binding["execution_authority"] is False
            and binding["identity"]["document_epoch"] and binding["mesh_instance"]
            and obs["schema"] == "m4.current_surface_focus.v1" and obs["execution_authority"] is False
            and obs["purpose"] == "reinspect_current_only" and type(region) is list and len(region) == 4
            and all(type(x) is int for x in region) and region == evidence["selection"]
            and obs["request"] == {"region_xyxy_px": region}
            and 0 <= region[0] < region[2] <= binding["resolution"][0]
            and 0 <= region[1] < region[3] <= binding["resolution"][1], "different_snapshot")
    require(obs["status"] == "observed" and receipt["status"] == "confirmed_current_point"
            and receipt["point"] is not None, "no_confirmed_primary")
    require(receipt["binding_sha256"] == binding_sha256
            and receipt["repair_direction"] == receipt["historical_correspondence"] == "unknown",
            "wrong_profile_binding")
    source = obs["current"]
    require(source["source"]["sha256"] == binding["source_sha256"] == evidence["source"]["sha256"]
            and source["source"]["bytes"] == binding["source_bytes"] == evidence["source"]["bytes"]
            and source["views"]["front"]["file"]["sha256"] == evidence["registered_photo"]["sha256"]
            and all(source[k] == binding[k] for k in ("units_m", "object_name", "frame"))
            and source["rendered_meshes"] == [source["object_name"]]
            and type(native) is bytes and len(native) == source["native"]["bytes"] <= 8_000_000
            and sha256(native).hexdigest() == source["native"]["sha256"], "different_current_source")
    cameras = {k: _camera(source["views"][k], binding) for k in VIEWS}
    require(binding["active_camera"] == cameras["front"]["name"], "different_active_camera")
    points = _stations(receipt, obs, region)
    surface = Surface(_load_mesh(native, binding), source, cameras)
    for p in points:
        surface.recheck(p, region)
    return surface, points
