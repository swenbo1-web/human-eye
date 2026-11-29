"""Verify the camera decision from only facts available before that batch."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from enumerable_inputs import prior
from allocation_evidence import audit_schedule as address_audit,public_evidence

def decide(order,available,hits,removed,cap_left,scouts,prefer_finite):
    eligible=[k for k in order if available[k]>0 and hits[k]+min(available[k],cap_left)>=16]
    for view in scouts:
        if view in eligible:
            return view,'first probe',eligible,[]
    small=[k for k in eligible if removed[k]>0 and available[k]<=cap_left]
    use_short=prefer_finite and bool(small)
    pool=small if use_short else eligible
    pick=max(pool,key=lambda k:(hits[k],removed[k])) if pool else None
    return pick,'certified and affordable' if use_short else 'observed hits and exclusions',eligible,small

def schedule(p,prefer_finite):
    record=address_audit(p,False)
    if not record['active']:return record
    loc=p['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
    fb=loc['foreground_feedback']
    order=record['pool']
    left={k:loc['candidates'][k]['eligible_pixel_centres'] for k in order}
    hits=dict.fromkeys(order,0);excluded=dict.fromkeys(order,0)
    scouts=order.copy();budget=64
    for step,raw in zip(record['batches'],fb['batches'],strict=True):
        view=step['view']
        if len(order)>1:
            expected,reason,eligible,small=decide(order,left,hits,excluded,budget,scouts,prefer_finite)
            assert view==expected and raw['reserved_samples']==0,('chosen camera',expected,view,budget,left,hits)
            if reason=='first probe':
                scouts=scouts[scouts.index(view)+1:]
            else:scouts=[]
            assert step['eligible']==eligible
            step.update(reason=reason,affordable=small)
        else:step.update(reason='single view',affordable=[])
        step.update(budget_before=budget,left_before=left.copy(),excluded_before=excluded.copy())
        hits[view]=step['hits'];excluded[view]+=step['excluded']
        a,b=raw['sample_range']
        bad=any(s.get('status')=='unverified' for s in loc['candidates'][view]['samples'][a:b])
        left[view]=0 if bad else step['remaining']
        budget-=step['used']
    assert budget==64-record['points']
    if len(order)>1 and not record['chosen']:
        assert decide(order,left,hits,excluded,budget,[],prefer_finite)[0] is None
    return record
