"""Planning-only calibration on the sealed 078 model rectangles and 077 ordinary gallery."""
import json
from pathlib import Path
import runpy
import subprocess

import numpy as np


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
OLD = runpy.run_path(str(VERIFY / "m6_bound_reference_to_preview_078_preflight/score_artec_pin.py"))
CHECK, PROJECT, RAY = (OLD[key] for key in ("checked", "project", "nearest_faces"))
PRODUCT = "10a046773ac3e5414716c32b91ba5c72c0e01c0a"


class ProjectedSurface:
    def __init__(self, xyz, triangles, metadata):
        self.xyz = xyz
        self.triangles = triangles
        self.view = metadata
        self.camera_direction = np.asarray(metadata["world_camera"])[:3, 2]
        tri_uv = PROJECT(xyz, metadata)[0][triangles]
        self.low = tri_uv.min(axis=1)
        self.high = tri_uv.max(axis=1)

    def first(self, pixel):
        x, y = pixel
        rows = np.flatnonzero((self.low[:, 0] <= x + 1e-8) & (self.high[:, 0] >= x - 1e-8) &
                              (self.low[:, 1] <= y + 1e-8) & (self.high[:, 1] >= y - 1e-8))
        if not len(rows):
            return None
        ids = self.triangles[rows].ravel()
        hits = RAY(self.xyz[ids], np.arange(len(ids)).reshape(-1, 3), self.view, np.asarray(pixel))
        if len(hits) != 1:
            return None
        _, local, bary = hits[0]
        return int(rows[local]), bary


def read_material(pixel, views, slots, allowed, triangles, direction, units):
    first = views["current", "front"].first(pixel)
    if first is None:
        return None
    row, bary = first
    vertices = triangles[row]
    world = {}
    for state in ("current", "historical"):
        corners = views[state, "front"].xyz[vertices]
        world[state] = bary @ corners
        normal = np.cross(corners[1] - corners[0], corners[2] - corners[0])
        length = np.linalg.norm(normal)
        if slots[state][row] not in allowed[state] or length == 0:
            return None
        for camera in ("front", "oblique"):
            surface = views[state, camera]
            if normal @ surface.camera_direction <= .15 * length:
                return None
            hit = first if (state, camera) == ("current", "front") else surface.first(PROJECT(world[state], surface.view)[0])
            if hit is None or hit[0] != row or np.linalg.norm(hit[1] @ corners - world[state]) * units > .002:
                return None
    return row, float((world["historical"] - world["current"]) @ direction * units)


def baseline_parser(regions, ref):
    path = "human_eye_plugin/local_refine_guided_reference.py"
    source = subprocess.check_output(["git", "show", f"{PRODUCT}:{path}"], cwd=HERE)
    module = {"__name__": "pinned_078_wire_contract"}
    exec(compile(source, path, "exec"), module)
    request = {"op": "compare_reference", "feature": "horizontal_relief", "preserve": list(module["PROTECTION"])}
    results = {}
    for field, key in (("pixel", "center_px"), ("box", "box_inclusive_px")):
        ends = {role: {"image_ref": ref, field: region[key]} for role, region in regions.items()}
        try:
            module["request"]({**request, **ends}, "preflight", "preflight", True)
            results[field] = "accepted_by_request_parser"
        except ValueError as exc:
            results[field] = str(exc)
    return {"product": PRODUCT, "stage": "offline_request_parser", **results}


