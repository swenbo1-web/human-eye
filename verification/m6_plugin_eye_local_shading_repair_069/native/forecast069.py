"""Probe a private raw-corner layer with Blender's native dependency graph."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np


TARGET = 50570
OBJECT = "1cfcd4b7-70cc-4834-815e-7c9bd3f17deb"
SHAPE = "Human Eye · Local Lift"


def column(collection, prop, width, dtype):
    value = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(prop, value)
    return value.reshape((len(collection), width))


def raw(mesh):
    attr = mesh.attributes["custom_normal"]
    prop = next(key for key in ("value", "vector") if key in attr.data[0].bl_rna.properties)
    return attr, prop


def fields(mesh):
    mesh.calc_loop_triangles()
    attr, prop = raw(mesh)
    return {
        "xyz": column(mesh.vertices, "co", 3, np.float32),
        "loops": column(mesh.loops, "vertex_index", 1, np.int32),
        "triangles": column(mesh.loop_triangles, "vertices", 3, np.int32),
        "sharp": column(mesh.edges, "use_edge_sharp", 1, np.bool_),
        "normals": column(mesh.corner_normals, "vector", 3, np.float32),
        "encoded": column(attr.data, prop, 2, np.int32),
    }


def snap(obj):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    updated = obj.evaluated_get(depsgraph)
    mesh = updated.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
    try:
        return fields(mesh)
    finally:
        updated.to_mesh_clear()


def normalize(v):
    return v / np.linalg.norm(v, axis=1)[:, None]


def error(x, y):
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(x,y), axis=1), (x*y).sum(axis=1)))


def install(obj, donor):
    g = bpy.data.node_groups.new("Human Eye private pilot", "GeometryNodeTree")
    g.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    out = g.nodes.new("NodeGroupOutput")
    get = g.nodes.new("GeometryNodeObjectInfo")
    get.inputs["Object"].default_value = donor
    get.transform_space = "ORIGINAL"
    g.links.new(get.outputs["Geometry"], out.inputs["Geometry"])
    mod = obj.modifiers.new("Human Eye private pilot normal layer", "NODES")
    mod.node_group = g
    return mod


job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_bytes())
root = Path(job["output"])
root.mkdir(exist_ok=False)
obj = bpy.context.scene.objects[OBJECT]
key = obj.data.shape_keys.key_blocks[SHAPE]
initial = snap(obj)
key.value = 0
original = snap(obj)
key.value = 1
chosen = np.flatnonzero(np.isin(initial["loops"].ravel(), initial["triangles"][TARGET]))
mask = np.isin(np.arange(len(initial["loops"])), chosen)
known = np.load(job["prior_normal"])["normal"][chosen]
deps = bpy.context.evaluated_depsgraph_get()
bpy.context.view_layer.update()
encoding_mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(deps), preserve_all_data_layers=True,
                                               depsgraph=deps)
wanted = initial["normals"].copy()
wanted[chosen] = normalize(known)
encoding_mesh.normals_split_custom_set(wanted.tolist())
encoding = fields(encoding_mesh)["encoded"][chosen]
donor = bpy.data.objects.new("Human Eye private pilot donor", obj.data.copy())
attr, prop = raw(donor.data)
for loop, saved in zip(chosen, encoding, strict=True):
    setattr(attr.data[int(loop)], prop, tuple(int(x) for x in saved))
donor.data.update()
donor.hide_render = True
if not job.get("unlinked"):
    bpy.context.scene.collection.objects.link(donor)
    donor.hide_set(True)
drive = donor.data.shape_keys.key_blocks[SHAPE].driver_add("value").driver
drive.type = "AVERAGE"
variable = drive.variables.new()
variable.type = "SINGLE_PROP"
target = variable.targets[0]
target.id_type = "KEY"
target.id = obj.data.shape_keys
target.data_path = key.path_from_id("value")
mod = install(obj, donor)
changes = []
for use_key, flag, expected in [(1, True, initial), (1, False, initial), (0, True, original),
                                (0, False, original), (1, True, initial)]:
    key.value = use_key
    mod.show_viewport = flag
    mod.show_render = flag
    current = snap(obj)
    changed = np.any(current["normals"] != expected["normals"], axis=1)
    same_xyz = np.array_equal(expected["xyz"], current["xyz"])
    changes.append({"geometry_key": use_key, "shading_enabled": flag,
                    "same_xyz": same_xyz, "same_topology": np.array_equal(expected["triangles"], current["triangles"]),
                    "raw_outside": int((current["encoded"][~mask] != expected["encoded"][~mask]).any(axis=1).sum()),
                    "evaluated_outside": int(changed[~mask].sum()), "evaluated_inside":int(changed[mask].sum()),
                    "before_degrees":error(expected["normals"][mask], known).tolist(),
                    "after_degrees":error(current["normals"][mask], known).tolist()})
receipt = {"checks": changes, "selected": chosen.tolist(), "flagged_edges": int(initial["sharp"].sum())}
(root / "FORECAST.json").write_text(json.dumps(receipt, indent=2), encoding="utf8")
bpy.data.meshes.remove(encoding_mesh)
assert all(row["same_xyz"] and row["same_topology"] and not row["raw_outside"] and not row["evaluated_outside"]
           for row in changes)
bpy.ops.wm.save_as_mainfile(filepath=str(root / "pilot.blend"))
