"""Blender-side preparation and independent native readback of the frozen 023 cases."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
from types import ModuleType

import bpy
from mathutils import Vector
import numpy as np


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        stream.write("\n")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(*parts):
    result = hashlib.sha256()
    for part in parts:
        result.update(repr((part.dtype.str, part.shape)).encode("ascii"))
        result.update(part.tobytes())
    return result.hexdigest()


def array(collection, prop, dtype, width=None):
    shape = (len(collection), width) if width else (len(collection),)
    result = np.empty(shape, dtype)
    collection.foreach_get(prop, result.ravel())
    return result


def data(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    vertices = array(mesh.vertices, "co", np.float32, 3)
    triangles = array(mesh.loop_triangles, "vertices", np.int32, 3)
    loops = array(mesh.loop_triangles, "loops", np.int32, 3)
    polygons = array(mesh.loop_triangles, "polygon_index", np.int32)
    assert np.array_equal(array(mesh.loops, "vertex_index", np.int32)[loops], triangles)
    keys = obj.data.shape_keys
    pose = ([[k.name, k.value, k.mute, k.vertex_group, k.relative_key.name,
              k.slider_min, k.slider_max] for k in keys.key_blocks
             if k.name != "Human Eye · Local Lift"] if keys else [])
    if len(pose) == 1 and pose[0][0] == "Basis":
        pose = []
    return dict(matrix=matrix, local=vertices, triangles=triangles, loops=loops, polygons=polygons,
                world=vertices.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3], pose=pose)


def camera_spec(camera, size):
    return dict(name=camera.name, matrix_world=[list(row) for row in camera.matrix_world],
                ortho_scale=camera.data.ortho_scale, resolution=[size, size])


def cast(scene, obj, points, camera, pixel):
    width, height = camera["resolution"]
    scale = camera["ortho_scale"]
    frame = np.asarray(camera["matrix_world"])
    outward = frame[:3, 2]
    x, y = pixel
    origin = frame[:3, 3] + frame[:3, 0] * (x-width/2)*scale/width + frame[:3, 1] * (height/2-y)*scale/height
    return ray_witness(scene, obj, points, origin, outward, 1.0)


def ray_witness(scene, obj, points, origin, outward, distance):
    hit, location, normal, polygon, hit_obj, _ = scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(), Vector(origin), Vector(-outward), distance=distance)
    if not hit or hit_obj.original != obj or np.asarray(normal) @ outward <= .20:
        raise ValueError("Expected a visible main-skin first hit at the frozen ray")
    row, = np.flatnonzero(points["polygons"] == polygon)
    vertices = points["triangles"][row]
    p = np.asarray(location)
    corners = points["world"][vertices]
    uv = np.linalg.lstsq((corners[1:] - corners[0]).T, p - corners[0], rcond=None)[0]
    weights = np.array([1-uv.sum(),*uv])
    if weights.min(initial=0) < -1e-4 or np.linalg.norm(weights@corners-p) > 2e-6:
        raise ValueError("Native surface hit lacks stable barycentric support")
    camera_normal = outward.copy()
    camera_normal[np.abs(camera_normal) < 1e-6] = 0
    camera_normal /= np.linalg.norm(camera_normal)
    return dict(object_name=obj.name, source_triangle=int(row), source_polygon=int(polygon),
                source_vertices=vertices.tolist(), source_corner_loops=points["loops"][row].tolist(),
                barycentric=weights.tolist(), point_world=p.tolist(), view_direction_outward=camera_normal.tolist(),
                visibility_ray=dict(origin_world=origin.tolist(), direction_world=(-outward).tolist(),
                                    max_distance_world=distance))


def projected(points, camera):
    width, height = camera["resolution"]
    frame = np.asarray(camera["matrix_world"])
    relative = (points - frame[:3, 3]) @ frame[:3, :2]
    scale = camera["ortho_scale"]
    return width/2 + relative[:, 0]*width/scale, height/2 - relative[:, 1]*height/scale


def connected(faces, seeds, selected):
    pairs = np.unique(np.sort(faces[:,((0,1),(1,2),(0,2))].reshape(-1,2), axis=1), axis=0)
    adjacency = {}
    for a, b in pairs:
        if selected[a] and selected[b]:
            adjacency.setdefault(int(a), []).append(int(b))
            adjacency.setdefault(int(b), []).append(int(a))
    known = set(int(x) for x in seeds if selected[x])
    pending = list(known)
    while pending:
        for neighbor in adjacency.get(pending.pop(), ()):
            if neighbor not in known:
                pending.append(neighbor)
                known.add(neighbor)
    return np.array(sorted(known), dtype=np.int32)


def protected_registration(scene, obj, mesh, definition):
    camera = definition["camera"]
    proof = cast(scene,obj,mesh,camera,definition["anchor_pixel"])
    x, y = projected(mesh["world"],camera)
    traced = np.array(definition["lower_lid"], dtype=np.float64)
    lid = (x>=traced[0,0]) & (x<=traced[-1,0]) & (np.abs(y-np.interp(x,traced[:,0],traced[:,1]))<=3)
    x0,y0,x1,y1=definition["other_eye"]
    other=(x>=x0)&(x<=x1)&(y>=y0)&(y<=y1)
    x0,y0,x1,y1=definition["transition"]
    candidates=(x>=x0)&(x<=x1)&(y>=y0)&(y<=y1)&~(lid|other)
    allowed=connected(mesh["triangles"],proof["source_vertices"],candidates)
    if not np.any(lid) or not np.any(other) or not set(proof["source_vertices"]) <= set(allowed):
        raise ValueError("Protected or connected write domain cannot be established")
    proof.update(hard_regions=dict(lower_lid=np.flatnonzero(lid).tolist(),
                                   contralateral_eye=np.flatnonzero(other).tolist()),
                 transition_vertices=allowed.tolist(),max_radius_m=.0085,
                 units_m=float(scene.unit_settings.scale_length),
                 frame=[scene.frame_current, scene.frame_subframe])
    return proof


def deformation(obj, mesh, proof, recipe):
    camera = recipe["camera"]
    region = recipe["deformation"]
    x,y=projected(mesh["world"],camera)
    center,radii=(np.asarray(region[field]) for field in ("pixel","radii_px"))
    rel = ((np.column_stack([x,y])-center)/radii)
    radius2 = np.sum(rel*rel,axis=1)
    is_far = region["classification"] == "far_control"
    if is_far:
        chin=cast(bpy.context.scene,obj,mesh,camera,region["pixel"])
        support=connected(mesh["triangles"],chin["source_vertices"],radius2<1.)
    else:
        support=np.array(proof["transition_vertices"], dtype=np.int32)
        support=support[radius2[support]<1.]
    hard={v for ids in proof["hard_regions"].values() for v in ids}
    if hard.intersection(support.tolist()) or len(support)<5:
        raise ValueError("Frozen control intersects protected skin or has inadequate support")
    weight=(1.-radius2[support])**2
    movement=np.asarray(region["move_world"])
    displacement=(weight[:,None]*movement) @ np.linalg.inv(mesh["matrix"][:3,:3]).T
    output=mesh["local"].copy()
    output[support]+=displacement.astype(np.float32)
    obj.data.vertices.foreach_set("co",output.ravel())
    obj.data.update()
    bpy.context.view_layer.update()


def contact_snapshot(repo):
    # Load the unchanged standalone exact validator without importing stdio/Pillow in Blender.
    entry = ModuleType("_fixture_exact_validator")
    entry.__path__ = [str(Path(repo)/"human_eye_plugin")]
    sys.modules[entry.__name__] = entry
    contact = importlib.import_module(entry.__name__+".local_refine_contact")
    return contact,contact.snapshot(bpy.context.evaluated_depsgraph_get())


def capture(request_path):
    request=read(request_path)
    folder=Path(request_path).parent
    original=Path(bpy.data.filepath).resolve()
    digest_before=sha(original)
    assert original == Path(request["input"]).resolve() and digest_before==request["input_sha"]
    scene=bpy.context.scene
    obj=scene.objects["Subject"]
    initial=data(obj)
    registration=None
    if "region" in request:
        registration=protected_registration(scene,obj,initial,request["region"])
    contact_result=None
    if request.get("deform"):
        contact, before=contact_snapshot(request["repository"])
        deformation(obj,initial,registration,request["region"])
        after=contact.snapshot(bpy.context.evaluated_depsgraph_get())
        contact_result=contact.verify(before,after,obj.name)
        output=Path(request["output"])
        if output.exists() or not output.is_relative_to(folder.parent):
            raise ValueError("Cannot overwrite or save outside new private fixture generation")
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(output),copy=True)
    mesh=data(obj)
    if registration is not None:
        registration=protected_registration(scene,obj,mesh,request["region"])
    if "recast_registration" in request:
        old = request["recast_registration"]
        ray = old["visibility_ray"]
        actual = ray_witness(scene,obj,mesh,np.asarray(ray["origin_world"]),
                             -np.asarray(ray["direction_world"]),ray["max_distance_world"])
        for field in ("source_triangle","source_polygon","source_vertices","source_corner_loops"):
            assert actual[field] == old[field], "Actual saved endpoint changes frozen native source support"
        registration = {**old,**actual}
    topology = digest(mesh["triangles"],mesh["loops"],mesh["polygons"])
    np.savez_compressed(folder/"NATIVE.npz",**{k:v for k,v in mesh.items() if k!="pose"})
    result=dict(
        pid=__import__("os").getpid(), source_sha256=digest_before, source_unchanged=sha(original)==digest_before,
        object_name=obj.name, mesh_name=obj.data.name, frame=[scene.frame_current,scene.frame_subframe],
        units_m=float(scene.unit_settings.scale_length), matrix_world=mesh["matrix"].tolist(), topology_sha256=topology,
        same_source_identity=request["same_source_identity"],pose_keys=mesh["pose"],
        render_scene=dict(engine=scene.render.engine,view_transform=scene.view_settings.view_transform,
                          look=scene.view_settings.look,exposure=scene.view_settings.exposure,
                          lights=[dict(name=o.name,energy=o.data.energy) for o in scene.objects if o.type=="LIGHT"]),
        vertex_count=len(mesh["world"]),triangle_count=len(mesh["triangles"]),registration=registration,
        contact_checks=contact_result,
    )
    if request.get("render"):
        scene.render.image_settings.file_format="PNG"
        for view in request["render"]:
            camera=scene.objects.get(view["native_camera"])
            scene.camera=camera
            size=view["size"]
            scene.render.resolution_x=size
            scene.render.resolution_y=size
            scene.render.resolution_percentage=100
            scene.render.filepath=str(folder/f'{view["name"]}.png')
            bpy.ops.render.render(write_still=True)
    if request.get("output"):
        result["saved_sha256"]=sha(request["output"])
    write(folder/"NATIVE.json",result)


if __name__=="__main__":
    capture(sys.argv[sys.argv.index("--")+1])
