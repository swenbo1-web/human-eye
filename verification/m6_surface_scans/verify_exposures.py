"""Solver-free replay of the finite address challenge and realized alternatives.

By default reproduce all 788 per-reply upper bounds. '--observed' skips
counterfactual ticks and certifies only the realized 50 alternatives.
"""
from pathlib import Path
import sys,time,math
from fractions import Fraction as F
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import HERE,read,need,loaded,save,encoded,hashed,ensure_isolated
import beam_finish as bf
import proof_io as io
import verify_relit as vr

pre=bf.pre
bq=pre.bq
W='d89cc72170707f1af4cede8436affc57c0cce079bd62351bc5d46abeddfbf674'
EDGE='3c425b49114f066322f3a22fd8b7862bb8346c9d93ab74fba27bfb153b9b74fd'
GY=pre.GY
CASE=pre.CASE


def checked(j,ans,x):
    need(type(x)is int and x>=0)
    z=F(float(j.target[x,2]))
    r=F(15,2000000)
    return list(range(math.ceil((z-r)*1048576),math.floor((z+r)*1048576)+1))


def verify_read(row,goal,source,expected):
    ys=[round(float(goal.target[i,2])*(1<<20))for i in expected]
    item=dict(source=source,side=0,values=ys)
    body={CASE:dict(ids=expected,answers=[item],call=row['call'])}
    need(hashed(encoded(body)+b'\n')==row['digest'] and item==row['observations'])
    return dict(zip(expected,ys))


def verify_price(j,ans,node,i):
    w=node['witness']
    b=pre.sc.Bound(j,ans,w)
    results=node['checks']
    need([q['settings']for q in results]in ([list(pre.BASE)],[list(pre.BASE),list(pre.MID)]))
    for q in results:
        computed=b.certify(*q['settings'])
        computed.pop('faces')
        need(dict(computed,settings=q['settings'])==q)
    need(node['i']==i and ans[i]==node['answer'])
    return min(q['upper_pm']for q in results)


def prove_final(j,t,key,ans,i,entry):
    extra=entry['answer']
    need(entry['id']==i and extra==ans[i])
    if entry['status']=='excluded':
        witness=entry['witness']
        score=bf.ex.exterior(j,ans,witness)
        need(score==entry['bound']and score['upper_pm']<=GY)
        return dict(status='excluded',level='enriched',ceiling_pm=score['upper_pm'])
    need(entry['status']=='constructed')
    h=vr.check(j,t,ans,key,entry['trial'],3,False)
    return dict(h,status='constructed',level='enriched')


def checked_inputs():
    a=io.unbox(HERE/'light_positions.json.gz',pre.POSITIONS)
    supplied=io.unbox(HERE/'obstruction.json.gz',pre.TWO)
    narrow=io.unbox(HERE/'repriced.json.gz',bf.MID)
    edge=io.unbox(HERE/'beam_edge.json.gz',EDGE)
    swap=io.unbox(HERE/'swap.json.gz',W)
    need(a['prior']==bq.vb.DIGEST and supplied['choices']==narrow['prior']==pre.POSITIONS)
    need(narrow['case']==supplied['case']==CASE and edge['earlier']==bf.MID and swap['prior']==EDGE)
    return a,supplied,narrow['decisions'],edge['final'],swap


