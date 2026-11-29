"""Independently verify actual v21 ray source rows and evaluated deformation scope."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from wind_fixture import pin, read, save


def components(faces, vertex_count):
    edges = [[] for _ in range(vertex_count)]
    for face in faces:
        for source, target in zip(face, np.roll(face, -1), strict=True):
            edges[source].append(target)
            edges[target].append(source)
    labels = np.full(vertex_count, -1, dtype=np.int64)
    component = 0
    for vertex, links in enumerate(edges):
        if not links or labels[vertex] != -1:
            continue
        pending = [vertex]
        labels[vertex] = component
        while pending:
            current = pending.pop()
            for adjacent in edges[current]:
                if labels[adjacent] == -1:
                    labels[adjacent] = component
                    pending.append(adjacent)
        component += 1
    triangles = labels[faces[:, 0]]
    return triangles == np.bincount(triangles).argmax()


def surface_hits(bodies, matrix, x, y, scale, size):
    right, up, back = matrix[:3, :3].T
    ray = -back
    camera = matrix[:3, 3]
    origin = camera + scale / size * ((x+.5-size/2)*right + (size/2-y-.5)*up)
    p0, p1, p2 = bodies.transpose((1,0,2))
    left, right = p1-p0, p2-p0
    h = np.cross(ray, right)
    divisor = np.einsum("ij,ij->i", left, h)
    reciprocal = np.divide(1.0, divisor, out=np.zeros(len(divisor)), where=abs(divisor)>1e-14)
    offset = origin - p0
    u = reciprocal * np.einsum("ij,ij->i", offset, h)
    cross = np.cross(offset, left)
    v = reciprocal * (cross @ ray)
    t = reciprocal * np.einsum("ij,ij->i", right, cross)
    valid = (reciprocal != 0) & (u > -1e-7) & (v > -1e-7) & (u + v <= 1 + 1e-7) & (t > 0)
    return np.where(valid, t, np.inf)


def verify_rays(folder):
    native_path = folder / "NATIVE_OBSERVED.json"
    packet = folder / "NATIVE_EVALUATED.npz"
    native = read(native_path)
    with np.load(packet, allow_pickle=False) as arrays:
        matrix = arrays["matrix_world"]
        world = arrays["points"] @ matrix[:3, :3].T + matrix[:3, 3]
        triangles, polygon_ids, loops = (arrays[key] for key in ("native_triangles", "native_polygons", "triangle_loops"))
    principal = components(triangles, len(world))
    rows = []
    for ray in native["witnesses"]:
        view = next(w for w in native["frames"] if w["view"] == ray["view"])
        d = surface_hits(world[triangles], np.asarray(view["world_camera"]), *ray["pixel"], view["scale"], view["resolution"][0])
        row = {"view": ray["view"], "pixel": ray["pixel"], "status": ray["status"], "reason": ray.get("reason")}
        for field, domain in (("visible_source", np.ones(len(triangles), bool)), ("principal_source", principal)):
            eligible = np.where(domain, d, np.inf)
            face = ray.get(field)
            if face is None:
                if np.isfinite(eligible).any():
                    raise ValueError("An unreported actual surface was independently visible")
                continue
            triangle_index = face["source_triangle"]
            minimum = eligible.min()
            if (not np.isfinite(eligible[triangle_index]) or abs(eligible[triangle_index] - minimum) > 8e-6
                    or abs(eligible[triangle_index] - face["depth"]) > 8e-6):
                raise ValueError(f"Observed source row is not the nearest independent ray hit: {ray['pixel']}")
            vertex_ids = triangles[triangle_index]
            expected_location = np.asarray(face["barycentric"]) @ world[vertex_ids]
            distance = np.linalg.norm(expected_location - face["point_world"])
            if (polygon_ids[triangle_index] != face["source_polygon"] or loops[triangle_index].tolist() != face["source_corner_loops"]
                    or vertex_ids.tolist() != face["source_vertices"] or distance > 2e-6):
                raise ValueError("Reported barycentric, native face or native loop binding changed")
            row[field] = {"source_triangle": triangle_index, "source_polygon": int(polygon_ids[triangle_index]),
                          "distance": float(distance), "independent_depth": float(eligible[triangle_index])}
        rows.append(row)
    return {"native": pin(native_path), "packet": pin(packet), "source_pixels": rows}


def measured_scope(native):
    with np.load(native / "001/NATIVE_EVALUATED.npz", allow_pickle=False) as before, np.load(
            native / "003/NATIVE_EVALUATED.npz", allow_pickle=False) as after:
        world = before["points"] @ before["matrix_world"][:3,:3].T + before["matrix_world"][:3,3]
        loops = before["triangle_loops"]
        corner_sources = np.full(len(before["evaluated_corner_normals"]), -1, dtype=np.int64)
        corner_sources[loops.ravel()] = before["native_triangles"].ravel()
        moved = np.any(before["points"] != after["points"], axis=1)
        normal_a, normal_b = before["evaluated_corner_normals"], after["evaluated_corner_normals"]
        changed_normals = np.any(normal_a != normal_b, axis=1)
        if np.any(corner_sources[changed_normals] < 0):
            raise ValueError("An actual changed evaluated normal has no native vertex source")
        centers = {"target": (1.43574434741478, 1.5057778386366083),
                   "reference": (1.399188791998673, 1.5057778386366083)}
        pitch = .112/720
        tx, ty = (world[:,1]-centers["target"][0])/pitch, (centers["target"][1]-world[:,2])/pitch
        rx, ry = (world[:,1]-centers["reference"][0])/pitch, (centers["reference"][1]-world[:,2])/pitch
        protective = {"outside_local": (abs(tx)>72)|(ty<28)|(ty>97),
                      "target_aperture_proxy": (abs(tx)<=72)&(abs(ty)<28),
                      "reference_eye_proxy": (abs(rx)<=102)&(abs(ry)<=90)}
        measured = {name: {"position_changes": int(np.count_nonzero(moved & scope)),
                           "evaluated_normal_changes": int(np.count_nonzero(changed_normals & scope[corner_sources]))}
                    for name, scope in protective.items()}
        for name, scope in protective.items():
            ids, = np.nonzero(changed_normals & scope[corner_sources])
            if not len(ids):
                measured[name]["max_evaluated_angular_change_degrees"] = 0.0
                continue
            a, b = (np.asarray(normal[ids], dtype=np.float64) for normal in (normal_a, normal_b))
            measured[name]["max_evaluated_angular_change_degrees"] = float(np.degrees(np.arctan2(
                np.linalg.norm(np.cross(a, b), axis=1), np.einsum("ij,ij->i", a, b))).max())
        if any(row["position_changes"] for row in measured.values()) or not np.array_equal(
                before["authored_corner_normals"], after["authored_corner_normals"]):
            raise ValueError("Private preview moved protected coordinates or authored normals")
    return measured


def main(root):
    proof = read(root / "RESULT.json")
    if proof["status"] != "pass":
        raise ValueError("Failed engineering cannot be represented as independently accepted")
    raw, = [p for p in (root / "owned/service").iterdir() if (p / "WIRE.jsonl").is_file()]
    observations = {key: verify_rays(raw / stage) for key, stage in (("initial","001"),("changed","004"),("undone","007"))}
    measured = measured_scope(raw)
    print(save(root / "BOUNDARY_AUDIT.json", {"status": "pass", "primary_receipt": pin(root/"RESULT.json"),
          "independent_visible_and_principal_source_witnesses": observations, "fixed_native_eye_proxies": measured}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    main(cli.parse_args().root)
