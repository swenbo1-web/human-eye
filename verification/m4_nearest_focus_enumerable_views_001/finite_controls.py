"""Challenge the independent decision trace and public pixel check with closed original packets."""
from copy import deepcopy
from pathlib import Path
import json
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from enumerable_inputs import prior
from finite_evidence import schedule as audit_schedule,public_evidence,decide
from history_finite import connection

def allocation_fields(product):
    trace=audit_schedule(product,True)
    if not trace['active']:return 0
    loc=product['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
    fb=loc['foreground_feedback'];order=trace['pool'];available=dict.fromkeys(order,True)
    remaining={k:loc['candidates'][k]['eligible_pixel_centres'] for k in order}
    reasons={'first probe':'scout_order','observed hits and exclusions':'baseline_rank',
             'certified and affordable':'enumerable_view','single view':'single_view'}
    steps=0
    for step,b in zip(trace['batches'],fb['batches'],strict=True):
        raw=b['allocation'];left=step['budget_before']
        assert raw['remaining_samples']==left and raw['reason']==reasons[step['reason']]
        need=[]
        for k in order:
            h=step['prior_hits'][k];ex=step['excluded_before'][k];rem=remaining[k]
            possible=available[k] and min(rem,left)>0 and h+min(rem,left)>=16
            need.append(dict(candidate=k,pending_centres=rem,hits=h,excluded_centres=ex,
                 sampler_available=available[k],feasible=possible,enumerable=possible and ex>0 and rem<=left))
        assert raw['candidates']==need
        k=step['view'];remaining[k]=step['remaining']
        a,z=b['sample_range']
        if any(v.get('status')=='unverified' for v in loc['candidates'][k]['samples'][a:z]):available[k]=False
        steps+=1
    return steps

def main():
    root=HERE.parents[1];loc=root/'preflight/installed_regression/t18/B'
    cap=prior.read(loc/'CAPTURE.json');prod,=prior.read(loc/'WORK.json')['producer']
    rx,=[j for raw in (loc/'RX.bin').read_bytes().splitlines() if 'content' in (j:=json.loads(raw)).get('result',{})]
    content=rx['result']['content'];body=json.loads(content[0]['text']);img=content[1]
    assert audit_schedule(prod,True)['confirmed_by_view']['RECTANGULAR_CHANNEL_2']==20
    assert public_evidence(body,img,cap)['selected_pixels']==99
    checked=[]
    def fail(name,fn):
        try:fn()
        except (AssertionError,ValueError,IndexError,KeyError) as exc:checked.append(dict(case=name,error=type(exc).__name__))
        else:raise AssertionError('unexpected acceptance '+name)
    def schedule(name,edit):
        p=deepcopy(prod);loc=p['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
        edit(loc,loc['foreground_feedback']['batches'])
        fail(name,lambda:audit_schedule(p,True))
    def expose(name,edit):
        p=deepcopy(body);edit(p);fail(name,lambda:public_evidence(p,img,cap))
    schedule('skip the first untested view',lambda l,b:b[1].update(candidate=b[2]['candidate']))
    schedule('switch after seeing future hits',lambda l,b:b[3].update(candidate=b[0]['candidate']))
    schedule('borrow one hit from another view',lambda l,b:b[-1].update(candidate_hits=b[-1]['candidate_hits']+1))
    schedule('claim 65 shared extra addresses',lambda l,b:b[-1].update(total_samples=65))
    schedule('conceal a reserved allowance',lambda l,b:b[0].update(reserved_samples=8))
    schedule('claim a different excluded address count',lambda l,b:b[0].update(excluded_centres=b[0]['excluded_centres']+1))
    schedule('change the surviving set size',lambda l,b:b[0].update(available_after_update=7))
    schedule('change which angle qualified',lambda l,b:l.update(selected_candidate=b[0]['candidate']))
    def move_pixel(l,b):
        rows=l['candidates'][b[0]['candidate']]['samples'];x=rows[0]
        x['row'],x['column']=rows[1]['row'],rows[1]['column']
    schedule('repeat one pixel under the same camera',move_pixel)
    expose('wrong frame reference',lambda d:d['facts']['focus']['sample'].update(image_ref='unbound'))
    expose('other source in the same object',lambda d:d['facts']['focus']['sample']['sampled_pixel'].update(source_triangle_index=1))
    expose('off-target pixel',lambda d:d['facts']['focus']['sample']['sampled_pixel'].update(row=0,column=0))
    expose('wrong geometry generation',lambda d:d['facts']['focus']['region_ref'].update(document_epoch='past'))
    expose('missing pick in a complete answer',lambda d:d['facts']['focus']['sample'].pop('sampled_pixel'))
    expose('claim whole-surface visibility',lambda d:d['facts']['focus'].update(complete_surface_visibility='complete'))
    expose('PNG digest substitution',lambda d:d['frames'][0].update(image_sha256='0'*64))
    def selection(label,capacities,hits,removed,remaining,scouts,expected,finite=True):
        names=list(capacities)
        actual=decide(names,capacities,hits,removed,remaining,scouts,finite)[0]
        assert actual==expected,(label,actual,expected)
        checked.append(dict(case=label,selected=actual))
    n,m='short','promising'
    selection('exactly affordable certified window wins',{n:16,m:97},{n:0,m:7},{n:2,m:0},16,[],n)
    selection('one point over the allowance uses old ordering',{n:17,m:97},{n:0,m:7},{n:2,m:0},16,[],m)
    selection('zero prior foreground proof cannot promote short view',{n:16,m:97},{n:0,m:7},{n:0,m:0},16,[],m)
    selection('fifteen potential hits remain insufficient',{n:15,m:97},{n:0,m:7},{n:9,m:0},22,[],m)
    selection('scouts precede the newly affordable option',{n:16,m:97},{n:0,m:0},{n:2,m:0},32,[m],m)
    selection('affordable tie uses actual independent hits',{n:16,m:20},{n:1,m:2},{n:9,m:2},20,[],m)
    selection('stable order on equal observed evidence',{n:16,m:16},{n:1,m:1},{n:9,m:9},20,[],n)
    selection('two views cannot pool their hits',{n:5,m:6},{n:8,m:7},{n:9,m:2},11,[],None)
    selection('old schedule with same evidence prefers observed hits',{n:16,m:97},{n:0,m:7},{n:2,m:0},16,[],m,False)
    for arm,would_be_new in [('A',True),('B',False)]:
        a=root/'preflight/installed_regression/a06'/arm
        pv,=prior.read(a/'WORK.json')['producer']
        assert audit_schedule(pv,arm=='B')['active']
        fail('wrong decision rule applied to actual a06 '+arm,lambda:audit_schedule(pv,would_be_new))
    source=root/'preflight/installed_regression/a06/B/WORK.json'
    original,=prior.read(source)['producer']
    for name,field,value in [('falsify pending count','pending_centres',0),('remove foreground proof','excluded_centres',0),
                             ('declare too many hits','hits',16),('deny affordable window','enumerable',False)]:
        tampered=deepcopy(original)
        steps=tampered['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']['foreground_feedback']['batches']
        sample=next(x for x in steps if x['allocation']['reason']=='enumerable_view')
        rec=next(c for c in sample['allocation']['candidates'] if c['candidate']==sample['candidate'])
        assert rec[field]!=value;rec[field]=value
        fail(name,lambda:allocation_fields(tampered))
    checked_batches=0;packets=0
    for path in list((root/'preflight/installed_regression').glob('*/B/WORK.json'))+list((HERE/'holdout_runs/B').glob('*/PRODUCER.json')):
        content=prior.read(path)
        producers=content['producer'] if path.name=='WORK.json' else [content]
        for producer in producers:
            if producer.get('work',{}).get('result_cache_hit'):continue
            checked_batches+=allocation_fields(producer)
            packets+=1
    prior.write(HERE/'ALLOCATION_TRACE.json',dict(packets=packets,batches=checked_batches,mutations=4))
    prior.write(HERE/'NEGATIVE.json',checked);print(len(checked),len(set(r['case'] for r in checked)))
if __name__=='__main__':main()
