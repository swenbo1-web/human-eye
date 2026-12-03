"""Blender proof for the later native expression in the two private App slots."""
from hashlib import sha256
import json

import bpy
import numpy as np

KEY = "M6 · Later expression"
VERTEX = 3784


def array(items, field, size, dtype):
    result = np.empty(len(items) * size, dtype=dtype)
    items.foreach_get(field, result)
    return result.reshape(len(items), size)


def rows_hash(rows):
    return sha256(rows.tobytes()).hexdigest()


def values(obj):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        mesh.calc_loop_triangles()
        raw = mesh.attributes.get("custom_normal")
        normal = {
            "encoding": None if raw is None else rows_hash(array(raw.data, "value", 2, np.int32)),
            "direction": rows_hash(array(mesh.corner_normals, "vector", 3, np.float32)),
        }
        points = array(mesh.vertices, "co", 3, np.float32)
        return points, {
            "points": rows_hash(points),
            "triangles": rows_hash(array(mesh.loop_triangles, "vertices", 3, np.int32)),
            "corners": rows_hash(array(mesh.loops, "vertex_index", 1, np.int32)),
            "sharp": rows_hash(array(mesh.edges, "use_edge_sharp", 1, np.bool_)),
            "uv": {layer.name: rows_hash(array(layer.uv, "vector", 2, np.float32)) for layer in mesh.uv_layers},
        }, normal
    finally:
        evaluated.to_mesh_clear()


def prepare(obj, local_corners):
    loops = array(obj.data.loops, "vertex_index", 1, np.int32)[:, 0]
    assert 0 <= VERTEX < len(obj.data.vertices) and VERTEX not in loops[local_corners], "Expression touched approved loops"
    keys = obj.data.shape_keys
    assert keys is None or KEY not in keys.key_blocks, "Expression could replace a real existing key"
    before = values(obj)[0]
    if keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=KEY, from_mix=False)
    key.relative_key = basis
    matrix = np.asarray(obj.matrix_world, dtype=float)[:3, :3]
    scale = bpy.context.scene.unit_settings.scale_length
    displacement = np.linalg.solve(matrix, [.001 / scale, 0., 0.])
    key.data[VERTEX].co = np.asarray(basis.data[VERTEX].co) + displacement
    key.value = 1.
    live = values(obj)[0]
    moved, = np.flatnonzero(np.any(live != before, axis=1))
    seen_mm = float(np.linalg.norm((live[VERTEX].astype(float) - before[VERTEX]) @ matrix.T) * scale * 1000)
    assert moved == VERTEX and abs(seen_mm - 1.) <= .001, "Expected actual 1 mm native expression"
    return {"world_mm": seen_mm, "native_vertex": VERTEX, "changed_geometry_points": 1,
            "basis_points_sha256": rows_hash(before), "active_points_sha256": rows_hash(live)}


def snapshot(obj):
    _, geometry, normal = values(obj)
    keys = obj.data.shape_keys
    geometry["base_points"] = rows_hash(array(obj.data.vertices, "co", 3, np.float32))
    geometry["modifiers"] = [[item.name, item.type, item.show_viewport, item.show_render] for item in obj.modifiers]
    geometry["keys"] = [{"name": key.name, "value": key.value, "mute": key.mute,
                         "relative": key.relative_key.name,
                         "coordinates": rows_hash(array(key.data, "co", 3, np.float32))}
                        for key in keys.key_blocks] if keys else []
    assert keys and keys.key_blocks[KEY].value == 1. and not keys.key_blocks[KEY].mute, "Expression was disabled"
    return {"geometry": geometry, "shading": normal}


if __name__ == "__main__":
    obj = bpy.context.scene.objects[SUBJECT]
    record = prepare(obj, LOCAL_CORNERS) if MODE == "prepare" else snapshot(obj)
    print("M6_PROOF=" + json.dumps(record, ensure_ascii=False, sort_keys=True))
