"""Frozen 048 registration and read-only native section/patch measurement."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from hashlib import file_digest
from itertools import product
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_plugin_refine_local_profile_037"))
from section037 import profile

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
FROZEN_SHA = "3557db35a1993aedf5540c061c3808efc1bed8806687b50d5ea31fe3bb1d89a7"
BASELINE_BINDING_SHA = "ca613af19b8b39e707a4611e05b74d8493dcd0105e0697e0c453b96b02d8ac84"
SIDES = ("reference", "target")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def native(root, name, inputs):
    where = root / "native" / name
    metadata = read(where / "NATIVE.json")
    path = where / "NATIVE.npz"
    if (digest(path) != metadata["array_file"]["sha256"]
            or metadata["source"]["sha256"] != inputs["inputs"][name]["sha256"]
            or metadata["uncaptured_surface_reasons"]):
        raise ValueError(f"Invalid or incomplete native source: {where}")
    with np.load(path, allow_pickle=False) as source:
        fields = ("world", "triangles", "polygons", "material_slots")
        scene = {"subject": {key: source[key] for key in fields},
                 "occluders": {label: {key: source[f"{label}__{key}"] for key in fields}
                               for label in metadata["occluder_arrays"]}}
        return scene, metadata, {key: source[key] for key in ("matrix", "native_base", "local")}


def map_pixel(source, target, pixel):
    def frame(ends):
        a, b = np.asarray(ends)
        v = b - a
        length = np.linalg.norm(v)
        along = v / length
        down = np.array([-along[1], along[0]]) * np.sign(along[0])
        return a, along, down, length

    a, x, y, length = frame(source)
    b, u, v, ref_length = frame(target)
    point = np.asarray(pixel) - a
    return b + (point @ x / length * ref_length) * u + (point @ y) * v


def xyz_to_pixel(points, camera):
    m = np.asarray(camera["world_camera"])
    dim = np.asarray(camera["resolution"])
    uv = (np.asarray(points) - m[:3, 3]) @ m[:3, :2]
    return dim / 2 + uv * (dim[0] / camera["scale"]) * [1, -1]


def pixel_to_yz(pixels, camera):
    m = np.asarray(camera["world_camera"])
    dim = np.asarray(camera["resolution"])
    ux, uy = (np.asarray(pixels) - dim / 2) * camera["scale"] / dim[0] * [1, -1]
    return (m[:3, 3] + ux * m[:3, 0] + uy * m[:3, 1])[1:]


def local_component(triangles, faces, seed):
    edges = defaultdict(list)
    for face in np.flatnonzero(faces):
        a, b, c = map(int, triangles[face])
        for edge in ((a, b), (b, c), (c, a)):
            edges[tuple(sorted(edge))].append(int(face))
    discovered = {seed}
    todo = deque(discovered)
    nonmanifold = set()
    while todo:
        face = todo.popleft()
        a, b, c = map(int, triangles[face])
        for edge in ((a, b), (b, c), (c, a)):
            key = tuple(sorted(edge))
            rows = edges[key]
            if len(rows) > 2:
                nonmanifold.add(key)
            if len(rows) != 2:
                continue
            for row in rows:
                if row not in discovered:
                    discovered.add(row)
                    todo.append(row)
    return np.array(sorted(discovered)), len(nonmanifold)


class Rays:
    def __init__(self, scene, basis):
        self.basis = basis
        self.triangles = scene["subject"]["triangles"]
        self.meshes = []
        for label, mesh in (("subject", scene["subject"]), *scene["occluders"].items()):
            points = (mesh["world"] @ basis)[mesh["triangles"]]
            box_lo = points[:, :, :2].min(axis=1)
            box_hi = points[:, :, :2].max(axis=1)
            self.meshes.append((label, mesh, points, box_lo, box_hi))

    def hits(self, projected):
        uv = np.asarray(projected)
        hits = []
        for label, mesh, p, lo, hi in self.meshes:
            ii = np.flatnonzero(np.all((uv >= lo - 2e-11) & (uv <= hi + 2e-11), axis=1))
            tri = p[ii]
            a = tri[:, 0]
            u = tri[:, 1, :2] - a[:, :2]
            v = tri[:, 2, :2] - a[:, :2]
            d = uv - a[:, :2]
            den = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            keep = np.abs(den) > 1e-17
            if np.any(~keep):
                return [], "edge_on_near_ray"
            x = (d[:, 0] * v[:, 1] - d[:, 1] * v[:, 0]) / den
            y = (u[:, 0] * d[:, 1] - u[:, 1] * d[:, 0]) / den
            weights = np.column_stack((1 - x - y, x, y))
            for j in np.flatnonzero((weights >= -2e-9).all(axis=1)):
                row = int(ii[j])
                depth = float(weights[j] @ tri[j, :, 2])
                point = np.r_[uv, depth] @ self.basis.T
                hits.append(dict(owner=label, row=row, polygon=int(mesh["polygons"][row]),
                                 material=int(mesh["material_slots"][row]), barycentric=weights[j].tolist(),
                                 depth=depth, world=point.tolist()))
        return sorted(hits, key=lambda hit: (-hit["depth"], hit["owner"], hit["row"])), None

    def adjacent(self, a, b):
        if a["owner"] != "subject" or b["owner"] != "subject":
            return False
        return (a["row"] == b["row"]
                or len(set(self.triangles[a["row"]]).intersection(self.triangles[b["row"]])) == 2)

    def select(self, projected, allowed, separation_world):
        ordered, issue = self.hits(projected)
        if issue or not ordered:
            return None, issue or "empty_ray", ordered
        winner = ordered[0]
        if winner["owner"] != "subject" or not allowed[winner["row"]]:
            return None, "first_surface_unproven_skin", ordered
        for other in ordered[1:]:
            difference = winner["depth"] - other["depth"]
            if difference > separation_world:
                break
            if self.adjacent(winner, other) and allowed[other["row"]]:
                continue
            return None, "nearby_other_surface", ordered
        return winner, None, ordered


class Registration:
    def __init__(self, root):
        self.root = root
        self.path = root / "registration/FROZEN.json"
        if digest(self.path) != FROZEN_SHA:
            raise ValueError("Frozen landmark/measurement configuration changed")
        self.freeze = read(self.path)
        self.inputs = read(root / "INPUTS.json")
        self.reg = self.inputs["registration"]
        self.camera = read(Path(self.freeze["provenance"]["baseline_cameras"]))
        self.base, self.meta, self.native_base = native(root, "base", self.inputs)
        source_path = root / "native/base/NATIVE.npz"
        if digest(source_path) != self.freeze["provenance"]["base_native_sha256"]:
            raise ValueError("Baseline native read changed")
        self.scale = 1000 * self.reg["units_m"]
        self.axes = np.eye(3)[:, [1, 2, 0]]
        start = np.array(self.reg["point_world"])
        self.base_center = start
        self.target_px = xyz_to_pixel(start, self.camera["front"])
        self.anchors = {key: [self.freeze["anchors"][key][role]["pixel"] for role in ("nasal", "temporal")]
                        for key in SIDES}
        self.reference_px = self.mapped_pixel(self.target_px)
        self.centers = {"reference": pixel_to_yz(self.reference_px, self.camera["front"]),
                        "target": start[1:]}
        self.holdout = self.held_out()
        self.offsets = self.grid()
        self.separation = self.freeze["uncertainty"]["minimum_depth_separation_mm"] / self.scale
        self.rays = {side: self.ray_pair(self.base, side) for side in SIDES}
        self.allowed, self.topology = self.skin_masks()

    def mapped_pixel(self, pixel, anchors=None):
        a = self.anchors if anchors is None else anchors
        return map_pixel(a["target"], a["reference"], pixel)

    def held_out(self):
        rows = [{
            **row,
            "predicted_reference": (point := self.mapped_pixel(row["target"])).tolist(),
            "residual_px": float(np.linalg.norm(point - row["reference"])),
            "residual_xy_px": (point - row["reference"]).tolist(),
        } for row in self.freeze["holdout_lower_rim"]]
        maximum = max(r["residual_px"] for r in rows)
        return {"samples": rows, "max_px": maximum,
                "passes_nominal_max": maximum <= self.freeze["uncertainty"]["lower_rim_holdout_max_residual_px"]}

    def variants(self):
        keys = [(side, role) for side in SIDES for role in ("nasal", "temporal")]
        coordinates = [self.freeze["anchors"][side][role] for side, role in keys]
        nominal = np.concatenate([p["pixel"] for p in coordinates])
        radii = np.concatenate([p["uncertainty_px"] for p in coordinates])
        return np.asarray([self.mapped_pixel(self.target_px, dict(zip(SIDES, a.reshape(2, 2, 2), strict=True)))
                           for signs in product((-1, 1), repeat=len(nominal))
                           for a in [nominal + radii * signs]])

    def grid(self):
        extent = self.freeze["regions"]
        step = extent["grid_step_mm"]
        def offsets(span):
            n = round(span / (2 * step))
            return np.arange(-n, n + 1) * step
        return offsets(extent["patch_width_mm"]), offsets(extent["patch_height_mm"])

    def ray_pair(self, scene, side):
        angle = self.camera[f"{side}_angle"]
        return Rays(scene, self.axes), Rays(scene, np.asarray(angle["world_camera"])[:3, :3])

    def skin_masks(self):
        subject = self.base["subject"]
        tri = subject["triangles"]
        mat = subject["material_slots"]
        pos = subject["world"]
        hard = set().union(*self.reg["hard_regions"].values())
        lid = set(self.reg["hard_regions"]["lower_lid"])
        transition = set(self.reg["transition_vertices"])
        excluded = np.isin(tri, list(hard)).any(axis=1)
        target = np.isin(tri, list(transition)).all(axis=1) & ~excluded
        all_faces = np.ones(len(tri), dtype=bool)
        target_seed = self.reg["source_triangle"]
        front_ref, _ = self.rays["reference"]
        ref_hits, ref_issue = front_ref.hits(self.centers["reference"])
        if ref_issue or not ref_hits:
            raise ValueError(f"Missing observed reference-center terrain: {ref_issue}")
        ref_seed = ref_hits[0]["row"]
        target_comp, target_nm = local_component(tri, all_faces, target_seed)
        target_slot, _ = local_component(tri, mat == mat[target_seed], target_seed)
        ref_slot, _ = local_component(tri, mat == mat[ref_seed], ref_seed)
        target &= np.isin(np.arange(len(tri)), target_slot)
        own_ref = np.isin(np.arange(len(tri)), ref_slot)
        rim = np.array(sorted([*self.anchors["reference"],
                              *[row["reference"] for row in self.freeze["holdout_lower_rim"]]]))
        px = xyz_to_pixel(pos, self.camera["front"])
        rim_y = np.interp(px[:, 0], rim[:, 0], rim[:, 1])
        guard = self.freeze["regions"]["reference_min_below_rim_mm"] / self.scale
        below = px[:, 1] >= rim_y + guard * self.camera["front"]["resolution"][0] / self.camera["front"]["scale"]
        own_ref &= np.all(below[tri], axis=1)
        target_hits, target_issue = self.rays["target"][0].hits(self.centers["target"])
        # A different material can be displayed separately. No anatomical
        # equivalence follows from a shared mesh identifier or face adjacency.
        topology = {
            "reference_seed_hits": ref_hits, "target_seed_hits": target_hits, "target_ray_issue": target_issue,
            "ref_seed": ref_seed, "target_seed": target_seed,
            "ref_material": int(mat[ref_seed]), "target_material": int(mat[target_seed]),
            "same_edge_component_across_all_materials": bool(ref_seed in target_comp),
            "same_registered_material_component": bool(ref_seed in target_slot),
            "target_component_face_count": len(target_comp), "target_component_nonmanifold_edges": target_nm,
            "target_slot_component_count": len(target_slot), "reference_slot_component_count": len(ref_slot),
            "target_slot_touches_hard_lower_lid_vertices": len(set(tri[target_slot].ravel()) & lid),
            "reference_slot_touches_hard_lower_lid_vertices": len(set(tri[ref_slot].ravel()) & lid),
            "reference_center_candidates_from_top_to_bottom": len(ref_hits),
            "target_center_candidates_from_top_to_bottom": len(target_hits),
        }
        return {"reference": own_ref, "target": target}, topology

    def sample(self, yz, side, rays):
        front, angle = rays
        one, issue, near = front.select(yz, self.allowed[side], self.separation)
        if issue:
            return dict(status="unknown", reason=issue, front_first=near[0] if near else None)
        projected = (np.asarray(one["world"]) @ angle.basis)[:2]
        two, problem, _ = angle.select(projected, self.allowed[side], self.separation)
        if problem:
            return dict(status="unknown", reason=f"angled_{problem}", front=one)
        error = float(np.linalg.norm(np.asarray(one["world"]) - two["world"]) * self.scale)
        if (not front.adjacent(one, two) and one["polygon"] != two["polygon"]) or error > .02:
            return dict(status="unknown", reason="angled_native_point_disagreed", front=one,
                        angled=two, error_mm=error)
        return dict(status="measured", front=one, angled=two, error_mm=error)

    def exact(self, stage, side, rays):
        center = self.centers[side]
        proof = self.reg.copy()
        subject = stage["subject"]
        seed, _, _ = rays[0].select(center, self.allowed[side], self.separation)
        if not seed:
            return {"status": "unknown", "reason": "center_layer_not_confirmed"}
        if side == "reference":
            proof["source_triangle"] = seed["row"]
            proof["transition_vertices"] = np.unique(subject["triangles"][self.allowed[side]]).tolist()
            proof["hard_regions"] = {}
        radius = self.freeze["regions"]["section_width_mm"] / 2 / 1000
        case = dict(registration=proof, right=[0, 1, 0], up=[0, 0, 1], outward=[1, 0, 0])
        exact = profile(stage, case, [0, *center], "horizontal", radius / proof["max_radius_m"])
        if isinstance(exact, dict):
            return exact
        exact, _ = exact
        witness = [self.sample(np.asarray(row["midpoint_world"])[1:], side, rays)
                   for row in exact["span_witnesses"]]
        face_ok = [all(self.allowed[side][key] for key in row["native_triangles"])
                   for row in exact["landmarks"].values()]
        return {"status": "measured" if all(r["status"] == "measured" for r in witness)
                and all(face_ok) else "unknown", "continuous_front": exact,
                "separate_angled_witness_counts": dict(Counter(r["status"] for r in witness)),
                "unknown_angled_witnesses": [r for r in witness if r["status"] != "measured"]}

    def patch(self, side, rays, center=None):
        if center is None:
            center = self.centers[side]
        u, v = self.offsets
        sign = -1 if side == "reference" else 1
        samples = [[self.sample(center + np.array([sign * x, y]) / self.scale, side, rays) for x in u] for y in v]
        result = np.full((len(v), len(u)), np.nan)
        for i, row in enumerate(samples):
            if row[0]["status"] != "measured" or row[-1]["status"] != "measured":
                continue
            endpoints = np.array([row[k]["front"]["depth"] * self.scale for k in (0, -1)])
            chord = np.linspace(*endpoints, len(u))
            for j, hit in enumerate(row):
                if hit["status"] == "measured":
                    result[i, j] = chord[j] - hit["front"]["depth"] * self.scale
        return result, samples

    def baseline(self):
        variants = self.variants()
        approx_x = np.linspace(variants[:, 0].min(), variants[:, 0].max(), 5)
        approx_y = np.linspace(variants[:, 1].min(), variants[:, 1].max(), 5)
        # Deterministic sampled landmark-offset interval, not a confidence bound.
        envelope = []
        j, i = (len(axis)//2 for axis in self.offsets)
        for x, y in product(approx_x, approx_y):
            center = pixel_to_yz([x, y], self.camera["front"])
            a, b, c = [self.sample(center + [delta / self.scale, 0], "reference", self.rays["reference"])
                       for delta in (-3.5, 0., 3.5)]
            value = None
            if all(r["status"] == "measured" for r in (a, b, c)):
                d = [r["front"]["depth"] for r in (a, b, c)]
                value = float(((d[0] + d[2]) / 2 - d[1]) * self.scale)
            envelope.append({"pixel": [x, y], "sag_mm": value})
        layer_path = self.root / "native_layer_continuity/RESULT.json"
        return {
            "frozen_sha256": digest(self.path),
            "target_px": self.target_px.tolist(), "reference_px": self.reference_px.tolist(),
            "yz_world": {side: self.centers[side].tolist() for side in SIDES},
            "holdout_lower_rim": self.holdout,
            "registration_perturbed_ref_px_min": variants.min(axis=0).tolist(),
            "registration_perturbed_ref_px_max": variants.max(axis=0).tolist(),
            "registered_reference_center_sag_25_shift_samples": envelope,
            "topology": self.topology,
            "baseline_sections": {side: self.exact(self.base, side, self.rays[side]) for side in SIDES},
            "baseline_patch_samples": {side: int(np.isfinite(self.patch(side, self.rays[side])[0]).sum())
                                       for side in SIDES},
            "nominal_center_index": [i, j],
            "native_layer_witness": {"path": str(layer_path), "sha256": digest(layer_path)},
            "same_material_component": self.topology["same_registered_material_component"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("baseline", "score", "detail"))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    start = perf_counter_ns()
    plan = Registration(args.root)
    dest = args.root / "registration"
    if args.phase == "baseline":
        report = plan.baseline()
        report["wall_ns"] = perf_counter_ns() - start
        write(dest / "BASELINE_BINDING.json", report)
        return
    if args.phase == "detail":
        detail(plan, dest, start)
        return
    score(plan, dest, start)


def ray_tasks(registration, sides):
    tasks = []
    for side, section in sides.items():
        if "continuous_front" not in section:
            continue
        profile = section["continuous_front"]
        directions = {"front": [1, 0, 0],
                      "own_angle": np.asarray(registration.camera[f"{side}_angle"]["world_camera"])[:3, 2].tolist()}
        for role, mark in profile["landmarks"].items():
            tasks.append(dict(side=side, kind="landmark", role=role, world=mark["world"],
                              directions_outward=directions, native_polygons=mark["native_polygons"],
                              native_triangles=mark["native_triangles"]))
        for number, mark in enumerate(profile["span_witnesses"]):
            tasks.append(dict(side=side, kind="exact_foremost_span_midpoint", role=f"span_{number:02}",
                              world=mark["midpoint_world"], directions_outward=directions,
                              native_polygons=[mark["native_polygon"]], native_triangles=[mark["native_triangle"]]))
    return tasks


def profile_values(section):
    if section["status"] != "measured":
        return None
    cap = section["continuous_front"]
    graph = np.asarray(cap["profile_vs_own_chord_mm"])
    slopes = np.diff(graph[:, 1]) / np.diff(graph[:, 0])
    angle = np.degrees(np.arctan(slopes))
    turns = np.diff(angle)
    at = int(np.argmax(np.abs(turns)))
    return {"center_sag_mm": cap["distance_centre_to_own_chord_mm"],
            "deepest_sag_mm": -cap["minimum_relative_height_mm"],
            "deepest_offset_mm": cap["minimum_location_offset_mm"],
            "maximum_outward_above_own_chord_mm": float(np.max(graph[:, 1])),
            "maximum_abs_profile_turn_deg": float(abs(turns[at])),
            "max_turn_native_offset_mm": float(graph[at + 1, 0]),
            "note": "2D cross-section derivatives; cannot identify a visually apparent crease or describe the whole skin patch."}


def invariant_shape_controls(registration):
    point = registration.centers["reference"]
    scene = registration.base
    first = registration.sample(point, "reference", registration.rays["reference"])
    same = registration.sample(point.copy(), "reference", registration.rays["reference"])
    shifted = {**scene, "subject": {**scene["subject"],
               "world": scene["subject"]["world"] + [0.25 / registration.scale, 0, 0]}}
    moved = registration.sample(point, "reference", registration.ray_pair(shifted, "reference"))
    zero = (same["front"]["depth"] - first["front"]["depth"]) * registration.scale
    observed = (moved["front"]["depth"] - first["front"]["depth"]) * registration.scale
    return {"repeat_zero_mm": zero, "known_outward_world_control_expected_mm": .25,
            "known_outward_world_control_measured_mm": observed,
            "passed": zero == 0 and abs(observed - .25) < .002,
            "scope": "Known displacement applied only to an isolated in-memory array copy for sign/units, no asset modification."}


def score(registration, dest, start):
    binding_path = dest / "BASELINE_BINDING.json"
    if digest(binding_path) != BASELINE_BINDING_SHA:
        raise ValueError("Missing first baseline-only binding")
    binding = read(binding_path)
    initial = registration.base["subject"]
    region = registration.freeze["regions"]
    epsilon = registration.freeze["uncertainty"]["numerical_resolution_mm"]
    obtained = [sample["sag_mm"] for sample in binding["registered_reference_center_sag_25_shift_samples"]
                if sample["sag_mm"] is not None]
    layer_bytes = Path(binding["native_layer_witness"]["path"])
    if digest(layer_bytes) != binding["native_layer_witness"]["sha256"]:
        raise ValueError("Independent native same-shell visibility witness changed")
    layer = read(layer_bytes)
    paired_basis = (binding["holdout_lower_rim"]["passes_nominal_max"]
                    and binding["topology"]["same_edge_component_across_all_materials"]
                    and len(layer["same_edge_native_path"]) > 0 and len(obtained) == 25)
    whole_hard = sorted(set().union(*registration.reg["hard_regions"].values()))
    left_only = initial["world"][:, 1] <= registration.inputs["reference_side_motion_only_world_y_cut"]
    allowed = np.isin(np.arange(len(initial["world"])), registration.reg["transition_vertices"])
    outputs, request, sample_arrays = {}, {}, {}
    for stage in ("base", "subtle", "light"):
        scene, metadata, source = native(registration.root, stage, registration.inputs)
        subject = scene["subject"]
        if metadata["frame"] != registration.meta["frame"] or metadata["object"] != registration.meta["object"]:
            raise ValueError(f"Stage poses or registered source differ: {stage}")
        if (not all(np.array_equal(initial[k], subject[k]) for k in ("triangles", "polygons", "material_slots"))
                or not all(np.array_equal(registration.native_base[k], source[k]) for k in ("matrix", "native_base"))):
            raise ValueError(f"Stage source topology, matrix, or unsubstituted base changed: {stage}")
        moved = np.any(subject["world"] != initial["world"], axis=1)
        protection = {"total_vertices": int(len(moved)), "moved_vertices": int(moved.sum()),
                      "left_vertices": int(left_only.sum()), "left_moved": int(moved[left_only].sum()),
                      "hard_vertices": len(whole_hard), "hard_moved": int(moved[whole_hard].sum()),
                      "outside_transition_moved": int(moved[~allowed].sum()),
                      "individual_hard_masks": {label: {"vertices": len(mask), "moved": int(moved[mask].sum())}
                                                for label, mask in registration.reg["hard_regions"].items()}}
        if protection["left_moved"] or protection["hard_moved"] or protection["outside_transition_moved"]:
            raise ValueError(f"Unexpected registered protection delta: {stage}")
        sections, patch, every_sample = {}, {}, {}
        for side in SIDES:
            rays = registration.ray_pair(scene, side)
            sections[side] = registration.exact(scene, side, rays)
            patch[side], every_sample[side] = registration.patch(side, rays)
            sample_arrays[f"{stage}_{side}"] = patch[side]
        comparisons = {side: profile_values(sections[side]) for side in SIDES}
        if paired_basis and all(comparisons.values()):
            target = comparisons["target"]["center_sag_mm"]
            reference = comparisons["reference"]["center_sag_mm"]
            comparisons.update({"status": "measured_registered_regional_section",
                "nominal_target_excess_sag_mm": target - reference,
                "observed_25_alignment_variants_with_numerical_pad_mm": [target - max(obtained) - epsilon,
                                                                        target - min(obtained) + epsilon],
                "sample_interval_establishes_positive_direction": target - max(obtained) > epsilon,
                "scope": "each side relative to its own chord; source continuity and comparable local anatomy, not exact bilateral homology"})
        else:
            comparisons["status"] = "unknown"
        joint = np.isfinite(patch["target"]) & np.isfinite(patch["reference"])
        counts = {side: dict(Counter(sample.get("reason", "measured") for row in every_sample[side]
                                     for sample in row)) for side in SIDES}
        for side in SIDES:
            paired_rows = every_sample[side][len(registration.offsets[1]) // 2]
            if not all(sample["status"] == "measured" for sample in paired_rows):
                comparisons["status"] = "unknown_section_fixed_grid_failed"
                comparisons.pop("nominal_target_excess_sag_mm", None)
                comparisons.pop("observed_25_alignment_variants_with_numerical_pad_mm", None)
                comparisons.pop("sample_interval_establishes_positive_direction", None)
        outputs[stage] = {"source": metadata["source"], "source_array": metadata["array_file"],
                          "protection": protection, "profiles": comparisons, "exact_sections": sections,
                          "patch": {"samples_total": int(joint.size), "both_rowchord_certified": int(joint.sum()),
                                    "coverage": float(joint.mean()), "per_side_visibility_counts": counts,
                                    "coverage_gate": region["patch_min_common_fraction"],
                                    "status": "sampled_only" if joint.mean() >= region["patch_min_common_fraction"]
                                    else "unknown_insufficient_common_coverage"}}
        write(dest / f"{stage.upper()}_POINTS.json", every_sample)
        request[stage] = ray_tasks(registration, sections)
    write(dest / "RAY_REQUESTS.json", {"stages": request, "frozen_registration_sha256": FROZEN_SHA})
    with (dest / "PATCH_GRID.npz").open("xb") as stream:
        np.savez_compressed(stream, offset_temple_mm=registration.offsets[0], offset_up_mm=registration.offsets[1],
                            **sample_arrays)
    controls = invariant_shape_controls(registration)
    base = outputs["base"]["profiles"]
    for stage in ("subtle", "light"):
        summary = outputs[stage]["profiles"]
        if summary.get("nominal_target_excess_sag_mm") is not None and base.get("nominal_target_excess_sag_mm") is not None:
            delta = base["nominal_target_excess_sag_mm"] - summary["nominal_target_excess_sag_mm"]
            summary["lift_recovered_mm"] = delta
            summary["fraction_of_nominal_baseline_excess_recovered"] = delta / base["nominal_target_excess_sag_mm"]
    write(dest / "MEASUREMENT.json", {"frozen_sha256": FROZEN_SHA, "baseline_binding_sha256": BASELINE_BINDING_SHA,
           "registration_holdout_max_pixels": binding["holdout_lower_rim"]["max_px"],
           "opposite_side_alignment_sensitivity_mm": [min(obtained), max(obtained)],
           "numeric_resolution_mm": epsilon, "same_shape_and_known_outward_controls": controls,
           "stages": outputs, "wall_ns": perf_counter_ns() - start})


def detail(registration, dest, start):
    core = dest / "MEASUREMENT.json"
    measurement = read(core)
    x = np.asarray(registration.offsets[0])
    y = np.asarray(registration.offsets[1])
    subject = registration.base["subject"]
    tris = subject["triangles"]
    protected = set().union(*registration.reg["hard_regions"].values())
    allowed = set(registration.reg["transition_vertices"])
    rows = []
    sag_observed = []
    low, high = None, None
    for pixels in registration.variants():
        center = pixel_to_yz(pixels, registration.camera["front"])
        probe = [registration.sample(center + [delta / registration.scale, 0], "reference", registration.rays["reference"])
                 for delta in (-3.5, 0., 3.5)]
        if not all(p["status"] == "measured" for p in probe):
            rows.append({"pixels": pixels.tolist(), "sag_mm": None, "unknown": probe})
            continue
        depth = [p["front"]["depth"] for p in probe]
        sag = ((depth[0] + depth[2]) / 2 - depth[1]) * registration.scale
        rec = {"pixels": pixels.tolist(), "sag_mm": sag, "source_rows": [p["front"]["row"] for p in probe]}
        rows.append(rec)
        sag_observed.append(sag)
        if low is None or sag < low["sag_mm"]:
            low = rec
        if high is None or sag > high["sag_mm"]:
            high = rec
    out = {}
    for stage, body in measurement["stages"].items():
        section = body["exact_sections"]["target"]["continuous_front"]
        graph = np.asarray(section["profile_vs_own_chord_mm"])
        k = int(np.argmax(graph[:, 1]))
        peak = {"peak_outside_own_chord_mm": float(graph[k, 1]),
                "peak_toward_temple_offset_mm": float(graph[k, 0])}
        unknown = Counter()
        for row in read(dest / f"{stage.upper()}_POINTS.json")["target"]:
            for point in row:
                if point["status"] == "measured":
                    continue
                hit = point.get("front_first")
                if hit is None or hit["owner"] != "subject":
                    unknown[point["reason"]] += 1
                    continue
                ids = set(tris[hit["row"]])
                tag = f"material{hit['material']}"
                tag += "+protected" if ids & protected else ""
                tag += "+outside_transition" if not ids <= allowed else ""
                unknown[tag] += 1
        target = body["profiles"]["target"]["center_sag_mm"]
        pad = measurement["numeric_resolution_mm"]
        out[stage] = {**peak, "all_frozen_anchor_corner_samples_with_numerical_pad_mm":
                      [target - high["sag_mm"] - pad, target - low["sag_mm"] + pad],
                      "target_ray_exclusions": dict(unknown),
                      "patch_span_mm": [float(x[-1] - x[0]), float(y[-1] - y[0])]}
    write(dest / "DETAIL.json", {"measurement_sha256": digest(core), "corner_variants": rows,
          "corner_variants_qualified": len(sag_observed), "least_convex_reference_sag_witness": high,
          "most_convex_reference_sag_witness": low, "stages": out, "wall_ns": perf_counter_ns() - start,
          "qualification": "All combinations of stipulated visual mark extremes, a deterministic sensitivity analysis only."})


if __name__ == "__main__":
    main()

