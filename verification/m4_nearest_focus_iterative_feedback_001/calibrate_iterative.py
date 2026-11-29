"""Run installed software only for montage qualification and reopened reference poses."""
import argparse
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent


def local(name):
    spec=importlib.util.spec_from_file_location(name,HERE/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    raw=path.read_bytes()
    return {'path':str(path.resolve()),'sha256':sha256(raw).hexdigest(),'bytes':len(raw)}


def write(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)
        stream.write('\n')


def digest(value):
    return sha256(json.dumps(value,separators=(',',':'),sort_keys=True,ensure_ascii=False,
                             allow_nan=False).encode('utf-8')).hexdigest()


def replay(source):
    meshes,display,instances=[],[],{}
    for i,row in enumerate(source['objects']):
        identity=f'cal-{i:03d}'
        coordinates=row['evaluated']
        meshes.append({'object_id':identity,'name':row['name'],
                       'vertices':coordinates['vertices_world'],'faces':coordinates['triangles']})
        instances[identity]=str(i+1)
        display.append({'host_id':identity,'instance_id':str(i+1),'visible_get':row['visible']})
    view={'schema':'blender-viewport-display-v1','scope':'active_view_layer','status':'captured',
          'view_layer':{'name':source['view_layer'],'instance_id':'cal-layer-'+source['scene']},'objects':display}
    view['sha256']=digest(view)
    order=digest(meshes)
    return {'unit':'m','coordinate_frame':'world','source':'blender','revision':'offline-cal:'+order,
            'capture_state':{'instance_id':'cal-'+order[:16],'epoch':1,'revision':1,'selection_key':'scene'},
            'host_identity':{'schema_version':'1.0','document_epoch':order,'capture_scope':'complete_scene_meshes',
                             'object_instances':instances},'meshes':meshes,'display_snapshot':view}


def bind_install(root):
    runner=local('real_mcp')
    record,install,site=runner.install_for(root,'A')
    sys.path.insert(0,str(site))
    from human_eye_plugin.runtime_identity import runtime_identity
    actual=runtime_identity()
    assert actual['source_sha256']==install['source_sha256'] and actual['source_files']==install['source_manifest']
    return runner,record,install


def intended_source(meshes,cases,builder):
    objects=[]
    for name,row in meshes.items():
        m=row['translation_m']
        native={'vertices_local_m':row['vertices_local_m'],
                'vertices_world':builder.aperture.shifted_world(row['vertices_local_m'],m),
                'triangles':row['faces']}
        objects.append({'name':name,'native':native,'evaluated':native,'visible':row['visible'],'hidden_render':False,
                        'matrix_world':[[float(i==j) if j!=3 or i==3 else m[i] for j in range(4)] for i in range(4)]})
    rows={row['name']:row for row in objects}
    scenarios={label:{'scale_length':1,'frame':1,'subframe':0,'scene':case['scene_name'],
                      'view_layer':case['view_layer_name'],
                      'objects':[rows[name] for name in case['ordered_source_objects']]}
               for label,case in cases.items()}
    return {'scenarios':scenarios,'default_scenario':'a12'}


def replay_scopes(source):
    return {'scenarios':{label:replay(scene) for label,scene in source['scenarios'].items()},
            'default_scenario':source['default_scenario']}


def heldout_baseline(producer, frames):
    selection = producer.get('stages', {}).get('focus_view_direction_selection', {})
    channel = selection.get('rectangular_channel', {})
    loc = channel.get('localized_probe', {})
    feedback = loc.get('foreground_feedback', {})
    return {
        'winning_source_pixels':[item['sample']['primary_surface_pixels'] for item in frames],
        'chosen_candidate':selection.get('chosen_candidate'),
        'rectangular_state':channel.get('state'),
        'uniform_rays':channel.get('probe_samples'),
        'localized_rays':loc.get('samples_checked'),
        'local_candidate_hits':[row['hits'] for row in loc.get('candidates',{}).values()],
        'feedback_state':feedback.get('state'),
        'feedback_candidates':{name:row['state'] for name,row in feedback.get('candidates',{}).items()},
    }


def verify_montage(root, directory):
    runner,receipt,install=bind_install(root)
    builder=local('build_fixture')
    meshes,cases,requests,archive=builder.construct(root)
    intended=intended_source(meshes,cases,builder)
    geometry=builder.verify_saved(intended,meshes,cases)
    captures=replay_scopes(intended)
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server

    class ReplayedHost:
        active='a12'

        def capture_scene(self):
            import copy
            return copy.deepcopy(captures['scenarios'][self.active])

    folder=root/'preflight'/directory
    folder.mkdir(exist_ok=False)
    write(folder/'SOURCE_MODEL.json',intended)
    write(folder/'SOURCE_PROOF.json',geometry)
    write(folder/'CAPTURE.json',captures)
    write(folder/'REQUESTS.json',requests)
    config=folder/'config.json'
    write(config,{'schema_version':'1.0','enabled':True,'project_root':str(folder),'state_file':'state.json',
                  'audit_file':'audit.jsonl','request_budget_s':30})
    host=ReplayedHost()
    service=LiveSpatialService(config,host=host,production_mode=True)
    def before_case(label):
        host.active = runner.scope_name(label)
    queue=runner.instrument(service,folder,requests,before_case=before_case)
    original=runner.packets(requests)
    tx=b''.join(runner.encode(req) for _,req in original)
    output=io.StringIO()
    run_stdio_mcp_server(service,io.StringIO(tx.decode()),output)
    data=output.getvalue().encode()
    (folder/'TX.bin').write_bytes(tx)
    (folder/'RX.bin').write_bytes(data)
    replies=[json.loads(row) for row in data.splitlines()]
    clean = not queue and len(replies)==len(requests)+2 and all(not r.get('error') and not r['result'].get('isError') for r in replies)
    outcomes={}
    rasters=0
    for case in builder.CASES:
        work=read(folder/'cases'/case/'WORK.json')
        rasters+=len(work['raster_calls'])
        producer=read(folder/'cases'/case/'PRODUCER.json')
        frames=read(folder/'cases'/case/'FRAMES.json')
        outcomes[case]=heldout_baseline(producer,frames)
    expected_hits={'a12':[9,0,0], 'face_limit':[1,0,0], 'owner_limit':[0,1,0]}
    expected_limit={'face_limit':'face_limit','owner_limit':'owner_limit'}
    differs={}
    for label,expected in expected_hits.items():
        actual=outcomes[label]['local_candidate_hits']
        if sorted(actual)!=sorted(expected):
            differs[label]={'archived_hits':expected,'current_hits':actual}
    for label,expected in expected_limit.items():
        actual=set(outcomes[label]['feedback_candidates'].values())
        if actual != {expected}:
            differs.setdefault(label,{}).update(archived_limit=expected,current_limits=sorted(actual))
    passed=(clean and rasters==11 and all(outcomes[label]['winning_source_pixels']==[0,0]
               and outcomes[label]['chosen_candidate']=='NORMAL' and outcomes[label]['uniform_rays']==192
               and outcomes[label]['localized_rays']==64 for label in builder.CHANNELS)
               and outcomes['a12']['local_candidate_hits']==expected_hits['a12']
               and all(not outcomes[label]['winning_source_pixels'] for label in ('a12_WARM','a12_NO_IMAGE'))
               and outcomes['VISIBLE']['winning_source_pixels']==[25279]
               and outcomes['SEALED']['winning_source_pixels']==[0,0])
    write(folder/'RESULT.json',{'passed':passed,'installed':receipt,'runtime_source':install['source_sha256'],
        'synthetic_native_only_before_save':True,'Blender':0,'models':0,'actual_rasters':rasters,
        'capture':pin(folder/'CAPTURE.json'),'source':pin(folder/'SOURCE_MODEL.json'),
        'source_proof':pin(folder/'SOURCE_PROOF.json'),'TX':pin(folder/'TX.bin'),'RX':pin(folder/'RX.bin'),
        'outcomes':outcomes,'archive':archive,'historical_deviations':differs})
    print(json.dumps({'passed':passed,'differences':differs,'outcomes':outcomes}))
    if not passed:
        raise SystemExit(2)


def connected_pixels(pixels):
    pixels=set(pixels)
    groups=[]
    while pixels:
        queued=[pixels.pop()]
        size=0
        while queued:
            row,column=queued.pop()
            size+=1
            for point in ((row-1,column),(row+1,column),(row,column-1),(row,column+1)):
                if point in pixels:
                    pixels.remove(point)
                    queued.append(point)
        groups.append(size)
    return sorted(groups,reverse=True)


def optics(color, mask, owners, triangles, depths):
    import numpy as np
    pixels = [tuple(int(value) for value in row) for row in np.argwhere(mask)]
    differences=[]
    nearest=set()
    boundary_sites=set()
    for row,column in pixels:
        for i,j in ((row-1,column),(row+1,column),(row,column-1),(row,column+1)):
            if not (0<=i<mask.shape[0] and 0<=j<mask.shape[1]) or mask[i,j]:
                continue
            differences.append(int(np.max(np.abs(color[row,column].astype(int)-color[i,j].astype(int)))))
            nearest.add((int(owners[i,j]),int(triangles[i,j])))
            boundary_sites.add((row,column))
    return {'components_4_connected':connected_pixels(pixels),
            'bounds_rc':[min(r for r,c in pixels),min(c for r,c in pixels),
                         max(r for r,c in pixels),max(c for r,c in pixels)],
            'boundary_target_pixels':len(boundary_sites),'boundary_comparisons':len(differences),
            'boundary_deltaRGB_Linf_admissible_count':sum(delta>=24 for delta in differences),
            'boundary_max_deltaRGB_Linf':max(differences),
            'neighbor_owner_source_ids':[list(row) for row in sorted(nearest)],
            'visible_depth_interval_m':[float(depths[mask].min()),float(depths[mask].max())]}


def calibrate(root, resume=False):
    import numpy as np
    from PIL import Image
    _,receipt,install=bind_install(root)
    builder=local('build_fixture')
    from human_eye_plugin import source_region
    folder=root/'preflight/fixture'
    saved,truth_file=(folder/name for name in ('CURRENT_SOURCE.json','TRUTH.json'))
    truth=read(truth_file)['cases']
    source=read(saved)
    captures=replay_scopes(source)
    proof=read(root/'preflight/scoped_montage_A/RESULT.json')
    assert proof['passed'] and read(Path(proof['capture']['path']))==captures
    out=root/'preflight/iterative_calibration'
    out.mkdir(exist_ok=resume)
    if resume:
        assert read(out/'CAPTURE.json')==captures and not (out/'RESULT.json').exists()
    else:
        write(out/'CAPTURE.json',captures)
    results={}
    success=True
    resumed=[]
    for label in builder.CHANNELS:
        entry=truth[label]
        sub=out/label
        if resume and (sub/'FRAME.json').is_file():
            record=sub/'FRAME.json'
            row=read(record)
            for evidence in ('PNG','NPZ'):
                assert pin(Path(row[evidence]['path']))==row[evidence]
            hits=row['confirmed_source_pixels']
            success=success and hits==entry['historical_calibrated_pixels']
            results[label]={'frame_record':pin(record),'confirmed_source_pixels':hits,
                            'historical_source_pixels':entry['historical_calibrated_pixels'],
                            'exact_historical_png':row['PNG']['sha256']==entry['historical_calibration']['prior_png']['sha256'],
                            'same_historical_mask':row['same_historical_mask'],
                            'view_direction_world':row['frame']['pose']['target_to_eye_unit']}
            resumed.append(label)
            continue
        sub.mkdir()
        start=perf_counter_ns()
        capture=captures['scenarios'][label]
        prepared=source_region.prepare_region(capture,{'region':{'object':{'name':entry['target']},
                    'source_triangle_indices':[0]}},_camera_directions=[('CALIBRATION',entry['independent_nominal_direction'])])
        scope=source_region.display_state(capture)
        prepared.images=source_region._region_image_store(prepared,sub,scope)
        work=dict.fromkeys(('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes',
                'local_verified_images','temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses'),0)
        stages={}
        frame,sample=source_region._capture_region_frame(prepared,'CALIBRATION',None,scope,work,stages,None,
                    lambda _:None,sampled_pixel=True,primary_source_triangle_index=0)
        png,arrays=(Path(frame[key+'_path']) for key in ('image','arrays'))
        historical=entry['historical_calibration']
        oldframe=read(Path(historical['prior_frame']['path']))
        if 'frame' in oldframe:
            oldframe=oldframe['frame']
        old_target='Piece s81' if label=='THRESHOLD' else 'Piece'
        oldindex, = (row['object_index'] for row in oldframe['image_scope']['objects']
                     if row['object_name']==old_target)
        with np.load(arrays,allow_pickle=False) as buffers,Image.open(png) as original:
            assert np.array_equal(np.asarray(original),buffers['color'])
            index=prepared.object_index
            offset=int(buffers['face_patch_offsets'][index])
            mask=(buffers['owners']==index)&(buffers['triangle_ids']==offset)&np.isfinite(buffers['depth'])
            hits=int(np.count_nonzero(mask))
            q=sample.get('sampled_pixel')
            if hits:
                assert q['source_triangle_index']==0 and bool(mask[q['row'],q['column']])
            else:
                assert not q
            assert hits==sample['primary_surface_pixels']==sample['selected_surface_pixels']
            with np.load(historical['prior_npz']['path'],allow_pickle=False) as previous:
                oldoffset=int(previous['face_patch_offsets'][oldindex])
                oldmask=(previous['owners']==oldindex)&(previous['triangle_ids']==oldoffset)&np.isfinite(previous['depth'])
                assert int(oldmask.sum())==entry['historical_calibrated_pixels']
                same_mask=bool(np.array_equal(mask,oldmask))
                pixel_differences=int(np.count_nonzero(mask^oldmask))
                old_optical=optics(previous['color'],oldmask,previous['owners'],previous['triangle_ids'],previous['depth'])
            optical=optics(buffers['color'],mask,buffers['owners'],buffers['triangle_ids'],buffers['depth']) if hits else None
        assert work['raster_attempts']==work['raster_completed']==1
        record=sub/'FRAME.json'
        write(record,{'frame':frame,'sample':sample,'work':work,'stages':stages,'optical':optical,
            'historical_optical':old_optical,'same_historical_mask':same_mask,'mask_xor_pixel_count':pixel_differences,
            'confirmed_source_pixels':hits,'elapsed_ns':perf_counter_ns()-start,'PNG':pin(png),'NPZ':pin(arrays)})
        satisfied=hits==entry['historical_calibrated_pixels']
        success=success and satisfied
        results[label]={'frame_record':pin(record),'confirmed_source_pixels':hits,
                        'historical_source_pixels':entry['historical_calibrated_pixels'],
                        'exact_historical_png':pin(png)['sha256']==historical['prior_png']['sha256'],
                        'same_historical_mask':same_mask,
                        'view_direction_world':frame['pose']['target_to_eye_unit']}
    write(out/'RESULT.json',{'passed':success,'build_fixture_source':pin(saved),'fixture_truth':pin(truth_file),
        'capture':pin(out/'CAPTURE.json'),'prior_installation':receipt,'runtime_sources':install['source_sha256'],
        'Blender':0,'models':0,'actual_calibration_rasters':4,'resumed_verified_rows':resumed,
        'new_rasters_in_completion':4-len(resumed),'cases':results,
        'semantics':'Offline historical directions are calibration only and do not appear in public requests.'})
    print(json.dumps(results))
    if not success:
        raise SystemExit(2)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda value:Path(value).resolve(strict=True))
    cli.add_argument('stage',choices=('montage','cal'))
    cli.add_argument('--directory',default='scoped_montage_A')
    cli.add_argument('--resume',action='store_true')
    args=cli.parse_args()
    if args.stage=='montage':
        verify_montage(args.root,args.directory)
    else:
        calibrate(args.root,args.resume)