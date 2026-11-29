"""Save and reopen seven sealed scenarios once in one Blender fixture."""
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent/'m4_nearest_focus_straight_crease_001/build_fixture.py'
spec = importlib.util.spec_from_file_location('straight_crease_fixture_helpers', PREVIOUS)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
aperture = prior.aperture
pin, save, require, read = prior.pin, prior.save, prior.require, prior.read
BATCH = 'M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'
RETAINED = 'M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'
PLAN = '08b7af51c7a061562917854777aaf5976016d36b8d964b633a3c24edb9625d18'
GEOMETRY = 'CAMERA_ALLOCATION_GEOMETRY.json'
HOLDOUTS = {
    't18': ('review/admin/holdout_inputs/t18.json', '2fe83e9ccff4c243f9ef8f5a7268f955709dc1cede702f311e52f546ac53871a'),
    't13': ('review/admin/holdout_inputs/t13.json', 'b555a2e121e8d5cec6212ead945d4561721f650e3a16e230277d08eed2508ce8'),
    't09': ('review/admin/holdout_inputs/t09.json', '48a9b7d4df2b18aee1394ab3719857b19b371e9b6aafb6dc33eb4188e0193f42'),
    'a12': ('preflight/fixture/sealed_holdout/a12.json', '301ccc331f958c80ddebe8e64bbb89d2f7f14a4299d3b88f30c8825e70e963b9'),
    'THRESHOLD': ('preflight/fixture/sealed_holdout/THRESHOLD.json', '70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6'),
}
CHANNELS = tuple(HOLDOUTS)
PLACEMENT = {label:('' if label=='t18' else ' '+label.lower(), [0,0,0]) for label in CHANNELS}
SCOPES = (*CHANNELS, 'VISIBLE', 'SEALED')
CASES = ('t18', 't18_WARM', 't18_NO_IMAGE', 't13', 't09', 'a12', 'THRESHOLD', 'VISIBLE', 'SEALED')
HISTORICAL_ROWS = {
    't18': ('6650248f861f3b1607e8e1bd1de1e057592a5cebe9ccffade561ec45c3367e72',
            '16b744c60b8814b5d66e608ea7fb2762710f158e7643fabd2895d4c19e6606ac',
            '884556c6bbe981de39d5d4bd72403abf8e08fd28a5622e0d90ceac905ad31c73',
            '3cec55ecfe5f65243cec08111d43ef814b42b8994a9cd987946826a2cfb9824e', 'NORMAL', [4,0,1], 99),
    't13': ('23f7783a28a316a7d29e91cd29bd8b1f618305ee9b8de657eef6e7756e82c3e0',
            '416588af586dc526aeabf6cbed9ec88663d3f91a6fcedef718238312c5eb6915',
            '8926182a0d64a1d103a660eb04ea15ff4e22f14b3f4d81b7998ca81e572e0e86',
            '760a384e3acd7c4d3c21e2f1be8f1054012577bbbb1b48375de28b3188ea4bff', 'RECTANGULAR_CHANNEL_2', [0,0,16], 16),
    't09': ('e30bc719628bf9b61d5c10734a6b5efe6ffe1854943a32693d50955282638d59',
            '8fdd09212abcde982e119019a85c44fbcdec1fcacef41d65c44b0c0990eb4735',
            '9c7cbe5cf96aa927f118942be7191290e6debca4a140d067659f667356c3047e',
            '43d371143a5504226ff6fb702c27ed1cd955514819f1c90f5d98e2a0b299c446', 'RECTANGULAR_CHANNEL_0', [16,0,0], 39),
}
CALIBRATION = {'a12':('88dff07eba6e0eda9ce3f2ddf9c7c701a0405a413334551ddb83256872a0a9a9',32),
               'THRESHOLD':('a8d6e2eb453201ba3800ea49ba59e6cd08fc93e0c7e776f413cb4875f8f47cd0',15)}


def pinned(path, digest):
    row = pin(path)
    require(row['sha256'] == digest, 'historical_source_drift/' + str(path))
    return row


