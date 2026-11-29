"""Rebuild four sealed foreground captures in a single read-only Blender fixture."""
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
BATCH = 'M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'
RETAINED = 'M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'
PLAN = '803a6fed0beba19b35c2655a3b2003e757839b276a61ae6faef772edd7aec357'
GEOMETRY = 'ITERATIVE_FEEDBACK_GEOMETRY.json'
HOLDOUTS = {
    'a12': ('review/admin/holdout_inputs/a12.json', '301ccc331f958c80ddebe8e64bbb89d2f7f14a4299d3b88f30c8825e70e963b9'),
    'face_limit': ('review/admin/limits/holdout_inputs/face_limit.json', 'ef81c4b6b41db7b912f693e168c37036786c380152c9baffae120f34f36b4fd7'),
    'owner_limit': ('review/admin/limits/holdout_inputs/owner_limit.json', 'ae581a727a7e08f02ae63f5ddf1717384e84d303c9cbfa50935ade974517386b'),
    'THRESHOLD': ('preflight/fixture/sealed_holdout/s81.json', '70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6'),
}
CHANNELS = tuple(HOLDOUTS)
PLACEMENT = {
    'a12': ('', [0, 0, 0]),
    'face_limit': (' face_limit', [0, 0, 0]),
    'owner_limit': (' owner_limit', [0, 0, 0]),
    'THRESHOLD': (' threshold', [0, 0, 0]),
}
SCOPES = (*CHANNELS, 'VISIBLE', 'SEALED')
CASES = ('a12', 'a12_WARM', 'a12_NO_IMAGE', 'face_limit', 'owner_limit', 'THRESHOLD', 'VISIBLE', 'SEALED')
HISTORICAL_ROWS = {
    'a12': ('review/admin/holdout_runs', 'a12', '315c87f1570696e6748414cc664370c07cce72b3a6339d4175b110e5b8919509',
            '9f71e49b6766d287db94348e47e171bf9a0cac710ba118e9ed5a6edd8530746c',
            '63411c100c2cfb8ac3ce33d485f7a2bb35693f3522e1dfdfcc28bf454a75099e', [9, 0, 0], 32),
    'face_limit': ('review/admin/limits/holdout_runs', 'face_limit', '607ea66c8b517741fc66f7594012cca53a36578489efcd4aab7ea103a961a8bf',
                   'f1748f4f20e70eb654250d1306552cb20152a48259639473779fe5aeb0480ebc',
                   '09329cc37cb2c719ecae7f1dc430c2a441e7853f0781720c5936ee81b0626ef3', [1, 0, 0], 20),
    'owner_limit': ('review/admin/limits/holdout_runs', 'owner_limit', '07d74e2908a0b1f352b39bcb47cc7a71a48af10fad5bf91a1a71219a22305208',
                    'd767c9b4154199b45f167a1185fd206d4bbaa9508a744b2956ce64df853c5d81',
                    'd05c0c2b70d08b275378606dca4e24c33f38dac69dc872d104c984184f6da426', [0, 1, 0], 16),
}
THRESHOLD_CALIBRATION = '70ee353355e1ae345e219461078b7a3f6cd4072085bd2ea92295cb029c13caff'


def pinned(path, digest):
    row = pin(path)
    require(row['sha256'] == digest, 'historical_source_drift/' + str(path))
    return row


