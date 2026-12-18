"""Post-hoc one-for-one exchanges. Verify each constructive or negative claim.

For 49 possible insertions the 17-read problem is already impossible.
Dropping evidence cannot make its robust feasible set larger. This
implication uses interval inclusion and the identical permission mask.
All sixteen survivors of this pruning are checked individually.
"""
from pathlib import Path
import sys,time
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,save,ensure_isolated
import lamp_interior as ui
import lamp_swaps
import verify_exposures as ev
import verify_relit as vr
import numpy as np

ls=ui.ls
io=ls.io
hp=ui.hp
EXTRA='1f2b01f6ed95d0f61292298d67fea8e4ab7831a01fc1791538c7df00228d920a'


def supplement(j,t,ans,note):
    need(note['status']=='constructed')
    row=note['result']
    y=io.key(j.xyz,row['key'])
    m=ls.pc.ps.model(j,ans)
    a,b=m.jobs
    c,w=ls.interval(j,ans)
    need(a.target.tobytes()==b.target.tobytes()==c.tobytes())
    need(all(abs(float(t.target[i,2]-c[i,2]))*1000<=w[i]for i in m.base))
    need(not hp.vr.fails(m.jobs,y,sorted(ans),ls.pc.ps.rt.R))
    evidence=m.check(y)
    need(evidence==row['angular']and evidence['monotone']and evidence['feasible_normals'])
    small=hp.chart(m,ls.pc.ps.rt.R)
    proof=hp.fc.verify(hp.cv.Curved(small,0),hp.cb.Band(m.jobs,[]),y,row['balance']['note'])
    need(proof==row['balance']['proof']and proof['verified']and row['visible']['ok'])
    nominal=hp.vu.measure(y,m.jobs,row['nominal'])
    real=hp.vu.validate(t,y)
    need(real['gain_mm']>.021)
    cover=vr.coverage(j,ans,y,3)
    need(cover==row['cover']and cover['minimum_pm']>0)
    return dict(key=row['key']['sha256'],cover=cover,balance=proof['margin_mm4'],
                nominal=nominal,measured=real,status='constructed')


def negative(j,ans,node,witness=None):
    b=node['bound']
    test=ui.ex.exterior(j,ans,node['witness']if witness is None else witness,*b['settings'])
    need(test==b and test['upper_pm']<=ev.GY)
    return dict(status='excluded',upper_pm=b['upper_pm'],cells=b['tested'])


def verify():
    t0=time.perf_counter()
    old=ev.verify(False)
    j,ans,key,t,first,tick=lamp_swaps.cells()
    need(len(ans)==16 and old['only']==[849]and old['alternatives'][849]['answer']==tick)
    other=io.unbox(HERE/'swaps.json.gz',ui.SWAPS)
    tighter=io.unbox(HERE/'interior_swap.json.gz',EXTRA)
    need(other['prior']==ev.W and tighter['prior']==ui.SWAPS and tighter['kind']=='swap')
    need(other['added']==849 and set(map(int,other['outcomes']))==set(ans)-{882})
    parts={row['i']:row for row in tighter['details']}
    need(len(parts)==len(tighter['details'])==3)
    need(all(F(abs(F(tick,2**20)-F(float(j.target[i,2]))))*1000<=F(15,2000)
        for i,tick in ans.items()))
    allcodes=ans|{849:tick}
    out={882:dict(status='constructed',new_execution=True,measured=old['swap']['geometry'])}
    # The underlying permission and orientation must be invariant. The
    # narrow ±0.0005 box at the removed vertex is inside the ±0.008 box.
    full=ls.pc.ps.model(j,allcodes).jobs[0]
    for i,entry in other['outcomes'].items():
        v=int(i)
        fresh={x:u for x,u in allcodes.items()if x!=v}
        kept=ls.pc.ps.model(j,fresh).jobs[0]
        need(full.sign==kept.sign==j.sign and np.array_equal(full.free,kept.free)and
             np.array_equal(j.free,kept.free)and np.array_equal(kept.locked,j.locked))
        if entry['status']=='excluded':
            out[v]=negative(j,fresh,entry)
        elif entry['status']=='constructed':
            out[v]=dict(vr.check(j,t,fresh,key,entry['trial'],3,False),status='constructed')
        else:
            need(entry['status']=='open')
            out[v]=supplement(j,t,fresh,parts.pop(v))
    need(not parts and len(out)==16)
    wins=sorted(i for i,x in out.items()if x['status']=='constructed')
    blocked=len(old['alternatives'])-len(old['only'])
    need(wins==[728,814,850,863,879,882]and blocked==49)
    return dict(seconds=time.perf_counter()-t0,insert=849,tick=tick,real_swap=882,
        inherited=16*blocked,winners=wins,excluded=16*blocked+len(out)-len(wins),results=out,
        sources=[ev.W,ui.SWAPS,EXTRA])


if __name__=='__main__':
    ensure_isolated()
    record=verify()
    print(record['winners'],record['excluded'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),record))