def verify(full=True):
    start=time.perf_counter()
    j,ans,key,t,base,cells=pre.original()
    plan,issued,middle,tail,swap=checked_inputs()
    source=vr.actuals()['X']['source'][CASE]
    need(source==issued['target'])
    # Reconstruct the permission-independent list of admissible observations.
    domain={v for u in j.tri[j.actual_faces].tolist()for v in u if j.moving[v]and j.demand[v]>.03}
    need(len(domain)==66 and len(ans)==16 and set(cells)==domain-set(ans))
    actual={i:round(float(t.target[i,2])*(1<<20))for i in domain}
    need(all(q==actual[i]for i,q in ans.items()))
    b=bq.original(j,ans,base)
    scores=Counter()
    per={}
    touched=0
    recalc=0
    for i,rows in sorted(cells.items()):
        avail=checked(j,ans,i)
        need([q[0]for q in rows]==avail and actual[i]in avail)
        ok=0
        for tick,value,nodes in rows:
            if tick==actual[i]or full:
                p,n=bq.response(b,i,tick)
                need((p,n)==(value,nodes))
                recalc+=1
                touched+=n
            ok+=value<=GY
        scores[ok==len(avail)]+=1
        per[i]=dict(excluded=ok,total=len(avail),low=min(y for x,y,z in rows),
                    mean=sum(y for x,y,z in rows)/len(rows))
    q=sorted(cells,key=lambda i:(-per[i]['low'],-per[i]['mean'],i))
    r=min(cells,key=lambda i:(j.mm[i,0]**2+j.mm[i,1]**2,i))
    need(plan['summary']['choices']==dict(priced=q[0],nearest=r)and q==plan['summary']['priority'])
    seen=0
    sumdel=0
    notes={}
    first=second=0
    for i,x,cap in pre.queries(t,cells):
        seen+=len(cells[i])
        sumdel+=per[i]['excluded']
        if cap<=GY:
            detail=dict(status='excluded',level='fixed',ceiling_pm=cap)
        else:
            first+=1
            extra=ans|{i:x}
            cap=verify_price(j,extra,middle[str(i)],i)
            if cap<=GY:
                detail=dict(status='excluded',level='repriced',ceiling_pm=cap)
            else:
                second+=1
                detail=prove_final(j,t,key,extra,i,tail[str(i)])
        notes[i]=dict(detail,answer=x,locked=bool(j.locked[i]),first_rank=1+q.index(i))
    need(first==len(middle)and second==len(tail)and len(notes)==50)
    need(sumdel==plan['summary']['excluded']and seen==plan['summary']['outcomes'])
    need(plan['summary']['all_excluded']==scores[True])
    observed={}
    # Two physical, one-scalar reads. The logs retain both failed proposals.
    need(set(issued['report'])=={'priced','nearest'})
    for name,row in issued['report'].items():
        i=row['address']
        x=row['reply']
        need(i==plan['summary']['choices'][name]and x==actual[i])
        need(row['upper_pm']==next(y for g,y,z in cells[i]if g==x))
        need(notes[i]['status']=='excluded'and all(not t['trial'] for t in row['tests'].values()))
        observed[name]=dict(i=i,answer=x,ceiling_pm=notes[i]['ceiling_pm'])
    good=[i for i,d in notes.items()if d['status']=='constructed']
    need(good==[849]and notes[849]['locked'])
    # Sixteen *actual* instrument responses recompute the result of fitting
    # with one old coordinate replaced. The worker never receives read 882.
    drop,add=swap['changed']
    need(drop in ans and add==good[0]and len(swap['cases'])==1)
    ids=sorted((set(ans)-{drop})|{add})
    row=swap['cases']['swap']
    need(ids==row['ids'] and len(ids)==16)
    answers=verify_read(row,t,source,ids)
    need(swap['first']['status']=='open'and swap['first']['log']==row['result']['log'])
    s=row['result']
    need(s['status']=='constructed')
    comparison=vr.check(j,t,answers,key,s['trial'],3,False)
    old=bf.ex.post.ba.displacement(j,key)
    new=bf.ex.post.ba.displacement(j,io.key(j.xyz,s['trial']['row']['key']))
    need(new[add]==0 and list(np.flatnonzero(new[j.locked]))==[])
    comparison.update(original_peak_mm=float(old.max()),original_total_mm=float(old.sum()),
          higher_than_original=int(sum(new>old)),address=add,position_mm=j.mm[add].tolist(),
          replaced=drop,shortening=s['attempts'][-1]['millionths'],actual_inputs=len(answers))
    counts=Counter(v['level']+'_'+v['status']for v in notes.values())
    return dict(elapsed_s=time.perf_counter()-start,alternatives=notes,by_stage=dict(counts),
            grid=dict(replayed=recalc,total=seen,refuted=sumdel,addresses_closed=scores[True],cells=touched),
            instrument=observed,only=good,swap=comparison,sources=[bq.vb.DIGEST,pre.POSITIONS,pre.TWO,bf.MID,EDGE,W])


if __name__=='__main__':
    ensure_isolated()
    result=verify('--observed'not in sys.argv[1:])
    print(result['grid'],result['by_stage'],result['swap'])
    if len(sys.argv)>1 and not sys.argv[1].startswith('--'):
        print(save(Path(sys.argv[1]),result))
