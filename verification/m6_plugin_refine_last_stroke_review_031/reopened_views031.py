"""Reopen the actual 031 delivery independently in each shape and check the delivered photographs."""
from __future__ import annotations

import argparse
from hashlib import sha256, file_digest
import importlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import traceback
import types

import numpy as np


RUN = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031")
PRIOR = RUN.with_name("M6-PLUGIN-REFINE-KEEP-CENTER-030")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
IDS = ("case", "state", "delivery", "object", "accepted_layer", "stroke_layer")
STATES = {"accepted": (1., 0.), "preview": (1., 1.), "source": (0., 0.)}
SOURCE_FILES = ("local_refine_visual.py", "local_refine_native.py", "local_refine_sparse.py")
OPTICAL = {"face": "target_angle", "richie": "closeup"}
FULL = ("front", "target_angle", "portrait")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def checked(row):
    value = pin(row["path"])
    need(all(row.get(key) == value[key] for key in ("sha256", "bytes")), "Pinned file differs")
    return Path(value["path"])


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def inverse_state(object_name, saved, registration):
    need(saved["object"] == object_name and registration["object_name"] == object_name,
         "The tool receipt and registered subject must identify this saved object")
    switch = saved["last_stroke"]
    selected, stroke = (switch[name] for name in ("accepted_layer", "stroke_layer"))
    need(type(selected) is str and type(stroke) is str and selected and stroke and selected != stroke
         and saved["layer"] == stroke and switch["default_weights"] == [1, 1]
         and switch["weights_to_state"] == {"1/0": "accepted_draft", "1/1": "selected_last_stroke", "0/0": "original_source"}
         and switch["relative_relationship"] == "last_stroke_relative_to_accepted",
         "Missing actual receipt of two named native layers and their switchable state mapping")
    return selected, stroke


def photo_bundle(path, wanted, saved):
    capture = read(path)
    body = capture["body"]
    need(body["status"] == "preview_view" and body["view_set"] == wanted and not capture.get("isError"),
         "Actual encoded geometric view did not complete")
    binding = {"preview_ref": saved["preview_ref"],
               "base_geometry_sha256": saved["selected_geometry_sha256"],
               "evaluated_geometry_sha256": saved["evaluated_geometry_sha256"]}
    need(all(body[k] == value for k, value in binding.items()), "Photographs identify another draft or another base")
    if "selected_preview_ref" in body:
        need(body["selected_preview_ref"] == saved["selected_preview_ref"], "Photographs identify another selected draft")
    rows = capture["images"]
    if isinstance(rows, list):
        need(len({row["role"] for row in rows}) == len(rows), "Duplicate publication roles")
        rows = {row["role"]: row for row in rows}
    roles = ("closeup",) if wanted == "closeup" else FULL
    expected = {role+suffix for role in roles for suffix in ("_before", "_preview")}
    need(set(rows) == expected, "Incomplete native PNG pair publication")
    for role in roles:
        for suffix, digest in (("_before", binding["base_geometry_sha256"]),
                               ("_preview", binding["evaluated_geometry_sha256"])):
            row = rows[role+suffix]
            image = checked(row["file"])
            need(row["bytes"] == row["file"]["bytes"] and row["sha256"] == row["file"]["sha256"]
                 and png_header(image) == (row["width"], row["height"])
                 and row["evaluated_geometry_sha256"] == digest
                 and row["preview_ref"] == saved["preview_ref"], "Actual PNG did not bind to the captured role")
        need(rows[role+"_before"]["camera"] == rows[role+"_preview"]["camera"], "Original publication changed camera")
    return {"pin": pin(path), "body": body, "images": rows, "payload_bytes": capture.get("payload_bytes")}


def ancestors(case):
    intake = read(PRIOR/"intake"/(case+".json"))
    baseline = read(PRIOR/"intake/ACCEPTED_BASELINES.json")[case]
    chosen = read(PRIOR/"scoring/model_selected_001/READBACK.json")["per_case"][case]
    need(chosen["status"] == "same_scored_geometry", "030 selected endpoint was not independently known")
    return (intake["old_original_native"]["arrays"], baseline["native"]["arrays"], chosen["new_native"]["arrays"])


