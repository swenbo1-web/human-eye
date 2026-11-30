"""Author the exact two revealed bounded-scanline cases in one isolated Blender file."""
from itertools import product
from math import fsum
from pathlib import Path
import struct
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from native_inputs import inputs,verified
from owned_blender_peer import checked_native_interfaces

ORDER=('v01','v02')
GRID=2**24


def f32(x):
    return struct.unpack('f',struct.pack('f',x))[0]


def local_vertex(world, rotation, offset):
    # All shared local plate corners use the same dyadic grid.
    return tuple(f32(round(GRID*fsum(rotation[i][axis]*(world[i]-offset[i])
                       for i in range(3)))/GRID) for axis in range(3))


def strict_enclosure(blocker,target):
    corners=blocker['vertices']
    bounds=[(min(c),max(c)) for c in zip(*corners,strict=True)]
    assert set(map(tuple,corners))==set(product(*bounds)) and len(corners)==8
    assert all(lo<point[i]<hi for point in target['vertices'] for i,(lo,hi) in enumerate(bounds))
    regular=[]
    for i,ranges in enumerate(bounds):
        for v in ranges:
            face=[tri for tri in blocker['faces'] if all(corners[j][i]==v for j in tri)]
            assert len(face)==2 and len(set(face[0]) | set(face[1]))==4
            diagonal=set(face[0]) & set(face[1])
            assert len(diagonal)==2
            a,b=[corners[j] for j in diagonal]
            assert all(a[j]!=b[j] for j in range(3) if j!=i)
            regular.extend(face)
    assert len(regular)==12 and set(map(tuple,regular))==set(map(tuple,blocker['faces']))
    return {'all_six_box_sides_exact':True,'strictly_inside':True,'world_bounds_m':bounds}


