"""Map selected image positions onto the current public mesh, without reading the healthy mesh."""
from collections import defaultdict
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def file_pin(path):
    return {"path": str(path.resolve(strict=True)), "sha256": digest(path), "bytes": path.stat().st_size}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as output:
        json.dump(data, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


class View:
    """Orthographic positions in the original image, with centers at half integers."""
    def __init__(self, native, geometry):
        self.matrix = np.asarray(native["matrix_world"], dtype=np.float64)
        self.size = np.asarray(native["resolution"], dtype=np.float64)
        self.scale = float(native["ortho_scale"])
        self.back = self.matrix[:3, 2]
        self.geometry = geometry
        self.pixel, self.depth = self.project(geometry.world)
        nodes = self.pixel[geometry.faces]
        self.lo, self.hi = nodes.min(axis=1), nodes.max(axis=1)

    def project(self, points):
        inverse = np.linalg.inv(self.matrix[:3, :3])
        local = (np.asarray(points) - self.matrix[:3, 3]) @ inverse.T
        return self.size / 2 + local[..., :2] * self.size / self.scale * [1, -1], local[..., 2]

    def ray(self, pixel):
        uv = (np.asarray(pixel) - self.size / 2) * [1, -1] * self.scale / self.size
        return self.matrix[:3, 3] + self.matrix[:3, :2] @ uv, -self.back

    def hit(self, pixel):
        pixel = np.asarray(pixel)
        choices = np.flatnonzero(((pixel >= self.lo - 1.e-9) & (pixel <= self.hi + 1.e-9)).all(axis=1))
        tri = self.geometry.faces[choices]
        a, b, c = self.pixel[tri].transpose(1, 0, 2)
        u, v, q = b - a, c - a, pixel - a
        det = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
        nonflat = np.abs(det) > 1.e-12
        if not np.any(nonflat):
            return None
        u, v, q, det = (item[nonflat] for item in (u, v, q, det))
        tri, choices = tri[nonflat], choices[nonflat]
        x = (q[:, 0] * v[:, 1] - v[:, 0] * q[:, 1]) / det
        y = (u[:, 0] * q[:, 1] - q[:, 0] * u[:, 1]) / det
        weights = np.column_stack((1 - x - y, x, y))
        inside = np.flatnonzero(np.min(weights, axis=1) >= -1.e-10)
        if not len(inside):
            return None
        rank = (weights[inside] * self.depth[tri[inside]]).sum(axis=1)
        index = inside[np.argmax(rank)]
        row = int(choices[index])
        weight = weights[index]
        point = weight @ self.geometry.world[tri[index]]
        return row, weight, point

    def confirms(self, point, polygon, *, tolerance=2.e-6):
        image, _ = self.project(point)
        match = self.hit(image)
        return (match is not None and self.geometry.polygons[match[0]] == polygon
                and np.linalg.norm(match[2] - point) <= tolerance)


class Current:
    def __init__(self, directory):
        self.receipt_path = directory / "NATIVE.json"
        self.receipt = json.loads(self.receipt_path.read_bytes())
        source = directory / "NATIVE.npz"
        if self.receipt["stage"] != "current" or digest(source) != self.receipt["arrays"]["sha256"]:
            raise ValueError("Only the pinned current native read may enter public marking")
        with np.load(source, allow_pickle=False) as archive:
            self.world = archive["world"]
            self.faces = archive["triangles"]
            self.loops = archive["triangle_loops"]
            self.polygons = archive["polygons"]
            self.materials = archive["material_slots"]
            self.edges = archive["edges"]
        self.array_pin = file_pin(source)
        self.at = {role: View(camera, self) for role, camera in self.receipt["cameras"].items()}
        neighbours = defaultdict(list)
        for left, right in self.edges:
            neighbours[int(left)].append(int(right))
            neighbours[int(right)].append(int(left))
        anchor = self.receipt["first_anchor_actual"]["native"][0]
        self.anchor_triangle = anchor["native_triangle"]
        self.anchor_material = anchor["material_slot"]
        stack = [anchor["vertices"][0]]
        visited = set(stack)
        while stack:
            for other in neighbours[stack.pop()]:
                if other not in visited:
                    visited.add(other)
                    stack.append(other)
        self.main_vertices = np.zeros(len(self.world), dtype=bool)
        self.main_vertices[list(visited)] = True
        self.main_faces = (self.main_vertices[self.faces].all(axis=1) & (self.materials == self.anchor_material))
        a, b, c = self.world[self.faces].transpose(1, 0, 2)
        normals = np.cross(b - a, c - a)
        lengths = np.linalg.norm(normals, axis=1)
        self.normals = normals / np.where(lengths > 0, lengths, np.inf)[:, None]

    def visible_on_both(self, row, point):
        return (self.main_faces[row]
                and all(self.normals[row] @ view.back >= .25 and view.confirms(point, self.polygons[row])
                        for view in self.at.values()))

    def marker(self, pixel):
        hit = self.at["front"].hit(pixel)
        if hit is None:
            return {"front": list(pixel), "status": "unknown"}
        row, weights, point = hit
        return {"front": list(pixel), "oblique": self.at["oblique"].project(point)[0].tolist(),
                "status": "measured" if self.visible_on_both(row, point) else "unqualified",
                "triangle": row, "polygon": int(self.polygons[row]), "vertices": self.faces[row].tolist(),
                "corner_loops": self.loops[row].tolist(), "barycentric": weights.tolist(), "world": point.tolist(),
                "front_normal_dot": float(self.normals[row] @ self.at["front"].back),
                "oblique_normal_dot": float(self.normals[row] @ self.at["oblique"].back)}


if __name__ == "__main__":
    import argparse

    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("source", type=Path)
    options.add_argument("--grid", nargs=6, type=float, required=True)
    options.add_argument("--out", type=Path, required=True)
    args = options.parse_args()
    data = Current(args.source)
    left, top, right, bottom, xs, ys = args.grid
    points = [[float(x), float(y)] for y in np.arange(top, bottom, ys) for x in np.arange(left, right, xs)]
    write(args.out, {"scope": "current surface only", "current": data.array_pin,
                     "main_component_vertices": int(data.main_vertices.sum()),
                     "samples": [data.marker(point) for point in points]})
