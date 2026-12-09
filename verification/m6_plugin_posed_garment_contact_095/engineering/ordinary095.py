"""Exercise the ordinary immutable product against an owned posed garment scene."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from math import floor
from pathlib import Path
from struct import unpack
import sys
from time import perf_counter_ns
import traceback


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095")
VERIFY = Path(__file__).resolve().parents[2]
A = "5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
PRODUCT_A = ROOT / "product_A/PRODUCT.json"
PUBLIC = ROOT / "fixture/release_001/BASE.json"
OBSERVE = "human_eye_scene_observe"
REFINE = "human_eye_local_refine"

sys.path[:0] = [str(VERIFY / "m6_plugin_skin_appearance_layer_094/engineering"),
                str(VERIFY / "m6_plugin_same_side_transition_dose_093/engineering")]
import baseline094 as prior
from stage093 import export

host = prior.host
ensure, pin, put, read = prior.ensure, prior.pin, prior.put, prior.read


CAPTURE = '''
import bpy
from hashlib import sha256
import json
import numpy as np
scene = bpy.context.scene
obj = scene.objects.get(SUBJECT)
assert obj is not None and obj.type == 'MESH'
rig = scene.objects.get(RIG) if RIG else None
graph = bpy.context.evaluated_depsgraph_get()
mesh = obj.data
ev = obj.evaluated_get(graph)

def col(rows, field, count, dtype):
    data = np.empty(len(rows)*count, dtype=dtype)
    rows.foreach_get(field, data)
    return sha256(data.tobytes()).hexdigest()

def matrix(obj):
    return [list(row) for row in obj]

def mesh_stamp(data):
    data.calc_loop_triangles()
    return {'vertices':len(data.vertices), 'polygons':len(data.polygons),
            'points':col(data.vertices,'co',3,np.float32),
            'triangles':col(data.loop_triangles,'vertices',3,np.int32),
            'triangle_source':col(data.loop_triangles,'polygon_index',1,np.int32),
            'material':col(data.polygons,'material_index',1,np.int32)}

def action_stamp(anim):
    if anim is None:
        return None
    action = anim.action
    if action is None:
        return {'action':None, 'nla_tracks':[track.name for track in anim.nla_tracks]}
    rows = []
    for layer in action.layers:
        strips = []
        for strip in layer.strips:
            bags = []
            for bag in getattr(strip, 'channelbags', ()):
                curves = []
                for curve in bag.fcurves:
                    points=curve.keyframe_points
                    curves.append((curve.data_path, curve.array_index, curve.mute, curve.extrapolation,
                                   [(list(k.co), list(k.handle_left), list(k.handle_right), k.interpolation, k.easing)
                                    for k in points]))
                bags.append((bag.slot_handle, curves))
            strips.append((strip.type,bags))
        rows.append((layer.name, strips))
    body={'action':action.name, 'slots':[(slot.identifier,slot.handle) for slot in action.slots],
          'bound_slot':anim.action_slot.handle if anim.action_slot else None, 'layers':rows,
          'nla_tracks':[(track.name, [(s.name,s.action.name if s.action else None,s.frame_start,s.frame_end)
                                     for s in track.strips]) for track in anim.nla_tracks]}
    return {'action':action.name, 'digest':sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()}

keys = mesh.shape_keys
key_stamp = None if keys is None else {'name':keys.name,
    'names':[(k.name,k.value,k.mute,k.relative_key.name,k.slider_min,k.slider_max,col(k.data,'co',3,np.float32))
             for k in keys.key_blocks],
    'animation':action_stamp(keys.animation_data)}
bone_stamp = None if rig is None else {'rig':rig.name, 'world':matrix(rig.matrix_world),
    'pose':sha256(json.dumps([(b.name,matrix(b.matrix),matrix(b.matrix_basis)) for b in rig.pose.bones],
                             sort_keys=True).encode()).hexdigest(),
    'animation':action_stamp(rig.animation_data)}
out={'frame':[scene.frame_current,scene.frame_subframe], 'fps':scene.render.fps/scene.render.fps_base,
     'bounds':[scene.frame_start,scene.frame_end], 'unit':scene.unit_settings.scale_length, 'scene':scene.name,
     'mesh_name':mesh.name, 'subject':obj.name, 'matrix':matrix(obj.matrix_world),
     'base':mesh_stamp(mesh), 'evaluated':mesh_stamp(ev.data), 'keys':key_stamp, 'rig':bone_stamp,
     'objects':[(o.name,o.type,o.hide_render,o.hide_get(),matrix(o.matrix_world))
                 for o in sorted(scene.objects,key=lambda item:item.name)],
     'file':bpy.data.filepath}
print(json.dumps(out,allow_nan=False,separators=(',',':')))
'''


def qa(owner, folder, tag, script):
    console = host.base.gui_qa(owner, tag, script, folder)
    return json.loads(console.strip().splitlines()[-1])


def capture(owner, folder, tag, case):
    script = f"SUBJECT = {case['object_name']!r}\nRIG = {case.get('rig_name')!r}\n" + CAPTURE
    return qa(owner, folder, tag, script)


def frame(owner, folder, tag, value):
    integer = floor(value)
    return qa(owner, folder, tag, f"import bpy,json\ns=bpy.context.scene\ns.frame_set({integer}, subframe={value-integer!r})\n"
              "bpy.context.view_layer.update()\nprint(json.dumps([s.frame_current,s.frame_subframe]))\n")


def config(leaf, owner, product, case, candidate=None):
    output = leaf / "delivery"
    output.mkdir()
    settings = {
        "schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
        "project_root": product["path"], "state_file": str(leaf / "STATE.json"),
        "audit_file": str(leaf / "AUDIT.jsonl"), "quad_size": 128, "max_sessions": 4,
        "request_budget_s": 110.0, "expected_identity": {"source_sha256": product["product"]["identity"]["source_sha256"]},
        "blender": {"host": owner.host, "port": owner.port, "timeout_s": 105.0},
    }
    if candidate is not None:
        settings["local_refine"] = {
            "workspace": str(ROOT), "input_blend": str(owner.workspace / "input.blend"),
            "input_sha256": case["blend"]["sha256"], "output_root": str(output),
            "session_id": host.SESSION, "registration": {}, "posed_garment_contact": candidate,
        }
    return put(leaf / "ARMED.json", settings)


def call(client, folder, label, tool, args):
    request = {"session_id": host.SESSION, **args}
    started = perf_counter_ns()
    reply = client.rpc("tools/call", {"name": tool, "arguments": request})
    ended = perf_counter_ns()
    body = reply.get("structuredContent")
    if body is None:
        body = json.loads(next(item["text"] for item in reply["content"] if item["type"] == "text"))
    images = []
    for index, item in enumerate(reply["content"]):
        if item["type"] != "image":
            continue
        raw = b64decode(item["data"], validate=True)
        ensure(item["mimeType"] == "image/png" and raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24,
               "Ordinary media bytes are not PNG")
        suffix = f"{label.lower()}_{index:02}.png"
        path = folder / "delivery" / suffix
        with path.open("xb") as stream:
            stream.write(raw)
        images.append({**pin(path), "size": list(unpack(">II", raw[16:24])), "content_index": index})
    record = {"tool": tool, "request": request, "wall_ns": ended - started, "is_error": reply.get("isError", False),
              "value": body, "images": images, "rpc_id": client.sequence}
    put(folder / f"{label}.json", record)
    return record


def run(generation, slug, package_file, case, drive, *, candidate=None, commit=A):
    asset = case["blend"]
    host.checked(asset)
    package = read(package_file)
    ensure(package["product"]["commit"] == commit, "Expected isolated implementation commit differs")
    host.ROOT, host.SESSION = ROOT, f"posed-095-{generation}-{slug}"
    host.set_source(Path(package["path"]))
    ensure(host.older.verify_product(commit) == package["product"], "Runtime files differ from pinned product")
    leaf = ROOT / "engineering" / generation / slug
    leaf.mkdir(parents=True, exist_ok=False)
    started = perf_counter_ns()
    initial = {"case": slug, "asset": asset, "status": "opening", "product": pin(package_file)}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {asset["sha256"]: slug}
        support = launcher.prepare()
        owner = launcher.Owned(leaf / "native", asset, support,
                               {"cycle_id": ROOT.name, "status": "available", "token": generation})
        qa(owner, leaf, "ADMISSION", "import bpy,json\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
           "print(json.dumps({'file':bpy.data.filepath,'scene':bpy.context.scene.name}))\n")
        initial["host_ready_ns"] = perf_counter_ns() - started
        initial["configuration"] = config(leaf, owner, package, case, candidate)
        with host.r1.client(leaf / "production", Path(initial["configuration"]["path"]), package["product"]["identity"]) as rpc:
            tools = rpc.rpc("tools/list", {})["tools"]
            initial["catalogue"] = put(leaf / "TOOLS.json", tools)
            initial["visible_tools"] = [t["name"] for t in tools]
            initial["client_ready_ns"] = perf_counter_ns() - started
            drive(leaf, owner, rpc, case, initial, tools)
    except Exception:
        initial.update(status="driver_failure", exception=traceback.format_exc())
    finally:
        if owner is not None:
            initial["owned_close"] = host.r1.closed_owner(owner)
        initial["asset_unchanged"] = pin(asset["path"]) == asset
        initial["wall_ns"] = perf_counter_ns() - started
        put(leaf / "RESULT.json", initial)
    print(slug, initial["status"], round(initial["wall_ns"] / 1e9, 3), flush=True)
    return initial


def stock(leaf, owner, client, case, result, tools):
    regpin = case["registration_explanation"]
    host.checked(regpin)
    reg = read(Path(regpin["path"]))
    names = {"name": case["object_name"]}
    rows = [entry["triangle"] for entry in reg["parts"]["sleeve"]]
    arms = {entry["triangle"] for entry in reg["parts"]["arm"]}
    initial = capture(owner, leaf, "BEFORE_BASELINE", case)
    observations = {}
    try:
        for i, requested in enumerate(case["samples"], 1):
            label = f"A_POSE_{i:02}"
            native_frame = frame(owner, leaf, label + "_FRAME", requested)
            posed = capture(owner, leaf, label + "_BEFORE", case)
            ensure(sum(native_frame) == requested and native_frame == posed["frame"], "Incorrect live pose")
            request = {"mode": "source_region",
                       "region": {"object": names, "source_triangle_indices": rows},
                       "reference": names, "requested_facts": ["surface_proximity"]}
            readout = call(client, leaf, label + "_LOCAL", OBSERVE,
                           {"response_detail": "brief", "include_image": False, "query": request})
            body = readout["value"]
            # Test the same-object geometry entry by requesting both registered parts
            # as anonymous named candidates, preserving A's actual admission result.
            comparison = call(client, leaf, label + "_PAIR", OBSERVE,
                              {"response_detail": "brief", "include_image": False,
                               "query": {"mode": "task", "objects": [names, names],
                                         "requested_facts": ["surface_proximity", "closed_solid_relation"]}})
            post = capture(owner, leaf, label + "_AFTER", case)
            ensure(posed == post, "A read changed the active native scene")
            observations[str(requested)] = {
                "actual_frame": native_frame, "scope_sleeve_rows": len(rows), "scope_arm_rows": len(arms),
                "stock_source_region": pin(leaf / (label + "_LOCAL.json")),
                "stock_two_object": pin(leaf / (label + "_PAIR.json")),
                "result_kind": body.get("result_kind"), "source_region_status": body.get("status"),
                "motion_digest": posed["evaluated"]["points"], "native_after_equals_before": True,
                "binding": body.get("binding"), "witness": body.get("task_result", {}).get("facts", {}),
                "pair_tool_error": comparison["is_error"],
            }
            if i in (1, (len(case["samples"]) + 1) // 2, len(case["samples"])):
                image = call(client, leaf, label + "_CURRENT_VIEW", OBSERVE,
                             {"include_image": True, "response_detail": "brief", "query": {"mode": "directory"}})
                observations[str(requested)]["ordinary_current_visual"] = {
                    "result": pin(leaf / (label + "_CURRENT_VIEW.json")), "images": image["images"],
                    "is_error": image["is_error"]}
    finally:
        frame(owner, leaf, "RESTORE_INITIAL_POSE", sum(initial["frame"]))
    restored = capture(owner, leaf, "AFTER_BASELINE", case)
    ensure(initial == restored and not list((leaf / "delivery").glob("*.blend")), "Baseline changed source or initial pose")
    result.update(status="stock_evaluated", restored_native_state=True, source_region_count=len(rows),
                  scope_other_side_not_expressible_as_distinct_part=True, samples=observations)


def stock_visual(leaf, owner, client, case, result, tools):
    initial = capture(owner, leaf, "BEFORE_VISUAL_SUPPLEMENT", case)
    count = len(case["samples"])
    sample = case["samples"][count // 2]
    try:
        frame(owner, leaf, "ACTIVE_REGISTERED_MIDFRAME", sample)
        exact = capture(owner, leaf, "ACTIVE_STATE_BEFORE", case)
        reference = case["registration_explanation"]
        host.checked(reference)
        members = [row["triangle"] for row in read(Path(reference["path"]))["parts"]["sleeve"]]
        name = {"name": case["object_name"]}
        same_source = call(client, leaf, "A_CURRENT_SOURCE_REGION_PICTURES", OBSERVE, {
            "response_detail": "brief", "include_image": True, "query": {"mode": "source_region",
                "region": {"object": name, "source_triangle_indices": members},
                "reference": name, "requested_facts": ["surface_proximity"]}})
        if not same_source["images"]:
            call(client, leaf, "A_CURRENT_OVERVIEW_PICTURES", OBSERVE,
                 {"include_image": True, "response_detail": "brief", "query": {"mode": "overview"}})
        ensure(exact == capture(owner, leaf, "ACTIVE_STATE_AFTER", case), "A image changed native state")
    finally:
        frame(owner, leaf, "RESTORE_VISUAL_POSE", sum(initial["frame"]))
    ensure(initial == capture(owner, leaf, "AFTER_VISUAL_SUPPLEMENT", case), "A image path changed initial state")
    result.update(status="stock_visual_supplement", restored_native_state=True, actual_sample=sample)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("cases", metavar="case", nargs="+")
    cli.add_argument("--public", type=Path, default=PUBLIC)
    cli.add_argument("--visual-supplement", action="store_true")
    args = cli.parse_args()
    actual = read(args.public)["cases"]
    export(A, PRODUCT_A)
    drive = stock_visual if args.visual_supplement else stock
    evidence = [run(args.generation, slug, PRODUCT_A, actual[slug], drive) for slug in args.cases]
    return all(row["status"] != "driver_failure" for row in evidence)


if __name__ == "__main__":
    raise SystemExit(int(not main()))
