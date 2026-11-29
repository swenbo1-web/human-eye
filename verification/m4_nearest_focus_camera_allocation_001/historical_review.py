"""Independently open both installed stdio replies, frames and source captures for each historical input."""
from pathlib import Path
from hashlib import sha256
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from allocation_review import prior,check,nearest,public_evidence,audit_schedule,rounded_first
from allocation_evidence import poly,patch_rows,address_set,fixed_grid
from numerical_boundaries import camera_id
from finalize_iterative import spectrum
from review_geometry import witness

ROOT=HERE.parents[1]
ORIG=prior.HERE
ARCH=ROOT/'preflight/installed_regression'
DETAIL={'t18','t13','t09','a12','a06','face_limit','owner_limit'}

def capture_source(k):
    if k.startswith('t'):folder=ORIG
    elif k.startswith('q'):folder=prior.OLD
    elif k in {'s82','s83','s84'}:
        # The sealed dense regression uses the actual multi-object Blender capture.
        old=ORIG.parents[1]/'preflight/regression'/k
        tx,=[t for line in (old/'TX.bin').read_bytes().splitlines() if (t:=json.loads(line)).get('method')=='tools/call']
        return dict(capture=prior.read(old/'source/CAPTURE.json'),arguments=tx['params']['arguments'])
    elif k in {'face_limit','owner_limit'}:folder=prior.PRIOR/'limits'
    else:folder=prior.PRIOR
    return prior.source(k,folder)

def initial_residual(cap,product):
    f=product['facts']['focus'];target=(f['object']['object_index'],f['primary_source_triangle_index'])
    loc=product['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
    fb=loc['foreground_feedback'];out={}
    for view,entry in fb['candidates'].items():
        b=next((v for v in fb['batches'] if v['candidate']==view),None)
        if not b:continue
        v=loc['candidates'][view];pose=v['pose']
        remaining=address_set(patch_rows(pose,[poly(v['projected_support_xy_px_exact'])]))-fixed_grid(pose)
        count0,count1=b['sample_range'];assert count0==0
        remaining.difference_update((s['row'],s['column']) for s in v['samples'][:count1])
        lo,hi=b['source_range']
        for cert in entry['sources'][lo:hi]:
            for row,left,right in cert.get('excluded_spans',[]):
                remaining.difference_update((row,col) for col in range(left,right+1))
        assert len(remaining)==b['available_after_update']
        hidden_truth=sum(hit==target for hit,distance in rounded_first(cap,pose,remaining))
        out[view]=dict(initial_batch=len(v['samples'][:count1]),first_hits=b['candidate_hits'],
            remaining_after_first=len(remaining),remaining_correct_by_all_depths=hidden_truth,
            posthoc_supported=b['candidate_hits']+hidden_truth,spent_at_end=len(v['samples']),hits_at_end=v['hits'])
    return out

def process(k,arm,data):
    loc=ARCH/k/arm
    cap=prior.read(loc/'CAPTURE.json');assert cap==data['capture']
    txs=[json.loads(i) for i in (loc/'TX.bin').read_bytes().splitlines()]
    emits=[json.loads(i) for i in (loc/'RX.bin').read_bytes().splitlines()]
    tx,=[q for q in txs if q.get('method')=='tools/call']
    rx,=[q for q in emits if q.get('id')==tx['id']]
    assert tx['params']['name']=='human_eye_scene_observe' and tx['params']['arguments']==data['arguments']
    work=prior.read(loc/'WORK.json')
    assert 'stdio_eof' in work['closed'] and prior.read(loc/'PROCESS.json')['exit']==0
    blocks=rx['result']['content'];body=json.loads(blocks[0]['text']);raw=blocks[0]['text'].encode()
    common=dict(status=body['status'],complete=body['status']=='complete',text_bytes=len(raw),
                rx_bytes=(loc/'RX.bin').stat().st_size,work_records=len(work['rasters']),original_TX=sha256((loc/'TX.bin').read_bytes()).hexdigest())
    if rx['result'].get('isError'):
        assert len(blocks)==1 and not work['producer'] and body['error']=='Attention raster pixel work budget exceeded'
        return dict(**common,error=body['error'],materialized=len(list((loc/'state.json.active_observation').rglob('*.npz'))))
    assert len(blocks)==2 and all('"'+name+'"' not in blocks[0]['text'] for name in ('localized_probe','seed_samples','excluded_spans'))
    p,=work['producer'];source=body['facts']['focus']['primary_source_triangle_index']
    info=public_evidence(body,blocks[1],cap)
    target=body['facts']['focus']['object']['object_name'];ref=body['facts']['focus']['reference']['object_name']
    w=witness(body['facts']['focus'],cap,(target,ref),nearest(cap,target,ref))
    assert body['facts']['focus']==p['facts']['focus']
    audit=audit_schedule(p,arm=='B')
    direction=p['stages'].get('focus_view_direction_selection',{})
    locstats=(direction.get('rectangular_channel') or {}).get('localized_probe') or {}
    pools={n:camera_id(v['pose']) for n,v in locstats.get('candidates',{}).items()}
    result=dict(**common,public=info,witness=w,pool=pools,schedule=audit,actual_rasters=p['work']['raster_completed'])
    if k in DETAIL or k.startswith('t'):
        full=check(loc,cap,p,body,blocks[1],target,ref,data,batches=True)
        result.update(optic=spectrum(full['optic']),rays=full['rays'],frame_pixels=[f['selected'] for f in full['frames']])
    if k in ('a06','t18'):result['initial_windows']=initial_residual(cap,p)
    return result

def main():
    inventory=prior.read(ARCH/'RESULT.json')
    out={}
    for k,pair in inventory['cases'].items():
        data=capture_source(k)
        rows={a:process(k,a,data) for a in 'AB'}
        assert all(r['status']==pair[a]['status'] for a,r in rows.items())
        if 'public' in rows['A'] and 'public' in rows['B']:
            assert rows['A']['pool']==rows['B']['pool']
            for a,r in rows.items():assert r['public']['selected_pixels']==pair[a]['pixels']
            assert rows['A']['witness']['exact_squared_m2']==rows['B']['witness']['exact_squared_m2']
        out[k]=rows
        print(k,[(a,r['status'],r.get('public',{}).get('selected_pixels')) for a,r in rows.items()],flush=True)
    prior.write(HERE/'HISTORICAL.json',out)
if __name__=='__main__':main()
