"""Independently locate registered original-image probes and verify material correspondence."""
from argparse import ArgumentParser
from collections import Counter
from functools import cached_property
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_bound_reference_to_preview_078/scoring"))
from score078 import GALLERY, GALLERY_SHA, MAX_RAY_WORLD, View, artec_data, checked, draft_score, native, pin, read, save

FACING_MIN = .15
POSITION_TOL_MM = .008
SCREEN_EDGE_TOL = 1e-7
RAY_TIE_WORLD = 1e-10


def cross2d(a, b):
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


class ScreenMesh:
    """Raster-plane barycentrics followed by interpolated depth on the original native triangles."""

    def __init__(self, world, faces, view, foregrounds=()):
        self.world = world
        self.faces = faces
        self.camera = View.from_record(view)
        axes = self.camera.world[:3, :3]
        origin = self.camera.world[:3, 3]
        camera_relative = (world - origin) @ axes
        self.front = axes[:, 2]
        coordinates = self.camera.size / 2. + camera_relative[:, :2] * [1, -1] / self.camera.pixel_pitch
        self.uv = coordinates[faces]
        self.low = self.uv.min(axis=1)
        self.high = self.uv.max(axis=1)
        self.depth = -camera_relative[:, 2]
        self.foregrounds = foregrounds

    def occluded_by_foreground(self, pixel, first_depth):
        origin = self.camera.ray_origin(pixel)
        direction = self.camera.direction
        static = np.abs(direction) <= 1e-16
        for lower, upper in self.foregrounds:
            if np.any(static & ((origin < lower) | (origin > upper))):
                continue
            a, b = (lower[~static]-origin[~static])/direction[~static], (upper[~static]-origin[~static])/direction[~static]
            entry = float(np.maximum.reduce(np.minimum(a,b)))
            leave = float(np.minimum.reduce(np.maximum(a,b)))
            if max(entry,0.) <= leave and max(entry,0.) < first_depth:
                return True
        return False

    def front_face(self, pixel):
        if not self.camera.contains(pixel):
            return None, "outside_original_view"
        rows = np.flatnonzero(((self.low - SCREEN_EDGE_TOL <= pixel)
                               & (self.high + SCREEN_EDGE_TOL >= pixel)).all(axis=1))
        if not len(rows):
            return None, "no_first_surface"
        corners = self.uv[rows]
        a = corners[:, 1] - corners[:, 0]
        b = corners[:, 2] - corners[:, 0]
        q = pixel - corners[:, 0]
        denominator = cross2d(a, b)
        usable = np.abs(denominator) > 1e-14
        v = np.divide(cross2d(q, b), denominator, where=usable, out=np.zeros_like(denominator))
        w = np.divide(cross2d(a, q), denominator, where=usable, out=np.zeros_like(denominator))
        barycentric = np.stack([1. - v - w, v, w], axis=1)
        depth = np.sum(self.depth[self.faces[rows]] * barycentric, axis=1)
        inside = usable & (barycentric >= -1e-10).all(axis=1) & (depth > 0) & (depth <= MAX_RAY_WORLD)
        order = np.flatnonzero(inside)
        if not len(order):
            return None, "no_first_surface"
        first = order[np.argmin(depth[order])]
        if self.foregrounds and self.occluded_by_foreground(pixel, depth[first]):
            return None, "checked_foreground_is_first_surface"
        if np.count_nonzero(np.abs(depth[order] - depth[first]) <= RAY_TIE_WORLD) != 1:
            return None, "multiple_first_surfaces"
        row = int(rows[first])
        weights = barycentric[first]
        world_corners = self.world[self.faces[row]]
        normal = np.cross(world_corners[1] - world_corners[0], world_corners[2] - world_corners[0])
        length = np.linalg.norm(normal)
        if not length or float(normal @ self.front / length) <= FACING_MIN:
            return None, "grazing_or_back_facing_first_surface"
        return (row, weights, weights @ world_corners), None


