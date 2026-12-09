"""Independent in-process reads through the private Blender QA transport."""
import json

from baseline094 import host


SCRIPT = '''
import bpy
from array import array
from hashlib import sha256
import json

def vecs(collection, prop, width):
    values = array('f', [0.]) * (len(collection) * width)
    collection.foreach_get(prop, values)
    return sha256(values.tobytes()).hexdigest()

def image_row(image):
    if image is None:
        return None
    values = array('f', [0.]) * len(image.pixels)
    image.pixels.foreach_get(values)
    packed = image.packed_file
    return {'name': image.name, 'size': list(image.size), 'colorspace': image.colorspace_settings.name,
            'pixels_sha256': sha256(values.tobytes()).hexdigest(),
            'packed_sha256': sha256(packed.data).hexdigest() if packed else None}

def materials(obj):
    result = []
    for slot in obj.material_slots:
        material = slot.material
        if material is None:
            result.append(None)
            continue
        tree = material.node_tree
        if tree is None:
            result.append({'name': material.name, 'use_nodes': material.use_nodes})
            continue
        nodes = [{k: v for k, v in [('name', n.name), ('image', image_row(n.image)), ('filter', n.interpolation),
                                    ('extend', n.extension)]}
                 for n in tree.nodes if n.type == 'TEX_IMAGE']
        links = [[ln.from_node.name, ln.from_socket.name, ln.to_node.name, ln.to_socket.name] for ln in tree.links]
        result.append({'name': material.name, 'use_nodes': material.use_nodes, 'texture_nodes': nodes, 'links': links})
    return result

def matrices(obj):
    return [list(r) for r in obj.matrix_world]

def mesh_value(obj):
    geo = obj.data
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    current = ev.to_mesh()
    try:
        return {
            'base': vecs(geo.vertices, 'co', 3), 'evaluated': vecs(current.vertices, 'co', 3),
            'corners': vecs(geo.corner_normals, 'vector', 3),
            'eval_corners': vecs(current.corner_normals, 'vector', 3),
            'uv': {layer.name: vecs(layer.uv, 'vector', 2) for layer in geo.uv_layers},
            'shape_keys': [[key.name, key.value, vecs(key.data, 'co', 3)]
                           for key in geo.shape_keys.key_blocks] if geo.shape_keys else [],
            'material_indices': [poly.material_index for poly in geo.polygons],
            'matrix': matrices(obj),
            'materials': materials(obj)}
    finally:
        ev.to_mesh_clear()

scene = bpy.context.scene
value = {'scene': scene.name, 'subject': SUBJECT, 'frame': [scene.frame_current, scene.frame_subframe],
         'note': scene.get('094_external_note'), 'meshes': {o.name: mesh_value(o) for o in scene.objects if o.type=='MESH'},
         'lights': {o.name: [o.data.type, o.data.energy, list(o.data.color), matrices(o)]
                    for o in scene.objects if o.type == 'LIGHT'}}
print('094_NATIVE='+json.dumps(value))
'''


def capture(owner, folder, name, subject):
    text = host.base.gui_qa(owner, name, SCRIPT.replace("SUBJECT", repr(subject)), folder)
    return json.loads(next(line[11:] for line in text.splitlines() if line.startswith("094_NATIVE=")))


def without_appearance(state):
    return {key: value for key, value in state.items() if key not in {"meshes", "note"}} | {
        "meshes": {name: {key: part for key, part in row.items() if key not in {"materials", "material_indices"}}
                   for name, row in state["meshes"].items()}
    }
