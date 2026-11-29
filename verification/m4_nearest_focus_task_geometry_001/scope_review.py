"""Score original frames, all extra ray hits and the public task without using the scope chosen by the product."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import SETS,prior,digest
from scope_optics import check_frame,native_sculpt_distance,raster,subject
from review_geometry import nearest,witness
from finite_evidence import public_evidence
from allocation_evidence import fixed_grid

def get_names(d):
    q=d['arguments']['query']
    return q['objects'][0]['name'],q['focus']['task_region']['reference']['name']

def calibrate():
    rows={}
    for key,spec in SETS.items():
        d=prior.source(key,HERE);cap=d['capture'];target,ref=get_names(d)
        truth=nearest(cap,target,ref)
        row=truth[1][0][0]
        assert row==prior.read(HERE/'TRUTH.json')[key]['selected_source_index']
        pose_rows=[]
        for pose in prior.proposed_poses(spec[0]):
            o,s,_,_=raster(cap,pose)
            pose_rows.append(int(np.sum((o==subject(cap,target))&(s==row))))
        dest=HERE/'holdout_runs/CAL'/key
        frame=prior.read(dest/'FRAME.json')
        optics=check_frame(cap,target,row,frame)
        assert optics['selected']==prior.read(dest/'SAMPLE.json')['selected_surface_pixels']
        rows[key]=dict(calibrated=optics,three_reference_directions=pose_rows,
                       known_reachable=max([*pose_rows,optics['selected']])>=16)
        print(key,pose_rows,optics['selected'],flush=True)
    # Actual meshes and interfaces, including shifted negative controls, have distinct immutable identities.
    cases={k:prior.source(k,HERE)['capture'] for k in ['g01','g02','g03','g04','g11']}
    group=[cases[k]['meshes'][-1] for k in ['g02','g03','g04','g11']]
    for mesh in group:
        assert mesh['faces']==group[0]['faces']
        diff=np.asarray(mesh['vertices'])-np.asarray(group[0]['vertices'])
        assert np.max(np.ptp(diff,axis=0))<1.5e-14
    assert cases['g03']['meshes']==cases['g11']['meshes']
    assert cases['g01']['meshes']==cases['g02']['meshes'][:-1]
    assert not cases['g11']['display_snapshot']['objects'][-1]['visible_get']
    assert rows['g01']['calibrated']['image_sha']==rows['g02']['calibrated']['image_sha']
    assert rows['g03']['calibrated']['selected']<rows['g02']['calibrated']['selected']
    prior.write(HERE/'CALIBRATED.json',rows)

def audit_rays(st,work,cap,target,si):
    loc=(st.get('rectangular_channel') or {}).get('localized_probe')
    result=dict(uniform=work.get('focus_view_probe_samples',0),localized=work.get('focus_localized_probe_samples',0),cameras={})
    assert result['uniform']==64*len(st.get('votes',{})) and result['localized']<=64
    if not loc:
        assert result['localized']==0
        return result
    oi=subject(cap,target);checked=0
    for name,trial in loc['candidates'].items():
        pose=trial['pose'];owner,row,depth,_=raster(cap,pose)
        grid=sorted(fixed_grid(pose))
        assert sum(owner[i,j]==oi and row[i,j]==si for i,j in grid)==loc['uniform_votes'][name]
        pairs=[];actual=[]
        for entry in trial['samples']:
            i,j=entry['row'],entry['column'];pairs.append((i,j))
            native_owner=owner[i,j]
            assert (None if native_owner<0 else int(native_owner))==entry['owner_object_index']
            assert (None if native_owner<0 else int(row[i,j]))==entry['owner_source_triangle_index']
            hit=bool(native_owner==oi and row[i,j]==si)
            assert hit==entry['target_hit']
            if native_owner>=0:assert abs(entry['depth_m']-depth[i,j])<1e-9
            else:assert entry['depth_m'] is None
            actual.append(hit)
        assert len(pairs)==len(set(pairs)) and not (set(pairs)&set(grid))
        assert sum(actual)==trial['hits']
        checked+=len(pairs)
        result['cameras'][name]=dict(whole_frame_target=int(((owner==oi)&(row==si)).sum()),confirmed=sum(actual),
                                      checked=len(pairs),non_target=len(pairs)-sum(actual))
    assert checked==result['localized']==loc['samples_checked']
    return result

def examine(d,prod,body,blocks,use_rays=True,cached=False):
    cap=d['capture'];target,ref=get_names(d)
    f=body['facts']['focus'];assert f==prod['facts']['focus'] and body['status']==prod['status']
    assert f['object']['object_name']==target and f['reference']['object_name']==ref
    row=f['primary_source_triangle_index'];scenario=d['id']
    truth=native_sculpt_distance(cap,target,ref) if scenario=='r03' else nearest(cap,target,ref)
    measured=dict(exact_squared_m2=str(truth[0]),tied_endpoint_rows=len(truth[1]))
    work=prod['work'];st=prod.get('stages',{}).get('focus_view_direction_selection') or {}
    report=dict(status=body['status'],reason=f['stop_reason'],scene_objects=len(cap['meshes']),
                actual_faces=sum(len(m['faces']) for m in cap['meshes']),rendered=work['raster_completed'],target=target,
                visual_reachable_evidence=False,independent_distance=measured,full_visibility=f['complete_surface_visibility'])
    assert report['full_visibility']=='unknown' and report['rendered']<=2
    if row is None:
        assert body['status']=='unknown' and not prod['frames'] and not prod['constructed_frames'] and len(blocks)==1
        assert f['region_ref'] is None and f['sample'] is None and f['nearest_surface']['status']=='unknown'
        assert work['raster_completed']==0
        return dict(report,unmeasured_reason=f['nearest_surface']['reason'])
    w=witness(f,cap,(target,ref),truth)
    report['witness']=dict(distance_m=w['distance_m'],source_pair=w['nearest_source_pair'],actual_points_m=w['actual_points_m'])
    if not prod['frames']:
        assert not d['arguments'].get('include_image',True) and not prod['constructed_frames'] and len(blocks)==1
        return report
    assert len(blocks)==2
    public=public_evidence(body,blocks[1],cap);report['public']=public
    imgs=[check_frame(cap,target,row,frame) for frame in prod['constructed_frames']]
    frame,=prod['frames'];optic=next((img for img in imgs if img['image_sha']==frame['image_sha256'] and img['selected']==public['selected_pixels']),None)
    if optic is None:optic=check_frame(cap,target,row,frame)
    assert optic['selected']==public['selected_pixels'] and (body['status']=='complete')==(optic['selected']>=16)
    assert len(imgs)==work['raster_completed'] or (work.get('result_cache_hit') and not work['raster_completed'])
    report.update(optic=optic,frames=imgs,visual_reachable_evidence=body['status']=='complete',
                  chosen=st.get('chosen_candidate'),selection_reason=st.get('reason'),aperture=st.get('aperture'),
                  scope={k:v for k,v in st.items() if ('geometry' in k or 'scope' in k) and isinstance(v,(dict,str,int))})
    report['rays']=audit_rays(st,work,cap,target,row) if use_rays and not work.get('result_cache_hit') else {}
    return report

def score(arm):
    result={}
    for key in prior.read(HERE/'holdout_inputs/INDEX.json'):
        d=prior.source(key,HERE)
        root=HERE/'holdout_runs'/arm/key
        tx,rx=(prior.read(root/name) for name in ('REQUEST.json','RESPONSE.json'))
        assert tx['id']==rx['id'] and tx['params']=={'name':'human_eye_scene_observe','arguments':d['arguments']}
        raw,*_=rx['result']['content'];body=json.loads(raw['text'])
        assert not rx['result'].get('isError') and all(t not in raw['text'] for t in ['"excluded_spans"','"localized_probe"','"vertices_world"'])
        product=prior.read(root/'PRODUCER.json')
        out=examine(d,product,body,rx['result']['content'])
        out.update(clock=prior.read(root/'CLOCK.json'),text_bytes=len(raw['text'].encode('utf8')))
        result[key]=out
        print(arm,key,out['status'],out.get('optic',{}).get('selected'),out.get('rays',{}).get('localized'),flush=True)
    prior.write(HERE/(arm+'_REVIEW.json'),result)
if __name__=='__main__':
    if sys.argv[1]=='CAL':calibrate()
    else:score(sys.argv[1])