def main():
    old_review = json.loads((VERIFY / "m6_bound_reference_to_preview_078_review/RESULT.json").read_bytes())
    for slot in ("artec_B", "wind_B"):
        CHECK(Path(old_review["raw_root"]) / "consumer/app_formal_001" / slot / "turn_1/FINAL.txt",
              old_review["first_answer_sha256"][slot])
    archive = OLD["RUN"]
    inventory = json.loads(CHECK(archive / "RAW_INVENTORY.json", OLD["INVENTORY_SHA"]).read_bytes())
    hashes = {row["relative"]: row["sha256"] for row in inventory["files"]}
    def read_original(relative):
        return json.loads(CHECK(archive / relative, hashes[relative]).read_bytes())
    gallery = read_original("gallery/GALLERY.json")["cases"]
    cfg = read_original("preflight/p04/artec_B/ARMED.json")["local_refine"]["expression_repair"]
    repeat = float(cfg["same_side_history"]["repeat_mm"])
    sources = gallery["artec"]["sources"]
    units = sources["current"]["units_m"] * 1000
    views, slots, allowed = {}, {}, {}
    triangles = polygons = None
    for state, source in sources.items():
        if source["rendered_meshes"] != [source["object_name"]] or source["units_m"] * 1000 != units:
            raise ValueError("Single-surface, common-scale calibration requires the sealed Artec pair")
        native = source["native"]
        with np.load(CHECK(Path(native["path"]), native["sha256"]), allow_pickle=False) as mesh:
            xyz = mesh["world"]
            if triangles is None:
                triangles, polygons = mesh["triangles"], mesh["polygons"]
            elif not (np.array_equal(triangles, mesh["triangles"]) and np.array_equal(polygons, mesh["polygons"])):
                raise ValueError("No common native triangle and polygon identities")
            slots[state] = mesh["material_slots"]
        allowed[state] = source["skin_material_slots"]
        for camera in ("front", "oblique"):
            view = source["views"][camera]
            CHECK(Path(view["file"]["path"]), view["file"]["sha256"])
            views[state, camera] = ProjectedSurface(xyz, triangles, view)
    def sample(pixel):
        return read_material(pixel, views, slots, allowed, triangles, np.asarray(cfg["direction"]), units)
    regions = {}
    for role, previous in (("target", "artec_B_picked"), ("reference", "artec_B_suggested_reference")):
        case = old_review["posthoc_boxes"]["cases"][previous]
        box = case["box_inclusive_px"]
        x0, y0, x1, y1 = box
        pin = sample(case["original_image_pixel"])
        if pin is None:
            raise ValueError("Registered center not visible at both endpoints")
        region = {"box_inclusive_px": box, "center_px": case["original_image_pixel"],
                  "center_triangle": pin[0], "center_signed_mm": pin[1], "grids": {}}
        for side in (3, 9):
            values = []
            for iy in range(side):
                for ix in range(side):
                    xy = [x0 + (ix + .5) * (x1 + 1 - x0) / side, y0 + (iy + .5) * (y1 + 1 - y0) / side]
                    hit = sample(xy)
                    if hit is not None:
                        values.append({"pixel": xy, "native_triangle": hit[0], "signed_mm": hit[1]})
            actual = [r for r in values if abs(r["signed_mm"]) > repeat]
            region["grids"][str(side)] = {"probes": side * side, "four_view_same_surface": len(values),
                "unknown": side * side - len(values), "above_repeat": len(actual),
                "strongest_observed": max(actual, key=lambda r: abs(r["signed_mm"])) if actual else None}
        regions[role] = region
    wind = {}
    for state, source in gallery["wind"]["sources"].items():
        native = source["native"]
        with np.load(CHECK(Path(native["path"]), native["sha256"]), allow_pickle=False) as mesh:
            wind[state] = {"vertices": len(mesh["world"]), "triangles": len(mesh["triangles"])}
    parser = baseline_parser(regions, sources["current"]["views"]["front"]["image_ref"])
    print(json.dumps({"gallery_sha256": hashes["gallery/GALLERY.json"], "first_answer_sha256": {
        slot: old_review["first_answer_sha256"][slot] for slot in ("artec_B", "wind_B")},
        "artec_signed_history_minus_current_outward_repeat_mm": repeat, "regions": regions,
        "wind_native_counts": wind, "baseline": parser, "read_only": True}, indent=2))


if __name__ == "__main__":
    main()
