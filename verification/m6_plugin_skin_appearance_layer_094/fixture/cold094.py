"""Independent Blender readback of frozen scenes and a real product delivery."""
import hashlib
import json
from pathlib import Path
import sys
import time

import bpy
from mathutils import Matrix, Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare094 import OBJECT, SIZE, UV_MAP, VIEWS, columns, pin, projection, read_rgb, save


def exact_pin(row):
    path = Path(row["path"])
    assert pin(path) == row, path
    return path


def image_bits(image):
    if image is None or image.packed_file is None:
        return None
    return hashlib.sha256(bytes(image.packed_file.data)).hexdigest()


def base_colour_link(material):
    if material is None or not material.use_nodes:
        return None
    tree = material.node_tree
    output, = [n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output]
    surface = output.inputs["Surface"]
    if not surface.is_linked or surface.links[0].from_node.type != "BSDF_PRINCIPLED":
        return None
    link = surface.links[0].from_node.inputs["Base Color"].links
    if len(link) != 1:
        return None
    return link[0].from_node


def base_image(material):
    node = base_colour_link(material)
    return node.image if node is not None and node.type == "TEX_IMAGE" else None


def scene_arrays(skin):
    mesh = skin.data
    mesh.calc_loop_triangles()
    scene = bpy.context.scene
    light = list(scene.world.color)
    for lamp in sorted((obj for obj in scene.objects if obj.type == "LIGHT"), key=lambda obj: obj.name):
        light.extend([float(lamp.hide_render), lamp.data.energy, *lamp.data.color, *np.array(lamp.matrix_world).ravel()])
    return dict(points=columns(mesh.vertices, "co", 3, np.float32),
                faces=columns(mesh.loop_triangles, "vertices", 3, np.int32),
                uv=columns(mesh.uv_layers[UV_MAP].data, "uv", 2, np.float32),
                normals=columns(mesh.corner_normals, "vector", 3, np.float32),
                world=np.array(skin.matrix_world, dtype=np.float64),
                materials=columns(mesh.polygons, "material_index", 1, np.int32).ravel(),
                lighting=np.array(light, dtype=np.float64))


def ray_hit(position, camera):
    scene = bpy.context.scene
    matrix = Matrix(camera["world_camera"])
    direction = matrix.to_3x3() @ Vector((0, 0, -1))
    target = Vector(position)
    hit, actual, _, face, hit_obj, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(),
                                                    target - direction * .10, direction, distance=.2)
    if not hit:
        return dict(hit=False)
    return dict(hit=True, object=hit_obj.original.name, face=face, distance_to_registered_mm=(actual - target).length * 1000,
                material_slot=hit_obj.data.polygons[face].material_index if face >= 0 else None,
                pixel=projection(camera, np.array([actual]))[0].tolist())


def visibility(entry, skin, arrays, positions):
    test = np.column_stack((positions, np.ones(len(positions))))
    world = (test @ arrays["world"].T)[:, :3]
    anchor = world[arrays["faces"][6873]].mean(axis=0)
    result = {role: ray_hit(anchor, value) for role, value in entry["views"].items()}
    if "Independent UV user" in bpy.context.scene.objects:
        other = bpy.context.scene.objects["Independent UV user"]
        assert other.data.materials[0] == skin.data.materials[0]
        p = np.mean([list(other.matrix_world @ v.co) for v in other.data.vertices], axis=0)
        coords = columns(other.data.uv_layers[UV_MAP].data, "uv", 2, np.float32)
        result["shared_object"] = dict(hits={role: ray_hit(p, value) for role, value in entry["views"].items()},
                                      support_min=(coords.min(axis=0)*SIZE).tolist(),
                                      support_max=(coords.max(axis=0)*SIZE).tolist())
    return result


