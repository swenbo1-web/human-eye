"""Replay both possible answers to an intent question. All tests use the same protected region."""
from collections import Counter
from pathlib import Path
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import intent_compare as ic
import verify_limits as vl
import proof_io as io
import stroke

DIGEST='db637a301bd202596d507e2012468f1d58f67a409d69da4b4c18eac83cc8f15b'


def swap(truth,side,key):
    j=truth[1-side]
    h=truth[side]
    need(j.sign==h.sign and np.array_equal(j.xyz,h.xyz)and np.array_equal(j.locked,h.locked)
         and np.array_equal(j.support,h.support)and np.array_equal(j.tri,h.tri))
    other=io.independent(j,key)
    need(not(other['protected_motion']or other['reversal']))
    faces=other['faces_worse']
    xyz=j.mm.copy()
    xyz[:,2]=io.endpoint(j,key)*1000
    v,t,e=(stroke.normals(a,j.patch)for a in (j.mm,j.goal,xyz))
    theta=stroke.angle(e,t)-stroke.angle(v,t)
    worst=float(theta.max(initial=0.))
    delta=(xyz[:,2]-j.goal[:,2])*j.sign
    far=float(max(delta[j.free],default=0.))
    need(int(np.count_nonzero(delta[j.free]>0))==other['overshoot'])
    return dict(gain_mm=other['gain'],bad_count=len(faces),excess_angle_deg=worst,
                overshoot=other['overshoot'],excess_mm=max(0.,far),key_overshoot=other['key_overshoot'],
                passes_other=bool(not faces and not other['overshoot']and
                  not other['key_overshoot']and other['gain']>.021))


def check(row,bundle,s,mode):
    if row['status']=='failure':
        return dict(status='failure',why=row['exception'])
    ids,pair,truth=ic.state(bundle,s,mode)
    need(ids==row['locations'])
    raw=row['row']
    if mode=='complete':
        r=ic.vm.oracle(truth,raw)
    else:
        m=ic.rt.fr.reading(pair,ids,ic.rt.R)
        vl.inclusion(m,truth,ids,'addresses')
        r=ic.vm.dual(row,pair,ids,truth,None)
    need(row['status']==r['status'])
    if r['status']=='constructed':
        y=io.key(truth[0].xyz,raw['key'])
        r['swap']=swap(bundle[1],s,y)
    return r


def inputs():
    a,b=ic.vm.inputs()
    t=io.unbox(HERE/'intent.json.gz',DIGEST)
    need(t['old']==ic.vm.MEASUREMENTS and t['placed']==ic.PLACED)
    need(set(t['cases'])==set(a['ordered']))
    return a,b,t['cases']


def summarize(out):
    counts={}
    for m in ic.MODES:
        status=Counter()
        rev=[]
        for case in out.values():
            pair=case[m]
            status['/'.join(r['status']for r in pair)]+=1
            rev.extend(r['swap']for r in pair if 'swap'in r)
        counts[m]=dict(states=status,actions=len(rev),
            swappable=sum(s['passes_other']for s in rev),
            directions_worse=sum(s['bad_count']>0 for s in rev),
            any_overshoot=sum(s['overshoot']>0 for s in rev),
            axial_pass=sum(s['gain_mm']>.021 for s in rev),
            max_bad=max((s['bad_count']for s in rev),default=0),
            max_deg=max((s['excess_angle_deg']for s in rev),default=0.),
            max_over_mm=max((s['excess_mm']for s in rev),default=0.))
    return counts


def inspect():
    a,b,t=inputs()
    out={}
    for k in a['ordered']:
        bundle=ic.setup(a,b,k)
        sides=t[k]
        need(len(sides)==2 and all(set(s)==set(ic.MODES)for s in sides))
        out[k]={m:[check(l[m],bundle,s,m)for s,l in enumerate(sides)]for m in ic.MODES}
        for s in (0,1):
            seen=False
            for m in ic.MODES:
                state=out[k][m][s]['status']
                need(not(seen and state=='excluded'))
                seen|=state=='constructed'
    return dict(cases=out,counts=summarize(out),raw=DIGEST)


if __name__=='__main__':
    ensure_isolated()
    item=inspect()
    print(item['counts'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),item))
