"""Run in Blender on a temporary copy. Test the native checkbox before and after a new local edit."""

import hashlib
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np


def array(coll, field, n, dtype):
    v = np.empty(len(coll)*n, dtype=dtype)
    coll.foreach_get(field, v)
    return v.reshape(-1,n)


def digest(v):
    return hashlib.sha256(v.tobytes()).hexdigest()


def snapshot(obj):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    owner = obj.evaluated_get(graph)
    m = owner.to_mesh(preserve_all_data_layers=True,depsgraph=graph)
    try:
        m.calc_loop_triangles()
        raw = m.attributes.get('custom_normal')
        stored = array(raw.data,'value',2,np.int32).astype(np.int16) if raw else None
        return {'coords':array(m.vertices,'co',3,np.float32), 'corners':array(m.loops,'vertex_index',1,np.int32).ravel(),
                'triangles':array(m.loop_triangles,'vertices',3,np.int32),'normals':array(m.corner_normals,'vector',3,np.float32),
                'sharp':array(m.edges,'use_edge_sharp',1,np.bool_), 'raw':stored,
                'base_uv':{s.name:digest(array(s.uv,'vector',2,np.float32)) for s in m.uv_layers}}
    finally:
        owner.to_mesh_clear()


def switch(obj, m, enabled):
    s = m.node_group.interface.items_tree['Local Shading']
    getattr(m.properties.inputs,s.identifier).value = enabled
    obj.update_tag()
    bpy.context.view_layer.update()


def compare_fields(before, after):
    assert before['base_uv']==after['base_uv']
    for k in ['coords','triangles','sharp','corners']:
        assert np.array_equal(after[k],before[k])
    changed = np.flatnonzero(np.any(before['normals']!=after['normals'],axis=1))
    stored = np.flatnonzero(np.any(before['raw']!=after['raw'],axis=1))
    assert np.array_equal(stored,changed)
    return changed


def world_motion(obj, before, after, idx):
    matrix = np.asarray(obj.matrix_world, dtype=float)[:3,:3]
    delta = (after['coords'].astype(float)-before['coords'].astype(float)) @ matrix.T
    return {'world_mm':float(np.linalg.norm(delta[idx])*1000*bpy.context.scene.unit_settings.scale_length),
            'changed_points':int(np.any(delta!=0,axis=1).sum())}


def native_transfer(obj, m, after, loops, before, new_key, index):
    # Compare an existing Blender modifier on the private test object. It does not enter the deliverable.
    donor, = [n.inputs['Object'].default_value for n in m.node_group.nodes if n.bl_idname=='GeometryNodeObjectInfo']
    switch(obj,m,False)
    new_key.value = 0
    grp = obj.vertex_groups.new(name='M6 review shading extent')
    grp.add(np.unique(after['corners'][loops]).tolist(),1,'REPLACE')
    tr = obj.modifiers.new('M6 review native corner transfer','DATA_TRANSFER')
    tr.object = donor
    tr.use_object_transform = False
    tr.use_loop_data = True
    tr.data_types_loops = {'CUSTOM_NORMAL'}
    tr.loop_mapping = 'TOPOLOGY'
    tr.vertex_group = grp.name
    obj.update_tag()
    converted = snapshot(obj)
    outside = np.ones(len(after['normals']),dtype=bool)
    outside[loops] = False
    def angle(a,b):
        a,b = a.astype(float),b.astype(float)
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),(a*b).sum(axis=1)))
    target_error = angle(after['normals'][loops],converted['normals'][loops])
    original_error = angle(after['normals'][loops],before['normals'][loops])
    new_key.value = 1
    edited = snapshot(obj)
    row = {'untouched_geometry_baseline':np.array_equal(before['coords'],converted['coords']),
           'next_key_motion':world_motion(obj,converted,edited,index),'max_angle_to_registered_on_deg':float(target_error.max()),
           'before_max_angle_to_registered_on_deg':float(original_error.max()),
           'changed_resolved_outside':int(np.any(converted['normals'][outside]!=before['normals'][outside],axis=1).sum()),
           'changed_raw_outside':int(np.any(converted['raw'][outside]!=before['raw'][outside],axis=1).sum()) if converted['raw'] is not None else None,
           'changed_sharp_edges':int(np.sum(converted['sharp']!=before['sharp'])),
           'max_resolved_angular_change_outside_deg':float(angle(before['normals'][outside],converted['normals'][outside]).max())}
    obj.modifiers.remove(tr)
    obj.vertex_groups.remove(grp)
    return row


def local_storage_control(obj, modifier, selected, original, corrected, new_key, vertex, displaced):
    # This is an in-memory feasibility test on the disposable object, with its former layer disabled.
    switch(obj,modifier,False)
    displaced.show_viewport = False
    new_key.value = 0
    attr = obj.data.attributes['custom_normal']
    saved = {int(i):tuple(attr.data[int(i)].value) for i in selected}
    for i in selected:
        attr.data[int(i)].value = tuple(map(int,corrected['raw'][i]))
    obj.data.update()
    amended = snapshot(obj)
    outside = np.ones(len(amended['normals']),dtype=bool)
    outside[selected] = False
    same = lambda a,b: bool(np.array_equal(a,b))
    result = {'registered_full_mesh_positions_exact':same(amended['coords'],original['coords']),
              'registered_selected_raw_exact':same(amended['raw'][selected],corrected['raw'][selected]),
              'registered_selected_directions_exact':same(amended['normals'][selected],corrected['normals'][selected]),
              'registered_outside_raw_exact':same(amended['raw'][outside],original['raw'][outside]),
              'registered_outside_directions_exact':same(amended['normals'][outside],original['normals'][outside])}
    new_key.value = 1
    with_key = snapshot(obj)
    result['next_key_motion'] = world_motion(obj,amended,with_key,vertex)
    new_key.value = 0
    displaced.show_viewport = True
    with_displace = snapshot(obj)
    result['upstream_displace_motion'] = world_motion(obj,amended,with_displace,vertex)
    for i,raw in saved.items():
        attr.data[i].value = raw
    obj.data.update()
    reverted = snapshot(obj)
    result['undo_preserves_user_displace'] = same(with_displace['coords'],reverted['coords'])
    displaced.show_viewport = False
    base = snapshot(obj)
    result['raw_and_directions_restore_at_registered_state'] = all(same(base[k],original[k]) for k in ('raw','normals','coords'))
    return result


