"""Write and independently reopen a QA-only native minimum-center control."""
from __future__ import annotations

import argparse
import importlib
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
import types

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from center_views032 import CASES, FREEZE, RUN, archive, checked, need, pin, read, write


CONTROL_LAYER = "QA · Center Only"


def worker(request):
    import bpy

    begun = perf_counter_ns()
    job = read(request)
    folder = request.parent
    load_from = checked(job["delivery"])
    need(bpy.app.background and Path(bpy.data.filepath).resolve(strict=True) == load_from,
         "The QA audit opened another file")
    product = [checked(job["product_modules"][name]) for name in archive.SOURCE_FILES]
    need(len({p.parent for p in product}) == 1, "QA renderer modules do not share one product")
    package = types.ModuleType("_m6_032_center_minimum")
    package.__path__ = [str(product[0].parent)]
    sys.modules[package.__name__] = package
    visual = importlib.import_module(package.__name__+".local_refine_visual")
    native = importlib.import_module(package.__name__+".local_refine_native")
    sparse = importlib.import_module(package.__name__+".local_refine_sparse")
    scene = bpy.context.scene
    obj = scene.objects[job["object"]]
    shape = obj.data.shape_keys
    config = visual.validate(read(checked(job["optics"])))
    need(shape is not None and shape.use_relative and shape.animation_data is None, "Medium lacks a supported editable key")
    basis = shape.reference_key
    medium = shape.key_blocks[job["accepted_layer"]]
    need(medium.relative_key == basis and medium.value == 1 and not medium.mute and not medium.vertex_group,
         "The real accepted editable layer is not active")

    def guard():
        need(perf_counter_ns() < job["deadline_ns"], "QA control exceeded the fixed independent deadline")

    def native_mesh():
        obj.data.update()
        bpy.context.view_layer.update()
        mesh = native.mesh_read(obj)
        guard()
        return mesh

    def exact_state(label, mesh):
        result = archive.array_proof(mesh, job["expected"][label])
        need(all(ok is True for key, ok in result.items() if not key.endswith("sha256")),
             f"QA control {label} failed independent whole-native byte match")
        return result

    def key_equal(block, label):
        value = native.coordinates(block.data, "co", 3, np.float32)
        with np.load(checked(job["expected"][label]), allow_pickle=False) as stored:
            return archive.exact(value, stored["local"])

    need(key_equal(basis, "source") and key_equal(medium, "accepted"),
         "Source or medium key no longer matches actual 031 accepted states")
    resources = native.resource_path_identity()
    control = shape.key_blocks.get(CONTROL_LAYER)
    states = {}
    if job["state"] == "write":
        need(len(shape.key_blocks) == 2 and control is None and not Path(job["control_save"]).exists(),
             "The actual original medium or exclusive output has changed")
        base = native_mesh()
        states["accepted"] = exact_state("accepted", base)
        need(base.geometry() == job["accepted_geometry"], "Control input must be the exact actual accepted medium")
        _, appearance, _ = visual.context(scene, obj, base.geometry())
        baseline_contact = native.capture_contact()
        medium.value = 0
        states["source"] = exact_state("source", native_mesh())
        source_contact = native.capture_contact()
        medium.value = 1
        # This is a fixed QA comparator from the independently calculated
        # minimum-center native coordinates, not a request or product mode.
        proposed = np.load(checked(job["expected"]["preview"]), allow_pickle=False)
        with proposed as stored:
            position = np.ascontiguousarray(stored["local"])
            need(position.dtype == np.float32 and position.shape == base.points.shape and np.isfinite(position).all(),
                 "Independent QA coordinates differ in native precision, form, or finite values")
        control = obj.shape_key_add(name=CONTROL_LAYER, from_mix=False)
        control.relative_key = medium
        control.data.foreach_set("co", position.ravel())
        control.value = 1
        obj.active_shape_key_index = shape.key_blocks.find(CONTROL_LAYER)
        new = native_mesh()
        formation_end = perf_counter_ns()
        states["preview"] = exact_state("preview", new)
        need(key_equal(medium, "accepted") and resources == native.resource_path_identity()
             and appearance == visual.context(scene, obj, new.geometry())[1],
             "QA write changed resources or a layer outside its independently provided coordinates")
        new_contact = native.capture_contact()
        contact = {"relative_to_source": native.contact_report(source_contact, new_contact, obj.name),
                   "relative_to_accepted": native.contact_report(baseline_contact, new_contact, obj.name)}
        check_end = perf_counter_ns()
        guard()
        delivery = Path(job["control_save"])
        need(bpy.ops.wm.save_as_mainfile(filepath=str(delivery), copy=True, check_existing=False,
                                         relative_remap=True, compress=True) == {"FINISHED"}
             and Path(bpy.data.filepath).resolve(strict=True) == load_from
             and checked(job["delivery"]) == load_from, "QA Blender save or old asset custody failed")
        finish = perf_counter_ns()
        write(folder/"REOPEN.json", {"pid": os.getpid(), "state": "write", "status": "saved",
            "control_save": pin(delivery), "input_medium": job["delivery"], "weights": [medium.value, control.value],
            "resources_sha256": resources, "appearance_sha256": appearance, "geometry_sha256": new.geometry(),
            "contact": contact, "tested_native": states, "wall_ns": {
                "initial_native_and_capture_and_apply": formation_end-begun,
                "coordinate_contact_and_appearance_checks": check_end-formation_end,
                "actual_save_and_source_check": finish-check_end}})
        return
    need(job["state"] == "reopen" and len(shape.key_blocks) == 3 and control is not None
         and control.relative_key == medium and control.value == 1 and not control.vertex_group
         and resources == job["writer_resources_sha256"] and key_equal(control, "preview"),
         "Independent QA reopen failed to find the dedicated control layer")
    reopened = native_mesh()
    states["opened_preview"] = exact_state("preview", reopened)
    need(reopened.geometry() == job["writer_geometry_sha256"],
         "Independent QA reopen produced another evaluated surface than the saved control")
    for a, b, label in ((0, 0, "source"), (1, 0, "accepted"), (1, 1, "preview")):
        medium.value, control.value = a, b
        states[label] = exact_state(label, native_mesh())
    geometry_end = perf_counter_ns()
    arrays = folder/"NATIVE.npz"
    final = native_mesh()
    with arrays.open("xb") as stream:
        np.savez_compressed(stream, local=final.points, world=final.world, matrix=final.matrix,
                            triangles=final.faces, polygons=final.polygons, loops=final.loops,
                            evaluated_corner_normals=final.normals)
    frames, marks = {}, {}
    appearances = {}
    for value, label in ((0, "accepted"), (1, "preview")):
        control.value = value
        mesh = native_mesh()
        render_objects, appearance, _ = visual.context(scene, obj, mesh.geometry())
        need(appearance == job["writer_appearance_sha256"], "Standalone control renderer sees different materials")
        appearances[label] = appearance
        destination = folder/label
        destination.mkdir()
        rendered = visual._render(config, scene, render_objects, destination, job["roles"], guard)
        source = rendered["target_angle"]
        camera = source["camera"]
        samples = {"target_angle": visual._mark_source_samples(
            scene, obj, mesh, render_objects, config["regional_sampling"], camera, camera, sparse, guard)}
        if "closeup" in rendered:
            near = rendered["closeup"]
            visual._mark_closeup(scene, obj, mesh, render_objects, config, near, sparse, guard)
            samples["closeup"] = near.pop("closeup_marker_sampling")
        need(native_mesh().geometry() == mesh.geometry(), "A rendering step changed the control geometry")
        frames[label], marks[label] = rendered, samples
    final_proof = exact_state("preview", native_mesh())
    need(checked(job["delivery"]) == load_from and checked(job["input_medium"]).is_file(),
         "Cold QA verification changed the real control or older accepted input file")
    at = perf_counter_ns()
    write(folder/"REOPEN.json", {"pid": os.getpid(), "state": "reopen", "status": "verified",
         "delivery": job["delivery"], "tested_native": states, "restored_preview": final_proof,
         "cold_native_arrays": pin(arrays), "geometry_sha256": final.geometry(), "resources_sha256": resources,
         "appearance_sha256": appearances, "original_resolution_views": frames, "native_sampling": marks,
         "wall_ns": {"reopen_and_three_state_geometry": geometry_end-begun,
                     "store_exact_arrays_render_and_verify": at-geometry_end, "total_before_write": at-begun}})