def render_fixed(directory, entry, prefix, *, close=False):
    scene = bpy.context.scene
    original_res = (scene.render.resolution_x, scene.render.resolution_y)
    produced = {}
    for role in VIEWS:
        scene.camera = bpy.data.objects[role]
        before = scene.camera.matrix_world.copy()
        scale = scene.camera.data.ortho_scale
        if close:
            view = entry["views"][role]
            box = entry["coarse_boxes"][role]
            x = (box["x1"]+box["x2"])*.5/view["full_resolution"][0] - .5
            y = .5 - (box["y1"]+box["y2"])*.5/view["full_resolution"][1]
            camera = before.copy()
            camera.translation += before.to_3x3() @ Vector((x*scale, y*scale, 0.0))
            scene.camera.matrix_world = camera
            scene.camera.data.ortho_scale = .029
            scene.render.resolution_x = scene.render.resolution_y = 896
        path = directory/(prefix + "_" + role + ".png")
        assert not path.exists()
        scene.render.filepath = str(path)
        begin = time.perf_counter_ns()
        bpy.ops.render.render(write_still=True)
        produced[role] = dict(file=pin(path), wall_ns=time.perf_counter_ns()-begin,
                             world_camera=list(map(list, scene.camera.matrix_world)),
                             scale=scene.camera.data.ortho_scale,
                             resolution=[scene.render.resolution_x,scene.render.resolution_y])
        scene.camera.matrix_world = before
        scene.camera.data.ortho_scale = scale
        scene.render.resolution_x, scene.render.resolution_y = original_res
    return produced


def fixture_readback(root, output):
    bundle = json.loads((root/"PUBLIC.json").read_bytes())["cases"]
    private = json.loads((root/"private/EXPECTED_PIXELS.json").read_bytes())["damage"]
    outputs = {}
    for case, entry in bundle.items():
        bpy.ops.wm.open_mainfile(filepath=str(exact_pin(entry["blend"])))
        skin = bpy.data.objects[OBJECT]
        arrays = scene_arrays(skin)
        reference = np.load(exact_pin(entry["native"]))
        assert all(np.array_equal(reference[k], v) for k, v in arrays.items()), case
        image = base_image(skin.data.materials[0])
        assert image_bits(image) == entry["colour_source"]["current"]["packed_sha256"]
        rays = visibility(entry, skin, arrays, arrays["points"])
        if case == "foreground":
            assert all(rays[k]["object"]=="Foreground card" for k in VIEWS), rays
        else:
            assert all(rays[k]["object"]==OBJECT and rays[k]["face"]==6873 for k in VIEWS), rays
        if case == "wrong_layer":
            assert all(rays[k]["material_slot"]==1 for k in VIEWS), rays
        if case == "shared":
            assert all(item["object"]=="Independent UV user" for item in rays["shared_object"]["hits"].values()), rays
            lo,hi = np.array(rays["shared_object"]["support_min"]), np.array(rays["shared_object"]["support_max"])
            assert all(np.all(lo < [p["x"],p["y"]]) and np.all(hi > [p["x"]+1,p["y"]+1]) for p in private)
        outputs[case] = dict(actual_blend=pin(Path(bpy.data.filepath)), ns=len(arrays["points"]),
                             native_matches_all_arrays=True, texture_digest=image_bits(image), rays=rays)
        if case=="healthy":
            outputs[case]["repeat"] = render_fixed(output,entry,"healthy_repeat")
            outputs[case]["closeup"] = render_fixed(output,entry,"healthy_close",close=True)
        if case=="texture":
            outputs[case]["closeup"] = render_fixed(output,entry,"texture_close",close=True)
    save(output/"NATIVE_FIXTURE.json",dict(case=outputs,engine="Blender cold factory native"))


