"""Open a source and its actual saved draft in a private Blender. Only write to the review scratch directory."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def column(items, field, width, dtype):
    arr = np.empty(len(items) * width, dtype=dtype)
    items.foreach_get(field, arr)
    return arr.reshape(-1, width)


def hexdigest(arr):
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def geometry(obj):
    mesh = obj.data
    eye = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    faces = column(mesh.loop_triangles, "vertices", 3, np.int32)
    loops = column(mesh.loop_triangles, "loops", 3, np.int32)
    uv = column(mesh.uv_layers.active.data, "uv", 2, np.float32)
    signature = dict(base=hexdigest(column(mesh.vertices, "co", 3, np.float32)),
                     evaluated=hexdigest(column(eye.vertices, "co", 3, np.float32)),
                     faces=hexdigest(faces), matrix=hexdigest(np.array(obj.matrix_world)),
                     uv=hexdigest(uv), corners=hexdigest(column(eye.corner_normals, "vector", 3, np.float32)),
                     keys={k.name: [k.value, hexdigest(column(k.data, "co", 3, np.float32))]
                           for k in mesh.shape_keys.key_blocks} if mesh.shape_keys else {})
    return signature, faces, uv[loops]


def base_input(mat):
    output, = [n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output]
    shader, = output.inputs["Surface"].links
    assert shader.from_node.type == "BSDF_PRINCIPLED"
    link, = shader.from_node.inputs["Base Color"].links
    return link.from_node


def packed(node, tmp):
    assert node.type == "TEX_IMAGE" and node.interpolation == "Closest" and node.extension == "CLIP"
    image = node.image
    assert image.colorspace_settings.name == "sRGB" and image.packed_file
    raw = bytes(image.packed_file.data)
    key = hashlib.sha256(raw).hexdigest()
    path = tmp / (key + ".png")
    if not path.exists():
        path.write_bytes(raw)
    return key


def main():
    tmp = Path(sys.argv[sys.argv.index("--") + 1])
    cfg = json.loads((tmp / "job.json").read_bytes())
    records = {}
    for label in ("source", "trial"):
        bpy.ops.wm.open_mainfile(filepath=cfg[label])
        scene = bpy.context.scene
        skin = scene.objects["Registered surface"]
        shared = scene.objects.get("Independent UV user")
        signature, faces, uv = geometry(skin)
        indices = column(skin.data.polygons, "material_index", 1, np.int32).ravel()
        if label == "source":
            original_indices = indices
            original_geometry = signature
            original_images = {int(i): packed(base_input(skin.data.materials[i]), tmp) for i in np.unique(indices)}
            other_state = (geometry(shared)[0], packed(base_input(shared.data.materials[0]), tmp)) if shared else None
            continue
        assert signature == original_geometry, "source and delivery geometry, keys, UV or corner normals differ"
        if shared:
            assert other_state == (geometry(shared)[0], packed(base_input(shared.data.materials[0]), tmp))
        changed = np.flatnonzero(indices != original_indices)
        assert set(changed) <= set(cfg["allowed"])
        switches = []
        for slot in np.unique(indices):
            node = base_input(skin.data.materials[slot])
            record = dict(faces=int(np.sum(indices == slot)))
            if slot in original_images:
                assert packed(node, tmp) == original_images[slot]
                record["original"] = original_images[slot]
            else:
                assert node.type == "MIX_RGB" and not node.inputs[0].is_linked and node.inputs[0].default_value == 1
                record.update(original=packed(node.inputs[1].links[0].from_node, tmp),
                              correction=packed(node.inputs[2].links[0].from_node, tmp))
                switches.append(node.inputs[0])
            records[str(slot)] = record
        assert switches
        np.savez(tmp / "mesh.npz", xyz=column(skin.data.vertices, "co", 3, np.float32),
                 world=np.array(skin.matrix_world), faces=faces, uv=uv, slots=indices, source_slots=original_indices)
        for setting in ("on", "off", "back_on"):
            for control in switches:
                control.default_value = int(setting != "off")
            bpy.context.view_layer.update()
            assert geometry(skin)[0] == original_geometry
            if shared:
                assert other_state == (geometry(shared)[0], packed(base_input(shared.data.materials[0]), tmp))
            for view in ("front", "oblique"):
                scene.camera = scene.objects[view]
                scene.render.filepath = str(tmp / (setting + "_" + view + ".png"))
                bpy.ops.render.render(write_still=True)
    result = dict(geometry=original_geometry, verified_shared=bool(other_state), native_slot_sources=records,
                  total_faces=len(faces), material_slot_changed_faces=changed.tolist(), permitted_faces=len(cfg["allowed"]))
    if other_state:
        result["shared_geometry_and_packed_image"] = other_state
        result["shared_world"] = [list(shared.matrix_world @ vertex.co) for vertex in shared.data.vertices]
    (tmp / "cold.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
