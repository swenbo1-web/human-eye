"""Independent cold read. Opens an existing .blend; only writes to the supplied scratch directory."""
from pathlib import Path
import json
import sys
import bpy
import numpy as np
from mathutils import Vector, Matrix


def fetch(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    e = obj.evaluated_get(graph)
    m = e.to_mesh()
    try:
        m.calc_loop_triangles()
        v = np.empty(3 * len(m.vertices), np.float32)
        f = np.empty(3 * len(m.loop_triangles), np.int32)
        normal = np.empty(3 * len(m.corner_normals), np.float32)
        m.vertices.foreach_get("co", v)
        m.loop_triangles.foreach_get("vertices", f)
        m.corner_normals.foreach_get("vector", normal)
        mat = np.asarray(e.matrix_world, dtype=np.float64)
        return v.reshape(-1, 3).astype(float) @ mat[:3, :3].T + mat[:3, 3], f.reshape(-1, 3), normal.reshape(-1, 3)
    finally:
        e.to_mesh_clear()


def sample(scene, reg, jobs, obj):
    graph = bpy.context.evaluated_depsgraph_get()
    front, angle = (np.asarray(reg["observation"]["cameras"][k]["world_camera"]) for k in ("front", "oblique"))
    spec = reg["observation"]["cameras"]["front"]
    chart = reg["chart"]["target"]
    results = []
    for uv in jobs:
        xy = np.asarray(chart["origin_px"])+uv @ np.array([chart["u_px"], chart["v_px"]])
        a, b = xy / spec["full_resolution"] - .5
        origin = front[:3, 3] + (a * front[:3, 0] - b * front[:3, 1])*spec["scale"]
        hit, pos, _, face, who, _ = scene.ray_cast(graph, Vector(origin), Vector(-front[:3, 2]), distance=2)
        if not hit or who.name != obj.name:
            results.append([float("nan"), -1])
            continue
        other_origin = np.asarray(pos) + .3*angle[:3, 2]
        again, p2, _, other_face, ob2, _ = scene.ray_cast(graph, Vector(other_origin), Vector(-angle[:3, 2]), distance=1)
        ok = again and ob2.name == obj.name and face == other_face and (pos - p2).length < .000002
        results.append([float(pos.z) if ok else float("nan"), face if ok else -1])
    return np.asarray(results)


def photo(scene, camdata, path):
    # Keep the exact publicly recorded close-up projection. Same neutral Workbench lighting for all states.
    from mathutils import Matrix
    camera = bpy.data.cameras.new("092 readback camera")
    ob = bpy.data.objects.new("092 readback camera", camera)
    scene.collection.objects.link(ob)
    ob.matrix_world = Matrix(camdata["world_camera"])
    camera.type, camera.ortho_scale = "ORTHO", camdata["scale"]
    camera.clip_start, camera.clip_end = .0001, 10.
    scene.camera = ob
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light, sh.studio_light, sh.color_type, sh.single_color = "STUDIO", "paint.sl", "SINGLE", (.58,.58,.58)
    sh.studiolight_rotate_z = 0.
    sh.show_shadows = sh.show_cavity = sh.show_specular_highlight = sh.show_object_outline = False
    sh.background_type, sh.background_color = "WORLD", (.20,.20,.20)
    scene.render.resolution_x, scene.render.resolution_y = camdata["full_resolution"]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure, scene.view_settings.gamma = 0., 1.
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(ob, do_unlink=True)


if __name__ == "__main__":
    work, tag = sys.argv[-2:]
    work = Path(work)
    job = json.loads((work/"job.json").read_bytes())
    scene = bpy.context.scene
    subject, = [o for o in scene.objects if o.type == "MESH" and len(o.data.vertices) in (9279,150002)]
    keys = subject.data.shape_keys
    kb = [] if keys is None else list(keys.key_blocks)
    act = [k for k in kb if k != keys.reference_key and k.value != 0.]
    if tag.endswith(("A", "B", "prior")):
        assert len(act) == 1 and act[0].value == 1., (tag,[k.name for k in act])
    xyz, triangles, normals = fetch(subject)
    arrays = dict(xyz=xyz, faces=triangles, normals=normals, key_names=np.asarray([k.name for k in kb], dtype="U64"))
    if tag in ("LeeB","reference","light","damaged"):
        results = sample(scene, job["registration"], np.asarray(job["uv"]), subject)
        arrays["samples"] = results
    if tag == "LeeB":
        photo(scene, job["closeup"], work/"after.png")
    if act:
        act[0].value = 0.
        bpy.context.view_layer.update()
        off, ff, nn = fetch(subject)
        assert np.array_equal(ff, triangles)
        arrays.update(off=off, off_normals=nn)
        if tag == "LeeB":
            photo(scene, job["closeup"], work/"before.png")
        act[0].value = 1.
        bpy.context.view_layer.update()
        restored = fetch(subject)
        assert all(np.array_equal(x,y) for x,y in zip((xyz,triangles,normals),restored))
    np.savez(work/(tag+".npz"), **arrays)
