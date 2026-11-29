"""Use real App Server requests for the 016 native edit and read-only observation preflight."""
from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
import json
import traceback

import numpy as np
from PIL import Image

from audit_capture import capture
from runtime016 import (BASE, CONTRACT, HERE, NATIVE, OBSERVE, OBSERVATION_TOOL, PUBLIC, RELAY, OBSERVER, RUNTIME,
                        actual_native, blocks, check, configure, core, ctl, invoke, isolated_blender,
                        launcher_receipts, need, now, open_app, pin, prepare_cell, prepare_gui, public, read, save)


TARGET = (-.475, 1.435, 1.497)
LOOK = {"mode": "viewport", "shading": "solid", "max_size": 768}
SETUP_CODE = """
import bpy,json,os
from mathutils import Vector
object_, = [o for o in bpy.context.view_layer.objects if o.type=='MESH' and len(o.data.vertices)==28318 and o.visible_get()]
mesh=object_.data
target=Vector((-.475,1.435,1.497))
vertex=min(mesh.vertices,key=lambda v:(object_.matrix_world @ v.co-target).length_squared)
loops=[loop.index for loop in mesh.loops if loop.vertex_index==vertex.index]
assert mesh.has_custom_normals and loops
state={'object':object_.name,'index':vertex.index,'co':vertex.co.copy(),'normals':[x.vector.copy() for x in mesh.corner_normals],'loop':loops[0]}
bpy.app.driver_namespace['M6_PREFLIGHT_016']=state
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        region=area.spaces.active.region_3d
        region.view_location=Vector((-.490,1.421,1.505))
        region.view_rotation=Vector((1,0,0)).to_track_quat('Z','Y')
        region.view_distance=.114
        region.view_perspective='ORTHO'
print('KNOWN='+json.dumps({'pid':os.getpid(),'name':object_.name,'index':vertex.index,'loop':loops[0],
    'co':list(vertex.co),'corner':list(mesh.corner_normals[loops[0]].vector),'has_custom_normals':mesh.has_custom_normals}))
"""
EDIT_CODE = """
import bpy,json
from mathutils import Vector
s=bpy.app.driver_namespace['M6_PREFLIGHT_016']
object_=bpy.data.objects[s['object']]
mesh=object_.data
vertex=mesh.vertices[s['index']]
vertex.co=s['co']+object_.matrix_world.to_3x3().inverted() @ Vector((.0025,0,0))
mesh.update()
normals=[vector.copy() for vector in s['normals']]
n=normals[s['loop']]
unit=min((Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1))),key=lambda axis:abs(axis.dot(n)))
turn=unit-n*unit.dot(n)
normals[s['loop']]=(n+.17*turn.normalized()).normalized()
mesh.normals_split_custom_set(normals)
mesh.update()
bpy.context.view_layer.update()
print('KNOWN='+json.dumps({'index':s['index'],'loop':s['loop'],'co':list(vertex.co),
    'corner':list(mesh.corner_normals[s['loop']].vector),'has_custom_normals':mesh.has_custom_normals}))
"""
SAVE_CODE = """
import json,os,bpy
from pathlib import Path
desk=Path(bpy.data.filepath).resolve().parent
result=desk/'result.blend'
assert not result.exists()
out=bpy.ops.wm.save_as_mainfile(filepath=str(result),copy=True,check_existing=False)
print('KNOWN='+json.dumps({'saved':str(result),'finished':sorted(out),'pid':os.getpid()}))
"""
RESTORE_CODE = """
import bpy,json
from mathutils import Vector
s=bpy.app.driver_namespace.pop('M6_PREFLIGHT_016')
mesh=bpy.data.objects[s['object']].data
vertex=mesh.vertices[s['index']]
vertex.co=s['co']
mesh.update()
mesh.normals_split_custom_set(s['normals'])
mesh.update()
bpy.context.view_layer.update()
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        region=area.spaces.active.region_3d
        region.view_rotation=Vector((1,.43,.07)).to_track_quat('Z','Y')
print('KNOWN='+json.dumps({'index':s['index'],'loop':s['loop'],'co':list(vertex.co),
    'corner':list(mesh.corner_normals[s['loop']].vector),'has_custom_normals':mesh.has_custom_normals}))
"""


def json_line(answer, prefix=None):
    names, images = blocks(answer)
    need(names and not images, "Expected actual text-only response")
    result = "\n".join(names)
    if prefix is not None:
        marker = prefix + "="
        line, = [item.partition(marker)[2] for item in result.splitlines() if marker in item]
        return json.loads(line)
    return json.loads(result)


