"""Repeat the old fixed geometric guides on newly reopened native source, privately."""
from hashlib import sha256
from PIL import Image
from pathlib import Path
import sys

import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as contract

PREVIOUS=HERE.parent/'m4_active_observation_usability_001/calibrate_usability.py'
def replay(source_region, capture, target, name, direction, folder):
    folder.mkdir(parents=True,exist_ok=False)
    prepared=source_region.prepare_region(capture,{'region':{'object':{'name':target},
        'source_triangle_indices':[0]}},_camera_directions=[(name,direction)])
    display=source_region.display_state(capture)
    prepared.images=source_region._region_image_store(prepared,folder,display)
    work=dict.fromkeys(('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes',
        'local_verified_images','temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses'),0)
    frame,sample=source_region._capture_region_frame(prepared,name,None,display,work,{},None,
                  lambda _:None,sampled_pixel=True,primary_source_triangle_index=0)
    assert work['raster_attempts']==work['raster_completed']==1
    image,arrays=(Path(frame[k+'_path']) for k in ('image','arrays'))
    object_index=next(row['object_index'] for row in frame['image_scope']['objects'] if row['object_name']==target)
    with np.load(arrays,allow_pickle=False) as npz:
        color,depth,owners,source,offsets=(npz[key] for key in ('color','depth','owners','triangle_ids','face_patch_offsets'))
    with Image.open(image) as png:
        assert np.array_equal(np.asarray(png),color)
    mask=(owners==object_index)&(source==offsets[object_index])&np.isfinite(depth)
    count=int(mask.sum())
    if count:
        assert sample['primary_surface_pixels']==sample['selected_surface_pixels']==count
    else:
        assert sample is None or sample['primary_surface_pixels']==sample['selected_surface_pixels']==0
    raw={'frame':frame,'sample':sample,'PNG':contract.pin(image),'NPZ':contract.pin(arrays),
         'target_current_object_index':object_index,'target_source_triangle_index':0,
         'source0_pixels':count,'task_owner_mask_sha256':sha256(mask.tobytes()).hexdigest()}
    record=folder/'FRAME.json'
    contract.save(record,raw)
    return (color,depth.view(np.uint64),owners,source,mask),count,contract.pin(record),image.read_bytes()



def cameras(case):
    slope=case['height']/(case['front_edge']+.035)
    rows={f'opening_{round(k*100):03d}':(1.,0.,k*slope) for k in (.24,.46,.65,.83,.91,1.3)}
    rows.update(away=(-1.,0.,slope/2),side1=(0.,1.,slope/2),side2=(0.,-1.,slope/2),
                above=(0.,0.,1.),oblique=(1.,.10,slope/2))
    rotation=np.asarray(case['rotation'])
    return {name:(rotation@np.asarray(axis)).tolist() for name,axis in rows.items()}


def main(root,mode):
    pre=root/'preflight'
    fixture=pre/'fixture'
    mounted=pre/('presave_ready' if mode=='presave' else 'dense_scope_calibration')
    out=pre/'dense_scope_guides_presave' if mode=='presave' else mounted
    out.mkdir(exist_ok=mode!='presave')
    contract_file=mounted/'CAPTURE.json'
    source_corpus=contract.read(contract_file)['scenarios']
    truth_path=pre/'presave_ready/TRUTH.json' if mode=='presave' else fixture/'TRUTH.json'
    truth=contract.read(truth_path)['cases']
    custody=root.parent/'M4-ACTIVE-OBSERVATION-CROSS-PLANE-001/preflight/INSTALL_CUSTODY.json'
    installation=Path(contract.read(custody)['installation']['path']).resolve(strict=True)
    sys.path.insert(0,str(installation))
    from human_eye_plugin import source_region
    core=('coarse','boundary512','boundary513','dense','hidden_dense','dense_same_mesh','dense_blocked','dense_self_blocked')
    old=pre/'dense_scope_controls/presave_ready_owned_call_replay/A/boundary512/PRODUCER.json'
    frame=contract.read(old)['constructed_frames'][-1]
    shared=frame['pose']['target_to_eye_direction_rational']
    stem=cameras(truth['dense'])
    # Four critical rays, including the old real product camera and controls
    # from the sealed optical sweep. No ray is sent as a business request.
    directions={'same_qualified_pose':shared,'lower_opening':stem['opening_046'],
                'upper_opening':stem['opening_091'],'behind':stem['away']}
    results={}
    selected_masks={}
    for name in core:
        results[name]={}
        for label,direction in directions.items():
            data,value,record,image=replay(source_region,source_corpus[name],truth[name]['target'],
                                           label,direction,out/name/label)
            results[name][label]={'pixels':value,'frame_record':record,'fixed_direction':direction}
            if label=='same_qualified_pose':
                selected_masks[name]=data[-1]
        if name in ('dense_blocked','dense_self_blocked'):
            assert all(v['pixels']==0 for v in results[name].values()), (name,results[name])
        else:
            assert results[name]['same_qualified_pose']['pixels']>=16,(name,results[name])
    for name in ('boundary512','boundary513','dense','hidden_dense','dense_same_mesh'):
        assert np.array_equal(selected_masks['coarse'],selected_masks[name]),name
    counts={name:{label:row['pixels'] for label,row in poses.items()} for name,poses in results.items()}
    result={'passed':True,'phase':mode,'scopes':list(core),'raster_count':len(core)*len(directions),
            'actual_Blender':0,'model':0,'same_qualified_camera_and_target_mask_for_all_six_open':True,
            'source':contract.pin(contract_file),'fixed_ray_parent':contract.pin(old),'truth':contract.pin(truth_path),
            'candidate_poses_not_in_formal_requests':True,'cases':results}
    contract.save(out/'RESULT.json',result)
    print(counts)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])

