"""Score reported image positions and native drafts without production state."""
from argparse import ArgumentParser
from dataclasses import dataclass
from functools import lru_cache
from hashlib import file_digest
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

RUNS = Path("D:/HumanEye/runs")
PREVIOUS = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"
GALLERY = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/GALLERY.json"
GALLERY_SHA = "4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b"
FROZEN_INPUT = PREVIOUS / "artec_input/INPUT.json"
FROZEN_BIND = PREVIOUS / "p/c02/continuous/CURRENT_BIND.json"
MAX_RAY_WORLD = 25.
WITNESS_ERROR_MM = .008


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    p = Path(path).resolve(strict=True)
    with p.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(p), "bytes": p.stat().st_size, "sha256": digest}


def checked(ref):
    path = Path(ref["path"])
    actual = pin(path)
    if actual["sha256"] != ref["sha256"] or actual["bytes"] != ref["bytes"]:
        raise ValueError(f"Frozen evidence changed: {path}")
    return path


def save(path, data):
    with Path(path).open("x", encoding="utf-8", newline="\n") as output:
        json.dump(data, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


@dataclass(frozen=True)
class View:
    world: np.ndarray
    size: float
    pixel_pitch: float

    @classmethod
    def from_record(cls, row):
        w, h = row["full_resolution"]
        matrix = np.asarray(row["world_camera"], dtype=float)
        if (w <= 0 or w != h or row["crop"] is not None or matrix.shape != (4, 4)
                or not np.isfinite(matrix).all() or row["scale"] <= 0):
            raise ValueError("The selected view does not have the original square orthographic raster")
        return cls(matrix, w, float(row["scale"]) / w)

    @property
    def direction(self):
        return -self.world[:3, 2]

    def contains(self, pixel):
        return bool(np.all((pixel >= 0.) & (pixel < self.size)))

    def ray_origin(self, pixel):
        offset = (pixel - self.size / 2.) * self.pixel_pitch
        return self.world[:3, 3] + self.world[:3, 0] * offset[0] - self.world[:3, 1] * offset[1]

    def project(self, world):
        horizontal, vertical = self.world[:3, :2].T @ (world - self.world[:3, 3])
        return self.size / 2. + np.array([horizontal, -vertical]) / self.pixel_pitch


def first_hit(world, faces, camera, pixel):
    """Intersect all frozen native triangles and report tied surface hits."""
    start = camera.ray_origin(pixel)
    direction = camera.direction
    results = []
    for i in range(0, len(faces), 32768):
        a, b, c = world[faces[i:i + 32768]].transpose(1, 0, 2)
        edge, cross_edge = b - a, c - a
        p = np.cross(direction, cross_edge)
        det = np.einsum("ij,ij->i", edge, p)
        possible = np.abs(det) > 1e-16
        inv = np.divide(1., det, out=np.zeros_like(det), where=possible)
        t = start - a
        u = np.einsum("ij,ij->i", t, p) * inv
        q = np.cross(t, edge)
        v = q @ direction * inv
        depth = np.einsum("ij,ij->i", cross_edge, q) * inv
        indexes = np.flatnonzero(possible & (u >= -1e-10) & (v >= -1e-10)
                                 & (u + v <= 1. + 1e-10) & (depth > 0.) & (depth <= MAX_RAY_WORLD))
        for j in indexes:
            normal = np.cross(edge[j], cross_edge[j])
            facing = float(np.dot(normal / np.linalg.norm(normal), -direction))
            results.append((float(depth[j]), i + int(j), float(u[j]), float(v[j]), facing))
    if not results:
        return None
    results.sort()
    depth, triangle, u, v, facing = results[0]
    return {"triangle": triangle, "world": start + direction * depth,
            "barycentric": np.array([1. - u - v, u, v]), "normal_dot_toward_view": facing,
            "ties": [row[1] for row in results if abs(row[0] - depth) <= 1e-10]}


@lru_cache(maxsize=4)
def native(path):
    with np.load(path, allow_pickle=False) as array:
        return tuple(array[key] for key in ("world", "triangles", "polygons", "material_slots"))


def selected_pixel(row):
    if "pixel" in row and "box_xyxy" in row:
        raise ValueError("Declare one point or one small original-image box")
    if "box_xyxy" not in row:
        pixel = np.asarray(row["pixel"], dtype=float)
        if pixel.shape != (2,) or not np.isfinite(pixel).all():
            raise ValueError("Invalid original-image coordinates")
        return pixel, None
    box = np.asarray(row["box_xyxy"], dtype=float)
    if box.shape != (4,) or not np.isfinite(box).all() or np.any(box[2:] <= box[:2]):
        raise ValueError("Invalid original-image corner pair")
    return (box[:2] + box[2:]) / 2., box


def score_selection(row, views):
    if "image_ref" in row:
        identified = [(key, view) for key, view in views.items() if view[0]["image_ref"] == row["image_ref"]]
        if len(identified) != 1:
            raise ValueError("Unknown or ambiguous selected original")
        (alias, role), (original, source) = identified[0]
        if row.get("source", alias) != alias or row.get("role", role) != role:
            raise ValueError("Image reference conflicts with the stated source or view")
    else:
        alias, role = row["source"], row["role"]
        original, source = views[alias, role]
    pixel, box = selected_pixel(row)
    checked(original["file"])
    checked(source["source"])
    world, faces, polygons, slots = native(checked(source["native"]))
    whole_scene = source["rendered_meshes"] == [source["object_name"]]
    camera = View.from_record(original)
    if box is not None and (not camera.contains(box[:2]) or not camera.contains(box[2:])):
        raise ValueError("Box corner outside the selected original")
    result = {"source": alias, "role": role, "image_ref": original["image_ref"], "image": original["file"],
              "original_pixel": pixel.tolist(), "box_xyxy": None if box is None else box.tolist(),
              "box_center_only": box is not None, "frame": source["frame"], "full_native_scene": whole_scene,
              "source_sha256": source["source"]["sha256"], "snapshot": source["native"]}
    if not camera.contains(pixel):
        return {**result, "status": "pixel_outside_original"}
    hit = first_hit(world, faces, camera, pixel)
    if hit is None:
        return {**result, "status": "no_frozen_surface_hit"}
    index = hit["triangle"]
    face = faces[index]
    allow = source["skin_material_slots"]
    material_pair = {int(slots[i]) for i in hit["ties"]}
    front = View.from_record(source["views"]["front"])
    other_role = "oblique" if np.allclose(camera.direction, front.direction, rtol=0., atol=1e-5) else "front"
    other = View.from_record(source["views"][other_role])
    reprojected = other.project(hit["world"])
    witness = first_hit(world, faces, other, reprojected) if other.contains(reprojected) else None
    mm = 1000. * source["units_m"]
    error = float(np.linalg.norm(witness["world"] - hit["world"]) * mm) if witness else None
    visible = bool(whole_scene and witness is not None and error <= WITNESS_ERROR_MM
                   and polygons[witness["triangle"]] == polygons[index]
                   and witness["normal_dot_toward_view"] > .15 and hit["normal_dot_toward_view"] > .15)
    return {**result, "status": "frozen_surface_hit", "triangle": index,
            "polygon": int(polygons[index]), "vertices": face.tolist(), "world": hit["world"].tolist(),
            "barycentric": hit["barycentric"].tolist(), "coincident_triangle_hits": hit["ties"],
            "material_slot": int(slots[index]), "registered_skin_material": None if allow is None
            else material_pair <= set(allow), "front_projection": front.project(hit["world"]).tolist(),
            "other_view": {"role": other_role, "pixel": reprojected.tolist(),
                           "triangle": witness["triangle"] if witness else None, "world_error_mm": error,
                           "same_frozen_visible_first_surface": visible}}


def artec_data():
    fixed = read(FROZEN_INPUT)
    bind = read(FROZEN_BIND)["value"]
    staged = read(checked(fixed["input_details"]))["real_arrays"]
    history = fixed["expression_repair"]["references"][0]
    with np.load(checked(staged), allow_pickle=False) as current, np.load(checked(history), allow_pickle=False) as old:
        baseline, original, faces = current["current_mesh_xyz"] * 1000., old["world_mm"], current["current_faces"]
        if not np.array_equal(old["faces"], faces):
            raise ValueError("Independent frozen Artec topology changed")
    settings = fixed["expression_repair"]
    allowed = np.isin(np.arange(len(baseline)), settings["licensed"])
    damaged = np.any(baseline != original, axis=1)
    hard = {name: np.isin(np.arange(len(baseline)), indices) for name, indices in bind["hard_protected_vertices"].items()}
    faces_scored = damaged[faces].any(axis=1) & allowed[faces].all(axis=1) & ~np.isin(faces, bind["source_vertices"]).any(axis=1)
    if faces_scored.sum() != 524:
        raise ValueError("Original score must use the frozen 524 unmarked faces")
    return fixed, settings, baseline, original, faces, allowed, damaged, hard, faces_scored


def point_scores(case, rows):
    if pin(GALLERY)["sha256"] != GALLERY_SHA:
        raise ValueError("Frozen 077 gallery manifest changed")
    sources = read(GALLERY)["cases"][case]["sources"]
    views = {(alias, role): (view, source) for alias, source in sources.items()
             for role, view in source["views"].items()}
    start = perf_counter_ns()
    output = []
    data = artec_data() if case == "artec" else None
    for row in rows:
        try:
            observed = score_selection(row, views)
        except (ValueError, KeyError, TypeError) as error:
            output.append({"reported": row, "status": "unknown", "reason": str(error)})
            continue
        if data is not None and observed["status"] == "frozen_surface_hit":
            fixed, settings, baseline, historical, faces, allowed, damaged, hard, patch = data
            idx = observed["triangle"]
            vertices = np.asarray(observed["vertices"])
            if not np.array_equal(faces[idx], vertices):
                raise ValueError("The independently frozen Artec triangles differ from the gallery")
            residual = (baseline[vertices] - historical[vertices]) @ settings["direction"]
            signed = float(np.asarray(observed["barycentric"]) @ residual)
            x, y = observed["front_projection"]
            a, b, c, d = settings["box"]
            protected = {name: bool(mask[vertices].any()) for name, mask in hard.items()}
            observed["offline_frozen_artec_truth"] = {
                "licensed_corner_count": int(allowed[vertices].sum()), "hard_protected_corner": protected,
                "inside_registered_front_box": observed["source"] == "current" and a <= x < c and b <= y < d,
                "damaged_corner_count": int(damaged[vertices].sum()), "is_one_of_524_unmarked_faces": bool(patch[idx]),
                "signed_current_minus_healthy_mm": signed,
                "dent_at_material_position_exceeds_repeat_threshold": signed < -fixed["metric"]["repeat_mm"],
                "scope": "offline geometry at the stated point only; no editing permission or causal judgment",
            }
        output.append({"reported": row, **observed})
    return {"case": case, "rows": output, "gallery": pin(GALLERY), "wall_ns": perf_counter_ns()-start}


def above_fraction(depth):
    triangle = list(np.eye(3))
    clipped = []
    for x, y in zip(triangle, triangle[1:] + triangle[:1]):
        a, b = float(x @ depth), float(y @ depth)
        if a > 0.:
            clipped.append(x)
        if (a > 0.) != (b > 0.):
            clipped.append(x + a / (a - b) * (y - x))
    if len(clipped) < 3:
        return 0.
    u, v = np.asarray(clipped)[:, 1:].T
    return float(abs(np.sum(u * np.roll(v, -1) - v * np.roll(u, -1))))


def boundary_angles(before, after, faces, changed, limit):
    affected = changed[faces].any(axis=1)
    if not affected.any():
        return {"status": "unchanged", "affected_triangles": 0}
    edges = np.sort(faces[:, [[0,1],[1,2],[2,0]]].reshape(-1,2), axis=1)
    native_edges, groups, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    watching = np.isin(groups, groups[affected.repeat(3)])
    watch_groups = np.unique(groups[watching])
    info = {"affected_triangles": int(affected.sum()), "undirected_incident_edges": len(watch_groups)}
    if np.any(counts[watch_groups] != 2):
        return {**info,"status":"unknown","reason":"open_or_nonmanifold_adjacent_edge"}
    rows = np.flatnonzero(watching)
    ordered = rows[np.argsort(groups[rows],kind="stable")].reshape(-1,2) // 3
    incident, indices = np.unique(ordered,return_inverse=True)
    normals = []
    for state in (before,after):
        p, q, r = state[faces[incident]].transpose(1,0,2)
        vectors = np.cross(q-p,r-p)
        lengths = np.linalg.norm(vectors,axis=1)
        if np.any(lengths <= 0.):
            return {**info,"status":"unknown","reason":"degenerate_adjacent_triangle"}
        normals.append(vectors/lengths[:,None])
    prior, actual = normals
    count_flip = int(np.count_nonzero(np.einsum("ij,ij->i",prior,actual)<=0.))

    def angle(rows):
        a,b = rows[indices.reshape(-1,2)].transpose(1,0,2)
        dot = np.einsum("ij,ij->i",a,b)
        cross = np.linalg.norm(np.cross(a,b),axis=1)
        return np.degrees(np.arctan2(cross,dot))

    shift = angle(actual)-angle(prior)
    increases = int(np.count_nonzero(shift>limit))
    return {**info,"status":"failed" if increases or count_flip else "passed",
            "adjacent_normals_reversed":count_flip,"extra_folds_above_limit":increases,"limit_deg":limit,
            "max_fold_increase_deg":float(shift.max()),
            "most_increased_edge":native_edges[watch_groups[int(np.argmax(shift))]].tolist()}


def draft_score(path, bound=None):
    start = perf_counter_ns()
    fixed, settings, baseline, original, faces, allowed, damaged, hard, patch = artec_data()
    with np.load(path, allow_pickle=False) as actual:
        if "zero_mm" in actual:
            zero, draft = actual["zero_mm"],actual["world_mm"]
        else:
            zero, draft = actual["off_world"]*1000.,actual["world"]*1000.
        if not np.array_equal(actual["faces"], faces) or not np.array_equal(zero, baseline):
            raise ValueError("Cold draft topology or zero-weight original disagrees with the frozen input")
        if draft.shape != baseline.shape or not np.isfinite(draft).all():
            raise ValueError("Cold draft coordinates are invalid")
    displacement = draft - baseline
    measured = np.linalg.norm(displacement, axis=1)
    changed = np.any(displacement != 0., axis=1)
    selected = faces[patch]
    a, b, c = original[selected].transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b-a, c-a), axis=1) / 2.
    tolerance = fixed["metric"]["repeat_mm"]

    def region(values):
        depth = ((values - original) @ settings["direction"])[selected]
        integrated = (np.square(depth.sum(axis=1)) + np.square(depth).sum(axis=1)) / 12.
        excess = sum(area * above_fraction(row-tolerance) for area, row in zip(areas, depth))
        dents = sum(area * above_fraction(-row-tolerance) for area, row in zip(areas, depth))
        return {"rms_mm": float(np.sqrt(np.average(integrated, weights=areas))),
                "excess_outward_area_mm2": float(excess), "excess_inward_area_mm2": float(dents),
                "outside_tolerance_area_mm2": float(excess+dents)}

    clean = allowed & ~damaged
    prior, after = region(baseline), region(draft)
    protect = {"frozen": hard}
    if bound:
        runtime = read(bound)
        details = runtime.get("value",runtime)["hard_protected_vertices"]
        protect["actual_bound"] = {name: np.isin(np.arange(len(draft)), ids) for name, ids in details.items()}
    return {"input_npz": pin(path), "world_zero_exact_frozen_source": True, "scored_faces": int(patch.sum()),
            "unmarked_area_mm2": float(areas.sum()), "before": prior, "actual": after,
            "rms_gain_mm": prior["rms_mm"] - after["rms_mm"], "dose_sum_mm": float(measured.sum()),
            "peak_mm": float(measured.max()), "moved_vertices": int(changed.sum()),
            "unlicensed_vertices_moved": int(np.count_nonzero(changed & ~allowed)),
            "original_normal_vertices_in_license": int(clean.sum()),
            "original_normal_vertices_moved": int(np.count_nonzero(changed & clean)),
            "hard_protected_moves": {label: {name: int(np.count_nonzero(changed & guard))
                                  for name, guard in masks.items()} for label, masks in protect.items()},
            "adjacent_edge_evidence": boundary_angles(baseline,draft,faces,changed,
                                                       fixed["metric"]["fold_increase_max_deg"]),
            "contact_evidence": "evaluate separately on the actual ordinary preview receipt",
            "wall_ns": perf_counter_ns()-start}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    point = commands.add_parser("points")
    point.add_argument("--case", choices=("artec", "wind"), required=True)
    draft = commands.add_parser("draft")
    draft.add_argument("--bound", type=Path)
    for parser in (point, draft):
        parser.add_argument("--input", type=Path, required=True)
        parser.add_argument("--out", type=Path)
    args = cli.parse_args()
    report = (point_scores(args.case, read(args.input)) if args.command == "points"
              else draft_score(args.input, args.bound))
    if args.out:
        save(args.out, report)
    else:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
