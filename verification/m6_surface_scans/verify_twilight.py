"""Challenge an old numerical candidate, then replay its replacement.

twilight.json.gz is the original compressed receipt with named fields
rather than the generic packed-mesh envelope. Verify its bytes directly.
"""
from pathlib import Path
import json,gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,hashed,ensure_isolated,save
import twilight
import verify_swaps as sw
from verify_swaps import hp,ls,io,ev
import box_margin as mb

SHA='56e5eadc39312ae9136ddb99b252ec8544c8441536b3e4adec9910d84c7b12cd'


def positive(j,s,row):
    m=ls.pc.ps.model(j,s)
    y=io.key(j.xyz,row['key'])
    a,b=m.jobs
    c,w=ls.interval(j,s)
    need(a.target.tobytes()==b.target.tobytes()==c.tobytes())
    need(not hp.vr.fails(m.jobs,y,sorted(s),ls.pc.ps.rt.R))
    checks=m.check(y)
    need(checks==row['angular']and checks['monotone']and checks['feasible_normals'])
    chart=hp.chart(m,ls.pc.ps.rt.R)
    verify=hp.fc.verify(hp.cv.Curved(chart,0),hp.cb.Band(m.jobs,[]),y,row['balance']['note'])
    need(verify==row['balance']['proof']and verify['verified']and row['visible']['ok'])
    nominal=hp.vu.measure(y,m.jobs,row['nominal'])
    center=hp.vu.validate(a,y)
    need(center['gain_mm']>.021)
    cover=mb.prove(j,s,y)
    need(cover==row['cover']and cover['minimum_pm']>0)
    return dict(key=row['key']['sha256'],cover=cover,balance=verify['margin_mm4'],
                nominal=nominal,measured=center,status='constructed')


def load():
    raw=(HERE/'twilight.json.gz').read_bytes()
    need(hashed(raw)==SHA)
    d=json.loads(gzip.decompress(raw))
    need(d['prior']==twilight.plan.MORE)
    return d


def verify():
    packet=load()
    j,s,slot,initial=twilight.known()
    need(len(s)==16 and slot['v']==879 and slot['i']==834 and s[834]==-325)
    y=io.key(j.xyz,initial['key'])
    on=j.xyz.copy()
    on[:,2]=io.endpoint(j,y)
    c,r=ls.interval(j,s)
    proof=packet['attack']
    evidence=twilight.challenge.inspect(j.xyz,on,c,j.patch,s,3,proof['negative'],False)
    need(evidence==proof['bound']and evidence['maximum_pm']<0)
    out=positive(j,s,packet['positive'])
    return dict(counterexample=evidence,located=proof['negative']['point'],
                sample_only=initial['sample'],positive=out)


if __name__=='__main__':
    ensure_isolated()
    d=verify()
    print(d['counterexample'],d['positive']['cover'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),d))