def intake_job(args):
    verification = read(args.delivery)
    if "body" in verification:
        verification = verification["body"]
    if "reopen" in verification:
        verification = verification["reopen"]
    need(verification["status"] == "verified" and verification["verified"] is True and verification["saved"] is True,
         "Actual ordinary delivery had no independently verified save receipt")
    saved = verification["save_receipt"]
    delivery = pin(saved["path"])
    product_readback = verification["verification"]["readback"]
    need(Path(delivery["path"]).is_relative_to(RUN.resolve())
         and saved["saved_sha256"] == delivery["sha256"] and saved["bytes"] == delivery["bytes"]
         and product_readback["pid"] != saved["saved_host_pid"]
         and product_readback["evaluated_geometry_sha256"] == saved["evaluated_geometry_sha256"]
         and all(product_readback["checks"].values()),
         "031 original on-disk delivery identity did not verify")
    source = read(PRIOR/"visual_preregister_002/FROZEN.json")["cases"][args.case]
    optics = source["visual"]
    registration = read(checked(source["registration"]))
    selected, stroke = inverse_state(product_readback["object"], saved, registration)
    geometry = {"source": saved["base_geometry_sha256"], "accepted": saved["selected_geometry_sha256"],
                "preview": saved["evaluated_geometry_sha256"]}
    weights = product_readback["last_stroke"]["geometry_by_weight"]
    need(weights == {"1/0": geometry["accepted"], "1/1": geometry["preview"],
                     "0/0": geometry["source"], "restored_1/1": geometry["preview"]},
         "Independent product readback did not observe all three actual native states")
    complete = photo_bundle(args.complete, "complete", saved)
    closeup = photo_bundle(args.closeup, "closeup", saved) if args.closeup else None
    need((args.case == "richie") == bool(closeup), "Only Richie has a qualified 031 optical closeup")
    if closeup is not None:
        body = closeup["body"]
        same = ("preview_ref", "base_geometry_sha256", "evaluated_geometry_sha256", "render_appearance_sha256",
                "base_render_state_sha256", "preview_render_state_sha256", "camera_registration_sha256")
        need(all(body[key] == complete["body"][key] for key in same), "Near and full view do not match draft")
    original, accepted, new = ancestors(args.case)
    frames = {**complete["images"], **(closeup["images"] if closeup else {})}
    need(all(Path(row["file"]["path"]).resolve().is_relative_to(RUN.resolve()) for row in frames.values()),
         "Photographic evidence is not from the actual 031 run")
    return {"case": args.case, "object": saved["object"], "delivery": delivery,
            "actual_delivery_verification": pin(args.delivery), "accepted_layer": selected, "stroke_layer": stroke,
            "actual_saved_host_pid": saved["saved_host_pid"], "actual_product_reopen_pid": product_readback["pid"],
            "actual_preview_ref": saved["preview_ref"], "actual_selected_preview_ref": saved["selected_preview_ref"],
            "actual_operation_id": saved["operation_id"], "actual_geometry_sha256": geometry,
            "selected_key_sha256": saved["last_stroke"]["accepted_shape_key_coordinate_sha256"],
            "stroke_key_sha256": saved["shape_key_coordinate_sha256"],
            "other_shape_keys_sha256": saved["last_stroke"]["unchanged_shape_keys_sha256"],
            "connected_resources_sha256": saved["last_stroke"]["connected_resource_paths_sha256"],
            "actual_appearance_sha256": complete["body"]["render_appearance_sha256"],
            "optics": optics, "case_registration": source["registration"], "source_triangle": source["mark"],
            "assets030": {"source": original, "accepted": accepted, "preview": new},
            "publications": [bundle["pin"] for bundle in (complete, closeup) if bundle],
            "published_png_payload_bytes": [bundle["payload_bytes"] for bundle in (complete, closeup) if bundle],
            "published": frames, "published_sampling": {
                "target_angle": complete["body"]["regional_sampling"],
                **({"closeup": closeup["body"]["closeup_sampling"]} if closeup else {})},
            "worker": pin(__file__), "product_modules": {name: pin(args.product_src/"human_eye_plugin"/name)
                                                       for name in SOURCE_FILES},
            "roles": list(FULL + (("closeup",) if closeup else ()))}


