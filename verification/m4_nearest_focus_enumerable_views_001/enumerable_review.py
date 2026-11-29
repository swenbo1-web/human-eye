"""Verify new specimens against independent whole-scene depth, same-frame picks and per-batch history."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from enumerable_inputs import SPECS,prior
from finite_evidence import schedule,public_evidence
from allocation_evidence import poly,patch_rows,address_set,fixed_grid
from allocation_review import all_target_pixels,nearest,contrast,check_frame,check,rounded_first,error_receipt
from finalize_iterative import spectrum

def blind_calibration():
    result={}
    for k,spec in SPECS.items():
        d=prior.source(k,HERE);cap=d['capture']
        row=nearest(cap,'Piece','Reference')[1][0][0]
        assert row==prior.read(HERE/'TRUTH.json')[k]['selected_source_index']
        dest=HERE/'holdout_runs/CAL'/k
        frame=prior.read(dest/'FRAME.json')
        raw=check_frame(dest,cap,frame,'Piece',row)
        optic=contrast(cap,'Piece',row,frame)
        assert raw['selected_pixels']==optic['selected']==prior.read(dest/'SAMPLE.json')['selected_surface_pixels']
        trials=[all_target_pixels(cap,pose,'Piece',row)['count'] for pose in prior.proposed_poses(spec[0])]
        assert all_target_pixels(cap,frame['pose'],'Piece',row)['count']==optic['selected']
        result[k]=dict(candidates=trials,designated=optic['selected'],known_reachable=max([optic['selected'],*trials])>=16,
                       source=row,calibration_png=frame['image_sha256'])
        print(k,optic['selected'],trials,flush=True)
    prior.write(HERE/'CALIBRATED.json',result)

def remaining_truth(product,sched,cap):
    """Only after the experiment, check whether exhausting each first affordable window could really reach 16."""
    if not sched['active']:return {}
    loc=product['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
    fb=loc['foreground_feedback']
    focus=product['facts']['focus']
    target=focus['object']['object_index'],focus['primary_source_triangle_index']
    sets={k:address_set(patch_rows(v['pose'],[poly(v['projected_support_xy_px_exact'])]))-fixed_grid(v['pose'])
          for k,v in loc['candidates'].items() if k in fb['candidates']}
    result={}
    for e,b in zip(sched['batches'],fb['batches'],strict=True):
        for k in e['affordable']:
            if k in result:continue
            pool=sets[k];assert 0<len(pool)==e['left_before'][k]<=e['budget_before']
            true_hits=sum(which==target for which,d in rounded_first(cap,loc['candidates'][k]['pose'],pool))
            result[k]=dict(eligible_centers=len(pool),true_target_remaining=true_hits,observed_hits=e['prior_hits'][k],
                           reachable_by_exhaustion=true_hits+e['prior_hits'][k]>=16,
                           first_offered_before_batch=b['batch_index'],selected_immediately=(e['view']==k))
        k=b['candidate'];v=loc['candidates'][k]
        lo,hi=b['sample_range'];sets[k].difference_update((p['row'],p['column']) for p in v['samples'][lo:hi])
        a,z=b['source_range']
        for cert in fb['candidates'][k]['sources'][a:z]:
            for y,x1,x2 in cert.get('excluded_spans',[]):sets[k].difference_update((y,x) for x in range(x1,x2+1))
    return result

def holdouts(arm):
    results={}
    for k,spec in SPECS.items():
        d=prior.source(k,HERE);cap=d['capture']
        dest=HERE/'holdout_runs'/arm/k
        tx,rx=(prior.read(dest/f) for f in ['REQUEST.json','RESPONSE.json'])
        assert tx['id']==rx['id'] and tx['params']['name']=='human_eye_scene_observe' and tx['params']['arguments']==d['arguments']
        blocks=rx['result']['content'];raw=blocks[0]['text'];body=json.loads(raw)
        if rx['result'].get('isError'):
            results[k]=error_receipt(dest,body,blocks)
            continue
        assert len(blocks)==2 and not any('"'+x+'"' in raw for x in ('localized_probe','vertices_world','vertices_local','excluded_spans','seed_samples'))
        p=prior.read(dest/'PRODUCER.json')
        row=check(dest,cap,p,body,blocks[1],'Piece','Reference',d,batches=True)
        state=schedule(p,arm=='B')
        result=dict(status=row['status'],complete=row['complete'],optic=spectrum(row['optic']),witness=row['witness'],rays=row['rays'],
                    frames=row['frames'],public=public_evidence(body,blocks[1],cap),bytes=len(raw.encode()),
                    clock=prior.read(dest/'CLOCK.json'),schedule=state,residual_truth=remaining_truth(p,state,cap))
        results[k]=result
        print(k,result['status'],result['optic']['selected'],result['rays']['extra'],flush=True)
    prior.write(HERE/(arm+'_REVIEW.json'),results)
if __name__=='__main__':
    if sys.argv[1]=='CAL':blind_calibration()
    else:holdouts(sys.argv[1])