def target(args):
    started = perf_counter_ns()
    family = read(FREEZE/"FROZEN.json")["cases"][args.case]
    source_031 = read(archive.RUN/"intake"/(args.case+".json"))
    existing = read(checked(source_031["accepted_path"]))[args.case]
    medium = existing["delivery"]
    checked(medium)
    numeric = pin(args.center_only)
    need(Path(numeric["path"]).is_relative_to(RUN.resolve()), "QA accepts only an isolated numeric comparator")
    output = args.output.resolve()
    need(output.is_relative_to(RUN.resolve()), "Control file and evidence must stay in the private run")
    output.mkdir(parents=True, exist_ok=False)
    blend = output/"CENTER_ONLY.blend"
    job = {"case": args.case, "object": read(checked(family["same_registration"]))["object_name"],
           "delivery": medium, "input_medium": medium, "accepted_layer": "Human Eye · Local Lift",
           "accepted_geometry": family["accepted_geometry_sha256"], "control_save": str(blend),
           "optics": family["visual"], "expected": {"source": source_031["original_inputs"]["arrays"],
               "accepted": family["accepted_medium_native"], "preview": numeric},
           "worker": pin(__file__), "product_modules": {name: pin(args.product_src/"human_eye_plugin"/name)
                                                       for name in archive.SOURCE_FILES},
           "roles": list(archive.FULL + (("closeup",) if "closeup" in family["required_views"] else ()))}
    write(output/"INTAKE.json", job)
    launch = perf_counter_ns()
    blender = args.blender.resolve(strict=True)
    result = {"status": "failed", "intake": pin(output/"INTAKE.json")}
    try:
        saved, writer = archive.launch(job, "write", output/"write", blender, args.timeout_s)
        delivery = saved["control_save"]
        proof, reopener = archive.launch({**job, "delivery": delivery,
                   "writer_geometry_sha256": saved["geometry_sha256"],
                   "writer_resources_sha256": saved["resources_sha256"],
                   "writer_appearance_sha256": saved["appearance_sha256"]}, "reopen", output/"reopen", blender, args.timeout_s)
        need(writer["pid"] != reopener["pid"], "QA save and independently opened control used the same process")
        choose = "closeup" if "closeup" in job["roles"] else "target_angle"
        before, after = (proof["native_sampling"][label][choose]["marks"][0] for label in ("accepted", "preview"))
        for role in job["roles"]:
            a,b = (proof["original_resolution_views"][label][role]["camera"] for label in ("accepted", "preview"))
            need(a == b, "Actual comparator optical pair does not share the same camera")
        motion = float(np.linalg.norm(np.subtract(after["full_xy"], before["full_xy"])))
        both_rays = all(mark["native_source_ray"] == "same_open_triangle" for mark in (before, after))
        physical = all(item["status"] == "pass" for item in saved["contact"].values())
        result.update(status="verified" if motion >= 2 and both_rays and physical else "qualification_failed",
                      delivery=delivery, independent_readback=pin(output/"reopen/REOPEN.json"),
                      native_arrays=proof["cold_native_arrays"], pids=[writer["pid"], reopener["pid"]],
                      independent_owned_processes={item["state"]: item for item in (writer,reopener)},
                      true_motion={"view": choose,"sampling_px": motion,"open_triangle_both": both_rays},
                      contact_both_physical_origins=saved["contact"], preserved_appearance=proof["appearance_sha256"])
    except Exception:
        result["error"] = traceback.format_exc()
        result["produced_process_records"] = {which: pin(output/which/"PROCESS.json")
              for which in ("write", "reopen") if (output/which/"PROCESS.json").is_file()}
    at = perf_counter_ns()
    result["wall_ns"] = {"intake_and_validation": launch-started,
                         "owned_processes_and_independent_checks": at-launch,"total_before_receipt_write": at-started}
    write(output/"RESULT.json", result)
    return result["status"]


if __name__ == "__main__":
    if "--" in sys.argv:
        request, = sys.argv[sys.argv.index("--")+1:]
        worker(Path(request).resolve(strict=True))
    else:
        p = argparse.ArgumentParser(description=__doc__)
        p.add_argument("case", choices=CASES)
        p.add_argument("--center-only", type=Path, required=True)
        p.add_argument("--product-src", type=Path, required=True)
        p.add_argument("--output", type=Path, required=True)
        p.add_argument("--blender", type=Path, default=archive.BLENDER)
        p.add_argument("--timeout-s", type=float, default=90.)
        args = p.parse_args()
        need(5 <= args.timeout_s <= 300, "Use a bounded background deadline per process")
        raise SystemExit(0 if target(args) == "verified" else 1)