def exact(left, right):
    return left.shape == right.shape and left.dtype == right.dtype and left.tobytes() == right.tobytes()


def array_proof(mesh, record):
    with np.load(checked(record), allow_pickle=False) as archived:
        arrays = {"local": mesh.points, "world": mesh.world, "matrix": mesh.matrix,
                  "triangles": mesh.faces, "loops": mesh.loops, "polygons": mesh.polygons}
        matches = {name: exact(value, archived[name]) for name, value in arrays.items()}
    return {**matches, "evaluated_float32_points_sha256": sha256(mesh.points.tobytes()).hexdigest()}


def live_key_digest(native, block):
    points = native.coordinates(block.data, "co", 3, np.float32)
    return sha256(points.tobytes()).hexdigest()


def compare_marker(frame_record, actual_receipt, state, role):
    marker, = frame_record["marks"]
    pair, = actual_receipt["marks"]
    submitted = pair["preview" if state == "preview" else "before"]
    keys = ("triangle", "polygon", "vertices", "corner_loops", "barycentric", "native_source_ray")
    need(all(marker[key] == submitted[key] for key in keys)
         and np.allclose(marker["point_world"], submitted["point_world"], rtol=0, atol=1e-11)
         and np.allclose(marker["full_xy"], submitted["full_xy"], rtol=0, atol=1e-8),
         f"{role} reopened native marker differs from actual delivered marker")
    return marker