def main(job):
    scene = bpy.context.scene
    obj=scene.objects[job['object']]
    m = obj.modifiers['Human Eye · Local Shading']
    switch(obj,m,True)
    initial = snapshot(obj)
    switch(obj,m,False)
    off = snapshot(obj)
    loops=compare_fields(off,initial)
    switch(obj,m,True)
    on = snapshot(obj)
    for k in ['coords','raw','normals']:
        assert np.array_equal(initial[k],on[k])
    assert len(loops)==job['expected_corners']
    if job['lane']=='wind':
        lift, = [k for k in obj.data.shape_keys.key_blocks if 'Local Lift' in k.name]
        lift.value=0
        off_shape_on_normals = snapshot(obj)
        switch(obj,m,False)
        off_shape_off_normals = snapshot(obj)
        assert np.array_equal(off_shape_on_normals['coords'],off_shape_off_normals['coords'])
        established_shape = int(np.any(off_shape_off_normals['coords']!=initial['coords'],axis=1).sum())
        lift.value=1
    else:
        established_shape = None
    switch(obj,m,False)
    # Use a same-material source polygon at 60 mm from the registered triangle, in the next editing session.
    vm = np.asarray(obj.matrix_world,dtype=float)[:3,:3]
    world = off['coords'] @ vm.T * (1000.*scene.unit_settings.scale_length)
    vertices = off['triangles'][job['triangle']]
    obj.data.calc_loop_triangles()
    tri_mats = np.array([t.material_index for t in obj.data.loop_triangles])
    candidates = np.unique(off['triangles'][tri_mats==tri_mats[job['triangle']]])
    distances = np.linalg.norm(world-world[vertices].mean(axis=0),axis=1)
    index = int(candidates[np.argmin(abs(distances[candidates]-60))])
    assert distances[index]>25 and index not in set(off['corners'][loops])
    if obj.data.shape_keys is None:
        obj.shape_key_add(name='Basis',from_mix=False)
    new_key=obj.shape_key_add(name='M6 review distant expression',from_mix=False)
    new_key.relative_key=obj.data.shape_keys.reference_key
    displacement=np.linalg.solve(vm,[.001/scene.unit_settings.scale_length,0.,0.])
    original_co=np.array(new_key.relative_key.data[index].co)
    new_key.data[index].co=original_co+displacement
    new_key.value=1
    with_key_off = snapshot(obj)
    switch(obj,m,True)
    with_key_on = snapshot(obj)
    switch(obj,m,False)
    with_key_off_again=snapshot(obj)
    assert np.array_equal(with_key_off['coords'],with_key_off_again['coords'])
    assert abs(world_motion(obj,off,with_key_off,index)['world_mm']-1)<.001
    result={'editable_object':obj.name,'pid':os.getpid(),'source_points':len(world),
            'registered_state_unchanged_outside_actual_corners':int(len(off['corners'])-len(loops)),
            'changed_corners':loops.tolist(), 'registered_states_geometries_exact':True,
            'existing_lift_geometry_key_toggles_points':established_shape,
            'next_edit_vertex':index,'distance_to_eye_mm':float(distances[index]),
            'new_key_on_shading_off':world_motion(obj,off,with_key_off,index),
            'new_key_on_shading_on':world_motion(obj,initial,with_key_on,index),
            'new_key_stored_value':new_key.value,'off_again_exact':True}
    result['native_transfer_control']=native_transfer(obj,m,initial,loops,off,new_key,index)
    # Upstream editing via a native modifier, independent of key drivers.
    new_key.value=0
    grp = obj.vertex_groups.new(name='M6 review distant edit')
    grp.add([index],1.0,'REPLACE')
    d = obj.modifiers.new('M6 review upstream sculpt','DISPLACE')
    d.vertex_group, d.direction, d.strength, d.mid_level = grp.name,'X',.001,0.
    obj.modifiers.move(len(obj.modifiers)-1,0)
    switch(obj,m,False)
    dis_off = snapshot(obj)
    switch(obj,m,True)
    dis_on = snapshot(obj)
    result['upstream_displace_shading_off']=world_motion(obj,off,dis_off,index)
    result['upstream_displace_shading_on']=world_motion(obj,initial,dis_on,index)
    assert result['upstream_displace_shading_off']['world_mm']>0
    result['local_storage_control']=local_storage_control(obj,m,loops,off,initial,new_key,index,d)
    # Private input on disk is never saved. Its untouched hash is checked by the outer script.
    Path(job['output']).write_text(json.dumps(result,indent=2),encoding='utf8',newline='\n')


main(json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_bytes()))