class Source:
    def __init__(self, name, source, foregrounds=()):
        self.name = name
        self.data = source
        if self.data["rendered_meshes"] != [self.data["object_name"]]:
            raise ValueError("Archived native geometry must account for the entire source rendering")
        checked(source["source"])
        self.native = checked(source["native"])
        world, triangles, polygons, slots = native(self.native)
        self.world, self.triangles, self.polygons, self.slots = world, triangles, polygons, slots
        self.allowed = source["skin_material_slots"]
        self.projected = {}
        self.foregrounds = foregrounds

    def screen(self, role):
        if role not in self.projected:
            view = self.data["views"][role]
            checked(view["file"])
            self.projected[role] = ScreenMesh(self.world, self.triangles, view, self.foregrounds)
        return self.projected[role]

    @cached_property
    def unit_mm(self):
        return 1000. * self.data["units_m"]

    @cached_property
    def loops(self):
        with np.load(self.native, allow_pickle=False) as native_rows:
            return native_rows["triangle_loops"] if "triangle_loops" in native_rows else None

    def witness(self, row, world, role, tolerance, *, same_polygon=False):
        screen = self.screen(role)
        pixel = screen.camera.project(world)
        hit, failure = screen.front_face(pixel)
        if failure:
            return None, failure
        actual, _, point = hit
        retained = self.polygons[actual] == self.polygons[row] if same_polygon else actual == row
        if not retained or np.linalg.norm(point - world) * self.unit_mm > tolerance:
            return None, "selected_material_is_not_first_surface"
        return pixel.tolist(), None


class Study:
    def __init__(self, case, tolerance=POSITION_TOL_MM, current_foregrounds=()):
        self.gallery = pin(GALLERY)
        if self.gallery["sha256"] != GALLERY_SHA:
            raise ValueError("Frozen gallery changed")
        self.case = case
        self.tolerance = tolerance
        self.samples = {}
        self.source = {name: Source(name, source, current_foregrounds if name == "current" else ()) for name, source in
                       read(GALLERY)["cases"][case]["sources"].items()}
        self.refs = {view["image_ref"]: (name, role) for name, source in self.source.items()
                     for role, view in source.data["views"].items()}
        current, old = self.source["current"], self.source["historical"]
        self.common = (case == "artec" and current.data["frame"] == old.data["frame"]
                       and current.unit_mm == old.unit_mm and current.world.shape == old.world.shape
                       and current.data["object_name"] == old.data["object_name"]
                       and np.array_equal(current.triangles, old.triangles)
                       and np.array_equal(current.polygons, old.polygons)
                       and current.loops is not None and np.array_equal(current.loops, old.loops)
                       and np.array_equal(current.slots, old.slots))
        self.repeat = None
        if self.common:
            frozen, settings, current_mm, old_mm, faces, *_ = artec_data()
            if (not np.array_equal(current.triangles, faces)
                    or not np.array_equal(current.world * current.unit_mm, current_mm)
                    or not np.array_equal(old.world * old.unit_mm, old_mm)):
                raise ValueError("Gallery material identity disagrees with independent specimen arrays")
            self.direction = np.asarray(settings["direction"])
            self.repeat = float(frozen["metric"]["repeat_mm"])

    def sample(self, origin, view, uv):
        key = (origin, view, tuple(float(value) for value in uv))
        if key not in self.samples:
            self.samples[key] = self._sample(origin, view, key[2])
        return self.samples[key]

    def _sample(self, origin, view, uv):
        selected = self.source[origin]
        pixel = np.asarray(uv, dtype=float)
        result = {"pixel": pixel.tolist()}
        hit, problem = selected.screen(view).front_face(pixel)
        if problem:
            return {**result, "unknown": f"selected/{view}/{problem}"}
        row, barycentric, world = hit
        result.update(native_triangle=row, polygon=int(selected.polygons[row]), material_slot=int(selected.slots[row]),
                      corners=selected.triangles[row].tolist(), selected_world=world.tolist(),
                      barycentric=barycentric.tolist())
        if selected.allowed is not None and result["material_slot"] not in selected.allowed:
            return {**result, "unknown": "selected_first_surface_is_other_layer", "first_native_surface": True}
        other = "oblique" if view == "front" else "front"
        witness, problem = selected.witness(row, world, other, self.tolerance, same_polygon=True)
        if problem:
            return {**result, "unknown": f"selected/{other}/{problem}"}
        result.update(selected_surface_same_version_two_views=True, registered_skin_same_version_two_views=selected.allowed is not None,
                      selected_witness={"view": other, "pixel": witness})
        if selected.allowed is None:
            return {**result, "unknown": "selected_layer_not_registered"}
        if not self.common:
            return {**result, "unknown": "common_native_material_identity_unverified"}
        paired = {}
        paired_source = "historical" if origin == "current" else "current"
        for name, source in self.source.items():
            if int(source.slots[row]) not in source.allowed:
                return {**result, "unknown": f"{name}/paired_material_layer_mismatch"}
            counterpart = barycentric @ source.world[source.triangles[row]]
            projections = {}
            two_views = (view, other)
            for camera in two_views:
                if name == origin and camera == view:
                    projections[camera] = pixel.tolist()
                    continue
                if name == origin and camera == other:
                    projections[camera] = witness
                    continue
                expected, problem = source.witness(row, counterpart, camera, self.tolerance, same_polygon=camera!=view)
                if problem:
                    return {**result, "unknown": f"{paired_source}/{camera}/{problem}"}
                projections[camera] = expected
            paired[name] = {"world": counterpart.tolist(), "pixels": projections}
        vector = (np.asarray(paired["current"]["world"]) - paired["historical"]["world"]) * selected.unit_mm
        signed = float(vector @ self.direction)
        return {**result, "paired": paired, "current_minus_history_mm": signed,
                "direction": "outward_positive", "distance_mm": float(np.linalg.norm(vector)),
                "outside_repeat": abs(signed) > self.repeat}

    def region(self, row, side, layout):
        name, role = self.refs[row["image_ref"]] if "image_ref" in row else (row["source"], row["view"])
        points = row.get("probes")
        if points is None:
            box = row["box"]
            x0, y0, x1, y1 = box if isinstance(box, list) else (box["x1"], box["y1"], box["x2"], box["y2"])
            limit = self.source[name].screen(role).camera.size
            if any(not 0 <= value < limit for value in (x0, y0, x1, y1)) or x0 > x1 or y0 > y1:
                raise ValueError("Original inclusive box is invalid")
            if layout == "inclusive":
                xs, ys = np.linspace(x0, x1, side), np.linspace(y0, y1, side)
            else:
                # The original independent planning calibration used cell midpoints.
                fractions = (np.arange(side) + .5) / side
                xs, ys = x0 + (x1 + 1 - x0) * fractions, y0 + (y1 + 1 - y0) * fractions
            points = [[x,y] for y in ys for x in xs]
        rows = [self.sample(name, role, pixel) for pixel in points]
        known = [item for item in rows if "current_minus_history_mm" in item]
        changed = [item for item in known if item["outside_repeat"]]
        outcomes = Counter(item["unknown"] for item in rows if "unknown" in item)
        return {"input": row, "source": name, "view": role, "sampled": len(rows),
                "visible_same_version": sum(bool(item.get("selected_surface_same_version_two_views")) for item in rows),
                "visible_registered_skin": sum(bool(item.get("registered_skin_same_version_two_views")) for item in rows),
                "comparable": len(known), "unknown": len(rows)-len(known), "reasons": dict(sorted(outcomes.items())),
                "outside_repeat": len(changed), "within_repeat": len(known)-len(changed),
                "strongest_measured": max(changed, key=lambda item: abs(item["current_minus_history_mm"])) if changed else None,
                "proves_full_area": False, "rows": rows}