def worker(request):
    import bpy

    job = read(request)
    started = perf_counter_ns()
    state = job["state"]
    folder = request.parent
    file = checked(job["delivery"])
    need(file == Path(bpy.data.filepath).resolve(strict=True) and bpy.app.background,
         "The worker is not independently reopening the genuine 031 file")
    need(os.getpid() not in (job["actual_saved_host_pid"], job["actual_product_reopen_pid"]),
         "The verified file was opened in a previously owning process")
    modules = [checked(job["product_modules"][name]) for name in SOURCE_FILES]
    need(len({item.parent for item in modules}) == 1, "Product modules are not from one source release")
    package = types.ModuleType("_m6_031_independent_product")
    package.__path__ = [str(modules[0].parent)]
    sys.modules[package.__name__] = package
    visual = importlib.import_module(package.__name__+".local_refine_visual")
    native = importlib.import_module(package.__name__+".local_refine_native")
    sparse = importlib.import_module(package.__name__+".local_refine_sparse")
    config = visual.validate(read(checked(job["optics"])))
    source = bpy.context.scene
    obj = source.objects[job["object"]]
    key = obj.data.shape_keys
    need(key is not None and key.use_relative and key.animation_data is None, "Unsupported shape-key relation")
    basis = key.reference_key
    accepted, final = (key.key_blocks[name] for name in (job["accepted_layer"], job["stroke_layer"]))
    need(len(key.key_blocks) == 3 and accepted.relative_key == basis and final.relative_key == accepted
         and all(not item.mute and not item.vertex_group and item.slider_min <= 0. and item.slider_max >= 1.
                 for item in (accepted, final)) and (accepted.value, final.value) == STATES["preview"],
         "The saved file does not open with a separately switchable reviewed draft")
    def render_mesh():
        bpy.context.view_layer.update()
        return native.mesh_read(obj)

    def prove(mesh, wanted):
        arrays = array_proof(mesh, job["assets030"][wanted])
        need(all(val is True for name, val in arrays.items() if not name.endswith("sha256")),
             f"Independent native {wanted} geometry does not match frozen 030 coordinates and topology")
        need(mesh.geometry() == job["actual_geometry_sha256"][wanted],
             f"Independent native {wanted} geometry and shading normals differ from the plugin receipt")
        return arrays

    def guard():
        need(perf_counter_ns() < job["deadline_ns"], "Reopen and rendering exceeded the fixed deadline")

    accepted_digest = native.arrays_digest(native.coordinates(accepted.data, "co", 3, np.float32))
    stroke_digest = native.arrays_digest(native.coordinates(final.data, "co", 3, np.float32))
    other_key_digest = native.fingerprint(native.key_state(obj, (accepted.name, final.name)))
    resources = native.resource_path_identity()
    need(accepted_digest == job["selected_key_sha256"] and stroke_digest == job["stroke_key_sha256"]
         and other_key_digest == job["other_shape_keys_sha256"] and resources == job["connected_resources_sha256"],
         "Saved editable key, unaffected key, or connected resource identity differs")
    opened = prove(render_mesh(), "preview")
    raw_keys = {label: live_key_digest(native, block) for label, block in
                (("source", basis), ("accepted", accepted), ("preview", final))}
    for label, recorded in raw_keys.items():
        with np.load(checked(job["assets030"][label]), allow_pickle=False) as reference:
            need(recorded == sha256(reference["local"].tobytes()).hexdigest(),
                 f"Native key {label} does not contain the intended vertex coordinates")
    opening_checked = perf_counter_ns()
    accepted.value, final.value = STATES[state]
    mesh = render_mesh()
    geometry = mesh.geometry()
    measured = prove(mesh, state)
    prep_started = perf_counter_ns()
    meshes, appearance, render_signature = visual.context(source, obj, geometry)
    need(appearance == job["actual_appearance_sha256"], "Registered appearance differs from the material and studio subject")
    preparation_ns = perf_counter_ns() - prep_started
    render_begin = perf_counter_ns()
    views = visual._render(config, source, meshes, folder, job["roles"], guard)
    render_end = perf_counter_ns()
    per_role = {}
    role = "target_angle"
    camera = views[role]["camera"]
    per_role[role] = visual._mark_source_samples(
        source, obj, mesh, meshes, config["regional_sampling"], camera, camera, sparse, guard)
    if "closeup" in views:
        visual._mark_closeup(source, obj, mesh, meshes, config, views["closeup"], sparse, guard)
        per_role["closeup"] = views["closeup"].pop("closeup_marker_sampling")
    for name, row in views.items():
        receipt = job["published"][name+("_preview" if state == "preview" else "_before")]
        need(row["camera"] == receipt["camera"], "Reopened file was rendered with different camera registration")
    endpoint_markers = ({role: compare_marker(sample, job["published_sampling"][role], state, role)
                         for role, sample in per_role.items()} if state != "source" else {})
    if state != "source":
        need(all(row["native_source_ray"] == "same_open_triangle" for row in endpoint_markers.values()),
             "Reopened endpoint fails the original native source visibility requirement")
    need(render_mesh().geometry() == geometry
         and visual.context(source, obj, geometry)[1] == appearance, "The read-only render modified native state")
    accepted.value, final.value = STATES["preview"]
    restored = prove(render_mesh(), "preview")
    need(checked(job["delivery"]) == file, "The saved file changed during a read-only check")
    guard()
    ended = perf_counter_ns()
    write(folder/"REOPEN.json", {**{key: job[key] for key in IDS},
          "pid": os.getpid(), "blender_version": bpy.app.version_string, "weights": STATES[state],
          "saved_weights": STATES["preview"], "restored_weights": STATES["preview"],
          "named_shapes": {k.name: {"relative_to": k.relative_key.name, "slider": [k.slider_min, k.slider_max]}
                           for k in (basis, accepted, final)},
          "opened_native": opened, "this_state_native": measured, "restored_native": restored,
          "native_key_point_sha256": raw_keys, "unaffected_shape_keys_sha256": other_key_digest,
          "connected_resources_sha256": resources, "evaluated_geometry_sha256": geometry, "appearance_sha256": appearance,
          "render_state_sha256": render_signature, "views": views, "native_sampling": per_role,
          "worker_walls_ns": {"initial_readback_and_key_check": opening_checked-started,
                              "apply_and_check_slider_state": prep_started-opening_checked,
                              "prepare_render_context": preparation_ns,
                              "render_and_png_production": render_end-render_begin,
                              "camera_marker_checks_state_restore_and_custody": ended-render_end,
                              "worker_total_before_receipt_write": ended-started}})


def png_header(path):
    with Path(path).open("rb") as source:
        header = source.read(24)
    need(header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "Expected a native PNG")
    return struct.unpack(">II", header[16:24])


