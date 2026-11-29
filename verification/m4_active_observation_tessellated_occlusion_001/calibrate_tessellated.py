"""Actual full-scene calibration at one fixed archived camera with paired rays."""
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

PRIMARY=('coarse','within','over','v04')
OPEN_FILLED=('hole_open','hole_filled','closed_self')
SCOPES=(*PRIMARY,*OPEN_FILLED,'hidden_panel')
PRIOR='M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
GUIDE='06fe6309e0c4f9dfb9c17a0ff2c489f8a441ea386a61875afe1602f46656fa18'


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def exact_plane(mesh,rows):
    faces=mesh['faces'][rows[0]:rows[1]]
    vertex_ids=sorted({j for f in faces for j in f})
    points={j:tuple(map(Q,mesh['vertices'][j])) for j in vertex_ids}
    a,b,c=(points[x] for x in faces[0])
    n=cross(tuple(x-y for x,y in zip(b,a,strict=True)),tuple(x-y for x,y in zip(c,a,strict=True)))
    assert any(n)
    constant=sum(x*y for x,y in zip(n,a,strict=True))
    assert all(sum(x*y for x,y in zip(n,v,strict=True))==constant for v in points.values())
    return {'source_interval':rows,'point_count':len(points),'mesh':mesh['name'],
            'binary64_world_coordinate_exact_plane_normal':list(map(str,n)),
            'plane_constant':str(constant)}


def native_panel(case,capture):
    name=next((row['current_name'] for row in case['role_mapping'] if row['archived_name']=='Perforated panel'),case['target'])
    idx=next(i for i,m in enumerate(capture['meshes']) if m['name']==name)
    mesh=capture['meshes'][idx]
    source=case['derived_variant'].get('self_owned_board_target_source_rows',[0,len(mesh['faces'])])
    return idx,mesh,source


def render(scope,target,source_region,capture,archived,out):
    out.mkdir()
    args={'region':{'object':{'name':target},'source_triangle_indices':[0]}}
    setup=source_region.prepare_region(capture,args,_camera_directions=[('FOCUS',archived['target_to_eye_direction_rational'])])
    # Retain the entire archived orthographic eye, basis, target, frustum
    # and both matrices. The admissible proof camera never goes through
    # the product's requests, discovery, or view-selection routines.
    setup.cameras['views'][0]=archived
    assert archived['name']=='FOCUS'
    display=source_region.display_state(capture)
    setup.images=source_region._region_image_store(setup,out,display)
    work=dict.fromkeys(('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes',
        'local_verified_images','temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses'),0)
    frame,sample=source_region._capture_region_frame(setup,'FOCUS',None,display,work,{},None,
                lambda _:None,sampled_pixel=True,primary_source_triangle_index=0)
    assert frame['pose']==archived and work['raster_completed']==1
    image,arrays=(Path(frame[k+'_path']) for k in ('image','arrays'))
    with np.load(arrays,allow_pickle=False) as npz:
        color,depth,owners,triangle,offsets=(npz[key] for key in ('color','depth','owners','triangle_ids','face_patch_offsets'))
    with Image.open(image) as img:
        assert np.array_equal(color,np.asarray(img))
    idx=next(x['object_index'] for x in frame['image_scope']['objects'] if x['object_name']==target)
    mask=(owners==idx)&(triangle==offsets[idx])&np.isfinite(depth)
    assert int(mask.sum())==sample['primary_surface_pixels']
    record=out/'FRAME.json'
    stock.save(record,{'scope':scope,'frame':frame,'sample':sample,'PNG':stock.pin(image),'NPZ':stock.pin(arrays),
                            'pixels':int(mask.sum()),'target_mask_sha256':sha256(mask.tobytes()).hexdigest()})
    return {'color':color,'depth':depth,'owners':owners,'source':triangle,'target':mask,
            'offsets':offsets,'record':stock.pin(record),'image':image.read_bytes()}