def calibration_files(root, label, source):
    if label == 'THRESHOLD':
        prior_frame = root/'preflight/foreground_calibration/s81/FRAME.json'
        pins = {'prior_frame': pinned(prior_frame, THRESHOLD_CALIBRATION)}
        previous = read(prior_frame)
        frame, sample = previous['frame'], previous['sample']
        expected = 15
    else:
        folder, prior_label, cut, frame_digest, sample_digest, votes, expected = HISTORICAL_ROWS[label]
        folder = root/folder
        run = folder/'B'/prior_label
        frame_path = folder/'CAL'/prior_label/'FRAME.json'
        sample_path = folder/'CAL'/prior_label/'SAMPLE.json'
        pins = {'prior_producer': pinned(run/'PRODUCER.json', cut),
                'prior_request': pin(run/'REQUEST.json'), 'prior_response': pin(run/'RESPONSE.json'),
                'prior_frame': pinned(frame_path, frame_digest),
                'prior_sample': pinned(sample_path, sample_digest)}
        producer = read(run/'PRODUCER.json')
        selection = producer['stages']['focus_view_direction_selection']
        localized = selection['rectangular_channel']['localized_probe']
        old_feedback = localized['foreground_feedback']
        require(selection['chosen_candidate'] == 'NORMAL' and localized['samples_checked'] == 64
                and [value['hits'] for value in localized['candidates'].values()] == votes,
                'archived_probe_baseline_disagrees/' + label)
        if label in ('face_limit', 'owner_limit'):
            require({record['state'] for record in old_feedback['candidates'].values()} == {label},
                    'archived_feedback_limit_disagrees/' + label)
        require(read(run/'REQUEST.json')['params']['arguments'] == source['arguments'],
                'archived_public_query_disagrees/' + label)
        frame, sample = read(frame_path), read(sample_path)
    require(frame['pose']['target_to_eye_direction_rational'] == source['clear_direction_world']
            and sample['selected_surface_pixels'] == sample['primary_surface_pixels'] == expected,
            'archived_calibrated_pose_or_pixels_disagree/' + label)
    pins['prior_png'] = pinned(Path(frame['image_path']), frame['image_sha256'])
    pins['prior_npz'] = pinned(Path(frame['arrays_path']), frame['arrays_sha256'])
    return pins, expected


def construct(root):
    retained = root.parent/RETAINED
    archived_sources = {name: pinned(retained/path, digest) for name,(path,digest) in HOLDOUTS.items()}
    archives = dict(archived_sources)
    current_source = retained/'preflight/fixture/CURRENT_SOURCE.json'
    current_truth = retained/'preflight/fixture/TRUTH.json'
    archives['control_source'] = pinned(current_source, '00e00828b46e8b157aabd97711b701da27d2ffbc139e3099a4a814b60af718af')
    archives['control_truth'] = pinned(current_truth, 'd912c61f576a757f4d418e1be64091a602a2572ea2ca8d41945cbcb68d189f07')
    control_meshes = {row['name']: row for row in read(current_source)['objects']}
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
        if label == 'a12':
            requests.extend([{'label':'a12_WARM','arguments':args},
                             {'label':'a12_NO_IMAGE','arguments':request(target, reference, image=False)}])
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
    require(snapshot['default_scenario']=='a12' and list(snapshot['scenarios'])==list(SCOPES),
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
        scene=initial if label=='a12' else bpy.data.scenes.new(case['scene_name'])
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
        result={'default_scenario':'a12','scenarios':{}}
        for label in SCOPES:
            case=cases[label]
            bpy.context.window.scene=bpy.data.scenes[case['scene_name']]
            obj=aperture.capture_saved(bpy)
            obj['view_layer']=bpy.context.view_layer.name
            result['scenarios'][label]=obj
        bpy.context.window.scene=bpy.data.scenes[cases['a12']['scene_name']]
        require(bpy.context.view_layer.name==cases['a12']['view_layer_name'], 'default_scope_not_restored')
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
    require(bpy.context.scene.name==cases['a12']['scene_name'], 'saved_default_scope_changed')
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
    save(pre/'ASSET_BINDING.json',{'schema':'m4-nearest-focus-iterative-feedback-fixture-v1','asset':asset,'plan':plan,
        'builder':pin(Path(__file__)),'builder_dependency':pin(PREVIOUS),'source':pin(pre/'CURRENT_SOURCE.json'),
        'truth':pin(pre/'TRUTH.json'),'requests':pin(pre/'REQUESTS.json'),'holdout_archive':archive,
        'blender':bpy.app.version_string,'save_count':1,'rasters':0,'objects':len(meshes),
        'triangles':sum(len(row['faces']) for row in meshes.values()),'elapsed_ns':perf_counter_ns()-started,
        'reopened_source_exact':True,'iterative_feedback_geometry':pin(pre/GEOMETRY),'presave_montage':pin(montage_path)})
    print(json.dumps({'passed':True,'asset':asset,'ordered_requests':[row['label'] for row in requests]}))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
