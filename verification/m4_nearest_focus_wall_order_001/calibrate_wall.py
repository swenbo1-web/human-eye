"""Physically rasterize predeclared clear directions on the reopened geometry offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns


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
          'view_layer':{'name':'ReopenedOfflineCalibration','instance_id':'cal-layer'},'objects':display}
    view['sha256']=digest(view)
    order=digest(meshes)
    return {'unit':'m','coordinate_frame':'world','source':'blender','revision':'offline-cal:'+order,
            'capture_state':{'instance_id':'cal-'+order[:16],'epoch':1,'revision':1,'selection_key':'scene'},
            'host_identity':{'schema_version':'1.0','document_epoch':order,'capture_scope':'complete_scene_meshes',
                             'object_instances':instances},
            'meshes':meshes,'display_snapshot':view}


def run(root):
    import numpy as np
    from PIL import Image

    prior=root.parent/'M4-NEAREST-FOCUS-SIDE-CHANNEL-001/preflight/INSTALL_CUSTODY.json'
    install=read(prior)
    assert install['candidate_commit']=='e5bfd11e1671257a60fc40ce130b017dce5a4165'
    assert install['source_sha256']=='3348190acecba952dbd2d069cfd89ef1e86dc44613927855702eeed967681a2e'
    site=Path(install['installation']['path']).resolve(strict=True)
    sys.path.insert(0,str(site))
    from human_eye_plugin import source_region
    from human_eye_plugin.runtime_identity import runtime_identity
    assert Path(source_region.__file__).resolve().is_relative_to(site)
    assert runtime_identity()['source_sha256']==install['source_sha256']
    folder=root/'preflight/fixture'
    saved=folder/'CURRENT_SOURCE.json'
    truth_file=folder/'TRUTH.json'
    truth=read(truth_file)['cases']
    capture=replay(read(saved))
    out=root/'preflight/wall_calibration'
    out.mkdir(exist_ok=False)
    write(out/'CAPTURE.json',capture)
    cases={}
    raster_samples=[]
    for label in ('s3','s3_REVERSED'):
        entry=truth[label]
        sub=out/label
        sub.mkdir(exist_ok=False)
        start=perf_counter_ns()
        prepared=source_region.prepare_region(capture,{'region':{'object':{'name':entry['target']},
                    'source_triangle_indices':[0]}},_camera_directions=[('CALIBRATION',entry['independent_nominal_direction'])])
        scope=source_region.display_state(capture)
        prepared.images=source_region._region_image_store(prepared,sub,scope)
        work={key:0 for key in ('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes',
                'local_verified_images','temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses')}
        stages={}
        frame,sample=source_region._capture_region_frame(prepared,'CALIBRATION',None,scope,work,stages,None,
                    lambda _:None,sampled_pixel=True,primary_source_triangle_index=0)
        png_file=Path(frame['image_path'])
        arrays_file=Path(frame['arrays_path'])
        with np.load(arrays_file,allow_pickle=False) as values,Image.open(png_file) as original:
            assert np.array_equal(np.asarray(original),values['color'])
            offset=int(values['face_patch_offsets'][prepared.object_index])
            result=(values['owners']==prepared.object_index)&(values['triangle_ids']==offset)&np.isfinite(values['depth'])
            source_count=int(np.count_nonzero(result))
            hit=sample['sampled_pixel']
            assert bool(result[hit['row'],hit['column']]) and hit['source_triangle_index']==0
            assert source_count==sample['primary_surface_pixels']==sample['selected_surface_pixels'] and source_count>=16
            raster_samples.append({'mask':result,'depth':values['depth'].copy(),
                    'rgb':values['color'].copy(),'pose':frame['pose']})
        assert work['raster_attempts']==work['raster_completed']==1
        result={'frame':frame,'sample':sample,'work':work,'stages':stages,'confirmed_source_pixels':source_count,
                'elapsed_ns':perf_counter_ns()-start,'PNG':pin(png_file),'NPZ':pin(arrays_file)}
        write(sub/'FRAME.json',result)
        cases[label]={'frame_record':pin(sub/'FRAME.json'),'confirmed_source_pixels':source_count,
                      'view_direction_world':frame['pose']['target_to_eye_unit']}
    first,second=raster_samples
    mask=first['mask']
    assert np.array_equal(mask,second['mask']), 'reversed_target_mask_changed_in_frozen_scene'
    translation=np.array(truth['s3_REVERSED']['translation_m'])
    camera_fields={}
    for key in ('eye','target'):
        a=np.asarray(first['pose'][key])
        b=np.asarray(second['pose'][key])-translation
        camera_fields[key]={'original':a.tolist(),'reversed_after_rebase':b.tolist(),
                           'max_abs_difference_m':float(np.max(np.abs(a-b)))}
    a,b=first['depth'][mask],second['depth'][mask]
    first_pose,second_pose=(row['pose'] for row in raster_samples)
    eye_shift=(np.asarray(second_pose['eye'])-translation)-np.asarray(first_pose['eye'])
    shift_along_eye=float(np.dot(eye_shift,first_pose['target_to_eye_unit']))
    calibration_alignment={
        'pure_object_translation_m':translation.tolist(),
        'target_mask_equal':True,'target_pixels':int(mask.sum()),
        'target_rgb_equal':bool(np.array_equal(first['rgb'][mask],second['rgb'][mask])),
        'target_depth_float64_bits_equal':bool(np.array_equal(a.view(np.uint64),b.view(np.uint64))),
        'target_depth_max_abs_difference':float(np.max(np.abs(a-b))),
        'target_depth_median_signed_difference':float(np.median(b-a)),
        'rebased_eye_difference_toward_eye_m':shift_along_eye,
        'whole_depth_equal':bool(np.array_equal(first['depth'],second['depth'])),
        'whole_rgb_equal':bool(np.array_equal(first['rgb'],second['rgb'])),
        'camera_rebase':camera_fields,
        'span_m':[first_pose['span'],second_pose['span']],
        'near_m':[first_pose['near'],second_pose['near']],
        'far_m':[first_pose['far'],second_pose['far']],
    }
    write(out/'RESULT.json',{'passed':True,'build_fixture_source':pin(saved),'fixture_truth':pin(truth_file),
        'capture':pin(out/'CAPTURE.json'),'prior_installation':pin(prior),'runtime_sources':install['source_sha256'],
        'Blender':0,'models':0,'actual_calibration_rasters':2,'cases':cases,'alignment':calibration_alignment,
        'semantics':'offline reference eye on the reopened dual-copy scene; remapped target membership, no natural product selection'})
    print(json.dumps(cases))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda value:Path(value).resolve(strict=True))
    run(cli.parse_args().root)