def static_scenarios(case):
    if case == "artec":
        return [{"label": "initial_target", "source": "current", "view": "front", "box": [390,320,650,750]},
                {"label": "initial_donor", "source": "current", "view": "front", "box": [825,370,1180,680]},
                {"label": "same_image_area_from_historical", "source": "historical", "view": "front", "box": [825,370,1180,680]},
                {"label": "shift_rescale_holdout", "source": "current", "view": "front", "box": [862,407,1073,649]},
                {"label": "legal_old_point", "source": "current", "view": "front", "probes": [[515,525]]}]
    return [{"label": "wind_target", "source": "current", "view": "oblique", "box": [735,790,850,865]},
            {"label": "wind_donor", "source": "historical", "view": "oblique", "box": [690,770,830,845]}]


def run(case, input_rows, n, tol, layout):
    started = perf_counter_ns()
    study = Study(case, tol)
    return {"case": case, "gallery": study.gallery, "source_pins": {name: pin(source.data["native"]["path"])
            for name, source in study.source.items()}, "source_current_history_identity": study.common,
            "repeat_mm": study.repeat, "position_tolerance_mm": study.tolerance, "sample_layout": layout,
            "regional_scores": [study.region(row, n, layout) for row in input_rows], "wall_ns": perf_counter_ns()-started}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    box = commands.add_parser("boxes")
    box.add_argument("--case", choices=("artec", "wind"), required=True)
    box.add_argument("--input", type=Path)
    box.add_argument("--side", type=int, choices=(3,9,17), default=9)
    box.add_argument("--layout", choices=("inclusive","cell-midpoint"), default="inclusive")
    box.add_argument("--position-tol-mm", type=float, default=POSITION_TOL_MM)
    draft = commands.add_parser("draft")
    draft.add_argument("--input", type=Path, required=True)
    draft.add_argument("--bound", type=Path)
    for command in (box,draft):
        command.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.command == "boxes":
        entries = read(args.input) if args.input else static_scenarios(args.case)
        report = run(args.case, entries, args.side, args.position_tol_mm, args.layout)
    else:
        report = draft_score(args.input, args.bound)
    if args.out:
        save(args.out,report)
    else:
        print(json.dumps(report,ensure_ascii=False,allow_nan=False))
