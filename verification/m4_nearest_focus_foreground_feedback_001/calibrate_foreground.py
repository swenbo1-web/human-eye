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
          'view_layer':{'name':'OfflineEvaluation','instance_id':'cal-layer'},'objects':display}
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


def intended_source(meshes,builder):
    objects=[]
    for name,row in meshes.items():
        m=row['translation_m']
        native={'vertices_local_m':row['vertices_local_m'],
                'vertices_world':builder.aperture.shifted_world(row['vertices_local_m'],m),
                'triangles':row['faces']}
        objects.append({'name':name,'native':native,'evaluated':native,'visible':row['visible'],'hidden_render':False,
                        'matrix_world':[[float(i==j) if j!=3 or i==3 else m[i] for j in range(4)] for i in range(4)]})
    return {'scale_length':1,'frame':1,'subframe':0,'objects':objects}


def verify_montage(root):
    runner,receipt,install=bind_install(root)
    builder=local('build_fixture')
    meshes,cases,requests,archive=builder.construct(root)
    intended=intended_source(meshes,builder)
    builder.verify_saved(intended,meshes,cases)
    capture=replay(intended)
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server

    class ReplayedHost:
        def capture_scene(self):
            import copy
            return copy.deepcopy(capture)

    folder=root/'preflight/synthetic_montage_A'
    folder.mkdir(exist_ok=False)
    write(folder/'SOURCE_MODEL.json',intended)
    write(folder/'CAPTURE.json',capture)
    write(folder/'REQUESTS.json',requests)
    config=folder/'config.json'
    write(config,{'schema_version':'1.0','enabled':True,'project_root':str(folder),'state_file':'state.json',
                  'audit_file':'audit.jsonl','request_budget_s':30})
    corpus=[row for row in requests if row['label'] in builder.CHANNELS]
    service=LiveSpatialService(config,host=ReplayedHost(),production_mode=True)
    queue=runner.instrument(service,folder,corpus)
    original=runner.packets(corpus)
    tx=b''.join(runner.encode(req) for _,req in original)
    output=io.StringIO()
    run_stdio_mcp_server(service,io.StringIO(tx.decode()),output)
    data=output.getvalue().encode()
    (folder/'TX.bin').write_bytes(tx)
    (folder/'RX.bin').write_bytes(data)
    replies=[json.loads(row) for row in data.splitlines()]
    assert not queue and len(replies)==6 and all(not r.get('error') and not r['result'].get('isError') for r in replies)
    outcomes={}
    for case in builder.CHANNELS:
        producer=read(folder/'cases'/case/'PRODUCER.json')
        frames=read(folder/'cases'/case/'FRAMES.json')
        counts=[item['sample']['primary_surface_pixels'] for item in frames]
        assert len(counts)==2
        outcomes[case]={'draws':len(counts),'winning_source_pixels':counts,
                        'chosen_candidate':producer['stages']['focus_view_direction_selection']['chosen_candidate'],
                        'rectangular_state':producer['stages']['focus_view_direction_selection'].get('rectangular_channel',{}).get('state'),
                        'uniform_probes':producer['stages']['focus_view_direction_selection'].get('rectangular_channel',{}).get('probe_samples'),
                        'uniform_target_votes':[v for k,v in producer['stages']['focus_view_direction_selection']['votes'].items()
                                                 if k.startswith('RECTANGULAR_CHANNEL_')],
                        'localized_samples':producer['stages']['focus_view_direction_selection'].get('rectangular_channel',{}).get('localized_probe',{}).get('samples_checked'),
                        'localized_state':producer['stages']['focus_view_direction_selection'].get('rectangular_channel',{}).get('localized_probe',{}).get('state')}
    passed=all(row['winning_source_pixels']==[0,0] and row['rectangular_state']=='sampled' and row['uniform_probes']==192 and row['uniform_target_votes']==[0,0,0] and row['localized_samples']==64
               for row in outcomes.values())
    write(folder/'RESULT.json',{'passed':passed,'installed':receipt,'runtime_source':install['source_sha256'],
        'synthetic_native_only_before_save':True,'Blender':0,'models':0,'actual_rasters':8,
        'capture':pin(folder/'CAPTURE.json'),'TX':pin(folder/'TX.bin'),'RX':pin(folder/'RX.bin'),
        'outcomes':outcomes,'archive':archive})
    print(json.dumps(outcomes))
    if not passed:
        raise SystemExit(2)


def calibrate(root):
    import numpy as np
    from PIL import Image
    _,receipt,install=bind_install(root)
    from human_eye_plugin import source_region
    folder=root/'preflight/fixture'
    saved,truth_file=(folder/name for name in ('CURRENT_SOURCE.json','TRUTH.json'))
    truth=read(truth_file)['cases']
    source=read(saved)
    capture=replay(source)
    proof=read(root/'preflight/synthetic_montage_A/RESULT.json')
    assert proof['passed'] and read(Path(proof['capture']['path']))==capture
    out=root/'preflight/foreground_calibration'
    out.mkdir(exist_ok=False)
    write(out/'CAPTURE.json',capture)
    results={}
    for label in ('s82','s83','s84','s81'):
        entry=truth[label]
        sub=out/label
        sub.mkdir()
        start=perf_counter_ns()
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
            geometry=truth[label]['archived_aperture_truth']
            expected=np.zeros(mask.shape,dtype=bool)
            for x0,y0,x1,y1 in geometry['rectangles_xy']:
                expected[y0:y1,x0:x1]=True
            assert hits==geometry['original_camera_pixel_count'] and np.array_equal(mask,expected), (label,hits)
        assert work['raster_attempts']==work['raster_completed']==1
        record=sub/'FRAME.json'
        write(record,{'frame':frame,'sample':sample,'work':work,'stages':stages,
            'confirmed_source_pixels':hits,'elapsed_ns':perf_counter_ns()-start,'PNG':pin(png),'NPZ':pin(arrays)})
        results[label]={'frame_record':pin(record),'confirmed_source_pixels':hits,
                        'view_direction_world':frame['pose']['target_to_eye_unit']}
    write(out/'RESULT.json',{'passed':True,'build_fixture_source':pin(saved),'fixture_truth':pin(truth_file),
        'capture':pin(out/'CAPTURE.json'),'prior_installation':receipt,'runtime_sources':install['source_sha256'],
        'Blender':0,'models':0,'actual_calibration_rasters':4,'cases':results,
        'numeric_visibility_threshold_controls':['s81'],
        'semantics':'offline guide applied only to confirm product raster of frozen threshold-aperture poses only'})
    print(json.dumps(results))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda value:Path(value).resolve(strict=True))
    cli.add_argument('stage',choices=('montage','cal'))
    args=cli.parse_args()
    (verify_montage if args.stage=='montage' else calibrate)(args.root)
