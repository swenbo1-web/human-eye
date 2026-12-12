"""Recompute two fixed UV support comparisons from 102/103. Requires NumPy and Pillow.

Run python -B support.py to check SUPPORT.json, or append --write to regenerate it.
No plugin, Blender, external process or renderer is involved.
"""
import argparse
import hashlib
import json
from fractions import Fraction as Q
from pathlib import Path

import numpy as np
from PIL import Image


RUNS = Path("D:/HumanEye/runs")
ARCHIVES = {
    "M6-PLUGIN-DENSE-SKIN-COLOUR-102": "d0066d062d4be51fc4d84174eaa5aa95a4c0309136806da9fc12ae5ea685d4ba",
    "M6-PLUGIN-COLOUR-FILE-DELIVERY-103": "614ae160dd28fd6793863bcd65fc2bafc85d1ebb0e8a993f102c9a473fbaa761",
}
GUARD = Q(1, 2**20)


def check(condition, label):
    if not condition:
        raise ValueError(label)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verified(pin):
    path = Path(pin["path"])
    check(path.stat().st_size == pin["bytes"] and digest(path) == pin["sha256"], path)
    return path


def archive(name):
    index = RUNS / name / "RAW_INVENTORY.json"
    check(digest(index) == ARCHIVES[name], index)
    rows = {r["relative"]: r for r in json.loads(index.read_bytes())["files"]}

    def read(relative):
        row = rows[relative]
        check(Path(row["path"]) == index.parent / relative, relative)
        return json.loads(verified(row).read_bytes())

    return read


def identity(old, new, job, cold):
    for key in ("object_name", "material_slot", "uv_map", "frame", "units_m",
                "protected_faces", "writable_faces"):
        check(old[key] == new[key] == job["scope"][key], key)
    check(old["texel_interpolation"] == new["texel_interpolation"] == "Closest", "baseline")
    check(old["native_signatures"] == new["native_signatures"] ==
          cold["source_native"]["exact_registered_native"]["native_rows"], "source")
    for key in ("native", "blend"):
        check(new[key] == job["scope"][key], key)
        verified(old[key])
        verified(new[key])
        check(old[key]["sha256"] == new[key]["sha256"], key)
    for phase in ("current", "reference"):
        src = new["colour_source"][phase]["image"]
        prior = old["colour_source"][phase]["image"]
        check(src == job["scope"]["colour_source"][phase]["image"], phase)
        verified(src)
        verified(prior)
        check(prior["sha256"] == src["sha256"], phase)
    ref = new["colour_source"]["reference"]["native"]
    verified(ref)
    check(ref["sha256"] == new["native"]["sha256"], "reference geometry")
    with np.load(new["native"]["path"], allow_pickle=False) as z:
        rows = {k: hashlib.sha256(z[k].tobytes()).hexdigest() for k in z.files}
        check(rows == new["native_signatures"], "raw arrays")
        for k in rows.keys() - {"materials"}:
            check(rows[k] == cold["actual_native"]["native_rows"][k], k)
        return z["uv"].reshape(-1, 3, 2), z["materials"], z["faces"]


def texels(case, atlas, cold):
    def rgb(key):
        with Image.open(case["colour_source"][key]["image"]["path"]) as image:
            return np.array(image.convert("RGB"))

    current, reference = rgb("current"), rgb("reference")
    height, width, _ = current.shape
    for array, key in ((current, "input_rgb"), (reference, "reference_rgb")):
        check(hashlib.sha256(array).hexdigest() == atlas[key], key)
    y, x = np.where((current != reference).any(axis=2))
    cells = sorted(zip(x.tolist(), y.tolist()))
    check(len(cells) == 197, "source differences")
    physical = cold["physical_restoration"]
    slot, = physical["per_slot_actual_delivery"]
    edited = {(u, height - 1 - v) for u, v in slot["actual_atlas_texels"]}
    check(slot["factor"] == 1 and slot["packed_edit_sha"] == atlas["packed_edit_sha"], "layer")
    check(slot["actual_native_assignments"] == atlas["assigned_faces"], "material assignments")
    check(edited == {tuple(a["xy"]) for a in atlas["full_colour_actions"] if a["physical_action"] == "repaired"},
          "cold actions")
    check(edited <= set(cells) and len(edited) == atlas["physical_changes"], "action coverage")
    for u, v in edited:
        current[v, u] = reference[v, u]
    check(hashlib.sha256(current).hexdigest() == atlas["verified_edited_rgb"], "full edited atlas")
    return cells, edited, (width, height)


def intersects(triangle, centre, radius):
    """Closed triangle/rectangle separating axes. Box axes already tested."""
    for a, b in zip(triangle, triangle[1:] + triangle[:1]):
        nx, ny = a[1] - b[1], b[0] - a[0]
        projections = [(x - centre[0]) * nx + (y - centre[1]) * ny for x, y in triangle]
        reach = abs(nx) * radius[0] + abs(ny) * radius[1]
        if min(projections) > reach or max(projections) < -reach:
            return False
    return True


def support(triangles, faces, cells, size, radius):
    # All input coordinates are float32 dyadics multiplied by a power of two.
    # The broad pass uses binary64. The remaining separating axes use exact fractions.
    bounds = tuple(radius + n * GUARD for n in size)
    margin = np.array(bounds, dtype=np.float64)
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    centres = np.array(cells) + 0.5
    active = faces[(high[faces] >= centres.min(axis=0) - margin).all(axis=1)
                   & (low[faces] <= centres.max(axis=0) + margin).all(axis=1)]
    exact = {int(k): [tuple(map(Q, p)) for p in triangles[k].tolist()] for k in active}
    results = {}
    for cell, mid in zip(cells, centres):
        indices = active[(high[active] >= mid - margin).all(axis=1)
                         & (low[active] <= mid + margin).all(axis=1)]
        point = tuple(map(Q, mid.tolist()))
        owners = {int(i) for i in indices if intersects(exact[int(i)], point, bounds)}
        results[cell] = len(indices), owners
    return results


