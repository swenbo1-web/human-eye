"""Scope the exact 018 native observation to the 019 owned files."""
from __future__ import annotations

from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from time import perf_counter_ns

import bpy

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "m6_plugin_eye_cause_018/observe/native.py"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019")


def file_hash(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def typed(value):
    if isinstance(value, (str, bool, int, float)) or value is None:
        return value
    if hasattr(value, "filepath") and isinstance(value, bpy.types.Image):
        packed = value.packed_file
        return [value.name, value.source, sha256(packed.data).hexdigest() if packed else value.filepath]
    if isinstance(value,set):
        return sorted(value)
    try:
        return [typed(item) for item in value]
    except TypeError:
        return None


def shader_tree(tree, active=()):
    if tree is None or tree in active:
        return None
    nodes = []
    for node in tree.nodes:
        props = {}
        for prop in node.bl_rna.properties:
            if prop.is_readonly or prop.identifier in {"name","label","location","width","height","select","parent"}:
                continue
            if prop.type in {"BOOLEAN","INT","FLOAT","ENUM","STRING"}:
                props[prop.identifier] = typed(getattr(node,prop.identifier))
        nodes.append([node.name,node.bl_idname,props,
                      [[socket.identifier,typed(getattr(socket,"default_value",None))] for socket in node.inputs],
                      typed(getattr(node,"image",None)),
                      shader_tree(getattr(node,"node_tree",None),(*active,tree))])
    return [nodes,[[link.from_node.name,link.from_socket.identifier,link.to_node.name,link.to_socket.identifier]
                   for link in tree.links]]


def snapshot_stamp(scene, state, signature):
    studio = []
    for data, matrix in state["lights"]:
        properties = {prop.identifier:typed(getattr(data,prop.identifier))
                      for prop in data.bl_rna.properties
                      if not prop.is_readonly and prop.type in {"BOOLEAN","INT","FLOAT","ENUM","STRING"}
                      and prop.identifier != "name"}
        studio.append([list(map(list,matrix)),properties,shader_tree(getattr(data,"node_tree",None))])
    world = state["world"]
    materials = []
    for _, _, baked in state["mesh_objects"]:
        materials.append([[mat.diffuse_color[:],shader_tree(mat.node_tree)] if mat else None for mat in baked.materials])
    display = scene.view_settings
    return {"geometry":signature(state),"frame":[scene.frame_current,scene.frame_subframe],
            "studio":studio,"world":None if world is None else [world.color[:],shader_tree(world.node_tree)],
            "materials":materials,"display":[display.view_transform,display.look,display.exposure,display.gamma]}


def run(job_path):
    if not Path(job_path).resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)):
        raise ValueError("private_observation_output_not_owned")
    spec = spec_from_file_location("eye019_legacy_native",SOURCE)
    old = module_from_spec(spec)
    spec.loader.exec_module(old)
    old.ROOT = ROOT
    create_snapshot = old.snapshot
    resolve_anchor = old.anchor_principal
    stamps, stamp_times = [],[]

    def explicit_reference_anchor(current, reference, subjects, camera, anchor, pixels):
        if not anchor:
            return resolve_anchor(current,reference,subjects,camera,anchor,pixels)
        # Registration supplies an approved first-visible skin witness. Ask the
        # existing exact validator to resolve it before using whole-object size.
        indexed=[]
        for state,subject in zip((current,reference),subjects,strict=True):
            indexed.append([(name,data,tree,None if name==subject else principal)
                            for name,data,tree,principal in state])
        return resolve_anchor(*indexed,subjects,camera,anchor,pixels)

    def snapshot(scene, subject):
        state = create_snapshot(scene,subject)
        started=perf_counter_ns()
        stamps.append(snapshot_stamp(scene,state,old.signature))
        stamp_times.append(perf_counter_ns()-started)
        return state

    old.snapshot = snapshot
    old.anchor_principal = explicit_reference_anchor
    job = json.loads(Path(job_path).read_bytes())
    original_scene = bpy.context.scene.session_uid
    old.run(job_path)
    finish=perf_counter_ns()
    source = [file_hash(job[key]) for key in ("input_blend","reference_blend")]
    stamp = [source,original_scene,job["registration"],stamps]
    key = sha256(json.dumps(stamp,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    old.write(Path(job_path).parent/"STATE_019.json",{"key":key,"native_capture_count":len(stamps),
              "state_stamp_snapshot_ns":stamp_times,"state_stamp_finalize_ns":perf_counter_ns()-finish})


if "REQUEST" in globals():
    run(REQUEST)
