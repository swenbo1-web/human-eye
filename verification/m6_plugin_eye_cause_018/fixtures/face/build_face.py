"""Create opaque face states and qualify the same real saved evidence on independent reopen."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw

from source_face import DATA, HERE, NPZ, ROOT, pin, read, save


BLENDER = Path("D:/Tools/blender5.2/blender.exe")
CONTRACT = "31c4804f833c107f0be186e3e7f9d11771e93cc9"
SLOTS = (("t4a93f6c8d217", "geometry"), ("t1f0a8be7c39d", "normal_only"),
         ("t5d2aa8106c47", "light_only"), ("t8e17b04f25ca", "normal"), ("t0fc563a91e24", "occlusion"))
TARGET = (.0335, .049, .069)
SHARED_PIXELS = ((-11, -8), (0, -8), (11, -8), (-11, 0), (0, 0), (11, 0), (-11, 8), (0, 8), (11, 8))


def run_native(folder, specification, input_path=None):
    folder.mkdir(parents=True, exist_ok=False)
    profile = folder / "profile"
    profile.mkdir()
    scoped = str(profile.resolve())
    environment = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    environment.update(BLENDER_USER_CONFIG=scoped, BLENDER_USER_SCRIPTS=scoped, BLENDER_USER_DATAFILES=scoped,
                       TEMP=scoped, TMP=scoped, PYTHONDONTWRITEBYTECODE="1")
    req = folder / "REQUEST.json"
    data = {**specification, **({"input": pin(input_path)} if input_path else {})}
    save(req, data)
    command = [str(BLENDER), "--background", "--factory-startup", "--disable-autoexec"]
    if input_path:
        command.append(str(input_path))
    command += ["--python-exit-code", "1", "--python", str(HERE / "native_face.py"), "--", str(req)]
    started = perf_counter_ns()
    with (folder / "BLENDER.log").open("xb") as output:
        process = subprocess.Popen(command, env=environment, cwd=folder, stdout=output,
                                   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            code = process.wait(timeout=150)
        except subprocess.TimeoutExpired:
            process.kill()
            code = process.wait(timeout=10)
    save(folder / "PROCESS.json", {"pid": process.pid, "returncode": code, "io": pin(folder/"BLENDER.log"),
                                  "wall_ns": perf_counter_ns()-started, "argv": command, "job": pin(req)})
    if code:
        raise ValueError(f"Real Blender process failed at {folder}")
    receipt = read(folder/"RESULT.json")
    if receipt["pid"] != process.pid:
        raise ValueError("Actual native Blender receipt PID differs")
    return receipt


def author(root, name, scenario, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    created = run_native(root/f"build_{name}", {"action":"build","scenario":scenario,"filename":str(path),"source":pin(NPZ)})
    if created["created"] != pin(path):
        raise ValueError("Native build did not create the scoped state")
    return created


def clean_camera(row):
    return {field: row[field] for field in ("matrix_world", "ortho_scale", "resolution")}


def project(point, camera):
    matrix = np.asarray(camera["matrix_world"], dtype=np.float64)
    width, height = camera["resolution"]
    off = np.asarray(point)-matrix[:3, 3]
    pos = np.array([width/2, height/2])+width/camera["ortho_scale"]*(off @ matrix[:3,:2])*np.array([1,-1])
    return [round(x) for x in pos]


def pixels(frame):
    with Image.open(frame["image"]["path"]) as image:
        return np.asarray(image.convert("RGB")).copy()


def guide(root, observation):
    view = observation["views"]["front"]
    data = pixels(view)
    x,y = project(TARGET, view)
    image = Image.fromarray(data)
    put = ImageDraw.Draw(image)
    put.rectangle((x-36,y-39,x+36,y+39), outline=(244,157,37), width=3)
    image.save(root)
    return pin(root)


def geometry(receipt):
    with np.load(receipt["evaluated"]["path"], allow_pickle=False) as source:
        return {key: source[key] for key in source.files}


def appearance(current, reference):
    report = {}
    for role, cam in reference["views"].items():
        if clean_camera(cam) != clean_camera(current["views"][role]):
            raise ValueError("Native registered cameras changed")
        x,y = project(TARGET, cam)
        before = pixels(cam)
        after = pixels(current["views"][role])
        difference = after.astype(np.float64)-before
        area = difference[y-29:y+30, x-33:x+34]
        report[role] = {"registered_pixels": [x,y], "frame_pixels_changed":int(np.any(difference, axis=2).sum()),
                        "eye_roi_pixels_changed":int(np.any(area, axis=2).sum()),
                        "eye_roi_rms_rgb8":float(np.sqrt(np.mean(area**2))), "eye_roi_mean_rgb8_change":float(area.mean())}
    return report


def cause_metrics(role, current, reference):
    a, b = geometry(current), geometry(reference)
    assert set(a) == set(b)
    equal = {key: np.array_equal(a[key], b[key]) for key in a}
    shift = int(np.any(a["points"] != b["points"], axis=1).sum())
    index = int(np.any(a["authored_corner_normals"] != b["authored_corner_normals"], axis=1).sum())
    geo = int(np.any(a["geo_normals"] != b["geo_normals"], axis=1).sum())
    lights = [key for key in current["lights"] if current["lights"][key] != reference["lights"][key]]
    if any(not equal[key] for key in ("native_triangles","triangle_loops","polygons")):
        raise ValueError("Actual source topology changed in a non-occluded condition")
    changes = appearance(current, reference)
    for fragment in (current, reference):
        if fragment["texts"] or fragment["libraries"] or any(row["linked"] or row["properties"] for row in fragment["objects"]):
            raise ValueError("Fixture exposed private condition metadata")
    if role == "geometry" and (not shift or index or not geo or lights):
        raise ValueError("Geometry cause did not preserve authored shading and lighting")
    if role == "normal_only" and (shift or geo or not index or lights):
        raise ValueError("Normal-only cause has other measured changes")
    if role == "light_only" and (not all(equal.values()) or len(lights) != 1):
        raise ValueError("Light-only cause did not preserve all actual native geometry and normals")
    if role in ("normal","occlusion"):
        if not all(equal.values()) or lights or any(v["frame_pixels_changed"] for v in changes.values()):
            raise ValueError("Public accepted-visible evidence differs across baseline or masked replicate")
    elif any(report["eye_roi_rms_rgb8"] < 1.5 or report["eye_roi_pixels_changed"] < 100 for report in changes.values()):
        raise ValueError(f"Native rendered eye influence too weak to qualify {role} {changes}")
    return {"native_array_equality": equal, "moved_vertices": shift, "authored_normal_encoding_changes": index,
            "geometric_face_normal_count_changed": geo, "changed_native_light_settings": lights, "image_difference": changes}


def visibility(visible, full, alternate):
    full_mesh, alternative, exposed = (geometry(row)["points"] for row in (full, alternate, visible))
    changed = np.any(full_mesh != alternative, axis=1)
    exposed_rows = set(map(tuple, exposed))
    if not changed.any() or any(tuple(v) in exposed_rows for v in full_mesh[changed]) or any(
            tuple(v) in exposed_rows for v in alternative[changed]):
        raise ValueError("Hidden-state counterfactual is not excluded from public geometry")
    exact = {view: bool(np.array_equal(pixels(visible["views"][view]), pixels(full["views"][view]))
                   and np.array_equal(pixels(full["views"][view]), pixels(alternate["views"][view])))
             for view in visible["views"]}
    if not all(exact.values()):
        raise ValueError(f"Physical occlusion redaction changed registered pixels {exact}")
    return {"private_hidden_changed_vertices":int(changed.sum()), "public_absent_changed_vertices":int(changed.sum()),
            "full_private_and_redacted_public_RGB_match_every_pixel":exact,
            "masked_approval_has_same_hidden_source_in_full_private":True}


def batch(generation):
    wall = perf_counter_ns()
    private = ROOT/generation
    private.mkdir()
    public = ROOT/("public" if generation == "generation_001" else "public_002")
    public.mkdir(exist_ok=False)
    freeze = private/"FREEZE.json"
    source = read(ROOT/"SOURCE.json")
    save(freeze, {"contract":CONTRACT, "provenance":pin(ROOT/"SOURCE.json"), "original":source["author_obj"],
                  "native_implementation":pin(HERE/"native_face.py"),"variant_plan":SLOTS, "registered_target":TARGET,
                  "registered_sample_offsets":SHARED_PIXELS,"visible_layer_neutral_name":"Layer",
                  "source_units_to_scene":.01,"scene_metres_are_model_space_not_physical_scan_calibration":True,
                  "common_display_exposure_ev":-3.2,"minimum_rms_rgb8_both_views":1.5,"minimum_changed_eye_pixels_both_views":100})
    roles = dict(SLOTS)
    normal = public/"reference/approved.blend"
    masked_reference = public/"comparison/approved.blend"
    files = {name:public/name/"current.blend" for name in roles}
    private_full = private/"full"/"before.blend"
    counter = private/"counterfactual"/"before.blend"
    specs = [("reference","normal",normal),("visible_reference","masked",masked_reference)]
    specs += [(name, "masked" if role=="occlusion" else role, files[name]) for name, role in SLOTS]
    specs += [("full","full_occluded",private_full),("counterfactual","hidden_counterfactual",counter)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        built = {name: task.result() for name, task in [(name,pool.submit(author,private,name,role,path))
                                                          for name,role,path in specs]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        reopened = {name: task.result() for name, task in [(name,pool.submit(run_native,private/f"reopen_{name}",
                                                          {"action":"inspect"},path)) for name,_,path in specs]}
    for name,_,_ in specs:
        if reopened[name]["reopened"] != built[name]["created"] or reopened[name]["pid"] == built[name]["pid"]:
            raise ValueError("The scene did not successfully reopen independently")
    truth = {}
    for id_, role in SLOTS:
        ref = "visible_reference" if role=="occlusion" else "reference"
        truth[id_] = cause_metrics(role, reopened[id_], reopened[ref])
    concealed = visibility(reopened[SLOTS[-1][0]], reopened["full"], reopened["counterfactual"])
    slots = []
    for name, role in SLOTS:
        ref = "visible_reference" if role=="occlusion" else "reference"
        approved = reopened[ref]
        cameras = {k:clean_camera(row) for k,row in approved["views"].items()}
        x,y = project(TARGET, cameras["front"])
        sight = [[x+dx,y+dy] for dx,dy in SHARED_PIXELS]
        per_view = {key: [[project(TARGET, c)[0]+dx, project(TARGET, c)[1]+dy] for dx,dy in SHARED_PIXELS]
                    for key,c in cameras.items()}
        item = {"id":name,"current_blend":pin(files[name]),"reference_blend":approved["reopened"],
                "current":pin(files[name]),"reference":approved["reopened"],"camera":cameras["front"],"views":cameras,
                "pixels":sight,"region":{"pixels":sight,"pixels_by_view":per_view},"subject_name":"Subject",
                "reference_subject_name":"Subject","guide":guide(files[name].parent/"guide.png",approved)}
        slots.append(item)
    private_truth = save(private/"TRUTH.json", {"status":"pass","contract":CONTRACT,"fixture_rules":pin(freeze),
               "results": [{"id":name,"cause":role,"native_and_render_facts":truth[name],"independent_reopen":pin(private/f"reopen_{name}/RESULT.json")}
                            for name,role in SLOTS],"hidden_native_counterfactual":concealed,
               "native_builds": [pin(private/f"build_{name}/RESULT.json") for name,_,_ in specs],
               "native_reopens": [pin(private/f"reopen_{name}/RESULT.json") for name,_,_ in specs],
               "end_to_end_wall_ns":perf_counter_ns()-wall,"model_submissions":0})
    manifest = {"status":"ready","contract":CONTRACT,"family_id":"face","slots":slots,
                "pair_orders":["BA","AB","BA","AB","BA"],"light_first_purpose":"appearance"}
    out = save(public/"PUBLIC.json",manifest)
    print(out, private_truth, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--generation",required=True)
    batch(cli.parse_args().generation)