def summarize(cells, near, linear, allowed, protected):
    result = {"texels": len(cells)}
    for mode, table in (("Closest", near), ("Linear", linear)):
        owners = set().union(*(table[c][1] for c in cells))
        result[mode] = {
            "box_pairs": sum(table[c][0] for c in cells),
            "intersections": sum(len(table[c][1]) for c in cells),
            "face_count": len(owners), "faces": sorted(owners),
            "outside_permission": sorted(owners - allowed), "protected": sorted(owners & protected),
            "all_owners_within_licence": owners <= allowed and not owners & protected,
        }
    added = set(result["Linear"]["faces"]) - set(result["Closest"]["faces"])
    result["new_faces"] = sorted(added)
    result["new_face_texels"] = {str(f): [c for c in cells if f in linear[c][1]] for f in sorted(added)}
    result["texels_gaining_owners"] = sum(bool(linear[c][1] - near[c][1]) for c in cells)
    return result


def witness(triangles, faces, edited, near, linear):
    face, cell = 73246, (2300, 1392)
    weights = (Q(35, 100), Q(64, 100), Q(1, 100))
    tri = triangles[face].tolist()
    point = [sum(w * Q(v[k]) for w, v in zip(weights, tri)) for k in range(2)]
    dx, dy = [abs(t - pixel - Q(1, 2)) for t, pixel in zip(point, cell)]
    factor = max(0, 1 - dx) * max(0, 1 - dy)
    check(cell in edited and face not in near[cell][1] and face in linear[cell][1] and factor > 0, "witness")
    return {"face": face, "ordered_vertices": faces[face].tolist(), "barycentric": list(map(float, weights)),
            "corner_texel_coordinates": tri, "point_texel_coordinates": list(map(float, point)),
            "texel": cell, "edited_in_103": True, "closest_weight": 0,
            "linear_weight_exact": str(factor), "linear_weight": float(factor)}


def analyse(a, b, group, folder, expected):
    job = b(folder + "/JOB.json")
    evidence = b(folder + "/EVIDENCE.json")
    cold = b(folder + "/OUTPUT/NATIVE.json")
    saved = cold["actual_readback_source"]
    verified(saved)
    check(saved == job["active_or_saved_file"] == evidence["current_editable_or_live_QA_copy"], "delivery")
    b_case = b("engineering/inputs/PUBLIC.json")[group]["texture"]
    uv, materials, faces = identity(a, b_case, job, cold)
    cells, edited, size = texels(b_case, evidence["full_atlas"], cold)
    check(len(edited) == expected and np.isfinite(uv).all() and uv.shape[:2] == faces.shape, "fixture")
    indices = np.flatnonzero(materials == b_case["material_slot"])
    triangles = uv.astype(np.float64) * size
    triangles[:, :, 1] = size[1] - triangles[:, :, 1]
    near = support(triangles, indices, cells, size, Q(1, 2))
    linear = support(triangles, indices, cells, size, Q(1))
    check(all(near[c][1] <= linear[c][1] for c in cells), "monotonicity")
    args = near, linear, set(b_case["writable_faces"]), set(b_case["protected_faces"])
    result = {
        "cold_fixture": folder, "size": size, "material_faces": len(indices),
        "identity": {"same_102_103_inputs_and_face_permissions": True, "native_102": a["native"],
                     "native_103": b_case["native"], "source_blend_sha256": a["blend"]["sha256"],
                     "uv_array_sha256": a["native_signatures"]["uv"], "saved_103": saved,
                     "current_png_sha256": a["colour_source"]["current"]["image"]["sha256"],
                     "reference_png_sha256": a["colour_source"]["reference"]["image"]["sha256"]},
        "permitted_face_count": len(args[2]), "kept_103": sorted(set(cells) - edited),
        "all_differences": summarize(cells, *args), "edited_103": summarize(sorted(edited), *args),
    }
    check(result["edited_103"]["Closest"]["faces"] == sorted(evidence["full_atlas"]["assigned_faces"]),
          "recomputed Closest owners vs cold assignments")
    if group == "cases":
        result["single_texel_witness"] = witness(triangles, faces, edited, near, linear)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    a, b = map(archive, ARCHIVES)
    old = a("engineering/inputs/PUBLIC.json")
    data = {
        "basis": "UV support only on the original registered slot. Clip, single level, closed bounds, top-left pixel coordinates.",
        "scope": "Prospective owner sets. Visibility, filtering in Blender, permission to write and actual Linear edits remain untested.",
        "half_width_texels_before_guard": {"Closest": 0.5, "Linear": 1.0},
        "normalized_guard_per_axis": str(GUARD), "source_inventory_sha256": ARCHIVES,
        "artec": analyse(old["cases"]["texture"], b, "cases", "fixture/S01_001", 194),
        "lee": analyse(old["lee"]["texture"], b, "lee", "fixture/S02_001", 195),
    }
    out = Path(__file__).with_name("SUPPORT.json")
    content = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if args.write:
        out.write_bytes(content)
    check(json.loads(out.read_bytes()) == json.loads(content), "SUPPORT.json mismatch")
    print(out.name, digest(out))


if __name__ == "__main__":
    main()