def read_delivery(root, output, asset, case):
    cases = json.loads((root/"PUBLIC.json").read_bytes())["cases"]
    entry = cases[case]
    masks = json.loads((root/"private/EXPECTED_PIXELS.json").read_bytes())["damage"]
    source = np.load(exact_pin(entry["native"]))
    begin = time.perf_counter_ns()
    bpy.ops.wm.open_mainfile(filepath=str(asset))
    skin = bpy.data.objects[OBJECT]
    actual = scene_arrays(skin)
    protected = set(range(len(source["materials"]))) - set(entry["writable_faces"])
    protected = np.array(sorted(protected), dtype=np.int32)
    immutable = {key: np.array_equal(actual[key], source[key]) for key in ("points","faces","uv","normals","world","lighting")}
    assert all(immutable.values()), immutable
    assert np.array_equal(actual["materials"][protected], source["materials"][protected])
    changed_faces = np.flatnonzero(actual["materials"] != source["materials"])
    assert len(changed_faces)>0
    image_seed = base_image(skin.data.materials[entry["material_slot"]])
    assert image_bits(image_seed)==entry["colour_source"]["current"]["packed_sha256"]
    if case=="shared":
        other = bpy.data.objects["Independent UV user"]
        assert base_image(other.data.materials[0])==image_seed
        shared_coords = columns(other.data.vertices,"co",3,np.float32)
        shared_world = (np.column_stack((shared_coords,np.ones(len(shared_coords)))) @ np.array(other.matrix_world).T)[:,:3]
        baseline = bpy.data.libraries.load(entry["blend"]["path"],link=False)
        with baseline as (_, selected):
            selected.objects=["Independent UV user"]
        old, = selected.objects
        assert np.array_equal(shared_coords,columns(old.data.vertices,"co",3,np.float32))
        assert np.array_equal(np.array(other.matrix_world),np.array(old.matrix_world))
        assert np.array_equal(columns(other.data.uv_layers[UV_MAP].data,"uv",2,np.float32),
                              columns(old.data.uv_layers[UV_MAP].data,"uv",2,np.float32))
        assert image_bits(base_image(old.data.materials[0]))==image_bits(image_seed)
        bpy.data.objects.remove(old)
    else:
        shared_world=None
    seed = read_rgb(image_seed)
    clean = read_rgb(bpy.data.images.load(str(exact_pin(entry["colour_source"]["reference"]["image"])), check_existing=False))
    independent_damage = {tuple(int(q) for q in xy) for xy in np.column_stack(np.where(np.any(seed!=clean,axis=-1)))[:,::-1]}
    documented_damage = {(row["x"],row["y"]) for row in masks}
    assert independent_damage==documented_damage
    changed_images = {int(actual["materials"][face]) for face in changed_faces}
    changes = {}
    confirmed = set()
    switches = []
    for slot in sorted(changed_images):
        switch = base_colour_link(skin.data.materials[slot])
        assert switch.type=="MIX_RGB" and switch.name.startswith("Human Eye - Local Colour")
        assert not switch.inputs[0].is_linked and switch.inputs[0].default_value==1.0
        assert all(inp.is_linked and inp.links[0].from_node.type=="TEX_IMAGE" for inp in switch.inputs[1:3])
        assert image_bits(switch.inputs[1].links[0].from_node.image)==image_bits(image_seed)
        switches.append(switch)
        image = switch.inputs[2].links[0].from_node.image
        assert image_bits(image) and image != image_seed
        rgb = read_rgb(image)
        slots_faces = set(np.flatnonzero(actual["materials"]==slot).tolist())
        change = {tuple(int(q) for q in xy) for xy in np.column_stack(np.where(np.any(rgb!=seed,axis=-1)))[:,::-1]}
        assert change <= documented_damage, (slot, len(change),len(change-documented_damage))
        assert all(np.array_equal(rgb[y,x], clean[y,x]) for x,y in change)
        served = {point for row in masks if (point := (row["x"],row["y"])) in change
                  and set(row["conservative_source_faces"]) <= slots_faces}
        confirmed |= served
        changes[slot] = dict(packed_sha256=image_bits(image), changed_count=len(change),
                             confirmed_all_original_face_owners=len(served), faces=sorted(slots_faces),
                             changed=sorted(change))
    on = render_fixed(output,entry,"delivery_on")
    near = render_fixed(output,entry,"delivery_on_close",close=True)
    for switch in switches:
        switch.inputs[0].default_value = 0
    bpy.context.view_layer.update()
    assert all(np.array_equal(v,actual[k]) for k,v in scene_arrays(skin).items())
    off = render_fixed(output,entry,"delivery_off")
    for switch in switches:
        switch.inputs[0].default_value = 1
    bpy.context.view_layer.update()
    assert all(np.array_equal(v,actual[k]) for k,v in scene_arrays(skin).items())
    again = render_fixed(output,entry,"delivery_again")
    save(output/"DELIVERY_NATIVE.json", dict(asset=pin(asset), case=case, kept_native_arrays=immutable,
         marked_faces=changed_faces.tolist(), protected_total=len(protected), outside_slot_unchanged=True,
         denominator_damage=len(independent_damage), fully_restored_texels=len(confirmed),
         remaining_unconfirmed_texels=len(independent_damage-confirmed), per_slot=changes,
         comparison=dict(on=on,off=off,again=again,close=near),
         old_shape_keys=list(skin.data.shape_keys.key_blocks.keys()) if skin.data.shape_keys else [],
         shared_uv_owner_original_geometry_uv_and_rgb_exact=(shared_world is not None),
         shared_quad_pixels={role:projection(camera,shared_world).tolist() for role,camera in entry["views"].items()} if shared_world is not None else None,
         verification_method="independent ordinary Blender material node factor 1/0/1 in memory", wall_ns=time.perf_counter_ns()-begin))


