"""Run inside a fresh Blender on copies of the two files saved after ordinary user edits."""

import hashlib
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np


def field(collection, name, width, dtype):
    values = np.empty(len(collection)*width, dtype=dtype)
    collection.foreach_get(name, values)
    return values.reshape(-1,width)


def snapshot(obj):
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    owner = obj.evaluated_get(deps)
    m = owner.to_mesh(preserve_all_data_layers=True,depsgraph=deps)
    try:
        m.calc_loop_triangles()
        return {
            'position':field(m.vertices,'co',3,np.float32),
            'normals':field(m.corner_normals,'vector',3,np.float32),
            'encoding':field(m.attributes['custom_normal'].data,'value',2,np.int32),
            'loops':field(m.loops,'vertex_index',1,np.int32),
            'triangles':field(m.loop_triangles,'vertices',3,np.int32),
            'hard':field(m.edges,'use_edge_sharp',1,np.bool_),
            'uv':{u.name:hashlib.sha256(field(u.uv,'vector',2,np.float32).tobytes()).hexdigest() for u in m.uv_layers},
        }
    finally:
        owner.to_mesh_clear()


def collect_states(obj, key, displace):
    result = {}
    for name,key_value,modifier_enabled in [('plain',0,False),('key',1,False),('displace',0,True),('both',1,True)]:
        key.value = key_value
        displace.show_viewport = modifier_enabled
        result[name] = snapshot(obj)
    return result


def run(job):
    obj = bpy.context.scene.objects[job['object']]
    key = obj.data.shape_keys.key_blocks['Review · Distant expression']
    displace = obj.modifiers['Review · 1 mm displace']
    assert 'human_eye_local_shading_control' not in sys.modules and key.value == 1 and displace.show_viewport
    assert not any(m.type=='NODES' and 'Local Shading' in m.name for m in obj.modifiers)
    started = snapshot(obj)
    on = collect_states(obj,key,displace)
    assert np.array_equal(started['position'],on['both']['position'])
    # Register the exact two scripts from the sealed optional UI ZIP in this temporary process only.
    sys.path.insert(0, job['zip'])
    import human_eye_local_shading_control as ui
    ui.register()
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.human_eye_local_shading(enable=False) == {'FINISHED'}
    off = collect_states(obj,key,displace)
    assert bpy.ops.object.human_eye_local_shading(enable=True) == {'FINISHED'}
    again = snapshot(obj)
    for prop in ('position','encoding','normals','triangles'):
        assert np.array_equal(again[prop],started[prop])
    scope = np.array(job['permitted'],dtype=int)
    outside = np.ones(len(started['loops']),dtype=bool)
    outside[scope]=False
    results={}
    for name,a in on.items():
        b=off[name]
        for prop in ('position','loops','triangles','hard'):
            assert np.array_equal(a[prop],b[prop])
        assert a['uv']==b['uv']
        for prop in ('normals','encoding'):
            assert np.array_equal(a[prop][outside],b[prop][outside])
        displacement = (a['position'].astype(float)-on['plain']['position'].astype(float))
        changed = np.flatnonzero(np.any(displacement!=0,axis=1))
        world = np.asarray(obj.matrix_world)[:3,:3] @ displacement[job['vertex']]
        value = float(np.linalg.norm(world))*1000*bpy.context.scene.unit_settings.scale_length
        if name not in ('plain','both'):
            assert changed.tolist()==[job['vertex']] and abs(value-1)<.002
        results[name]={'vertex_motion_mm':value,'moved_count':len(changed),'written_corners':int(np.any(a['encoding']!=b['encoding'],axis=1).sum())}
        assert results[name]['written_corners']==len(scope)
    ui.unregister()
    return {'pid':os.getpid(), 'vertices':len(started['position']), 'outside_corners':int(outside.sum()),
            'stored_together_before_registering_addon':True,'states':results,'restore_exact':True}


job=json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_bytes())
Path(job['output']).write_text(json.dumps(run(job),indent=2),encoding='utf8')