def calibration_files(root, label, source):
    if label in CALIBRATION:
        digest, expected=CALIBRATION[label]
        old_cal=root/'preflight/iterative_calibration'/label/'FRAME.json'
        pins={'prior_frame':pinned(old_cal,digest)}
        previous=read(old_cal)
        frame,sample=previous['frame'],previous['sample']
        if label=='a12':
            actual=root/'slots/B'
            producer=actual/'cases/a12/PRODUCER.json'
            pins['prior_producer']=pinned(producer,'83c52b2a9dcfb445f19390fac79e02d894ad64681ab086436f7ea2131c413851')
            pins['prior_request']=pin(actual/'wire/003/TX.bin')
            pins['prior_response']=pin(actual/'wire/003/RX.bin')
            frames=read(actual/'cases/a12/FRAMES.json')
            require([row['sample']['primary_surface_pixels'] for row in frames]==[0,32]
                    and frames[-1]['png']['sha256']==frame['image_sha256']
                    and read(actual/'wire/003/TX.bin')['params']['arguments']==source['arguments'],
                    'prior_actual_a12_frame_or_request_differs')
    else:
        producer_hash,frame_hash,sample_hash,response_hash,chosen,votes,expected=HISTORICAL_ROWS[label]
        folder=root/'review/admin/holdout_runs'
        run=folder/'B'/label
        frame_path=folder/'CAL'/label/'FRAME.json'
        sample_path=folder/'CAL'/label/'SAMPLE.json'
        pins={'prior_producer':pinned(run/'PRODUCER.json',producer_hash),
              'prior_request':pinned(run/'REQUEST.json','22da9ea27d90155c37533f9b7afb49be4a7a34c6fa4401e1a917c834e5eb4e31'),
              'prior_response':pinned(run/'RESPONSE.json',response_hash),
              'prior_frame':pinned(frame_path,frame_hash),'prior_sample':pinned(sample_path,sample_hash)}
        producer=read(run/'PRODUCER.json')
        selection=producer['stages']['focus_view_direction_selection']
        localized=selection['rectangular_channel']['localized_probe']
        require(selection['chosen_candidate']==chosen
                and [value['hits'] for value in localized['candidates'].values()]==votes
                and read(run/'REQUEST.json')['params']['arguments']==source['arguments'],
                'archived_camera_allocation_baseline_disagrees/'+label)
        frame,sample=read(frame_path),read(sample_path)
        require((producer['constructed_frames'][-1]['image_sha256']==frame['image_sha256']) is (label!='t18'),
                'archived_camera_calibration_and_live_status_disagree/'+label)
    require(frame['pose']['target_to_eye_direction_rational']==source['clear_direction_world']
            and sample['selected_surface_pixels']==sample['primary_surface_pixels']==expected,
            'archived_calibrated_pose_or_pixels_disagree/'+label)
    pins['prior_png']=pinned(Path(frame['image_path']),frame['image_sha256'])
    pins['prior_npz']=pinned(Path(frame['arrays_path']),frame['arrays_sha256'])
    return pins,expected


