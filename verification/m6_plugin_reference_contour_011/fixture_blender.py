"""Build parent-authorized isolated scenes; all state selectors live in the private plan."""

from __future__ import annotations

import json
from math import cos, pi, sin
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_native import camera_facts, capture_native, native_arrays, write_json
from fixture_render import configure_front, render_front


def set_mesh_coordinates(obj, rows):
    obj.data.vertices.foreach_set("co", np.ascontiguousarray(rows, dtype=np.float32).reshape(-1))
    obj.data.update()
    bpy.context.view_layer.update()


def pulse(x):
    return np.maximum(1-x*x, 0.)**2


def deform(body, spec):
    original = native_arrays(body)
    source = original["world"]
    z_offset = (source[:, 2]-spec["z"]) / spec["half_z"]
    # Follow the sloping outer sleeve edge across the height of the window.
    transverse = spec["side"] * source[:, 1]
    center = spec["y"] + spec["slope"] * (source[:, 2]-spec["z"])
    away = (transverse-center) / spec["half_y"]
    displacement = spec["amplitude"] * pulse(away) * pulse(z_offset)
    support = displacement > 0.
    inverse = body.matrix_world.inverted()
    local = original["local"].copy()
    for i in np.flatnonzero(support):
        p = Vector(source[i])
        p.y += spec["side"] * displacement[i]
        local[i] = inverse @ p
    permitted = (np.abs(z_offset) <= 1.13) & (np.abs(away) <= 1.3)
    return local, support, permitted


def material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeEmission")
    node.inputs["Color"].default_value = (*rgb, 1)
    node.inputs["Strength"].default_value = .34
    out = mat.node_tree.nodes.get("Material Output")
    mat.node_tree.links.new(node.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_clutter():
    out = []
    colors = ((.26,.39,.54), (.73,.4,.26), (.52,.54,.33), (.38,.31,.47))
    for row in range(12):
        for col in range(3):
            kind = (row+col) % 4
            y = (-1 if col==0 else 1) * ([.308,.267,.335][col] + .008*sin(row))
            z = .073+.076*row + [0.,.01,-.018][col]
            x = -.65-.08*col
            radius = [.014,.016,.02][kind % 3]
            if kind == 0:
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=radius, location=(x,y,z))
            elif kind == 1:
                bpy.ops.mesh.primitive_cube_add(size=radius*1.5, location=(x,y,z))
            elif kind == 2:
                bpy.ops.mesh.primitive_cone_add(vertices=13, radius1=radius*1.2, depth=radius*2.15,
                                                location=(x,y,z))
            else:
                bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=radius*.24,
                                                 major_segments=16, minor_segments=8, location=(x,y,z))
            obj = bpy.context.object
            obj.name = f"Object {len(out)+1:02d}"
            obj.rotation_euler = (.22*row, .23*col, .19*row)
            obj.data.materials.append(material("Matte", colors[kind]))
            out.append(obj)
    return out


def add_occluder(spec):
    y = spec["side"] * (spec["y"] + .004)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(.51, y, spec["z"]))
    obj = bpy.context.object
    obj.name = "Screen"
    obj.scale = (.03, .156, .144)
    obj.data.materials.append(material("Panel", (.18, .21, .23)))
    return obj


def build(plan_path):
    plan = json.loads(plan_path.read_bytes())
    public = Path(plan["publication"])
    hidden = plan_path.parent
    scene = bpy.context.scene
    choices = [o for o in scene.objects if o.type=="MESH" and not o.hide_get() and not o.hide_render]
    body, = choices
    # Freeze both reference and fixture cameras on the untouched original shape.
    original = native_arrays(body)
    spec = plan["deformation"]
    configure_front(scene, plan["camera"])
    capture_native(hidden/"original", body.name)
    bpy.context.preferences.filepaths.save_version = 0
    baked, support, permitted = deform(body, spec)
    if not (24 < support.sum() < 900 and np.all(permitted[support])):
        raise ValueError("Frozen deformation fails native size and support")
    with (hidden/"domain.npz").open("xb") as stream:
        np.savez_compressed(stream, changed=support, permitted=permitted)
    clutter = add_clutter()
    occluder = add_occluder(spec)
    for row in plan["slots"]:
        # Genuinely remove absent decoys from scene inventory for regular/simple slots.
        for obj in (*clutter, occluder):
            should_link = (row["occlusion"] if obj == occluder else row["clutter"])
            linked = obj.name in scene.objects
            if should_link and not linked:
                scene.collection.objects.link(obj)
            elif linked and not should_link:
                for collection in tuple(obj.users_collection):
                    collection.objects.unlink(obj)
            if should_link:
                obj.hide_render = False
                obj.hide_set(False)
        set_mesh_coordinates(body, baked if row["changed"] else original["local"])
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active = body
        scene.render.filepath = "//preview.png"
        slot_dir = public / row["slot"]
        slot_dir.mkdir(exist_ok=False)
        out = slot_dir/"current.blend"
        if out.exists():
            raise FileExistsError(out)
        bpy.ops.wm.save_as_mainfile(filepath=str(out), relative_remap=False)
    write_json(hidden/"BUILD.json", dict(status="pass", source_name=body.name,
        native_geometry_captured=True, public_camera=camera_facts(scene),
        created=[r["slot"] for r in plan["slots"]]))


def reopen(spec_path, output):
    spec = json.loads(spec_path.read_bytes())
    output.mkdir(exist_ok=False)
    capture_native(output/"native", spec["body"])
    render_front(output/"front.png")
    if spec.get("repeat_reference"):
        render_front(output/"repeat.png")


def verify_occlusion(spec_path, output):
    scene = bpy.context.scene
    camera = scene.camera
    dg = bpy.context.evaluated_depsgraph_get()
    facts = camera_facts(scene)
    w,h = facts["resolution"]
    projected_inverse = camera.calc_matrix_camera(dg,x=w,y=h) @ camera.matrix_world.inverted()
    projected_inverse = projected_inverse.inverted()
    points = json.loads(spec_path.read_bytes())["points"]
    hits = []
    expected_screen = scene.objects["Screen"]
    direction = camera.matrix_world.to_3x3() @ Vector((0,0,-1))
    for x,y in points:
        clip = Vector((2*(x+.5)/w-1, 1-2*(y+.5)/h, -1, 1))
        start = projected_inverse @ clip
        ok, xyz, _, polygon, item, _ = scene.ray_cast(dg, start.xyz/start.w, direction)
        hits.append(dict(pixel=[x,y], first_hit=bool(ok and item==expected_screen),
                         xyz_world=list(xyz) if ok else None, source_polygon=int(polygon) if ok else None))
    write_json(output,dict(points=len(points), all_points_occluded=all(h["first_hit"] for h in hits), rays=hits))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    if args[0] == "build":
        build(Path(args[1]))
    elif args[0] == "reopen":
        reopen(Path(args[1]), Path(args[2]))
    elif args[0] == "verify_occlusion":
        verify_occlusion(Path(args[1]), Path(args[2]))
    else:
        raise ValueError(args[0])
