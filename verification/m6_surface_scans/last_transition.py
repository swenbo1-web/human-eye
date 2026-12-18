"""Can the sole inconclusive crossed mechanism be proved one way or the other?

Depth objective, normal reference, and individual eligibility are separate.
The selected vector is a diagnostic and never submitted as a trial.
"""
from pathlib import Path
from fractions import Fraction as F
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,read,save,pin,need,loaded
import agreement as ag
import agreement_bound as cert
import normal_barrier
import normal_bound
import duality as du
import paired_inputs as inputs
import cones
import mechanism


def indices(metric,cap):
    open_ids=normal_barrier.propagate(cap,ag.zero(cap))['unresolved']
    return sorted(set(open_ids).intersection(cert.models([metric,cap])))


def prices(metric,cap,candidate):
    ids=np.asarray(indices(metric,cap),dtype=int)
    base,details=ag.outer([cap],ids,candidate[ids])
    a,b,upper=base
    lim=np.minimum(upper,metric.demand[ids])
    probes=[candidate[ids]]
    for k in range(7):
        x,z,m,c=ag.optimize([metric],ids,(a,b,lim),probes)
        slope,off=ag.scoring(metric,ids,x)
        if slope@x+off>=z-1.e-7 or k==6:
            break
        probes.append(x)
    obj=[dict(weight=float(k),probe=ag.compress(t,ids)) for k,t in zip(c,probes) if k>1.e-10]
    r=details[0]
    face=[]
    for i in np.flatnonzero(m>1.e-10):
        p=r['keep'][i]
        k,l=divmod(p,ag.SIDES+1)
        face.append(dict(weight=float(m[i]/r['scale'][p]),face=int(r['faces'][k]),
                         w=r['directions'][k,l].tolist()))
    return dict(objective=obj,face=face)


def verify_upper(metric,cap,data):
    ids=indices(metric,cap)
    limits=[du.exact_targets(j)for j in (metric,cap)]
    over={i:min(a[i]for a in limits)for i in ids}
    v={i:F(0)for i in ids}
    total,weight=F(0),F(0)
    for r in data['objective']:
        probe={int(i):F(x)for i,x in r['probe'].items()}
        c,g=cert.tangent(metric,ids,probe)
        w=F(r['weight'])
        need(w>0)
        total+=c*w
        weight+=w
        for i in ids:
            v[i]+=g[i]*w
    need(weight>0)
    used=np.unique(cap.patch)
    build=lambda p:{int(i):tuple(F(float(q))*1000 for q in p[i])for i in used}
    start,target=build(cap.xyz),build(cap.target)
    for r in data['face']:
        w=F(r['weight'])
        need(w>=0 and r['face'] in cap.support and len(r['w'])==3)
        g,b=normal_bound.exact_row(cap,start,target,r['face'],r['w'])
        total+=w*b
        for i,s in g.items():
            if i in v:
                v[i]-=s*w
    rest=sum(max(0,s)*over[i]for i,s in v.items())
    return du.up((total+rest)/weight)


def finish(root,dep):
    cones.runtime(dep)
    case=pin(root/'isolation01/G21-ET.json')
    need(loaded(case)["status"]=='inconclusive')
    refs=inputs.targets(root,"G21")
    e,t=[inputs.retrieve(root,"G21",refs[k])[0]for k in "ET"]
    need(np.array_equal(e.free,t.free))
    tests={}
    for n in (64,128,256,512):
        ag.SIDES=n
        y,log=mechanism.seek([e,t],1)
        scores=[cert.gain(j,y)for j in (e,t)]
        a=ag.state([e,t],y)
        need(a['sides'][1]['safe'] and a['sides'][0]['worse']>0)
        need(all(ag.admissible(r['stats']) and ag.trajectory.proof(j,y)['ok'] for j,r in zip([e,t],a['sides'])))
        if n==64:
            need(a["key_sha"]==loaded(case)['record'])
        tests[str(n)]=dict(scores=scores,answer=a,log=log)
    ag.SIDES=64
    # Use the already verified, visible T-side proposal as a probe as well.
    _,k,_=inputs.retrieve(root,'G21',refs['T'])
    same=ag.state([e,t],k)
    prices_used=prices(e,t,t.motion(k))
    upper=verify_upper(e,t,prices_used)
    need(upper>=max(v['scores'][0]['verified_mm']for v in tests.values()))
    return save(root/'isolation01/LAST.json',dict(input=case,tests=tests,prices=prices_used,
        primary_upper_mm=upper,T_benchmark=same,no_motion_authorized=True))


if __name__=='__main__':
    ensure_isolated()
    print(finish(*[Path(p).resolve(strict=True)for p in sys.argv[1:]]))