def construct(root):
    retained = root.parent/RETAINED
    archived_sources = {name: pinned(retained/path, digest) for name,(path,digest) in HOLDOUTS.items()}
    archives = dict(archived_sources)
    current_source = retained/'preflight/fixture/CURRENT_SOURCE.json'
    current_truth = retained/'preflight/fixture/TRUTH.json'
    archives['control_source'] = pinned(current_source, 'ee8a537af80142dff68967b91b687b5372614f719026c483de36f0ac08db5eaa')
    archives['control_truth'] = pinned(current_truth, '274f6ace66834b9c4d4181aff53e83b57b058e21097542f0ff18f1d2208717f9')
    control_meshes = {row['name']:row for name in ('VISIBLE','SEALED')
                      for row in read(current_source)['scenarios'][name]['objects']}
    controls = read(current_truth)['cases']
    request = aperture.mirror.request
    meshes, cases, requests = {}, {}, []
    for label, (suffix, translation) in PLACEMENT.items():
        source = read(Path(archived_sources[label]['path']))
        capture = source['capture']
        prior_meshes = capture['meshes']
        identity = sha256(aperture.canonical(prior_meshes)).hexdigest()
        require(identity == capture['host_identity']['document_epoch']
                and source['arguments'] == request('Piece', 'Reference', image=True)
                and source['expected_gap_m'] == .25, 'archived_current_scope_disagrees/' + label)
        evidence, pixels = calibration_files(retained, label, source)
        archives.update({label+'_'+key: value for key,value in evidence.items()})
        displayed = {row['host_id']: row['visible_get'] for row in capture['display_snapshot']['objects']}
        names = [mesh['name'] for mesh in prior_meshes]
        require(names[:3] == ['Piece', 'Reference', 'Shell']
                and [displayed[mesh['object_id']] for mesh in prior_meshes]
                    == [True, False, *([True]*(len(names)-2))], 'bad_source_order_or_display/' + label)
        actual_names = [name+suffix for name in names]
        for ordinal, (name, mesh) in enumerate(zip(actual_names, prior_meshes, strict=True)):
            meshes[name] = aperture.bind_mesh(name, mesh['vertices'], mesh['faces'],
                                              displayed[mesh['object_id']], translation)
            meshes[name]['historical_ordinal'] = ordinal
            meshes[name]['historical_host_id'] = mesh['object_id']
        target, reference, housing, *screens = actual_names
        args = request(target, reference)
        requests.append({'label':label, 'arguments':args})
        if label == 't18':
            requests.extend([{'label':'t18_WARM','arguments':args},
                             {'label':'t18_NO_IMAGE','arguments':request(target, reference, image=False)}])
        cases[label] = {'target':target,'reference':reference,'housing':housing,'case':label,
                        'control':label,'translation_m':translation,'expected_source_triangle_indices':[0],
                        'reference_triangle_index':0,'distance_m':.25,'distance_exact_m':'1/4',
                        'direction_world_target_to_reference':[-row[2] for row in source['rotation']],
                        'source_capture_sha256':identity,'nominal_section_descriptors':source['sections'],
                        'source_origin':source['origin'],'source_rotation':source['rotation'],
                        'sealed_source':archives[label],
                        'independent_nominal_direction':source['clear_direction_world'],
                        'historical_calibrated_pixels':pixels,'historical_calibration':evidence,
                        'screen':screens[0],'foreground_objects':screens,'ordered_source_objects':actual_names,
                        'scene_name':'Fixture '+label, 'view_layer_name':'Scope '+label}
    for label in ('VISIBLE', 'SEALED'):
        entry = controls[label]
        for name in (entry['target'], entry['reference'], *entry['panels']):
            row = control_meshes[name]
            geom = row['evaluated']
            require(geom == row['native'] and row['visible'], 'retained_control_geometry_changed')
            meshes[name] = aperture.bind_mesh(name,geom['vertices_world'],geom['triangles'],True,[0,0,0])
        cases[label] = dict(entry, retained_truth=archives['control_truth'], retained_source=archives['control_source'],
                            ordered_source_objects=[entry['target'],entry['reference'],*entry['panels']],
                            scene_name='Fixture '+label, view_layer_name='Scope '+label)
        requests.append({'label':label, 'arguments':request(entry['target'],entry['reference'])})
    require(tuple(row['label'] for row in requests) == CASES, 'request_corpus_wrong_order')
    return meshes, cases, requests, archives


def native_face_orientation(original, native, faces):
    points = [[tuple(map(Fraction, point)) for point in vertices] for vertices in (original,native)]
    for idx, triangle in enumerate(faces):
        a,b = (prior.cross(prior.sub(p[triangle[1]],p[triangle[0]]),
                           prior.sub(p[triangle[2]],p[triangle[0]])) for p in points)
        require((not any(a) and not any(b)) or prior.dot(a,b)>0, 'native_triangle_winding_changed/' + str(idx))


