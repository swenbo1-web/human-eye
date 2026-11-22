"""Private Blender extraction, native validation and render operations for the isolated case."""
import argparse
import json
from pathlib import Path
import sys
import time

import bpy
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "m6_local_reference_016")]
import blender_common as core
import blender_edit

import numpy as np

core.HERE = HERE


def metadata(target):
    mesh = target.data
    attributes = []
    arrays = {}
    for attr in mesh.attributes:
        if attr.name not in ("custom_normal", ".custom_normal", "sharp_face", "sharp_edge"):
            continue
        collection = attr.data
        field = collection[0].bl_rna.properties.keys() if len(collection) else []
        field_name = next((name for name in ("vector", "value") if name in field), None)
        pack = None
        if field_name:
            values = [getattr(value, field_name) for value in collection]
            pack = np.asarray([tuple(v) if not isinstance(v,(int,float,bool)) else v for v in values])
            arrays["attr_" + attr.name] = pack
        attributes.append(dict(name=attr.name, domain=attr.domain, type=attr.data_type,
                               count=len(collection), fields=list(field),
                               hash=core.array_hash(pack) if pack is not None else None))
    properties = dict(attributes=attributes, has_custom_normals=mesh.has_custom_normals)
    return properties, arrays


def read_mesh(job):
    target = core.get_target(job)
    arrays = core.mesh_arrays(target)
    mesh = target.data
    nodes, normal_data = metadata(target)
    arrays.update(vertices=arrays["vertices_world"], **normal_data)
    arrays["triangle_polygon_ids"] = np.asarray([tri.polygon_index for tri in mesh.loop_triangles], dtype=np.int64)
    arrays["polygon_materials"] = np.asarray([p.material_index for p in mesh.polygons], dtype=np.int32)
    arrays["corner_normals"] = np.asarray([tuple(item.vector) for item in mesh.corner_normals], dtype=np.float32)
    arrays["loop_vertex_indices"] = np.array([loop.vertex_index for loop in mesh.loops], dtype=np.int64)
    output = Path(job["output_npz"])
    if not output.resolve().is_relative_to(HERE / "private"):
        raise ValueError("readback_destination_not_owned")
    np.savez_compressed(output, **arrays)
    signature = core.scene_signature(target)
    signature["normals"] = nodes
    signature["mesh_attributes"] = [(attr.name, attr.data_type, attr.domain) for attr in mesh.attributes]
    core.write_json(job["scene"], signature)
    slot_rows = [dict(index=i, name=mat.name if mat else None,
        base_color=list(mat.diffuse_color) if mat else None) for i, mat in enumerate(mesh.materials)]
    return dict(status="read", object=target.name, readback=core.file_identity(output),
        scene=core.file_identity(job["scene"]), materials=slot_rows, custom_normals=nodes)


def survey(job):
    scene = bpy.context.scene
    objects = []
    for obj in scene.objects:
        row = dict(name=obj.name, type=obj.type, visible=not obj.hide_render,
            matrix=[list(r) for r in obj.matrix_world],
            bounds=[list(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box])
        if obj.type == "MESH":
            row.update(vertices=len(obj.data.vertices), faces=len(obj.data.polygons),
                       materials=[m.name if m else None for m in obj.data.materials])
        if obj.type == "CAMERA":
            row.update(lens=obj.data.lens, ortho_scale=obj.data.ortho_scale, type_camera=obj.data.type)
        objects.append(row)
    target = [obj for obj in scene.objects if obj.type=="MESH" and len(obj.data.vertices)==28318]
    if len(target)!=1:
        raise ValueError("registered_target_not_unique")
    job = dict(job,object_name=target[0].name)
    result = read_mesh(job)
    return dict(result,objects=objects,active_camera=scene.camera.name if scene.camera else None,
        render_engine=scene.render.engine, assets=[dict(name=i.name,packed=bool(i.packed_file),
            filepath=i.filepath,source=i.source,size=list(i.size)) for i in bpy.data.images])


def render(job):
    started = time.perf_counter()
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 1
    shade = sc.display.shading
    shade.light = "STUDIO"
    shade.color_type = job.get("color_type","TEXTURE")
    shade.background_type = "WORLD"
    shade.show_shadows = True
    shade.show_cavity = True
    sc.world.color = (.38,.38,.38)
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    sc.render.resolution_percentage = 100
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1
    cam = bpy.data.objects.new("study_camera", bpy.data.cameras.new("study_camera"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    output = core.output_path(job["output_dir"])
    output.mkdir(parents=True,exist_ok=False)
    delivered=[]
    for view in job["views"]:
        back=Vector(view["back"]).normalized()
        right=Vector(view["up"]).cross(back).normalized()
        up=back.cross(right)
        cam.location=Vector(view["target"])+view.get("distance",10.0)*back
        cam.rotation_euler=Matrix((right,up,back)).transposed().to_euler()
        cam.data.ortho_scale=view["scale"]
        width,height=view["resolution"]
        sc.render.resolution_x,sc.render.resolution_y=width,height
        bpy.context.view_layer.update()

        def projection(point):
            v=world_to_camera_view(sc,cam,Vector(point))
            return np.array((v.x*width,(1-v.y)*height))

        origin=projection((0.,0.,0.))
        affine=np.column_stack([projection(axis)-origin for axis in np.eye(3)])
        path=output/(view["name"]+".png")
        sc.render.filepath=str(path)
        step=time.perf_counter()
        bpy.ops.render.render(write_still=True)
        delivered.append(dict(role=view["name"],image=core.file_identity(path),
            camera=dict(specification=view,camera_matrix_world=[list(row) for row in cam.matrix_world],
                world_to_image_affine_2_by_3=affine.tolist(),world_to_image_offset=origin.tolist(),
                pixel_convention="continuous top-left pixel edges"),render_wall_s=time.perf_counter()-step))
    return dict(status="rendered",views=delivered,wall_s=time.perf_counter()-started)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--job",required=True)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    job=json.loads(Path(args.job).read_bytes())
    core.assert_loaded(job)
    initial=core.file_identity(job["current_blend"])
    if initial["sha256"]!=job["expected_input_sha256"]:
        raise ValueError("wrong_loaded_blend")
    operation=job["operation"]
    if operation=="write":
        result=blender_edit.edit(job)
    else:
        result={"survey":survey,"read":read_mesh,"render":render}[operation](job)
    if core.file_identity(job["current_blend"])!=initial:
        raise ValueError("input_blend_changed")
    core.write_json(job["receipt_path"],dict(result,initial=initial,operation=operation))


if __name__=="__main__":
    main()