def screenshot(path, answer):
    _, images = blocks(answer)
    need(len(images) == 1 and images[0], "Ordinary look did not return an actual image")
    with Image.open(BytesIO(images[0])) as image:
        pixels = np.asarray(image.convert("RGB"))
    need(min(pixels.shape[:2]) >= 100 and float(pixels.std()) >= 4, "Ordinary actual image is blank or tiny")
    with path.open("xb") as f:
        f.write(images[0])
    return pin(path)


def actual_observation(folder, label, answer):
    texts, images = blocks(answer)
    need(texts and len(images) == 1, "Actual observer requires one packet with a composite")
    body = json.loads(texts[0])
    pic = screenshot(folder / (label + ".png"), answer)
    need(body.get("status") == "observed" and body.get("live_version_sha256"),
         "Observation reply did not bind to the live version")
    return {"image": pic, "body": body}


def native_snapshot(owner, folder, label):
    result = capture(owner.host, owner.port, owner.pid, folder / "audit" / label, phase=label)
    need(result["status"] == "captured", "Owned native audit did not obtain complete arrays")
    return pin(folder / "audit" / label / "RESULT.json")


def same_source(before, after):
    one, two = (read(check(pin)) for pin in (before, after))
    a, b = (read(check(entry["scene_facts"])) for entry in (one, two))
    need(a["view"] == b["view"] and a["objects"] == b["objects"] and a["filepath"] == b["filepath"],
         "Original view and current source state changed during observation")
    with np.load(check(one["geometry"]), allow_pickle=False) as a1, np.load(check(two["geometry"]), allow_pickle=False) as a2:
        need(a1.files == a2.files and all(np.array_equal(a1[key], a2[key]) for key in a1.files),
             "Read-only observer changed native source arrays")


def sequence(app, opened, owner, folder, arm, actions):
    def call(tool, args, server=NATIVE):
        return invoke(app, opened, server, tool, args, actions)

    status = json_line(call("get_addon_status", {}))
    need(status.get("telemetry_consent") is not True, "Private upstream telemetry is enabled")
    inventory, _ = blocks(call("get_scene_info", {"limit": 20}))
    need(inventory and not any(text.lstrip().startswith("Error:") for text in inventory), "Native scene inventory unusable")
    before = json_line(call("execute_blender_code", {"code": SETUP_CODE}), "KNOWN")
    need(before["pid"] == owner.pid, "Real native Python ran in the wrong Blender")
    first = screenshot(folder / "ordinary_before.png", call("look", LOOK))
    observing = {}
    if arm == "B":
        start = native_snapshot(owner, folder, "before_observer")
        observation = actual_observation(folder, "local_default", call(OBSERVATION_TOOL, {}, OBSERVE))
        finish = native_snapshot(owner, folder, "after_observer")
        same_source(start, finish)
        observing["default"] = {**observation, "before": start, "after": finish}

    edited = json_line(call("execute_blender_code", {"code": EDIT_CODE}), "KNOWN")
    need(edited["index"] == before["index"] and edited["loop"] == before["loop"] and edited["has_custom_normals"]
         and np.linalg.norm(np.subtract(edited["co"], before["co"])) > 0
         and np.linalg.norm(np.subtract(edited["corner"], before["corner"])) > .015,
         "Actual Blender edit did not change both position and the witnessed custom corner normal")
    second = screenshot(folder / "ordinary_after.png", call("look", LOOK))
    need(first["sha256"] != second["sha256"], "Native look returned the same archived frame after editing")
    if arm == "B":
        start = native_snapshot(owner, folder, "before_compare")
        observation = actual_observation(folder, "local_compare",
                                         call(OBSERVATION_TOOL, {"mode": "compare_geometry"}, OBSERVE))
        finish = native_snapshot(owner, folder, "after_compare")
        same_source(start, finish)
        need(observation["body"]["live_version_sha256"] != observing["default"]["body"]["live_version_sha256"],
             "Observed old geometry after native edit")
        observing["compare_geometry"] = {**observation, "before": start, "after": finish}

    stored = json_line(call("execute_blender_code", {"code": SAVE_CODE}), "KNOWN")
    saved = pin(owner.workspace / "result.blend")
    need(stored["saved"] == saved["path"] and stored["finished"] == ["FINISHED"] and stored["pid"] == owner.pid,
         "Normal native save was not committed in this owned folder")
    restored = json_line(call("execute_blender_code", {"code": RESTORE_CODE}), "KNOWN")
    need(restored["co"] == before["co"] and np.linalg.norm(np.subtract(restored["corner"], before["corner"])) <= .005,
         "Actual manual rollback did not restore the tested coordinate and normal")
    angled = screenshot(folder / "ordinary_restored_angled.png", call("look", LOOK))
    need(angled["sha256"] != first["sha256"], "Native look after changing viewport orientation was stale")
    return {"native_status": status, "initial_value": before, "edited_value": edited, "saved": saved,
            "restored_value": restored, "screenshots": [first, second, angled], "observe": observing}


