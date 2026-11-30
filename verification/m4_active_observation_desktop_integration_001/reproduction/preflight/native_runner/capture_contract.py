"""Stock source comparison shared by native authoring, bridge and local oracles."""
import importlib.util
from hashlib import sha256
import json
from pathlib import Path
import sys
from math import sqrt


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with Path(path).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,allow_nan=False,indent=2)
        stream.write('\n')


def pin(path):
    path=Path(path).resolve(strict=True)
    data=path.read_bytes()
    return {'path':str(path),'sha256':sha256(data).hexdigest(),'bytes':len(data)}


def pinned(path,expected):
    actual=pin(path)
    require(expected==actual['sha256'],'frozen_source_hash_mismatch/'+str(path))
    return actual


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()


def projection(capture):
    display=capture['display_snapshot']
    return {'unit':capture['unit'],'source':capture['source'],'coordinate_frame':capture['coordinate_frame'],
            'meshes':capture['meshes'],
            'visibility':[{k:v for k,v in row.items() if k!='instance_id'} for row in display['objects']],
            'view_layer_name':display['view_layer']['name'],'display_status':display['status']}


def geometry_digest(capture):
    return digest(projection(capture))


def stock_order(capture):
    return [[row['name'],row['object_id']] for row in capture['meshes']]


def world_points(vertices,matrix):
    return [[sum(matrix[row][c]*p[c] for c in range(3))+matrix[row][3] for row in range(3)] for p in vertices]


def corner_sequence(meshes):
    return [[[mesh['vertices'][i] for i in row] for row in mesh['faces']] for mesh in meshes]


def unique_stock_position(name, case_index, ordinal, count):
    for nonce in range(4096):
        candidate=f'{name} {case_index:02X}{nonce:03X}'
        key=digest(['',candidate])
        if (int(key,16)*count >> 256)==ordinal:
            return candidate,'blender:'+key
    raise ValueError('could_not_assign_stable_stock_ordinal')


def rotation_axes(matrix):
    cols=[[matrix[r][c] for r in range(3)] for c in range(3)]
    a,b=([v/sqrt(sum(x*x for x in col)) for v in col] for col in cols[:2])
    dot=sum(x*y for x,y in zip(a,b,strict=True))
    second=[y-dot*x for x,y in zip(a,b,strict=True)]
    length=sqrt(sum(x*x for x in second))
    second=[x/length for x in second]
    third=[a[1]*second[2]-a[2]*second[1],a[2]*second[0]-a[0]*second[2],a[0]*second[1]-a[1]*second[0]]
    return [a,second,third]


def import_file(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module


def pinned_stock_host(known):
    manifest=read(known['baseline_custody']['path'])
    root=Path(manifest['installation']['path']).resolve(strict=True)
    bootstrap=root/'human_eye_plugin/verified_source_loader.py'
    expected=next(r['sha256'] for r in manifest['source_manifest'] if r['path']=='human_eye_plugin/verified_source_loader.py')
    pinned(bootstrap,expected)
    loader=import_file('human_eye_usability_fixture_loader',bootstrap)
    guard=loader.install(root,manifest['source_manifest'],bootstrap_module=loader)
    source=root/'human_eye_plugin/blender_host.py'
    spec=importlib.util.spec_from_file_location('human_eye_usability_fixture_blender_host',source)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    guard.exec_path(module,source)
    require(guard.verify_loaded(),'verified_loader_integrity_check_failed')
    return module.BlenderSceneHost(execution_metadata=True,identity_metadata=True)


def current_source(bpy):
    scene=bpy.context.scene
    graph=bpy.context.evaluated_depsgraph_get()
    def geometry(mesh,matrix):
        mesh.calc_loop_triangles()
        local=[list(v.co) for v in mesh.vertices]
        return {'vertices_local_m':local,'vertices_world':world_points(local,matrix),
                'triangles':[list(tri.vertices) for tri in mesh.loop_triangles]}
    rows=[]
    for obj in scene.objects:
        if obj.type!='MESH':
            require(obj.type=='EMPTY' and obj.parent is None and obj.data is None,'unexpected_non_mesh')
            continue
        live=obj.evaluated_get(graph)
        mesh=live.to_mesh()
        try:
            matrix=[list(row) for row in live.matrix_world]
            require(matrix==[list(row) for row in obj.matrix_world],'evaluated_frame_changed')
            rows.append({'name':obj.name,'native':geometry(obj.data,matrix),
                         'evaluated':geometry(mesh,matrix),'visible':obj.visible_get(),
                         'hidden_render':obj.hide_render,'matrix_world':matrix})
        finally:
            live.to_mesh_clear()
    return {'scene':scene.name,'scale_length':scene.unit_settings.scale_length,'frame':scene.frame_current,
            'subframe':scene.frame_subframe,'objects':rows}

