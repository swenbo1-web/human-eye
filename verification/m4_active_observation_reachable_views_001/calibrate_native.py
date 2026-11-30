"""Verify actual reopened bodies and render the two archived physical guide poses."""
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys
from hashlib import sha256

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from native_inputs import verified,admission
import numpy as np
from PIL import Image


def determinant(m):
    return sum(m[0][i]*(m[1][(i+1)%3]*m[2][(i+2)%3]-m[1][(i+2)%3]*m[2][(i+1)%3])
               for i in range(3))


def exact_local(frame, point):
    m=[[Fraction(v) for v in row] for row in frame]
    b=[Fraction(x)-m[i][3] for i,x in enumerate(point)]
    axes=[r[:3] for r in m[:3]]
    d=determinant(axes)
    assert d>0
    value=[determinant([[b[i] if j==axis else v for j,v in enumerate(row)]
                        for i,row in enumerate(axes)])/d for axis in range(3)]
    assert all((v*2**24).denominator==1 for v in value)
    return value


def verify_box(body, vertex):
    boundary=[]
    coordinate=list(zip(*vertex,strict=True))
    limits=[(min(v),max(v)) for v in coordinate]
    corners=set(product(*limits))
    assert len(vertex)==8 and set(map(tuple,vertex))==corners
    for axis in range(3):
        for limit in limits[axis]:
            on=[row for row in body['faces'] if all(vertex[v][axis]==limit for v in row)]
            assert len(on)==2 and len(set(on[0]) | set(on[1]))==4
            assert len(set(on[0]) & set(on[1]))==2
            both=set(on[0]) & set(on[1])
            p,q=[vertex[i] for i in both]
            assert all(p[j]!=q[j] for j in range(3) if j!=axis)
            boundary.extend(on)
    assert {tuple(v) for v in boundary}=={tuple(v) for v in body['faces']}
    return limits


def shell(map_by_name,cap):
    rows={m['name']:m for m in cap['meshes']}
    transform=map_by_name['Component A']['matrix_world_actual_f32']
    assert all(p['matrix_world_actual_f32']==transform for p in map_by_name.values())
    local={k:[exact_local(transform,pos) for pos in rows[v['stock_name']]['vertices']]
           for k,v in map_by_name.items()}
    boxes={k:verify_box(rows[v['stock_name']],local[k]) for k,v in map_by_name.items() if k.startswith('J')}
    if 'J6' not in boxes:
        return {'full_shell_certified':False,'additional_front_wall_absent':True}
    sides=[('J2',1,'J6',0),('J3',1,'J4',0),('J5',1,'J1',0)]
    low=[boxes[left][i][top] for i,(left,top,right,bottom) in enumerate(sides)]
    high=[boxes[right][i][bottom] for i,(left,top,right,bottom) in enumerate(sides)]
    assert all(low[i]<p[i]<high[i] for p in local['Component A'] for i in range(3))
    for i,(a,_,b,_) in enumerate(sides):
        assert all(boxes[k][j][0]<=low[j]<high[j]<=boxes[k][j][1]
                   for k in (a,b) for j in range(3) if j!=i)
    return {'full_shell_certified':True,'common_exact_world_affine':True,
            'all_six_closed_rectangular_faces_cover_box':True,
            'inner_local_minmax':[[str(v) for v in low],[str(v) for v in high]],
            'sides':sides}


def main(root):
    pins,_,_=admission(root)
    site=Path(stock.read(verified(pins['baseline']))['installation']['path'])
    sys.path.insert(0,str(site))
    from human_eye_plugin import source_region as provider
    f=root/'preflight/fixture'
    proof=stock.read(f/'EXACT_NATIVE_PROJECTION.json')
    out=root/'preflight/native_calibration'
    out.mkdir()
    all_cases={}
    for label in ('h13','h14'):
        dest=out/label
        dest.mkdir()
        exact=verified(proof['reopened_stock'][label])
        cap=stock.read(exact)
        mapping=proof['archive_object_role_map'][label]
        target=mapping['Component A']['stock_name']
        geometry=shell(mapping,cap)
        assert geometry['full_shell_certified']==(label=='h14')
        archived=pins['cases'][label]['guide']
        guide=stock.read(verified(archived))
        pose=guide['pose']
        name=pose['name']
        region={'region':{'object':{'name':target},'source_triangle_indices':[0]}}
        setup=provider.prepare_region(cap,region,_camera_directions=[(name,pose['target_to_eye_direction_rational'])])
        setup.cameras['views'][0]=pose
        display=provider.display_state(cap)
        setup.images=provider._region_image_store(setup,dest,display)
        work=dict.fromkeys(('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes',
             'local_verified_images','temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses'),0)
        frame,sample=provider._capture_region_frame(setup,name,None,display,work,{},None,lambda _:None,
                                                  sampled_pixel=True,primary_source_triangle_index=0)
        assert frame['pose']==pose and work['raster_completed']==1
        image,arrays=(Path(frame[key+'_path']) for key in ('image','arrays'))
        with np.load(arrays,allow_pickle=False) as npz:
            color,depth,owners,triangle,offsets=(npz[k] for k in ('color','depth','owners','triangle_ids','face_patch_offsets'))
        with Image.open(image) as png:
            assert np.array_equal(color,np.asarray(png))
        idx=next(row['object_index'] for row in frame['image_scope']['objects'] if row['object_name']==target)
        mask=(owners==idx)&(triangle==offsets[idx])&np.isfinite(depth)
        count=int(mask.sum())
        assert count==sample['selected_surface_pixels'] and (count>=16 if label=='h13' else count==0)
        stock.save(dest/'FRAME.json',{'scope':label,'frame':frame,'sample':sample,'PNG':stock.pin(image),'NPZ':stock.pin(arrays)})
        all_cases[label]={'exact_reopened_source':stock.pin(exact),'same_archived_pose_identity':archived,
                          'selected_source_pixels':count,'frame_record':stock.pin(dest/'FRAME.json'),
                          'selected_mask_sha256':sha256(mask.tobytes()).hexdigest(),
                          'measured_rasters':1,'geometry':geometry}
    receipt=out/'RESULT.json'
    stock.save(receipt,{'passed':True,'scopes':all_cases,'native_Blender':0,'model':0,'software_rasters':2,
                       'calibration_pose_never_used_in_public_itinerary':True})
    print(stock.pin(receipt))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
