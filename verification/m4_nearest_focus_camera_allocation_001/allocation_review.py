"""Recompute calibrated pixels and independent truth, then read the installed product's public results."""
from hashlib import sha256
import json
import sys
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from allocation_inputs import SPECS,prior
from allocation_evidence import audit_schedule,public_evidence
from independent_review import check,error_receipt
from review_geometry import contrast,nearest
from numerical_boundaries import check_frame,rounded_first

def all_target_pixels(cap,pose,name,source_row):
    # In an orthographic view, clipping only decreases the triangle's screen-space bounding rectangle.
    idx,mesh=next((i,m) for i,m in enumerate(cap['meshes']) if m['name']==name)
    v=np.asarray(mesh['vertices'])[mesh['faces'][source_row]]
    view=np.asarray(pose['view_matrix']);proj=np.asarray(pose['projection_matrix'])
    assert np.array_equal(proj[3],[0.,0.,0.,1.]) and np.array_equal(view[3],[0.,0.,0.,1.])
    cam=v@view[:3,:3].T+view[:3,3]
    clip=cam@proj[:3,:3].T+proj[:3,3]
    size=np.asarray(pose['size_px']);xy=(clip[:,:2]*[1,-1]+1)*(size-1)/2
    lo=np.maximum(np.floor(xy.min(axis=0)).astype(int)-1,0)
    hi=np.minimum(np.ceil(xy.max(axis=0)).astype(int)+1,size-1)
    xy=[(y,x) for y in range(lo[1],hi[1]+1) for x in range(lo[0],hi[0]+1)]
    count=sum(owner==(idx,source_row) for owner,d in rounded_first(cap,pose,xy))
    return dict(count=count,checked_centres=len(xy))

def calibration(where=HERE):
    result={}
    for key,spec in SPECS.items():
        data=prior.source(key,where);cap=data['capture']
        row=nearest(cap,'Piece','Reference')[1][0][0]
        assert row==prior.read(where/'TRUTH.json')[key]['selected_source_index']
        p=where/'holdout_runs/CAL'/key
        frame=prior.read(p/'FRAME.json');report=check_frame(p,cap,frame,'Piece',row)
        optic=contrast(cap,'Piece',row,frame)
        assert optic['selected']==prior.read(p/'SAMPLE.json')['selected_surface_pixels']==report['selected_pixels']
        poses=prior.proposed_poses(spec[0])
        pool=[all_target_pixels(cap,v,'Piece',row) for v in poses]
        actual=all_target_pixels(cap,frame['pose'],'Piece',row)
        assert actual['count']==optic['selected'],(key,actual,optic['selected'])
        result[key]=dict(reference_frame=optic,clean_proposal_counts=pool,known_reachable=max(v['count'] for v in [actual,*pool])>=16,
                         at_designated_view=optic['selected']>=16,source=row)
        print(key,optic['selected'],[v['count'] for v in pool],flush=True)
    prior.write(where/'CALIBRATED.json',result)

def read_public(loc,cap,data,arm,target='Piece',ref='Reference',offset=(0,0,0),known=None):
    tx=prior.read(loc/'REQUEST.json');rx=prior.read(loc/'RESPONSE.json')
    assert tx['params']['name']=='human_eye_scene_observe' and tx['params']['arguments']==data['arguments'] and tx['id']==rx['id']
    blocks=rx['result']['content'];raw=blocks[0]['text'];body=json.loads(raw)
    if rx['result'].get('isError'):
        return error_receipt(loc,body,blocks)
    assert len(blocks)==2 and all('"'+k+'"' not in raw for k in ('seed_samples','excluded_spans','localized_probe','vertices_local','vertices_world'))
    p=prior.read(loc/'PRODUCER.json')
    v=check(loc,cap,p,body,blocks[1],target,ref,data,offset,known,batches=True)
    v.update(schedule=audit_schedule(p,arm=='B'),public=public_evidence(body,blocks[1],cap),
             text_bytes=len(raw.encode('utf8')),tx_file_bytes=(loc/'REQUEST.json').stat().st_size,
             response_file_bytes=(loc/'RESPONSE.json').stat().st_size,clock=prior.read(loc/'CLOCK.json'))
    return v

def review(arm):
    results={}
    for key in SPECS:
        data=prior.source(key,HERE);cap=data['capture']
        r=read_public(HERE/'holdout_runs'/arm/key,cap,data,arm)
        results[key]=r
        print(key,r['status'],r.get('optic',{}).get('selected'),r.get('rays',{}).get('extra'),flush=True)
    prior.write(HERE/(arm+'_REVIEW.json'),results)

if __name__=='__main__':
    if sys.argv[1]=='CAL':calibration()
    else:review(sys.argv[1])