def evaluated_points(obj):
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return columns(evaluated.data.vertices,"co",3,np.float32)


def continuation(root, output, asset, reopen):
    """Use a separate native copy to check an unrelated editable shape key."""
    src=json.loads((root/"PUBLIC.json").read_bytes())["cases"]["texture"]
    bpy.ops.wm.open_mainfile(filepath=str(asset))
    skin=bpy.data.objects[OBJECT]
    key_names=list(skin.data.shape_keys.key_blocks.keys()) if skin.data.shape_keys else []
    switches=[node for material in skin.data.materials if (node:=base_colour_link(material))
              and node.type=="MIX_RGB" and node.name.startswith("Human Eye - Local Colour")]
    assert len(switches)==1 and switches[0].inputs[0].default_value==1
    key_name="Independent continuation proof"
    if reopen:
        added=skin.data.shape_keys.key_blocks[key_name]
        assert added.value==1
    else:
        if not skin.data.shape_keys:
            skin.shape_key_add(name="Basis",from_mix=False)
        added=skin.shape_key_add(name=key_name,from_mix=False)
        points=columns(skin.data.vertices,"co",3,np.float32)
        index=int(np.argmin(points[:,0]))
        # A vertex outside the occupied licensed cheek and close-up.
        assert all(index not in skin.data.polygons[face].vertices for face in src["writable_faces"])
        added.data[index].co.z+=.00015
    added.value=0
    bpy.context.view_layer.update()
    prior=evaluated_points(skin)
    added.value=1
    bpy.context.view_layer.update()
    changed=evaluated_points(skin)
    moved=np.flatnonzero(np.any(changed!=prior,axis=1))
    assert len(moved)==1 and 0.149 < float(np.linalg.norm((changed-prior)[moved])*1000) < .151
    on=render_fixed(output,src,"continued_on",close=True)
    switches[0].inputs[0].default_value=0
    bpy.context.view_layer.update()
    assert np.array_equal(evaluated_points(skin),changed)
    off=render_fixed(output,src,"continued_off",close=True)
    switches[0].inputs[0].default_value=1
    bpy.context.view_layer.update()
    assert np.array_equal(evaluated_points(skin),changed)
    copy=None
    if not reopen:
        bpy.context.preferences.filepaths.save_version=0
        proof=output/"CONTINUATION_PROOF.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(proof))
        copy=pin(proof)
    save(output/"CONTINUATION.json",dict(input=pin(asset), copy=copy,key_names_before=key_names,
         moved_vertex=int(moved[0]),movement_mm=float(np.linalg.norm((changed-prior)[moved])*1000),
         geometry_equal_colour_off_on=True, fresh_reopen=reopen, on=on,off=off))


if __name__ == "__main__":
    command, root, output, *tail = sys.argv[sys.argv.index("--")+1:]
    root, output = Path(root), Path(output)
    output.mkdir(parents=True, exist_ok=False)
    if command=="fixture":
        fixture_readback(root,output)
    elif command=="delivery":
        read_delivery(root,output,Path(tail[0]),tail[1])
    elif command in {"continue","reopen_continued"}:
        continuation(root,output,Path(tail[0]),command=="reopen_continued")
    else:
        raise ValueError(command)
