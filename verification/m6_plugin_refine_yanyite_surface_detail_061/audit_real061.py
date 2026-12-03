"""Audit actual 061 derived basis, normal ordinary refusal and endpoint packets."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from importlib import import_module
from types import ModuleType
import json
import sys

import numpy as np
from PIL import Image

from visibility061 import Surface, Unknown, clip, evaluate, load_snapshot, orient, pin, read


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_yanyite_patch_060"))
from audit_ordinary060 import capture_summary, checked, equal_native, first_surface, operation, require, rpc


PRODUCT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
SOURCE_SHA = "afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"
TOL_MM = .002


def write(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def exact_samples(abc):
    return [tuple(Fraction(float(v)) for v in xy) for xy in abc]


def area_twice(poly):
    return sum(a[0]*b[1] - a[1]*b[0] for a, b in zip(poly, poly[1:]+poly[:1], strict=True))


def check_parent_triangles(lineage, original, derived):
    by_parent = defaultdict(list)
    same = Counter()
    old_faces = original["triangles"]
    old_loops = original["triangle_loops"]
    new_faces = derived["triangles"]
    new_loops = derived["triangle_loops"]
    loop_ids = lineage["original_loop_ids"]
    loop_weights = lineage["original_loop_weights"]
    lookup = defaultdict(list)
    for index, poly in enumerate(original["polygons"]):
        lookup[int(poly)].append(index)
    rows = lineage["parent_triangle"]
    polygon_parents = lineage["parent_polygon"]
    for i, polygon in enumerate(derived["polygons"]):
        parent_polygon = int(polygon_parents[polygon])
        triangle = int(rows[polygon])
        child, child_loops = new_faces[i], new_loops[i]
        origin = loop_ids[child_loops]
        if triangle < 0:
            available = lookup[parent_polygon]
            accounted = [j for j in available if set(old_faces[j]) == set(child)
                         and {frozenset(tuple(row)) for row in origin} == {frozenset([v]) for v in old_loops[j]}]
            chosen, = accounted
            require(np.isin(old_loops[chosen], origin).all(), "Unsplit source polygon changed actual evaluated diagonal or native corners")
            same[chosen] += 1
            continue
        require(triangle in lookup[parent_polygon] and np.array_equal(origin, np.broadcast_to(old_loops[triangle], (3, 3))),
                "A composed child does not use its registered original triangle/loop parent")
        w = loop_weights[child_loops]
        # For exact partition equality use two independent simplex coordinates.
        screen = exact_samples(w[:, 1:])
        require(all(min(sample) >= 0 and sum(sample) <= 1 for sample in screen) and area_twice(screen)>0,
                "Composed child exceeded closure of parent triangle or reversed")
        by_parent[triangle].append(screen)
    require(set(range(len(old_faces))) == set(same) | set(by_parent)
            and not set(same) & set(by_parent) and all(count == 1 for count in same.values()), "A source triangle was lost or placed twice")
    for parent, children in by_parent.items():
        require(sum(map(area_twice, children)) == 1, f"Composed children do not cover the whole source triangle {parent}")
        for at, one in enumerate(children):
            for other in children[at+1:]:
                intersection = other
                for a, b in zip(one, one[1:]+one[:1], strict=True):
                    intersection = clip(intersection, lambda x: orient(a,b,x))
                require(area_twice(intersection)==0, f"Composed siblings overlap in original material triangle {parent}")
    return {"original_triangles_reproduced_as_one": len(same)+sum(len(v)==1 for v in by_parent.values()),
            "exact_partition_split_native_rows": {row:len(children) for row, children in by_parent.items() if len(children)>1},
            "expected_parent_triangle_count": len(old_faces), "actual_child_triangle_count": len(new_faces)}


def actual_cameras(state):
    metadata = read(state/"IMAGES.json")
    return {role: {**desc["camera"], "clip_start": desc["clip_start"], "clip_end": desc["clip_end"], "type":"ORTHO"}
            for role, desc in metadata.items()}


def image_change(original, derived):
    rows = (read(folder/"IMAGES.json") for folder in (original, derived))
    old, new = rows
    require(actual_cameras(original) == actual_cameras(derived), "actual before/after render optics differ")
    result = {}
    for role in ("front", "target_angle", "portrait"):
        pair = [Path(items[role]["path"]) for items in (old, new)]
        require(all(pin(path)["sha256"] == expected[role]["sha256"] for path, expected in zip(pair, (old,new), strict=True)), "Original rendered bytes changed")
        with Image.open(pair[0]) as a, Image.open(pair[1]) as b:
            first, second = (np.asarray(im.convert("RGB"), dtype=np.int16) for im in (a,b))
        require(first.shape == second.shape, "Actual PNG raster dimensions differ")
        difference = np.abs(first-second).max(axis=-1)
        result[role] = {"actual_original": pin(pair[0]), "actual_state": pin(pair[1]), "height_width": list(difference.shape),
                        "rgb_any": int((difference > 0).sum()), "rgb_at_least_4": int((difference >= 4).sum()),
                        "max_rgb_channel": int(difference.max()), "mean_max_channel_delta": float(difference.mean())}
    return result


def contact_check(folder_before, folder_after, source, name):
    before_meta, before = load_snapshot(folder_before)
    after_meta, after = load_snapshot(folder_after)
    package = ModuleType("_audited_stock_061")
    package.__path__ = [str(source.resolve(strict=True)/"human_eye_plugin")]
    sys.modules[package.__name__] = package
    source_path = source.resolve(strict=True)/"human_eye_plugin"/"local_refine_contact.py"
    # Use Git-confirmed stock module bytes instead of trusting import path alone.
    import subprocess
    from hashlib import sha256
    old = subprocess.check_output(["git", "show", f"{PRODUCT}:human_eye_plugin/local_refine_contact.py"], cwd=HERE.parents[1])
    expected = sha256(old).hexdigest()
    require(pin(source_path)["sha256"] == expected, "Contact checker did not use unchanged stock product source")
    product = import_module(package.__name__+".local_refine_contact")
    for group in (before, after):
        for geometry in group.values():
            # Rebuild the stock validated dyadic bound rather than admitting a
            # serialized proof box supplied by the trial.
            geometry["lower"], geometry["upper"] = product._boxes(geometry["points"], geometry["matrix"], geometry["triangles"])
    result = product.verify({**before_meta["context"], "meshes": before}, {**after_meta["context"], "meshes": after}, name)
    return {"stock_contact_source": pin(source_path), "ordinary_deformation_support": result,
            "captured_before": pin(folder_before/"CONTACT.npz"), "captured_after": pin(folder_after/"CONTACT.npz")}


def whole_visibility(phase, affected, expected_source=None, *, rendered=None):
    metadata, actual = load_snapshot(phase)
    need = expected_source if expected_source else metadata["arrays_sha256"]
    require(metadata["arrays_sha256"] == pin(phase/"CONTACT.npz")["sha256"] == need, "Native evaluated contact arrays differ from retained manifest")
    views = {}
    imaged = rendered or phase
    for name, record in actual_cameras(imaged).items():
        if name in {"front", "target_angle"}:
            try:
                views[name] = evaluate(actual, record, ("object", "Character"), affected, 1.)
                subject = Surface(actual[("object", "Character")], record["world_camera"])
                vertices = np.unique(subject.faces[affected])
                projected = np.array([tuple(float(x) for x in subject.one(int(i))[:2]) for i in vertices])
                dimensions = np.array(record["full_resolution"], dtype=float)
                quantized_scale = float(np.float32(record["scale"]))
                image = dimensions/2 + projected*dimensions/quantized_scale*[1,-1]
                crop = record["crop"] or [0,0,*dimensions]
                outside = np.any((image < crop[:2]) | (image > crop[2:]), axis=1)
                views[name]["entire_affected_footprint_inside_original_view_crop"] = not bool(outside.any())
                views[name]["outside_view_native_corner_ids"] = vertices[outside].tolist()
                views[name]["affected_footprint_full_pixel_box"] = [image.min(axis=0).tolist(), image.max(axis=0).tolist()]
            except (Unknown, ArithmeticError) as error:
                views[name] = {"status": "unknown", "reason": str(error)}
    require(set(views) == {"front", "target_angle"}, "Two actual original native orthographic views not supplied")
    return {"native_actual_frame": metadata["frame"], "camera_registry": pin(imaged/"IMAGES.json"),
            "snapshot": pin(phase/"CONTACT.npz"), "views": views}


def qualified_zero(work, output):
    result = read(work/"RESULT.json")
    stopped = read(work/"CLOSED.json")
    lineage = read(work/"LINEAGE.json")
    inputs = read(work/"JOB.json")
    a, b = (work/"states"/phase for phase in ("original", "zero"))
    old, derived = (read(state/"NATIVE.json") for state in (a, b))
    require(result["source_unchanged"] and result["actual_key_value"] == 0
            and inputs["source_sha256"] == old["source_sha256"] == derived["source_sha256"] == SOURCE_SHA
            and result["pid"] == stopped["pid"] == old["pid"] == derived["pid"] and stopped["exit_code"] == 0 and not stopped["forced"]
            and old["frame"] == derived["frame"] == [1,0.] and old["unit_scale_m"] == derived["unit_scale_m"] == 1.
            and old["material_slots"] == derived["material_slots"] and old["UV_layer"] == derived["UV_layer"]
            and not lineage["archive_rendered_uses"] and lineage["arrays_sha256"] == pin(work/"LINEAGE.npz")["sha256"],
            "Zero basis did not bind to the frozen native input, same process, or isolated archived source")
    original_arrays = checked(old["arrays"])
    derived_arrays = checked(derived["arrays"])
    with np.load(original_arrays, allow_pickle=False) as initial, np.load(derived_arrays, allow_pickle=False) as evaluated, np.load(
            work/"LINEAGE.npz", allow_pickle=False) as native:
        n = len(initial["local"])
        require(np.array_equal(initial["matrix"], evaluated["matrix"]) and initial["local"].tobytes() == evaluated["local"][:n].tobytes()
                and initial["base_local"].tobytes() == evaluated["base_local"][:n].tobytes()
                and evaluated["local"].tobytes() == evaluated["shape_key_0"].tobytes(), "Frozen actual source roots or zero evaluated coordinates changed")
        require(np.array_equal(evaluated["polygon_material"], initial["polygon_material"][native["parent_polygon"]]), "Child surface material inheritance differs")
        inherited_loops, barycentric = native["original_loop_ids"], native["original_loop_weights"]
        expected_uv = np.einsum("ij,ijk->ik", barycentric, initial["loop_uvs"][inherited_loops]).astype(np.float32)
        require(np.array_equal(expected_uv, evaluated["loop_uvs"]) and np.array_equal(expected_uv, evaluated["evaluated_uvs"]), "Child actual texture coordinates disagree with native parent interpolation")
        report = check_parent_triangles(native, initial, evaluated)
        children = native["new_vertex"]
        old_ids = initial["triangles"][native["new_vertex_parent_triangle"]]
        resampled = np.einsum("ij,ijk->ik", native["new_vertex_parent_barycentric"], initial["world"][old_ids])
        errors = np.linalg.norm(evaluated["world"][children]-resampled, axis=1)*1000
        require(errors.max(initial=0) <= TOL_MM, "Zero basis changed actual parent mapped surface beyond the fixed tolerance")
        shifts = np.any(evaluated["shape_key_1"] != evaluated["shape_key_0"], axis=1)
        require(not shifts[:n].any(), "Unactivated draft promises an unauthorized original vertex displacement")
        affected = np.flatnonzero(shifts[evaluated["triangles"]].any(axis=1)).tolist()
        report.update(maximum_zero_basis_material_position_error_mm=float(errors.max(initial=0)),
                      registered_native_children=len(children), predicted_only_nonzero_controls=np.flatnonzero(shifts).tolist(),
                      same_actual_topology_future_affected_faces=affected)
    visuals = image_change(a,b)
    result = {"status": "audited_zero_lineage_and_full_endpoint_geometry", "native_and_partition": report,
              "zero_only_image_comparison": visuals, "old_native_capture": pin(original_arrays), "derived_native_capture": pin(derived_arrays),
              "same_state_visibility": whole_visibility(b, affected) if affected else None, "draft_file": pin(result["zero_blend"]),
              "owner_close": pin(work/"CLOSED.json"), "no_enabled_trial_measured": True,
              "source_note": "Actual zero layer only. Effective authored normal/readback required separately; pixel differences are reported without extrapolating aesthetic acceptance."}
    write(output, result)


def ordinary_refusal(leaf, output):
    formal = read(leaf/"RESULT.json")
    receipt = read(checked(formal["ordinary"]))
    actual = leaf/"A"
    rows = rpc(actual)
    bound = operation(rows, "bind")
    assertive = read(actual/"ORDINARY_BIND.json")
    stage = read(checked(receipt["stage"]))
    body = bound["body"]
    command = bound["request"]["arguments"]
    plan = read(leaf/"PLAN.json")
    require(formal["status"] == "pass" and receipt["product"]["commit"] == PRODUCT
            and stage["status"] == "bind_refused_unchanged" and bound["is_error"] and body == stage["scope"] == assertive["body"]
            and command == assertive["arguments"] and body.get("host_mutation_started") is False
            and ("approved_source_face_mismatch" in body["error"] or "control_mapping_unproven" in body["error"]
                 or "native_indices_changed" in body["error"] or "native_triangles_do_not_correspond" in body["error"])
            and not any(row["method"] == "tools/call" and row["request"].get("arguments", {}).get("op") not in {None,"bind"} for row in rows)
            and equal_native(actual/"NATIVE_BEFORE.npz", checked(stage["after"])) and not list((actual/"delivery").glob("*.blend*")),
            "Ordinary thread did not prove the targeted composed mapping refusal with unchanged native state")
    write(output, {"status": "ordinary_identity_refusal_proved", "tested_zero_only": pin(checked(plan["zero_derivative"])),
                   "literal_normal_error": body["error"], "actual_app_request": bound["sent"], "actual_app_reply": bound["received"],
                   "zero_state_preserved": stage["after"], "cost_and_custody": capture_summary(actual,receipt,rows),
                   "new_native_method_admitted_to_ordinary_write": False})


def archived_outliers(work, output):
    previous, derivative = (work/"states"/name for name in ("original", "zero"))
    image_paths = [read(stage/"IMAGES.json") for stage in (previous, derivative)]
    metadata = [read(stage/"NATIVE.json") for stage in (previous, derivative)]
    with np.load(work/"LINEAGE.npz", allow_pickle=False) as lin:
        split_parents = set(map(int, lin["new_vertex_parent_triangle"]))
        parent_of_derived_poly = lin["parent_polygon"].copy()
    def load(entry):
        with np.load(checked(entry["arrays"]),allow_pickle=False) as native:
            return {k: native[k] for k in ("world", "triangles", "polygons")}
    original, zero = map(load, metadata)
    results = {}
    cameras = actual_cameras(previous)
    require(cameras == actual_cameras(derivative), "Paired original and zero renders used different optics")
    for role, camera in cameras.items():
        pair = [Path(group[role]["path"]) for group in image_paths]
        require(all(pin(path)["sha256"] == rec[role]["sha256"] for path,rec in zip(pair,image_paths,strict=True)), "actual raster pin differs")
        samples = [np.asarray(Image.open(path).convert("RGB"),dtype=np.int16) for path in pair]
        changes = np.abs(samples[0]-samples[1]).max(axis=2)
        max_rgb = int(changes.max(initial=0))
        xy = np.argwhere(changes>=4)[:,::-1]
        require(len(xy) <= 24, "Too many pixel outliers for precise per-pixel stage audit")
        pose = np.asarray(camera["world_camera"],dtype=float)
        direction = -pose[:3,2]/np.linalg.norm(pose[:3,2])
        size = np.asarray(camera["full_resolution"],dtype=float)
        scale = float(np.float32(camera["scale"]))
        split_points = original["world"][np.unique(original["triangles"][sorted(split_parents)])]
        local = (split_points-pose[:3,3]) @ np.linalg.inv(pose[:3,:3]).T
        projected = size/2 + size*local[:,:2]/scale*[1,-1]
        lo, hi = projected.min(axis=0), projected.max(axis=0)
        valid = []
        for coordinate in xy:
            distance = float(np.linalg.norm(np.maximum(np.maximum(lo-coordinate, coordinate-hi), 0.)))
            location = tuple(map(int, coordinate))
            differences = {"original": samples[0][location[1],location[0]].tolist(), "zero": samples[1][location[1],location[0]].tolist()}
            underlying = {}
            for name, geometry in (("original",original),("zero",zero)):
                first_hits = set()
                for xoff in (.125,.5,.875):
                    for yoff in (.125,.5,.875):
                        px = (coordinate + (xoff,yoff)-size/2)*scale/size*[1,-1]
                        point = pose[:3,3]+pose[:3,:2]@px
                        hit = first_surface(geometry["world"],geometry["triangles"],point,direction)
                        if hit is not None:
                            tri, _ = hit
                            native_poly = int(geometry["polygons"][tri]); actual_poly = native_poly if name == "original" else int(parent_of_derived_poly[native_poly])
                            first_hits.add((tri,actual_poly))
                underlying[name] = [list(row) for row in sorted(first_hits)]
            valid.append({"original_full_image_xy": list(location), "minimum_to_any_refined_parent_projection_px": distance,
                          "rgba_RGB": differences, "nine_subpixel_rays": underlying})
        labels = {tuple(map(int,q)) for q in xy}
        isolated = all(not any((x+dx,y+dy) in labels for dx in (-1,0,1) for dy in (-1,0,1) if dx or dy) for x,y in labels)
        results[role] = {"each_isolated_eight_connected": isolated, "split_parent_projection_box": [lo.tolist(),hi.tolist()],
                         "maximum_rgb_channel":max_rgb, "count_ge_four":len(xy), "exact_outliers":valid}
    write(output,{"status":"zero_only_original_png_outliers_localized", "actual_original":pin(previous/"IMAGES.json"),
                  "actual_zero":pin(derivative/"IMAGES.json"), "observed":results,
                  "interpretation":"Registration at native material centers and finite raster changes, no semantic diagnosis of anti-aliasing or illumination. A same-state repeat is needed to separate representation differences and rendering variability. All sampling is source-only and activates nothing."})


def check_repeat(research, output):
    base = research/"zero_001"/"states"/"original"
    zero = research/"zero_001"/"states"/"zero"
    repeat = research/"original_repeat_001"
    pid = read(repeat/"RESULT.json")
    closed = read(repeat/"CLOSED.json")
    require(pid["status"] == "same_source_images_read_only" and pid["source_unchanged"]
            and pid["actual_activations"] == pid["outputs_blend_written"] == 0
            and pid["pid"] == closed["pid"] != read(base/"NATIVE.json")["pid"] and not closed["forced"] and closed["exit_code"] == 0
            and pin(pid["actual_source_file"])["sha256"] == SOURCE_SHA and pin(repeat/"IMAGES.json")["sha256"] == pid["images_sha256"],
            "Same-state original render repeat cannot be tied to independently closed original source")
    same_state = image_change(base, repeat)
    compared = read(research.parent/"audit"/"ACTUAL_ZERO_OUTLIERS_001.json")["observed"]
    source = [read(folder/"NATIVE.json") for folder in (base,zero)]
    normal_samples = []
    with np.load(checked(source[0]["arrays"]),allow_pickle=False) as orig, np.load(checked(source[1]["arrays"]),allow_pickle=False) as detail:
        lin_path = research/"zero_001"/"LINEAGE.npz"
        with np.load(lin_path,allow_pickle=False) as lin:
            for row in compared["portrait"]["exact_outliers"]:
                orig_row, = row["nine_subpixel_rays"]["original"]
                zero_row, = row["nine_subpixel_rays"]["zero"]
                loops_a = orig["triangle_loops"][orig_row[0]]
                loops_b = detail["triangle_loops"][zero_row[0]]
                original_loop_ids = lin["original_loop_ids"][loops_b,0]
                require(set(loops_a) == set(original_loop_ids) and orig_row[1] == zero_row[1], "Remote portrait outlier does not use the same original loops")
                a = orig["corner_normals"][original_loop_ids].astype(float)
                b = detail["corner_normals"][loops_b].astype(float)
                drift = np.linalg.norm(a-b,axis=1)
                degrees = np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1), np.einsum("ij,ij->i",a,b)))
                normal_samples.append({"portrait_xy":row["original_full_image_xy"],"same_native_polygon":orig_row[1],
                                       "original_poly_corner_ids": original_loop_ids.tolist(), "actual_corner_normal_drift_deg":degrees.tolist(),
                                       "actual_corner_normal_vector_distance":drift.tolist()})
    write(output,{"status":"exact_source_repeat_and_remote_zero_normals_verified", "repeat_input":pin(pid["actual_source_file"]),
                  "actual_source_repeat":same_state,"remote_portrait_outliers":normal_samples, "original_and_zero_custom_normal_present":[s["custom_normals_present"] for s in source],
                  "scope":"Native normal changes at remote, unchanged polygons are directly measured. This comparison does not uniquely attribute the exact two pixel variations to the normals or quantify a perceptual defect."})


def real_foreground_contact(research, output):
    phase = research/"foreground_001"
    basis = research/"zero_001"/"states"/"zero"
    actual = read(phase/"PHYSICAL_FOREGROUND.json")
    fresh = read(phase/"RESULT.json")
    closed = read(phase/"CLOSED.json")
    require(fresh["status"] == "foreground_first_layer_control_pass" and fresh["source_unchanged"]
            and fresh["nonzero_activations"] == fresh["outputs_blend_written"] == 0
            and closed["pid"] == fresh["pid"] and closed["exit_code"] == 0 and not closed["forced"]
            and actual["shape_key_value"] == 0 and actual["outputs_blend_written"] == 0
            and not list(phase.glob("*.blend*")), "Actual masked foreground control was not isolated or held zero")
    reference, clean = load_snapshot(basis)
    new_meta, blocked = load_snapshot(phase)
    subject = ("object","Character")
    original = clean[subject]
    actual_shape = blocked[subject]
    keys = ("points", "matrix", "triangles", "loops", "polygons")
    require(reference["arrays_sha256"] == pin(basis/"CONTACT.npz")["sha256"]
            and new_meta["arrays_sha256"] == pin(phase/"CONTACT.npz")["sha256"]
            and all(original[k].shape == actual_shape[k].shape and original[k].dtype == actual_shape[k].dtype
                    and original[k].tobytes() == actual_shape[k].tobytes() for k in keys), "Foreground calibration altered the true zero subject in some native way")
    initial, latter = (actual[key] for key in ("first_before", "first_with_blocker"))
    new_mesh = ("object",latter["object"])
    require(initial["hit"] and latter["hit"] and initial["object"] == subject[1] and set(blocked)-set(clean) == {new_mesh},
            "Actual first-layer source change is not a unique known physical foreground")
    control = int(actual["point_control_id"])
    tris = np.flatnonzero(np.any(actual_shape["triangles"] == control,axis=1)).tolist()
    pose = actual_cameras(basis)["front"]
    before = evaluate(clean,pose,subject,tris,1.)
    after = evaluate(blocked,pose,subject,tris,1.)
    proof = after["witnesses"].get("occluded")
    require(before["status"] == "clear" and after["status"] == "occluded" and tuple(proof["blocker_occurrence"]) == new_mesh
            and proof["camera_overlap"]["positive_area"], "Real narrow foreground did not produce a continuous closed-face refusal")
    write(output,{"status":"actual_native_small_foreground_strict_occlusion", "actual_zero_control":actual, "clean":before,"with_foreground":after,
                  "before_npz":pin(basis/"CONTACT.npz"),"foreground_npz":pin(phase/"CONTACT.npz"),"closed":pin(phase/"CLOSED.json"),
                  "scope_limit":"Real composed affected face detector at disabled endpoint, corroborated by an actual physical foreground capture. No trial/write control was sent or enabled."})


def guide_line_guard(plan, lineage, arrays, move_faces, moved):
    intersections = []
    for span in plan["guide_pieces"]:
        row = span["native_triangle"]
        segment = [tuple(Fraction(t) for t in span[name][1:]) for name in ("start_barycentric", "end_barycentric")]
        # Barycentric coefficients vary linearly in parent space. Test every
        # intersection including the boundary where exact zero is legal.
        for child in (int(cell) for cell in move_faces if lineage["parent_triangle"][arrays["polygons"][cell]] == row):
            parents = lineage["original_loop_weights"][arrays["triangle_loops"][child],1:]
            tri = exact_samples(parents)
            moving = moved[arrays["triangles"][child]]
            relevant = segment
            for first, second in zip(tri,tri[1:]+tri[:1],strict=True):
                relevant = clip(relevant,lambda p: orient(first,second,p))
            if relevant:
                determinant = orient(*tri)
                maximum = max(sum(w for w,on in zip((orient(tri[1],tri[2],p)/determinant,
                    orient(tri[2],tri[0],p)/determinant, orient(tri[0],tri[1],p)/determinant),moving,strict=True) if on) for p in relevant)
                intersections.append({"parent":row,"child":child,"largest_moving_basis_weight":str(maximum)})
    return {"passes_exact_zero_material_line": all(Fraction(row["largest_moving_basis_weight"]) == 0 for row in intersections),
            "registered_whole_line_spans_checked": len(plan["guide_pieces"]), "intersecting_moving_cells": intersections}


def detail_ticket(work, output):
    ticket = work/"AWAIT_INDEPENDENT_GATE.json"
    request = read(ticket)
    job = read(work/"JOB.json")
    roots = work.parent/"zero_001"
    origin = roots/"states"/"zero"
    before, detail = (work/"states"/stage for stage in ("zero", "detail"))
    lineage = roots/"LINEAGE.npz"
    design_pin = read(roots/"PLAN.json")["method"]
    design = read(checked(design_pin))
    hold = read(work/"CONTACT_COMPARE.json")
    native_a, native_b = (read(x/"NATIVE.json") for x in (before,detail))
    native_0 = read(origin/"NATIVE.json")
    validated = {"actual_contact":pin(work/"CONTACT_COMPARE.json")["sha256"],"actual_coordinates":pin(detail/"NATIVE.npz")["sha256"],
                 "source_sha256":pin(job["input"])["sha256"],"review_images":pin(detail/"IMAGES.json")["sha256"]}
    require(request == validated and request["source_sha256"] == read(roots/"RESULT.json")["zero_sha256"]
            and pin(lineage)["sha256"] == read(roots/"LINEAGE.json")["arrays_sha256"] and hold["status"] == "pass"
            and native_a["frame"] == native_b["frame"] == [1,0.] and native_a["pid"] == native_b["pid"] != native_0["pid"]
            and actual_cameras(detail) == actual_cameras(origin), "Held trial is not the real qualified source and dated tool ticket")
    key = read(roots/"LINEAGE.json")["key"]
    require(native_a["key_manifest"][key]["value"] == 0 and native_b["key_manifest"][key]["value"] == 1,
            "Actual activation witnesses do not represent the intended 0→1 change")
    endpoint_files = [checked(meta["arrays"]) for meta in (native_0,native_a,native_b)]
    with (np.load(endpoint_files[0],allow_pickle=False) as earlier, np.load(endpoint_files[1],allow_pickle=False) as base,
          np.load(endpoint_files[2],allow_pickle=False) as current, np.load(lineage,allow_pickle=False) as lin):
        require(set(earlier.files) == set(base.files) == set(current.files)
                and all(earlier[k].tobytes() == base[k].tobytes() for k in base.files), "Actual reopened disabled state drifted from qualified original derivative")
        immutable = set(base.files)-{"world", "local", "corner_normals"}
        require(all(base[k].tobytes() == current[k].tobytes() for k in immutable)
                and current["local"].tobytes() == current["shape_key_1"].tobytes(),
                "Actual enabled stage changed native authored data, source pose, basis, loops or arbitrary keys")
        moved = np.any(base["local"].view(np.uint32)!=current["local"].view(np.uint32),axis=1)
        require(np.array_equal(np.flatnonzero(moved), np.flatnonzero(lin["lift_mm"]>0.)) and not moved[lin["original_vertices"]].any(),
                "Actual affected native vertices differ from the four frozen interior controls")
        faces = base["triangles"]
        changed_faces = np.flatnonzero(moved[faces].any(axis=1))
        require(changed_faces.tolist() == hold["changed_face_rows"] and int(moved.sum()) == hold["changed_vertex_count"],
                "Actual safety receipts use a different whole affected footprint")
        d = (current["world"]-base["world"])*1000
        mag = np.linalg.norm(d[moved],axis=1)
        direction = np.asarray(design["outward_world"],dtype=float)
        axial = d @ direction
        deviation = np.linalg.norm(d-axial[:,None]*direction,axis=1)
        caps = design["dose"]
        jacobians = []
        areas = []
        for tri in faces[changed_faces]:
            p = base["world"][tri] * 1000
            ab = p[1:]-p[0]
            area = np.linalg.norm(np.cross(*ab))/2
            require(area>0., "Actual affected child rest area is zero")
            q = (d[tri[1:]]-d[tri[0]]).T
            jacobians.append(float(np.linalg.svd(q@np.linalg.pinv(ab.T),compute_uv=False)[0]))
            areas.append(float(area))
        maximum_gradient = max(jacobians)
        require(float(mag.sum()) <= caps["original_total_mm"] and float(mag.max()) <= caps["original_per_node_mm"]
                and maximum_gradient <= caps["original_slope_cap"] and float(axial[moved].min()) > 0
                and float(deviation.max()) <= caps["coordinate_tolerance_mm"], "Actual rounded field violates original outward dose, peak or deformation gradient")
        line = guide_line_guard(design,lin,base,changed_faces,moved)
        require(line["passes_exact_zero_material_line"], "Actual child support crosses parts of the required original orange material line")
        detail_dose = [{"native_control":int(i),"parent_triangle":int(lin["new_vertex_parent_triangle"][list(lin["new_vertex"]).index(i)]),
                       "outward_mm":float(axial[i])} for i in np.flatnonzero(moved)]
        motion = {"affected_faces":changed_faces.tolist(), "actual_controls":detail_dose,"total_mm":float(mag.sum()),
                  "peak_mm":float(mag.max()),"gradient_actual_continuous_per_child_max":maximum_gradient,"off_axis_max_mm":float(deviation.max()),
                  "area_integrated_outward_mm3":float(np.dot(areas,axial[faces[changed_faces]].mean(axis=1))), "guide":line}
    actual_contact = contact_check(before,detail,Path(job["product"]),"Character")
    reproduced = actual_contact["ordinary_deformation_support"]
    require(reproduced["status"] == "pass" and all(reproduced[k] == hold[k] for k in ("changed_vertex_count", "changed_face_rows", "flips", "contacts")),
            "Stock contact replay on actual halves disagrees with real held endpoint receipts")
    before_visibility = whole_visibility(before,changed_faces.tolist(),rendered=origin)
    after_visibility = whole_visibility(detail,changed_faces.tolist())
    full = all(row["status"] == "clear" and row.get("entire_affected_footprint_inside_original_view_crop")
               for endpoint in (before_visibility,after_visibility) for row in endpoint["views"].values())
    write(output,{"status":"actual_independent_geometry_guard_clear" if full else "independent_visibility_requires_refusal",
                  "actual_hold_binding":request,"same_capture_ticket":pin(ticket),"motion":motion,"reused_stock_actual_contact":actual_contact,
                  "independent_visibility_before":before_visibility,"independent_visibility_after":after_visibility,
                  "actual_pixel_state":image_change(origin,detail),"const_native_source_shapes":list(map(pin,endpoint_files)),
                  "scope": "Held isolated research activation only. Contact and visibility are endpoint tests, not a swept guarantee or release approval."})


def reopen_proof(cold, output):
    hold = cold.parent/"detail_001"
    result = read(hold/"RESULT.json")
    gate = read(hold/"INDEPENDENT_GATE.json")
    reopen = read(cold/"RESULT.json")
    job = read(cold/"JOB.json")
    closed = read(cold/"CLOSED.json")
    saved = pin(result["detail_blend"])
    require(result["status"] == "saved_requires_independent_cold_toggle" and result["actual_activations"] == 1 and result["source_unchanged"]
            and gate["status"] == "allow_research_save" and gate["binding"] == read(hold/"AWAIT_INDEPENDENT_GATE.json")
            and reopen["status"] == "independent_cold_toggle_pass" and reopen["toggle_sequence"] == [1,0,1]
            and reopen["actual_writes_to_delivery_file"] == 0 and reopen["source_unchanged"]
            and saved["sha256"] == result["detail_sha256"] == job["source_sha256"] and pin(job["input"]) == saved
            and reopen["pid"] == closed["pid"] != result["pid"] and closed["exit_code"] == 0 and not closed["forced"],
            "Actual saved trial does not have a separate successful immutable reopen and closure")
    basis = read(hold/"states/zero/NATIVE.json")
    enabled = read(hold/"states/detail/NATIVE.json")
    output_arrays = []
    for role, expected, value in (("enabled",enabled,1), ("disabled",basis,0), ("enabled_again",enabled,1)):
        actual = cold/"states"/role/"NATIVE.json"
        receipt = read(actual)
        path = checked(receipt["arrays"])
        comparison = checked(expected["arrays"])
        with np.load(path,allow_pickle=False) as observed, np.load(comparison,allow_pickle=False) as original:
            require(set(observed.files) == set(original.files) and all(observed[k].dtype == original[k].dtype
                    and observed[k].shape == original[k].shape and observed[k].tobytes() == original[k].tobytes() for k in original.files),
                    f"New process at {role} did not recover the exact actual eligible state")
        require(receipt["source_sha256"] == saved["sha256"] and receipt["pid"] == reopen["pid"]
                and receipt["frame"] == expected["frame"] and receipt["UV_layer"] == expected["UV_layer"]
                and receipt["material_slots"] == expected["material_slots"] and receipt["key_manifest"] == expected["key_manifest"],
                "cold phase was rebound to unexpected pose, material or key")
        output_arrays.append({"role":role,"detail_value":value,"fresh_capture":pin(path),"native_receipt":pin(actual),
                              "actual_hold_data":pin(comparison)})
    archive = cold/"ARCHIVED_MESH.npz"
    initial = cold.parent/"zero_001"/"states"/"original"/"NATIVE.npz"
    require(pin(archive)["sha256"] == reopen["archived_arrays_sha256"], "Archived original Blender mesh became detached from cold readback")
    with np.load(archive,allow_pickle=False) as backed, np.load(initial,allow_pickle=False) as before:
        stored_fields = ("local", "triangles", "triangle_loops", "polygons", "loop_vertices", "loop_uvs", "polygon_material", "authored_normals")
        require(set(backed.files) == set(stored_fields) and all(backed[k].dtype == before[k].dtype and backed[k].shape == before[k].shape
                and backed[k].tobytes() == before[k].tobytes() for k in stored_fields), "Restorable original archive bytes differ from the real damaged source mesh")
    write(output,{"status":"true_research_delivery_exact_in_independent_cold_toggle", "stored":saved,
                  "hold_ticket":pin(hold/"AWAIT_INDEPENDENT_GATE.json"), "actual_authorization":pin(hold/"INDEPENDENT_GATE.json"),
                  "native_closed_states":output_arrays,"independent_exit":pin(cold/"CLOSED.json"),
                  "archived_principal_original_native_exact": {"archived":pin(archive), "frozen_original":pin(initial),"same_fields":stored_fields},
                  "toggle_scope":"The named layer recovers the exact derived zero-basis surface. Original native source topology lives in the separate unselected archive, not in the evaluator with the shape key zero."})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("zero", "ordinary", "zero-pixels", "zero-repeat", "foreground", "detail", "reopen"))
    parser.add_argument("--leaf", required=True,type=Path)
    parser.add_argument("--out", required=True,type=Path)
    opts = parser.parse_args()
    {"zero": qualified_zero, "ordinary": ordinary_refusal, "zero-pixels": archived_outliers, "zero-repeat": check_repeat,
     "foreground": real_foreground_contact, "detail": detail_ticket, "reopen": reopen_proof}[opts.phase](opts.leaf, opts.out)
