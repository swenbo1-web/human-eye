"""Run inside a fresh Blender on a temporary copy. Toggle the stored draft and check actual arrays."""

import hashlib
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np


def column(collection, field, width, dtype):
    a = np.empty(len(collection)*width, dtype=dtype)
    collection.foreach_get(field, a)
    return a.reshape(-1, width)


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def corner_rows(mesh):
    attr = mesh.attributes['custom_normal']
    prop = next(p for p in ['value', 'vector'] if p in attr.data[0].bl_rna.properties)
    return prop, np.array([tuple(getattr(item,prop)) for item in attr.data], dtype=np.int16)


def field(mesh):
    return column(mesh.corner_normals, 'vector', 3, np.float32)


def angles(a,b):
    a,b = a.astype(float), b.astype(float)
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b), axis=1), (a*b).sum(axis=1)))


def local_experiment(obj, inputs):
    # These meshes have no users and never enter the scene, the saved draft or its render.
    donor, sample = obj.data.copy(), obj.data.copy()
    try:
        sample.calc_loop_triangles()
        actual = column(sample.loops, 'vertex_index', 1, np.int32).ravel()
        topology = column(sample.loop_triangles, 'vertices', 3, np.int32)
        source = np.load(inputs['prior_native'])
        assert np.array_equal(source['corners'], actual)
        assert np.array_equal(source['start'],column(sample.polygons,'loop_start',1,np.int32).ravel())
        assert np.array_equal(source['total'],column(sample.polygons,'loop_total',1,np.int32).ravel())
        assert np.array_equal(source['slots'],column(sample.polygons,'material_index',1,np.int32).ravel())
        tri = topology[50570]
        different = (source['faces']!=topology).any(axis=1)
        assert np.array_equal(tri,source['faces'][50570]) and not np.isin(topology[different],tri).any()
        allowed = set(inputs['transition_ids'])-set(inputs['lid_ids'])-set(inputs['contralateral_ids'])
        assert set(tri) <= allowed
        mask = np.isin(actual,tri)
        totals = column(sample.polygons, 'loop_total',1,np.int32).ravel()
        mats = np.repeat(column(sample.polygons,'material_index',1,np.int32).ravel(),totals)
        assert np.isin(mats[mask], inputs['skin_slots']).all()
        original = field(sample)
        requested = original.copy()
        requested[mask] = source['normal'][mask]
        prop, saved = corner_rows(sample)
        edge_flags = column(sample.edges,'use_edge_sharp',1,np.bool_)
        donor.normals_split_custom_set(requested.tolist())
        _, encoded = corner_rows(donor)
        sharp_diff = int(np.any(column(donor.edges,'use_edge_sharp',1,np.bool_)!=edge_flags,axis=1).sum())
        rows = np.flatnonzero(mask)
        def put(mesh, raw):
            for i in rows:
                setattr(mesh.attributes['custom_normal'].data[int(i)],prop,tuple(int(v) for v in raw[i]))
            mesh.update()
        put(sample, encoded)
        actual_normals = field(sample)
        _, local_raw = corner_rows(sample)
        assert np.array_equal(saved[~mask],local_raw[~mask])
        assert np.array_equal(edge_flags,column(sample.edges,'use_edge_sharp',1,np.bool_))
        put(sample,saved)
        _, restored = corner_rows(sample)
        assert np.array_equal(restored,saved) and np.array_equal(original,field(sample))
        before = angles(original[mask], requested[mask])
        after = angles(actual_normals[mask], requested[mask])
        return {'anchor_triangle':50570, 'vertices':tri.tolist(), 'selected_corners':len(rows),
                'historical_retessellated_triangle_rows_elsewhere':int(different.sum()),
                'total_corners':len(mask), 'donor_bulk_changed_raw_outside':int(np.any(encoded[~mask]!=saved[~mask],axis=1).sum()),
                'donor_sharp_edge_differences':sharp_diff, 'selected_rows_changed':int(np.any(local_raw[mask]!=saved[mask],axis=1).sum()),
                'single_row_writes_raw_changed_outside':0, 'resolved_changed_outside':int(np.any(actual_normals[~mask]!=original[~mask],axis=1).sum()),
                'resolved_changed_inside':int(np.any(actual_normals[mask]!=original[mask],axis=1).sum()),
                'prior_vs_original_max_deg':float(before.max()), 'prior_vs_local_max_deg':float(after.max()),
                'restored_raw_and_resolved_exact':True, 'basis':'unlinked copy of the authored base mesh; no scene edit, image or product inference'}
    finally:
        bpy.data.meshes.remove(donor)
        bpy.data.meshes.remove(sample)


def main(job):
    obj = bpy.context.scene.objects[job['object']]
    if obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    block = obj.data.shape_keys.key_blocks[job['key']]
    assert block.value == 1
    expected = np.load(job['expected'])
    baseline = np.load(job['baseline'])
    def capture():
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        owner = obj.evaluated_get(dg)
        m = owner.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
        try:
            m.calc_loop_triangles()
            assert np.array_equal(column(m.loop_triangles,'vertices',3,np.int32),expected['faces'])
            return column(m.vertices,'co',3,np.float32),field(m)
        finally:
            owner.to_mesh_clear()
    states = []
    for v, reference in [(1,expected),(0,baseline),(1,expected)]:
        block.value = v
        xyz,n = capture()
        assert np.array_equal(xyz,reference['points']) and np.array_equal(n,reference['normals'])
        states.append({'value':v, 'coordinates_sha256':digest(xyz),'resolved_normals_sha256':digest(n)})
    result = {'pid':os.getpid(),'blender':bpy.app.version_string,'object':obj.name,'states':states}
    if 'pilot' in job:
        result['detached_normal_test'] = local_experiment(obj,job['pilot'])
        xyz,n = capture()
        assert np.array_equal(xyz,expected['points']) and np.array_equal(n,expected['normals'])
    Path(job['output']).write_text(json.dumps(result,indent=2),encoding='utf8')


main(json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_bytes()))
