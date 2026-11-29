"""Audit only evidence available before each dispatch, and read back the actual public task pixel."""
from collections import defaultdict
from fractions import Fraction as F
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import base64
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from allocation_inputs import prior
from batch_review import poly
from foreground_feedback import patch_rows
from hit_face_study import address_set
from numerical_boundaries import fixed_grid

def pixel_order(remaining, count):
    intervals=[]
    for row,points in groupby(sorted(remaining),key=lambda p:p[0]):
        for _,part in groupby(enumerate(p[1] for p in points),key=lambda q:q[1]-q[0]):
            cols=[v for _,v in part]
            intervals.append((row,cols[0],len(cols)))
    ranked=[(0,len(remaining))] if remaining else []
    order=[]
    while ranked and len(order)<count:
        lo,hi=min(ranked,key=lambda v:(v[0]-v[1],v[0],v[1]))
        ranked.remove((lo,hi));mid=(lo+hi)//2
        pos=mid
        for row,left,width in intervals:
            if pos<width:
                order.append((row,left+(pos+row)%width))
                break
            pos-=width
        if lo<mid:ranked.append((lo,mid))
        if mid+1<hi:ranked.append((mid+1,hi))
    return order

def audit_schedule(product,candidate):
    st=product['stages'].get('focus_view_direction_selection',{})
    loc=(st.get('rectangular_channel') or {}).get('localized_probe')
    if not loc or 'foreground_feedback' not in loc:return dict(active=False)
    fb=loc['foreground_feedback']
    cams={}
    for name in fb['candidates']:
        v=loc['candidates'][name];pose=v['pose']
        remaining=address_set(patch_rows(pose,[poly(v['projected_support_xy_px_exact'])]))-fixed_grid(pose)
        assert len(remaining)==v['eligible_pixel_centres']
        cams[name]=dict(remaining=remaining,ordinary=pixel_order(remaining,64),seen=set(),hits=0,excluded=0,available=True)
    rank=list(cams)
    scouting=rank.copy()
    total=0;events=[];first={}
    def feasible(n):
        r=cams[n]
        return r['available'] and bool(r['remaining']) and r['hits']+min(64-total,len(r['remaining']))>=16
    for index,b in enumerate(fb['batches']):
        assert 0<=total<64 and not any(d['hits']>=16 for d in cams.values())
        n=b['candidate'];r=cams[n]
        eligible=[k for k in rank if feasible(k)]
        assert n in eligible and index==b['batch_index']
        if candidate and len(rank)>1:
            while scouting and scouting[0] not in eligible:scouting.pop(0)
            reason='initial' if scouting else 'observed_feedback'
            wanted=scouting.pop(0) if scouting else max(eligible,key=lambda k:(cams[k]['hits'],cams[k]['excluded']))
            assert n==wanted,('cross-camera ordering',index,wanted,n)
            assert b['reserved_samples']==0
        else:
            reason='original'
        before_hits={k:cams[k]['hits'] for k in rank}
        v=loc['candidates'][n]
        lo,hi=b['sample_range']
        assert lo==len(r['seen']) and 0<hi-lo<=8 and hi-lo==min(8,64-total-b['reserved_samples'],len(r['remaining']))
        actual=[(p['row'],p['column']) for p in v['samples'][lo:hi]]
        if r['excluded']:expected=pixel_order(r['remaining'],len(actual))
        else:expected=[p for p in r['ordinary'] if p not in r['seen']][:len(actual)]
        assert actual==expected,('within-camera addresses',index,n)
        first.setdefault(n,tuple(actual))
        r['seen'].update(actual);r['remaining'].difference_update(actual)
        ns=sum(bool(p.get('target_hit')) for p in v['samples'][lo:hi])
        r['hits']+=ns
        if any(p.get('status')=='unverified' for p in v['samples'][lo:hi]):r['available']=False
        assert r['hits']==b['candidate_hits'] and ns==b['hits_in_batch']
        start,stop=b['source_range'];lost=0
        for cert in fb['candidates'][n]['sources'][start:stop]:
            for row,left,right in cert.get('excluded_spans',[]):
                cells={(row,i) for i in range(left,right+1)}
                assert cells<=r['remaining']
                lost+=len(cells);r['remaining'].difference_update(cells)
        r['excluded']+=lost;total+=len(actual)
        assert len(r['remaining'])==b['available_after_update'] and lost==b['excluded_centres'] and total==b['total_samples']
        events.append(dict(view=n,reason=reason,eligible=eligible,prior_hits=before_hits,used=len(actual),gained=ns,
                           hits=r['hits'],excluded=lost,remaining=len(r['remaining']),total=total))
    counts={k:d['hits'] for k,d in cams.items()}
    winners=[k for k,h in counts.items() if h>=16]
    assert (winners==[loc['selected_candidate']]) if loc['selected_candidate'] else (not winners)
    if candidate and len(rank)>1 and not winners:assert not any(feasible(k) for k in rank)
    return dict(active=True,pool=rank,batches=events,points=total,confirmed_by_view=counts,chosen=loc['selected_candidate'],
                first_batch_digest={n:sha256(str(v).encode()).hexdigest() for n,v in first.items()})

def public_evidence(body, png, cap):
    """Choose the target pixel using the public result alone; open its frame map to check the pick."""
    focus=body['facts']['focus'];ref=focus['region_ref'];selection=focus['sample'];obj=focus['object']
    assert focus['complete_surface_visibility']=='unknown' and ref['host_id']==obj['host_id'] and ref['instance_id']==obj['instance_id']
    row=focus['primary_source_triangle_index']; assert row in ref['source_triangle_indices']
    assert ref['document_epoch']==body['binding']['document_epoch'] and cap['host_identity']['object_instances'][ref['host_id']]==ref['instance_id']
    frame,=body['frames'];assert (frame['image_ref'],frame['frame_identity'])==(selection['image_ref'],selection['frame_identity'])
    opened=Path(frame['image_path']).read_bytes()
    assert opened==base64.b64decode(png['data'],validate=True) and sha256(opened).hexdigest()==frame['image_sha256']
    file=Path(frame['arrays_path']);assert sha256(file.read_bytes()).hexdigest()==frame['arrays_sha256']
    anchor=selection.get('sampled_pixel')
    picked=None
    if anchor:
        i,j=anchor['row'],anchor['column']
        with np.load(file,allow_pickle=False) as m:
            assert 0<=i<m['owners'].shape[0] and 0<=j<m['owners'].shape[1]
            owner=int(m['owners'][i,j]);assert owner==obj['object_index']
            source=int(m['triangle_ids'][i,j])-int(m['face_patch_offsets'][owner])
            assert source==anchor['source_triangle_index']==row
            assert np.isfinite(m['depth'][i,j])
            picked=dict(row=i,column=j,source=row,object_name=obj['object_name'],depth_m=float(m['depth'][i,j]))
    if body['status']=='complete':assert picked and selection['selected_surface_pixels']>=16
    return dict(source_triangles=sum(len(m['faces']) for m in cap['meshes']),objects=len(cap['meshes']),
                anchor=picked,path_bound=True,selected_pixels=selection['selected_surface_pixels'],
                png_bytes=len(opened),status=body['status'],single_view_complete_surface_claim=False)
