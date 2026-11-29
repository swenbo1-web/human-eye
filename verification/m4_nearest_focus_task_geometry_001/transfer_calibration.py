"""Search a fixed angular grid for reference evidence on the original, unaltered dense overhang. No directions enter A or B."""
from pathlib import Path
from hashlib import sha256
from math import sqrt
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import prior
from scope_optics import raster,subject,check_frame,nearest

def run():
    site=Path(sys.argv[1]).resolve(strict=True);sys.path.insert(0,str(site))
    from human_eye_plugin.source_region import prepare_region,display_state,_region_image_store,_capture_region_frame
    case=prior.source('r02',HERE);cap=case['capture'];target='S034';ref='M4_Focal'
    value,pairs=nearest(cap,target,ref)
    row=pairs[0][0]
    assert row==0 and cap['meshes'][subject(cap,target)]['name']==target
    axes=[(1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1)]
    poses=[]
    for ix,slope in enumerate((1/16,1/8,1/4,1/2,1.)):
        for j,(x,y) in enumerate(axes):
            length=sqrt(x*x+y*y)
            v=[x/length,y/length,slope]
            poses.append((f'SLOPE{ix}_AZ{j}',v))
    out=HERE/'transfer_reference';out.mkdir(exist_ok=True);assert not any(out.iterdir())
    p=prepare_region(cap,{'region':{'object':{'name':target},'source_triangle_indices':[row]}},_camera_directions=poses)
    posemap={v['name']:v for v in p.cameras['views']}
    assert len(posemap)==len(poses)
    values={};source=subject(cap,target)
    for name,raw_direction in poses:
        pose=posemap[name]
        owner,face,z,_=raster(cap,pose)
        count=int(np.sum((owner==source)&(face==row)))
        values[name]=dict(direction=raw_direction,count=count)
    selected=next((key for key in values if values[key]['count']>=16),None)
    result=dict(case='r02',asset_capture_sha=prior.read(HERE/'TRUTH.json')['r02']['original_native_rx_sha'],
                exact_distance_m=sqrt(value),source_index=row,threshold=16,scanned=values,first_qualifying=selected,
                reached=sum(v['count']>=16 for v in values.values()),supplemental_reference_rasters=0)
    if selected:
        display=display_state(cap);p.images=_region_image_store(p,out,display)
        work=dict.fromkeys(('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes','local_verified_images',
                           'temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses'),0)
        frame,sample=_capture_region_frame(p,selected,None,display,work,{},None,lambda _:None,
                                          sampled_pixel=True,primary_source_triangle_index=row)
        optics=check_frame(cap,target,row,frame)
        assert optics['selected']==sample['selected_surface_pixels']==values[selected]['count']
        prior.write(out/'FRAME.json',frame);prior.write(out/'SAMPLE.json',sample)
        result.update(actual_reference=optics,supplemental_reference_rasters=work['raster_completed'])
    prior.write(HERE/'TRANSFER_CALIBRATION.json',result)
    print(result['reached'],selected,result.get('actual_reference',{}).get('selected'),flush=True)
if __name__=='__main__':run()