def verify_saved(snapshot, meshes, cases):
    require(snapshot['default_scenario']=='t18' and list(snapshot['scenarios'])==list(SCOPES),
            'planned_scenes_not_reopened')
    by_name = {}
    for label, scope in snapshot['scenarios'].items():
        case=cases[label]
        require(scope['scene']==case['scene_name'] and scope['view_layer']==case['view_layer_name']
                and scope['scale_length']==1 and scope['frame']==1 and scope['subframe']==0
                and [row['name'] for row in scope['objects']]==case['ordered_source_objects'],
                'current_native_scope_order_frame_or_units_changed/'+label)
        by_name.update((row['name'],row) for row in scope['objects'])
    require(list(by_name)==list(meshes), 'planned_mesh_partition_drift')
    details = {}
    for name, row in by_name.items():
        actual, wanted = row['evaluated'], meshes[name]
        expect = aperture.shifted_world(wanted['vertices_local_m'],wanted['translation_m'])
        require(actual==row['native'] and actual['vertices_local_m']==wanted['vertices_local_m']
                and actual['vertices_world']==expect and actual['triangles']==wanted['faces']
                and row['visible']==wanted['visible'] and not row['hidden_render']
                and [row['matrix_world'][i][3] for i in range(3)]==wanted['translation_m'],
                'evaluated_source_or_winding_changed/'+name)
        vertices = wanted['vertices_original']
        native_face_orientation(vertices, actual['vertices_local_m'], actual['triangles'])
        delta = [max(abs(a[i]-b[i]) for a,b in zip(vertices,actual['vertices_local_m'],strict=True))
                 for i in range(3)]
        require(max(delta)<6e-8, 'native_coordinate_error_limit/'+name)
        details[name] = {'triangles':len(actual['triangles']),'vertices':len(vertices),'native_delta_m':delta,
                         'historical_ordinal':wanted.get('historical_ordinal'),
                         'historical_host_id':wanted.get('historical_host_id'),
                         'retained_rows_identical': True,'visible':row['visible']}
    reports = {}
    for label in CHANNELS:
        case = cases[label]
        target, ref = (by_name[case[key]]['evaluated'] for key in ('target','reference'))
        primary = prior.math_prior.prove_gap(target,ref,case)
        plane = prior.local_frame(case,primary[0])[2]
        require(plane==0 and all(prior.local_frame(case,point)[2]==plane for point in primary),
                'actual_target_face_outside_archived_target_plane/'+label)
        axial = {}
        for name in case['foreground_objects']:
            mesh = by_name[name]['evaluated']
            local = [prior.local_frame(case,p) for p in mesh['vertices_world']]
            crosses = [i for i,row in enumerate(mesh['triangles']) if min(local[j][2] for j in row)<0
                       and max(local[j][2] for j in row)>0]
            axial[name] = {'extrema_exact_m':[str(v) for v in (min(p[2] for p in local),
                          max(p[2] for p in local))], 'crossing_source_rows':crosses}
        if label=='a12':
            require(bool(axial[case['screen']]['crossing_source_rows']), 'actual_depth_crossing_missing')
        geometry = {name:details[name] for name in case['ordered_source_objects']}
        reports[label] = {'source_objects':geometry, 'translation_m':case['translation_m'],
                          'foreground_axial_extrema':axial,
                          'target_to_reference_direction_world':case['direction_world_target_to_reference'],
                          'distance_exact_m':case['distance_exact_m']}
        case['foreground_storage'] = geometry
        case['foreground_axial_extrema'] = axial
    return reports