def once(folder, fixture, gui, support, arm):
    folder.mkdir(parents=True, exist_ok=False)
    owner = app = None
    actions = []
    result = {"status": "fail", "arm": arm, "started_ns": now()}
    try:
        work, owner, guide = prepare_cell(folder, fixture, gui, support)
        result["native_ready_ns"] = now()
        result["owned_blender_pid"] = owner.pid
        result["guard"] = isolated_blender(owner)
        result["initial_native"] = native_snapshot(owner, folder, "initial")
        binding = configure(folder, work, owner, arm)
        app = ctl.r1.App(folder, work.resolve(), binding)
        opened = result["opened"] = open_app(app, binding, guide.resolve())
        result["status_gate"] = sequence(app, opened, owner, folder, arm, actions)
        result["status"] = "pass"
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if app:
            try:
                closed = result["app_close"] = app.close()
                need(not closed["forced"] and not closed["pids"] and closed["exit_code"] == 0 and closed["readers_joined"],
                     "App Job or reader did not close")
                result["connectors"] = launcher_receipts(folder, closed, owner.identity_tools)
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner:
            try:
                close = result["gui_close"] = owner.close()
                need(close["process_reaped"] and not close["released_port"]["any_listener"]
                     and close["source_unchanged"] and close["owned_copy_unchanged"], "Private owner state not recovered")
                tmp = owner.workspace / "temp/quit.blend"
                result["ordinary_private_quit_cache"] = pin(tmp) if tmp.is_file() else None
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        elif (folder / "native").exists():
            outcome = core.recovered_gui_startup(folder / "native", gui, support)
            result["known_reaped_startup_failure" if outcome else "gui_cleanup_failure"] = outcome or "Missing startup teardown"
        result["calls"] = actions
        result["model_submissions"] = len(ctl.prior.observed_transmit(folder))
        need(result["model_submissions"] == 0, "Native preflight attempted a model turn")
        result["ended_ns"] = now()
        save(folder / "RESULT.json", result)
        print(arm, result["status"], result.get("error", ""), result.get("app_cleanup_failure", ""), flush=True)
    return result


def main(as_run, arms):
    need(as_run.startswith("preflight_") and as_run[10:].isdigit(), "Fresh preflight name required")
    folder = RUNTIME / as_run
    folder.mkdir(parents=True, exist_ok=False)
    began = now()
    fixture = public()
    gui, support = prepare_gui(fixture)
    src = [pin(p) for p in (Path(__file__), HERE / "runtime016.py", RELAY, OBSERVER, HERE / "native016.py",
                           HERE / "render_common.py", HERE / "audit_capture.py", HERE / "audit_native_snapshot.py")]
    outcomes, catalogs = {}, {}
    for arm in arms:
        result = once(folder / arm, fixture, gui, support, arm)
        outcomes[arm] = pin(folder / arm / "RESULT.json")
        if "opened" in result:
            catalogs[arm] = result["opened"]["catalog"]
        if result.get("gui_cleanup_failure") or result.get("app_cleanup_failure"):
            break
    ready = set(outcomes) == set("AB") and all(read(check(row))["status"] == "pass" for row in outcomes.values())
    shape = ready and read(check(catalogs["A"]))[NATIVE] == read(check(catalogs["B"]))[NATIVE]
    data = {"status": "pass" if ready and shape else "fail", "contract": CONTRACT, "fixture": pin(PUBLIC),
            "arms": outcomes, "catalogs": catalogs, "native_catalogs_equal": shape, "native": actual_native(),
            "model_submissions": 0, "source_files": src, "gui_support": support, "wall_ns": now() - began}
    save(folder / "RESULT.json", data)
    print(data["status"], pin(folder / "RESULT.json"), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", required=True)
    parser.add_argument("--arms", choices=("A", "AB"), default="AB")
    args = parser.parse_args()
    main(args.generation, args.arms)