def main(root):
    import bpy
    from mathutils import Matrix
    begin=time.perf_counter_ns()
    assert bpy.app.background
    pins,docs,old=inputs(root)
    source=stock.read(verified(pins['parent_source_transform']))['h05']
    transform=stock.read(verified(pins['earlier_rotation']))['r02']['rotation']
    supplied=old['v01']['proper_rotation']
    axis=[[sum(supplied[i][k]*transform[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    rotation=[[sum(axis[i][k]*source['rotation'][k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    offset=[sum(axis[i][k]*source['origin'][k] for k in range(3)) for i in range(3)]
    directory=root/'preflight/fixture'
    directory.mkdir(exist_ok=False)
    raw=directory/'stock_capture'
    raw.mkdir()
    before_scenes=list(bpy.data.scenes)
    scenes={k:bpy.data.scenes.new('Scope '+k[1:]) for k in ORDER}
    scope_names={}
    for k,scene in scenes.items():
        scene.unit_settings.system='METRIC'
        scene.unit_settings.scale_length=1.
        scene.view_layers[0].name='Layer'
        scope_names[k]=[scene.name,scene.view_layers[0].name]
    provider,_,_=checked_native_interfaces(pins['baseline'])
    complete=docs['v02']['capture']['meshes']
    sealed=old['v02']['enclosure']
    assert sealed not in {m['name'] for m in docs['v01']['capture']['meshes']}
    local={}
    for shape in complete:
        name=shape['name']
        # The added closure is an axis-aligned world box after the archived
        # axis permutation. Shared source bodies retain the common affine pose.
        coordinates=([tuple(f32(x) for x in v) for v in shape['vertices']] if name==sealed else
                     [local_vertex(v,rotation,offset) for v in shape['vertices']])
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(coordinates,[],shape['faces'])
        mesh.update(calc_edges=True)
        assert not mesh.validate(verbose=False,clean_customdata=False)
        o=bpy.data.objects.new(name,mesh)
        assert o.name==name
        if name!=sealed:
            o.rotation_mode='QUATERNION'
            o.rotation_quaternion=Matrix(rotation).to_quaternion()
            o.location=offset
        if 'color_rgb' in shape:
            o.color=[c/255. for c in shape['color_rgb']]+[1.]
        for key in ('v02',) if name==sealed else ORDER:
            doc=docs[key]['capture']
            scene=scenes[key]
            scene.collection.objects.link(o)
            bpy.context.window.scene=scene
            bpy.context.view_layer.update()
            visible=next(row['visible_get'] for row in doc['display_snapshot']['objects']
                         if row['host_id']==shape['object_id'])
            o.hide_set(not visible,view_layer=scene.view_layers[0])
        local[name]=coordinates
    bpy.context.window.scene=scenes['v01']
    bpy.context.window.view_layer=scenes['v01'].view_layers[0]
    for s in before_scenes:
        bpy.data.scenes.remove(s)
    for o in list(bpy.data.objects):
        if not o.users:
            bpy.data.objects.remove(o)

    def capture(label):
        scene=bpy.data.scenes[scope_names[label][0]]
        bpy.context.window.scene=scene
        bpy.context.window.view_layer=scene.view_layers[scope_names[label][1]]
        bpy.context.view_layer.update()
        return provider.capture_scene()

    def validate(label,body):
        original=docs[label]['capture']
        assert body['unit']==original['unit']=='m' and body['coordinate_frame']==original['coordinate_frame']=='world'
        names={o['name']:(i,o) for i,o in enumerate(body['meshes'])}
        visible={r['host_id']:r['visible_get'] for r in body['display_snapshot']['objects']}
        old_visible={r['host_id']:r['visible_get'] for r in original['display_snapshot']['objects']}
        assert set(names)=={m['name'] for m in original['meshes']}
        report={}
        for prior_i,archived in enumerate(original['meshes']):
            name=archived['name']
            i,actual=names[name]
            assert archived['faces']==actual['faces']
            assert old_visible[archived['object_id']]==visible[actual['object_id']]
            o=bpy.data.objects[name]
            native_local=[tuple(v.co) for v in o.data.vertices]
            matrix=[list(row) for row in o.matrix_world]
            assert native_local==local[name] and stock.world_points(native_local,matrix)==actual['vertices']
            error=max(abs(x-y) for a,b in zip(actual['vertices'],archived['vertices'],strict=True)
                      for x,y in zip(a,b,strict=True))
            assert error<3e-7
            report[name]={'current_name':name,'old_object_id':archived['object_id'],'object_id':actual['object_id'],
                          'archived_index':prior_i,'stock_index':i,'maximum_coordinate_delta_m':error,
                          'matrix_world_actual_f32':matrix,'visible_get':visible[actual['object_id']],
                          'archived_source_color':archived.get('color_rgb'),'current_capture_color':actual['color_rgb'],
                          'source_triangle_rows':len(actual['faces'])}
        box=strict_enclosure(names[sealed][1],names[old[label]['target']][1]) if label=='v02' else None
        return {'objects':report,'fully_enclosed_geometric_proof':box,'target':old[label]['target'],
                'reference':old[label]['reference'],'source_triangle_index':0}

    before={}
    for label in ORDER:
        before[label]=capture(label)
        validate(label,before[label])
        stock.save(raw/f'{label}_presave.json',before[label])
    capture('v01')
    blend=directory/'main.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False,compress=False)=={'FINISHED'}
    asset=stock.pin(blend)
    assert bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=True,use_scripts=False)=={'FINISHED'}
    proof,scenarios={},{}
    for label in ORDER:
        actual=capture(label)
        proof[label]=validate(label,actual)
        assert stock.projection(actual)==stock.projection(before[label])
        path=raw/f'{label}.json'
        stock.save(path,actual)
        scenarios[label]=stock.pin(path)
    assert stock.pin(blend)==asset
    blend.chmod(0o444)
    scene=directory/'SCENE_LAYERS.json'
    result=directory/'EXACT_NATIVE_PROJECTION.json'
    rail=stock.read(verified(pins['ordinary_rail_capture']))
    stock.save(scene,{'RAIL':['Scene',rail['display_snapshot']['view_layer']['name']],**scope_names})
    stock.save(result,{'passed':True,'source_cases':pins['revealed'],'stock':scenarios,'roles':proof,
                       'common_local_dyadic_denominator':GRID,
                       'archived_poses_used_as_runtime_request_input':False})
    a=directory/'AUTHORING.json'
    stock.save(a,{'passed':True,'new_Blender_authoring_processes':1,'save_count':1,'same_process_reopens':1,
                  'formally_registered_slots':0,'actual_rasters':0,'model':0,'elapsed_ns':time.perf_counter_ns()-begin,
                  'asset':asset,'proof':stock.pin(result),'scopes':stock.pin(scene),'builder':stock.pin(__file__)})
    print(stock.pin(a))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