def png_color(path):
    data = Path(path).read_bytes()
    info = {}
    end = 8
    while end < len(data):
        length, kind = struct.unpack_from(">I4s", data, end)
        payload = data[end+8:end+length+8]
        if kind in (b"IHDR", b"iCCP", b"sRGB", b"gAMA", b"cHRM", b"cICP", b"sBIT", b"tRNS"):
            info[kind.decode("ascii")] = sha256(payload).hexdigest()
        end += length+12
    need(end == len(data), "Neither published image nor native rerender should have misplaced PNG bytes")
    return info


def compare_png(before, rerendered):
    from PIL import Image

    original = checked(before["file"])
    current = checked(rerendered)
    need(png_header(original) == png_header(current) == (before["width"], before["height"]), "View dimensions drifted")
    with Image.open(original) as a, Image.open(current) as b:
        initial = np.asarray(a.convert("RGBA"), dtype=np.uint8)
        reopened = np.asarray(b.convert("RGBA"), dtype=np.uint8)
        mode_matches = a.mode == b.mode
    diff = initial.astype(np.int16) - reopened.astype(np.int16)
    identical = np.array_equal(initial, reopened)
    matching_color = mode_matches and png_color(original) == png_color(current)
    byte_exact = before["sha256"] == rerendered["sha256"]
    status = ("byte_exact" if byte_exact else "decoded_pixels_exact" if identical and matching_color
              else "rendered_pixel_difference" if matching_color else "color_encoding_difference")
    return {"status": status, "published_png": pin(original), "reopened_png": pin(current),
            "byte_exact": byte_exact, "decoded_rgba_exact": bool(identical), "color_encoding_exact": matching_color,
            "pixels_changed": int(np.any(diff != 0, axis=2).sum()), "all_pixels": int(diff.size//4),
            "max_abs_channel_lsb": int(np.max(np.abs(diff))), "mean_abs_rgb_lsb": float(np.abs(diff[..., :3]).mean()),
            "rms_rgb_lsb": float(np.sqrt(np.square(diff[..., :3], dtype=np.float64).mean()))}


def launch(job, state, leaf, blender, timeout):
    leaf.mkdir()
    work_begin = perf_counter_ns()
    path = leaf/"REQUEST.json"
    write(path, {**job, "state": state, "deadline_ns": work_begin+int(timeout*1e9)})
    cmd = [str(blender), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
           job["delivery"]["path"], "--python-exit-code", "66", "--python", job["worker"]["path"], "--", str(path)]
    windowless = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("PYTHON", "BLENDER_", "BLENDERMCP_"))}
    child = None
    profile = None
    timed_out = False
    result = None
    try:
        with TemporaryDirectory(prefix="profile_", dir=leaf) as owned:
            profile = Path(owned).resolve(strict=True)
            need(profile.is_relative_to(leaf), "Private Blender profile must be within this evidence leaf")
            for key in ("APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS",
                        "BLENDER_USER_DATAFILES", "BLENDER_USER_EXTENSIONS"):
                env[key] = str(profile)
            with (leaf/"BLENDER.log").open("xb") as log:
                child = subprocess.Popen(cmd, cwd=leaf, env=env, stdin=subprocess.DEVNULL,
                                         stdout=log, stderr=subprocess.STDOUT, creationflags=windowless)
                try:
                    result = child.wait(timeout=max(0., timeout-(perf_counter_ns()-work_begin)/1e9))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    child.kill()
                    result = child.wait(timeout=5)
    finally:
        process = {"state": state, "argv": cmd, "pid": child.pid if child else None, "exit_code": result,
                   "timed_out": timed_out, "reaped": child is not None and child.poll() is not None,
                   "profile_removed": profile is not None and not profile.exists(),
                   "request": pin(path), "log": pin(leaf/"BLENDER.log") if (leaf/"BLENDER.log").is_file() else None,
                   "total_ns": perf_counter_ns()-work_begin}
        write(leaf/"PROCESS.json", process)
    need(result == 0 and process["reaped"] and process["profile_removed"], "Independent Blender did not finish cleanly")
    state_result = read(leaf/"REOPEN.json")
    need(state_result["pid"] == process["pid"] and state_result["state"] == state, "Process result identity differs")
    return state_result, process