def main(root):
    plan=pin(root/'preflight/ADMIN_PLAN.md')
    require(root.name==BATCH and plan['sha256']==PLAN,'wrong_fixed_batch')
    started=perf_counter_ns()
    meshes,cases,requests,archive=construct(root)
    montage_path = root/'preflight/scoped_montage_A/RESULT.json'
    montage = read(montage_path)
    require(montage['passed'] and montage['archive']==archive and montage['Blender']==0
            and montage['models']==0, 'native_stage_not_confirmed_by_presave_montage')
    pre=root/'preflight/fixture'
    pre.mkdir(exist_ok=False)
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    initial=bpy.context.scene
    window=bpy.context.window
    require(window is not None, 'owned_background_window_missing')
    for label in SCOPES:
        case=cases[label]
        scene=initial if label=='t18' else bpy.data.scenes.new(case['scene_name'])
        scene.name=case['scene_name']
        scene.view_layers[0].name=case['view_layer_name']
        window.scene=scene
        scene.unit_settings.system='METRIC'
        scene.unit_settings.scale_length=1
        scene.frame_set(1,subframe=0)
        for name in case['ordered_source_objects']:
            row=meshes[name]
            mesh=bpy.data.meshes.new(name+' Mesh')
            mesh.from_pydata(row['vertices_local_m'],[],row['faces'])
            mesh.update()
            obj=bpy.data.objects.new(name,mesh)
            obj.location=row['translation_m']
            scene.collection.objects.link(obj)
            obj.hide_set(not row['visible'])
        bpy.context.view_layer.update()

    def original_snapshot():
        result={'default_scenario':'t18','scenarios':{}}
        for label in SCOPES:
            case=cases[label]
            bpy.context.window.scene=bpy.data.scenes[case['scene_name']]
            obj=aperture.capture_saved(bpy)
            obj['view_layer']=bpy.context.view_layer.name
            result['scenarios'][label]=obj
        bpy.context.window.scene=bpy.data.scenes[cases['t18']['scene_name']]
        require(bpy.context.view_layer.name==cases['t18']['view_layer_name'], 'default_scope_not_restored')
        return result

    before=original_snapshot()
    verify_saved(before,meshes,cases)
    software=read(Path(montage['source']['path']))
    require(before==software, 'actual_blender_capture_disagrees_with_presave_software_source')
    blend=pre/'main.blend'
    bpy.context.preferences.filepaths.save_version=0
    require(bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False)=={'FINISHED'}, 'save_failed')
    asset=pin(blend)
    bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=True,use_scripts=False)
    require(bpy.context.scene.name==cases['t18']['scene_name'], 'saved_default_scope_changed')
    reopened=original_snapshot()
    require(before==reopened and pin(blend)==asset,'reopened_scene_changed')
    verification=verify_saved(reopened,meshes,cases)
    sealed=pre/'sealed_holdout'
    sealed.mkdir()
    for label,(_,digest) in HOLDOUTS.items():
        file=sealed/(label+'.json')
        file.write_bytes(Path(archive[label]['path']).read_bytes())
        cases[label]['sealed_source_local_copy']=pinned(file,digest)
    save(pre/GEOMETRY,verification)
    save(pre/'CURRENT_SOURCE.json',reopened)
    save(pre/'TRUTH.json',{'asset_sha256':asset['sha256'],'default_view_directions':aperture.exact_direction_map(),'cases':cases})
    save(pre/'REQUESTS.json',requests)
    save(pre/'ASSET_BINDING.json',{'schema':'m4-nearest-focus-camera-allocation-fixture-v1','asset':asset,'plan':plan,
        'builder':pin(Path(__file__)),'builder_dependency':pin(PREVIOUS),'source':pin(pre/'CURRENT_SOURCE.json'),
        'truth':pin(pre/'TRUTH.json'),'requests':pin(pre/'REQUESTS.json'),'holdout_archive':archive,
        'blender':bpy.app.version_string,'save_count':1,'rasters':0,'objects':len(meshes),
        'triangles':sum(len(row['faces']) for row in meshes.values()),'elapsed_ns':perf_counter_ns()-started,
        'reopened_source_exact':True,'camera_allocation_geometry':pin(pre/GEOMETRY),'presave_montage':pin(montage_path)})
    print(json.dumps({'passed':True,'asset':asset,'ordered_requests':[row['label'] for row in requests]}))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