def main(root,phase):
    pre=root/'preflight'
    dest=pre/'tessellated_guides_presave' if phase=='presave' else pre/'tessellated_calibration'
    dest.mkdir(exist_ok=phase=='current')
    capture_path=pre/'presave_ready/CAPTURE.json' if phase=='presave' else dest/'CAPTURE.json'
    truth_path=pre/('presave_ready/TRUTH.json' if phase=='presave' else 'fixture/TRUTH.json')
    scenes=stock.read(capture_path)['scenarios']
    truth=stock.read(truth_path)['cases']
    previous=root.parent/PRIOR
    archive=previous/'review/admin/coplanar_comparison/holdout_runs/B/coarse/PRODUCER.json'
    guide_pin=stock.pinned(archive,GUIDE)
    saved=stock.read(archive)['constructed_frames'][-1]['pose']
    cwd=stock.read(previous/'preflight/INSTALL_CUSTODY.json')
    sys.path.insert(0,cwd['installation']['path'])
    from human_eye_plugin import source_region
    actual={label:render(label,truth[label]['target'],source_region,scenes[label],saved,dest/label) for label in SCOPES}
    valid=actual['coarse']
    counts={k:int(v['target'].sum()) for k,v in actual.items()}
    for label in PRIMARY:
        m=actual[label]
        assert m['image']==valid['image']
        for k in ('color','owners','source','target'):
            assert np.array_equal(m[k],valid[k]),(label,k)
        assert np.array_equal(m['depth'].view(np.uint64),valid['depth'].view(np.uint64))
        assert counts[label]==counts['coarse'] and counts[label]>=16
    # Each open-source ray uses an actual depth-derived point in this exact
    # array. Every one in the filled pair must have the new positive-depth
    # foreground, with its actual ownership and authored input triangle row.
    through=actual['hole_open']['target']
    assert np.array_equal(through,valid['target']) and counts['hole_open']>16
    points=np.argwhere(through)
    evidence={}
    for label in ('hole_filled','closed_self'):
        full=actual[label]
        idx,mesh,rows=native_panel(truth[label],scenes[label])
        l,r=truth[label]['derived_variant']['fill_source_rows']
        local=full['source'][through]-full['offsets'][idx]
        good=(full['owners'][through]==idx)&(rows[0]+l<=local)&(local<rows[0]+r)
        nearer=actual['hole_open']['depth'][through]-full['depth'][through]
        assert counts[label]==0 and int(good.sum())==len(points) and float(nearer.min())>0.
        evidence[label]={'all_open_target_rays_replaced_by_actual_fill_rows':True,'source_owner_index':idx,
                        'source_owner_name':mesh['name'],'source_local_minmax':[int(local.min()),int(local.max())],
                        'compared_real_pixel_count':len(points),'positive_depth_difference_m_min':float(nearer.min()),
                        'positive_depth_difference_m_max':float(nearer.max()),
                        'coordinates_examples':points[:8].tolist()}
    exact_planes={}
    for label in OPEN_FILLED:
        idx,mesh,rows=native_panel(truth[label],scenes[label])
        exact_planes[label]=exact_plane(mesh,rows)
    result={'passed':True,'phase':phase,'raster_count':len(actual),'source':stock.pin(capture_path),
            'truth':stock.pin(truth_path),'archived_actual_producer':guide_pin,
            'exact_shared_camera':saved,'same_current_full_frame_color_depth_owner_src_of_primary':True,
            'source0_mask_pixels':counts,'frame_records':{k:v['record'] for k,v in actual.items()},
            'matched_open_filled_rays':evidence,'support_planes_exact_in_current_binary64':exact_planes,
            'no_camera_in_formal_arguments':True,'Blender':0,'model':0}
    stock.save(dest/'RESULT.json',result)
    print(json.dumps({'counts':counts,'depth':evidence},ensure_ascii=False))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])