def audit(args):
    began = perf_counter_ns()
    job = intake_job(args)
    output = args.output.resolve()
    need(output.is_relative_to(RUN.resolve()), "Evidence output must be in the exclusive 031 run")
    output.mkdir(parents=True, exist_ok=False)
    write(output/"INTAKE.json", job)
    outcomes = {}
    processes = {}
    start_workers = perf_counter_ns()
    for state in STATES:
        try:
            outcomes[state], processes[state] = launch(job, state, output/state, args.blender.resolve(strict=True), args.timeout_s)
        except Exception:
            folder = output/state
            processes[state] = {"status": "failed", "failure": traceback.format_exc(),
                                "process": pin(folder/"PROCESS.json") if (folder/"PROCESS.json").is_file() else None}
    workers_end = perf_counter_ns()
    evidence = {"case": args.case, "delivery": job["delivery"], "status": "worker_failure",
                "intake": pin(output/"INTAKE.json"), "processes": processes,
                "native_state_receipts": {state: pin(output/state/"REOPEN.json") for state in outcomes}}
    try:
        need(set(outcomes) == set(STATES) and len({row["pid"] for row in outcomes.values()}) == len(STATES),
             "Each of the three states needs a fresh owned and successful Blender read")
        comparisons = {}
        for state, suffix in (("accepted", "_before"), ("preview", "_preview")):
            for role, frame in outcomes[state]["views"].items():
                comparisons[role+suffix] = compare_png(job["published"][role+suffix], frame)
        role = OPTICAL[args.case]
        marks = [outcomes[state]["native_sampling"][role]["marks"][0] for state in ("accepted", "preview")]
        movement = float(np.linalg.norm(np.asarray(marks[1]["full_xy"])-marks[0]["full_xy"]))
        custody = (job["delivery"] == pin(job["delivery"]["path"]) and
                   all(pin(row["file"]["path"])["sha256"] == row["sha256"] for row in job["published"].values()))
        evidence.update({"status": ("verified" if movement >= 2 and custody and
                                    all(item["color_encoding_exact"] for item in comparisons.values())
                                    else "visual_or_custody_mismatch"),
                         "same_native_sampling": {"role": role, "marker_motion_px": movement, "marks": marks},
                         "published_vs_reopened": comparisons, "file_and_published_png_unchanged": custody,
                         "source_state_native_reopened_views": outcomes["source"]["views"],
                         "visual_interpretation": "Image drift is reported per native PNG. Marker movement is a sampling check."})
    except Exception:
        evidence["analysis_failure"] = traceback.format_exc()
    finally:
        at = perf_counter_ns()
        evidence["wall_ns"] = {"intake_and_validation": start_workers-began, "three_owned_processes": workers_end-start_workers,
                               "postprocess_state_and_pixel_checks": at-workers_end, "total_before_receipt_write": at-began}
        write(output/"RESULT.json", evidence)
    return evidence["status"]


if __name__ == "__main__":
    if "--" in sys.argv:
        request, = sys.argv[sys.argv.index("--")+1:]
        worker(Path(request).resolve(strict=True))
    else:
        cli = argparse.ArgumentParser(description=__doc__)
        cli.add_argument("--case", required=True, choices=tuple(OPTICAL))
        cli.add_argument("--delivery", type=Path, required=True, help="Recorded actual ordinary verified delivery receipt")
        cli.add_argument("--complete", type=Path, required=True, help="Actual ordinary complete native PNG publication")
        cli.add_argument("--closeup", type=Path, help="Actual ordinary closeup native PNG publication for Richie")
        cli.add_argument("--product-src", type=Path, required=True, help="031 isolated checkout used by the ordinary tool")
        cli.add_argument("--output", type=Path, required=True, help="New evidence directory in the private 031 run")
        cli.add_argument("--blender", type=Path, default=BLENDER)
        cli.add_argument("--timeout-s", type=float, default=90.)
        params = cli.parse_args()
        need(5 <= params.timeout_s <= 300, "Choose a bounded background render deadline")
        sys.exit(0 if audit(params) == "verified" else 1)
