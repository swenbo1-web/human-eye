"""Integer checks on proportional reduction, two lights and spatial rebalancing."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import numpy as np
import scalar_stop,scalar_panels,rig_proof,mixed_bounds as mb
import several as ms
import verify_relit as vr
from several import io

PLAN='6393f623bd1ba339f5da1f72dcb59dd34afa29433a02ac147805a1d4abd15ee5'
RIG='ed75706ad84e8c8772e36d1e98847801385014f167048db3201b841514d3bc43'
COUNTER='f5ee0ab1b523fc19e0dc28d77b2a3c25b876c2a41f81161113d5521eaa84593c'
CASE='P180v-smooth'


def material(row,doc,width,truths):
    k,_,j,ans,old,c,r,t=row
    goal=vr.ls.old.truth(truths[k[0]],k,j)
    need(np.array_equal(goal.target,t))
    key=old[:,2].astype(np.float32)
    need(np.array_equal(old[:,2],io.endpoint(j,key)))
    note=vr.check(j,goal,ans,key,doc,width)
    y=j.xyz.copy()
    y[:,2]=io.endpoint(j,io.key(j.xyz,doc['row']['key']))
    z=row[:4]+(y,)+row[5:]
    n,h=ms.whole(z,width,False)
    note.update(affected=n,possibly_dark=h,prior_total_mm=float(abs(old[:,2]-j.xyz[:,2]).sum()*1000))
    return z,note


def fixed(row,lights,measured):
    q=ms.trial(row,measured)
    return mb.interval(*mb.edges(row,[0]*len(q.nodes),measured),lights,3)


def verify():
    entry=io.unbox(HERE/'rig.json.gz',RIG)
    prev=io.unbox(HERE/'panels.json.gz',PLAN)['cases']
    extra=io.unbox(HERE/'rig_counter.json.gz',COUNTER)
    rows={v[0]:v for v in ms.cases()}
    truths=vr.actuals()
    need(entry['case']==CASE and extra['candidate']==RIG and extra['panels']==PLAN)
    need(extra['old']==entry['prior']and len(prev)==18)
    old=rows[CASE]
    proofs={}
    left=[]
    for k,t in prev.items():
        if t['result']['status']=='excluded':
            proofs[k]=scalar_panels.verify(rows[k],t['witnesses'],t['result'])
        else:
            need(t['result']['status']=='open')
            left.append(k)
    need(left==['X233v-smooth']and len(proofs)==17)
    general=scalar_stop.run(old,extra['fixed'])
    need(general['high']['intervals']==21)
    data=entry['record']
    L=entry['lights']
    need(len(L)==2)
    notes={}
    for tag,h in data['refit'].items():
        r=int(tag)
        z,note=material(old,h['trial'],r,truths)
        w=extra['counters'][tag]
        m,n=w['weights']
        need(min(m,n)>0 and m+n==2048)
        a,b=L
        pair=[[x*m*b[2]for x in a],[x*n*a[2]for x in b]]
        need(pair==w['record']['lights'])
        val=mb.interval(*mb.edges(z,w['record']['flags'],False),pair,3)
        need(val==w['audit']and val['gain'][1]<0)
        note.update(counter=val,weights=[m,n])
        notes[tag]=note
    need(set(notes)=={'2','3'}and notes['2']['possibly_dark']==0)
    doc=data['closed']
    z,note=material(old,doc['record'],3,truths)
    check=rig_proof.verify(z,L,doc['rig'])
    need(check==doc['audit']and check['lower_pm']>0)
    need(np.array_equal(z[4][:,2]!=z[2].xyz[:,2],old[4][:,2]!=old[2].xyz[:,2]))
    before=fixed(old,L,True)
    now=fixed(z,L,True)
    need(before['gain'][1]<0 and now['gain'][0]>0 and now['before']==before['before'])
    witness=extra['additional']
    additional=mb.verify(z,witness['record'],3,False)
    need(additional==witness['audit'])
    note.update(power=check,old_pair_disclosed=before,new_pair_disclosed=now,
                other_lamps_adverse=additional,actual_addresses=len(z[3]))
    smooth={}
    for k,v in extra['tests'].items():
        _,p=material(rows[k],v['trial'],3,truths)
        need(p['possibly_dark']==0)
        smooth[k]=p
    need(sorted(smooth)==['P160v-smooth','X282v-smooth'])
    return dict(development_only=True,scalar_excluded=proofs,scalar_open=left,second_check=general,
        intermediate=notes,rig=note,front_lit=smooth,documents=[RIG,PLAN,COUNTER])


if __name__=='__main__':
    ensure_isolated()
    record=verify()
    print(len(record['scalar_excluded']),record['rig']['power'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),record))
