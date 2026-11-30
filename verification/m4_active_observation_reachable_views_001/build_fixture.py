"""Author and reopen the one isolated native slit/closed fixture."""
from math import fsum, radians
from pathlib import Path
import struct
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from native_inputs import admission, verified
from owned_blender_peer import checked_native_interfaces

ORDER=('h13','h14')
GRID=2**24


def f32(value):
    return struct.unpack('f',struct.pack('f',value))[0]


def local_vertex(world, rotation, offset):
    # Use one common 2^-24 local grid so repeated corners stay common and the
    # native transform, rather than separately rounded world positions, defines faces.
    return tuple(f32(round(GRID*fsum(rotation[i][axis]*(world[i]-offset[i])
                       for i in range(3)))/GRID) for axis in range(3))


def main(root):
    import bpy
    start=time.perf_counter_ns()
    assert bpy.app.background
    paths,cases,args=admission(root)
    tr=stock.read(verified(paths['authored_reference_truth']))
    assert tr['h13']['rotation']==tr['h14']['rotation'] and tr['h13']['origin']==tr['h14']['origin']
    pose=tr['h13']
    rotation=pose['rotation']
    offset=pose['origin']
    angular=(radians(pose['tilt']),0.,radians(pose['yaw']))
    directory=root/'preflight/fixture'
    directory.mkdir(exist_ok=False)
    raw=directory/'stock_capture'
    raw.mkdir()
    layer_names={}
    created={}
    legacy=list(bpy.data.scenes)
    scenes={key:bpy.data.scenes.new('Scope '+key[1:]) for key in ORDER}
    for key,scene in scenes.items():
        scene.unit_settings.system='METRIC'
        scene.unit_settings.scale_length=1.
        scene.view_layers[0].name='Layer'
        layer_names[key]=[scene.name,scene.view_layers[0].name]
    stock_scene,_,_=checked_native_interfaces(paths['baseline'])
    all_shapes=cases['h14']['meshes']
    for i,data in enumerate(all_shapes):
        label=data['name']
        native_name,native_id=stock.unique_stock_position(label,13,i,len(all_shapes))
        vst=[local_vertex(w,rotation,offset) for w in data['vertices']]
        mesh=bpy.data.meshes.new(native_name)
        mesh.from_pydata(vst,[],data['faces'])
        mesh.update(calc_edges=True)
        assert not mesh.validate(verbose=False,clean_customdata=False)
        obj=bpy.data.objects.new(native_name,mesh)
        obj.rotation_mode='XYZ'
        obj.rotation_euler=angular
        obj.location=offset
        for key in ORDER if label!='J6' else ('h14',):
            scene=scenes[key]
            scene.collection.objects.link(obj)
            vis=next(row['visible_get'] for row in cases[key]['display_snapshot']['objects']
                     if row['host_id']==data['object_id'])
            bpy.context.window.scene=scene
            bpy.context.view_layer.update()
            obj.hide_set(not vis,view_layer=scene.view_layers[0])
        created[label]={'stock_name':native_name,'object_id':native_id,'origin_ordinal':i,
                        'native_local_vertices':vst,'visibility':label!='Component B'}
    bpy.context.window.scene=scenes['h13']
    bpy.context.window.view_layer=scenes['h13'].view_layers[0]
    for legacy_scene in legacy:
        bpy.data.scenes.remove(legacy_scene)
    for obj in list(bpy.data.objects):
        if not obj.users:
            bpy.data.objects.remove(obj)
    asset=directory/'main.blend'

    def capture(key):
        scene=bpy.data.scenes[layer_names[key][0]]
        bpy.context.window.scene=scene
        bpy.context.window.view_layer=scene.view_layers[layer_names[key][1]]
        bpy.context.view_layer.update()
        return stock_scene.capture_scene()

    def check(key,current):
        body=cases[key]
        shown={r['host_id']:r['visible_get'] for r in current['display_snapshot']['objects']}
        expected_view={r['host_id']:r['visible_get'] for r in body['display_snapshot']['objects']}
        assert body['unit']==current['unit']=='m' and body['coordinate_frame']==current['coordinate_frame']=='world'
        assert len(current['meshes'])==len(body['meshes'])
        result={}
        for expected,actual in zip(body['meshes'],current['meshes'],strict=True):
            mapping=created[expected['name']]
            assert (actual['name'],actual['object_id'])==(mapping['stock_name'],mapping['object_id'])
            assert expected['faces']==actual['faces'] and len(expected['vertices'])==len(actual['vertices'])
            assert expected_view[expected['object_id']]==shown[actual['object_id']]
            obj=bpy.data.objects[mapping['stock_name']]
            matrix=[list(row) for row in obj.matrix_world]
            stored=[tuple(row.co) for row in obj.data.vertices]
            assert stored==mapping['native_local_vertices']
            assert stock.world_points(stored,matrix)==actual['vertices']
            error=max(abs(x-y) for a,b in zip(actual['vertices'],expected['vertices'],strict=True)
                      for x,y in zip(a,b,strict=True))
            assert error<3e-7
            result[expected['name']]={'stock_name':actual['name'],'host_id':actual['object_id'],
                                    'ordered_faces':len(actual['faces']),'coordinate_max_error_m':error,
                                    'matrix_world_actual_f32':matrix,'visible':shown[actual['object_id']]}
        return result

    before={}
    for key in ORDER:
        value=capture(key)
        check(key,value)
        before[key]=value
        stock.save(raw/(key+'_presave.json'),value)
    capture('h13')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(asset),check_existing=False,compress=False)=={'FINISHED'}
    published=stock.pin(asset)
    assert bpy.ops.wm.open_mainfile(filepath=str(asset),load_ui=True,use_scripts=False)=={'FINISHED'}
    rows, captures={},{ }
    for key in ORDER:
        current=capture(key)
        rows[key]=check(key,current)
        assert stock.projection(current)==stock.projection(before[key])
        path=raw/(key+'.json')
        stock.save(path,current)
        captures[key]=stock.pin(path)
    assert stock.pin(asset)==published
    asset.chmod(0o444)
    stocks=stock.read(verified(paths['ordinary_rail_capture']))
    scope_file=directory/'SCENE_LAYERS.json'
    stock.save(scope_file,{'RAIL':['Scene',stocks['display_snapshot']['view_layer']['name']],**layer_names})
    fact=directory/'EXACT_NATIVE_PROJECTION.json'
    stock.save(fact,{'passed':True,'current_coordinates_not_archived_unrounded':True,
                     'construction_local_grid_denominator':GRID,'archive_object_role_map':rows,
                     'reopened_stock':captures,
                     'common_h13_h14_original_triangle_rows_and_geometry':'all shared native object data',
                     'additional_closed_object':'J6','source_cases':paths['cases']})
    out=directory/'AUTHORING.json'
    stock.save(out,{'passed':True,'authoring_Blender_processes':1,'authoring_saves':1,'same_process_reopens':1,
                    'actual_rasters':0,'native_slots':0,'model':0,'elapsed_ns':time.perf_counter_ns()-start,
                    'asset':published,'scopes':stock.pin(scope_file),'proof':stock.pin(fact),
                    'builder':stock.pin(__file__)})
    print(stock.pin(out))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
