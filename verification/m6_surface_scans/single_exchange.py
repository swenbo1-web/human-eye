"""Audit all response codes with one prior observation withheld.

The larger conditioned set gives exclusions only. A positive certificate
is checked again in its own full uncertainty set. Post-disclosure work.
No held-out truth required to solve these subproblems.
"""
from pathlib import Path
from collections import Counter
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,pin,save,read,loaded,verify_sources,sources_lock,ensure_isolated
import verify_bit as vb
from verify_bit import bw,ui,ls,io
from lamp_branches import ex
from verify_swaps import negative
import numpy as np


def inputs():
    j,a,y,w,cells=ui.br.inputs()
    pattern=io.unbox(HERE/'binary.json.gz',vb.BINARY)
    successful={(r['i'],r['x'])for r in pattern['rows']}
    need(len(successful)==len(pattern['rows'])==11)
    work=[]
    for i in sorted({p for p,z in successful}):
        order,q=bw.RULES[i]
        steps=sorted([z for p,z in successful if p==i],key=lambda t:order*t)
        for v in sorted(a):
            work.extend((i,v,x)for x in steps)
    return j,a,y,w,work


def choose(j,a,key,w,lights,i,v,x,view,previous):
    other={k:z for k,z in a.items()if k!=v}
    s=other|{i:x}
    need(len(s)==16)
    if previous:
        # Re-derive the actual proofs at this code. No property of an
        # earlier code is taken to establish the current result.
        h=io.key(j.xyz,previous)
        step=ui.ball.Bundle(j,s,view)
        checks=ui.Require(step)
        note,result=checks.ask(h)
        if result:
            return dict(status='constructed',trial=result,origin='shared')
    e=ui.br.pre.fit(j,other,key,{i:x},w,lights)
    note,series=ui.br.selection(e,lights)
    if series is None:
        return note
    estimate,prices,y=min(series,key=lambda z:z[0])
    last=series[-1]
    record=ui.inside(j,s,view,last[1],last[2],offset=.5e-6,steps=9)
    if record['status']=='constructed':
        return dict(note,status='constructed',trial=record['result'],origin='coupled')
    return dict(note,status='open',witness=prices,estimate=estimate,
                partial=record,probe=last[2].tolist(),light=[r['point']for r in last[1]['images']])


def export(dst,cases,methods):
    verify_sources(methods)
    flat=[loaded(p)for p in cases]
    need(len(flat)==len(set((o['i'],o['v'],o['x'])for o in flat)))
    meta=save(dst/'OUTCOMES.json',dict(rows=cases,methods=methods))
    f=dst/'exchange.json.gz'
    ui.pack.export(f,dict(schema=1,units='metres',source=meta['sha256'],prior=vb.BINARY,rows=flat))
    return pin(f)


def run(root,dep,sub):
    need(Path(sub).name==sub and sub.startswith('replacement_'))
    dst=root/sub
    dst.mkdir()
    start=time.perf_counter()
    seals=pin(root/'REPLIES_RECHECK.json')
    need(seals['sha256']==vb.FULL)
    methods=sources_lock([HERE/q for q in ('SIXTEEN.md','single_exchange.py','lamp_branches.py',
        'lamp_interior.py','reprice_lamp.py','relief_exchange.py','lighting_balance.py')])
    j,a,key,w,tasks=inputs()
    need(len(tasks)==176)
    lock=save(dst/'PLAN.json',dict(methods=methods,known=True,tasks=tasks,earlier=seals))
    ui.cones.runtime(dep)
    ui.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ui.ex.post.live(root,ui.CASE)
    pool=ui.br.pre.initial(j,a,key,w)
    rows=[]
    counts=Counter()
    before={}
    for i,v,x in tasks:
        t0=time.perf_counter()
        row=choose(j,a,key,w,pool,i,v,x,view,before.get((i,v)))
        status=row['status']
        if status=='constructed':
            before[i,v]=row['trial']['key']
        p=save(dst/f'{i}_{v}_{x}.json',dict(row,i=i,v=v,x=x,seconds=time.perf_counter()-t0))
        rows.append(p)
        counts[status]+=1
        if len(rows)%8==0 or status=='open':
            print(i,v,x,len(rows),dict(counts),round(time.perf_counter()-start,2),flush=True)
    result=export(dst,rows,methods)
    save(dst/'END.json',dict(output=result,counts=dict(counts),elapsed_s=time.perf_counter()-start,plan=lock))
    return result


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
