"""037 offline native save/reopen QA. No product, renderer, add-on or callback."""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix

RAW=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native').resolve()


def artifact(path):
    path=Path(path).resolve(strict=True);raw=path.read_bytes()
    return {'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}


def write(path,doc):
    path=Path(path).resolve();assert path.is_relative_to(RAW)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8',newline='\n') as stream:
        json.dump(doc,stream,allow_nan=False,separators=(',',':'));stream.write('\n')
    return artifact(path)


def matrix(obj):return [[float(x) for x in row] for row in obj.matrix_world]


def mesh_data(mesh,transform,scale):
    mesh.calc_loop_triangles()
    vertices=[[float(x) for x in vertex.co] for vertex in mesh.vertices]
    world=[[scale*(sum(transform[r][c]*p[c] for c in range(3))+transform[r][3]) for r in range(3)] for p in vertices]
    assert all(math.isfinite(x) for row in vertices+world for x in row)
    triangles=[[int(x) for x in tri.vertices] for tri in mesh.loop_triangles]
    polygon_ids=[int(tri.polygon_index) for tri in mesh.loop_triangles]
    return {'vertices':vertices,'vertices_local':vertices,'vertices_world_m':world,'triangles':triangles,
        'triangle_polygons':polygon_ids,'source_vertex_ids':list(range(len(vertices))),
        'source_triangle_ids':list(range(len(triangles))),
        'polygons':[[int(x) for x in poly.vertices] for poly in mesh.polygons],
        'polygon_loop_start':[int(p.loop_start) for p in mesh.polygons],
        'polygon_loop_total':[int(p.loop_total) for p in mesh.polygons],
        'loop_vertex_indices':[int(loop.vertex_index) for loop in mesh.loops],
        'edges':[[int(x) for x in edge.vertices] for edge in mesh.edges]}


def snapshot():
    scene=bpy.context.scene;scale=float(scene.unit_settings.scale_length)
    assert scene.frame_current==1 and float(scene.frame_subframe)==0 and scale==1.
    graph=bpy.context.evaluated_depsgraph_get();objects=[];settings=[]
    for index,obj in enumerate(scene.objects):
        settings.append({'name':obj.name,'type':obj.type,'matrix_world':matrix(obj),
            'parent':obj.parent.name if obj.parent else None,'hide_viewport':bool(obj.hide_viewport),
            'hide_render':bool(obj.hide_render),'hide_get':bool(obj.hide_get()),'display_type':obj.display_type,
            'modifiers':[[m.name,m.type] for m in obj.modifiers],
            'collections':[c.name for c in obj.users_collection]})
        if obj.type!='MESH':continue
        native=mesh_data(obj.data,matrix(obj),scale)
        evaluated_obj=obj.evaluated_get(graph);em=matrix(evaluated_obj)
        mesh=evaluated_obj.to_mesh(preserve_all_data_layers=True,depsgraph=graph)
        try:evaluated=mesh_data(mesh,em,scale)
        finally:evaluated_obj.to_mesh_clear()
        assert native['vertices']==evaluated['vertices']
        assert native['triangles']==evaluated['triangles'] and native['triangle_polygons']==evaluated['triangle_polygons']
        library=str(getattr(getattr(obj,'library',None),'filepath',''))
        oid='blender:'+hashlib.sha256(json.dumps([library,obj.name_full],sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
        objects.append({'name':obj.name,'name_full':obj.name_full,'object_id':oid,'source_object_index':index,
            'instance_id':str(getattr(obj,'session_uid',obj.as_pointer())),
            'matrix_world':em,'native_matrix_world':matrix(obj),'native':native,'evaluated':evaluated,
            'native_evaluated_row_correspondence':True})
    return {'schema':'037-native-snapshot-v1','source':{'kind':'actual_offline_owned_Blender_native',
        'pid':os.getpid(),'asset_sha256':artifact(bpy.data.filepath)['sha256'],'blend':artifact(bpy.data.filepath),
        'frame':int(scene.frame_current),'subframe':float(scene.frame_subframe),'scale_length':scale,
        'scene':scene.name,'view_layer':bpy.context.view_layer.name,'coordinate_frame':'world','unit':'m',
        'world_forward_map':'binary64 Python sum of actual matrix_world * native float32-promoted local coordinates, then scale_length',
        'binary_path':bpy.app.binary_path,'version':bpy.app.version_string,'background':bool(bpy.app.background)},
        'objects':objects,'scene':{'objects':settings,'unit_settings':{'system':scene.unit_settings.system,
            'scale_length':scale,'length_unit':scene.unit_settings.length_unit},
            'render_engine':scene.render.engine,'render_filepath':scene.render.filepath,
            'active_camera':scene.camera.name if scene.camera else None},
        'native_order':'actual scene object / vertex / edge / polygon / loop / calc_loop_triangles order; no dedup or sorting'}


def arrays(doc):
    result={};manifest=[]
    for index,obj in enumerate(doc['objects']):
        key=f'o{index:04d}';manifest.append({'prefix':key,'name':obj['name'],'object_id':obj['object_id']})
        result[key+'_matrix_world_f64']=np.asarray(obj['matrix_world'],dtype='<f8')
        for kind in ('native','evaluated'):
            mesh=obj[kind];prefix=key+'_'+kind+'_'
            for field in ('vertices','vertices_world_m'):
                result[prefix+field+'_f64']=np.asarray(mesh[field],dtype='<f8')
            for field in ('triangles','triangle_polygons','source_vertex_ids','source_triangle_ids',
                          'polygon_loop_start','polygon_loop_total','loop_vertex_indices','edges'):
                result[prefix+field+'_i64']=np.asarray(mesh[field],dtype='<i8')
    result['object_manifest_json_utf8']=np.frombuffer(json.dumps(manifest,separators=(',',':')).encode(),dtype=np.uint8)
    return result,manifest


def check_change(before,after,names,action):
    old={o['name']:o for o in before['objects']};new={o['name']:o for o in after['objects']}
    assert list(old)==list(new)
    for name in old:
        for kind in ('native','evaluated'):
            assert {k:v for k,v in old[name][kind].items() if k!='vertices_world_m'}=={
                k:v for k,v in new[name][kind].items() if k!='vertices_world_m'}
        if name not in names:
            assert old[name]['matrix_world']==new[name]['matrix_world']
            assert old[name]['evaluated']['vertices_world_m']==new[name]['evaluated']['vertices_world_m']
    old_scene={o['name']:o for o in before['scene']['objects']};new_scene={o['name']:o for o in after['scene']['objects']}
    assert old_scene.keys()==new_scene.keys()
    for name in old_scene:
        a=dict(old_scene[name]);b=dict(new_scene[name])
        if name in names:a.pop('matrix_world');b.pop('matrix_world')
        assert a==b,(name,action)
    assert {k:v for k,v in before['scene'].items() if k!='objects'}=={k:v for k,v in after['scene'].items() if k!='objects'}


def main(job_path):
    started=time.perf_counter_ns();job=json.loads(Path(job_path).read_bytes())
    assert Path(bpy.data.filepath).resolve()==Path(job['input']['path']).resolve()
    assert artifact(bpy.data.filepath)['sha256']==job['input']['sha256']
    assert bpy.app.background is True
    action=job['action'];before=snapshot();operation={}
    if action in ('rotate','translate'):
        output=Path(job['output_blend']).resolve();assert output.is_relative_to(RAW) and not output.exists()
        names=job['names'];assert len(set(names))==len(names)
        before_matrices={name:matrix(bpy.data.objects[name]) for name in names}
        if action=='rotate':
            assert names==['Obj_014','Obj_003'] and job['degrees']==30
            rotation=Matrix.Rotation(math.radians(30.),4,'Z')
            for name in names:bpy.data.objects[name].matrix_world=rotation@bpy.data.objects[name].matrix_world
            operation={'type':'one world-origin left multiplication Rz(+30deg)','rotation_matrix':[[float(x) for x in row] for row in rotation]}
        else:
            assert len(names)==1 and job['delta_numerator']==1 and job['delta_denominator'] in (4096,1024)
            delta=1/job['delta_denominator'];name=names[0];obj=bpy.data.objects[name]
            # Both fixed assets are independent/unparented. Editing only the
            # location component preserves the stored rotation/scale exactly.
            assert obj.parent is None and float(obj.location.z)==float(obj.matrix_world[2][3])
            obj.location.z+=delta
            operation={'type':'world +Z translation','numerator':1,'denominator':job['delta_denominator']}
        bpy.context.view_layer.update();after=snapshot()
        check_change(before,after,names,action)
        if action=='translate':
            actual=matrix(bpy.data.objects[names[0]]);prior=before_matrices[names[0]]
            assert all(actual[r][c]-prior[r][c]==(1/job['delta_denominator'] if (r,c)==(2,3) else 0.) for r in range(4) for c in range(4))
        operation.update(before_matrices=before_matrices,after_matrices={name:matrix(bpy.data.objects[name]) for name in names})
        write(job['before_snapshot'],before)
        output.parent.mkdir(parents=True,exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=False)
        assert output.exists() and Path(bpy.data.filepath).resolve()==output
        capture=snapshot()
    else:
        assert action=='capture';capture=before
    snap=write(job['snapshot'],capture)
    data,manifest=arrays(capture);npz=Path(job['npz']).resolve();assert npz.is_relative_to(RAW) and not npz.exists()
    with npz.open('xb') as stream:np.savez_compressed(stream,**data)
    receipt={'status':'pass','action':action,'job':artifact(job_path),'worker':artifact(__file__),
        'pid':os.getpid(),'input':job['input'],'output_blend':artifact(job['output_blend']) if action!='capture' else None,
        'snapshot':snap,'npz':artifact(npz),'npz_object_manifest':manifest,'npz_keys':list(data),
        'operation':operation,'input_file_unchanged':artifact(job['input']['path'])==job['input'],
        'fresh_process_direct_open':True,'background':bool(bpy.app.background),
        'wall_ns':time.perf_counter_ns()-started}
    write(job['worker_receipt'],receipt)


if __name__=='__main__':main(sys.argv[sys.argv.index('--')+1])
