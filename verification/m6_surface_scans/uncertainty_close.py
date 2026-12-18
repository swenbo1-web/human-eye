"""Resolve *only* the five inconclusive sensitivity queries, after inspection.

Rerun the conservative search with a finer polygon, use shared-corner
identities, or give one possible reference that defeats *every* key.
Never treat a hypothetical goal as a registration or an instruction.
"""
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,read,save,sources_lock,verify_sources,ensure_isolated
from trajectory import dot
import surface_error as se
import uncertainty_run as study
import proof_io as io
import paired_stress as ps
import stroke
import transition_search as tr
import pack
import cones
import intake

ORIGINAL='96ef542bcf0e411437c5299dadecc1babb2af5992f5bade305eaee3b047ee095'


def frozen():
    return io.unbox(HERE/'uncertainty.json.gz',ORIGINAL)['cases']


def questions():
    earlier=frozen()
    for name,jobs,v in study.inputs():
        for err,d in earlier[name]['arms']['independent'].items():
            if d['status']=='unknown':
                yield name,jobs,F(err),d


def flat_mix(m,tri):
    """Find a target parallel to the current triangle in the convex hull.

    We need only its normal constraint. No intermediate goal is assumed
    admissible in the RMS objective.
    """
    need(m.kind=='independent')
    a={i:m.nominal[0][i]-m.base[i][2]for i in tri}
    b={i:m.nominal[1][i]-m.nominal[0][i]for i in tri}
    lo,hi=F(0),F(1)
    for i,h in permutations(tri,2):
        c=b[i]-b[h]
        limit=2*m.pulse-a[i]+a[h]
        if c>0:
            hi=min(hi,F(limit,c))
        elif c<0:
            lo=max(lo,F(limit,c))
        elif limit<0:
            return None
    if lo>hi:
        return None
    gap=[a[i]+lo*b[i]for i in tri]
    origin=(min(gap)+max(gap))/2
    diff=[origin-q for q in gap]
    need(max(map(abs,diff))<=m.pulse)
    # Adding this same offset to either goal is allowed. At lambda=lo
    # their unnormalized normals then average to the initial one.
    return dict(ratio=str(lo),axial_numerator=[str(t)for t in diff])


def contracted(jobs,r):
    m=se.Tube(jobs,r,'independent')
    witness={}
    for f,(ids,n,choices)in m.rows.items():
        if not set(ids).intersection(m.initial) or f in m.parallel:
            continue
        p=flat_mix(m,ids)
        if p is not None:
            witness[str(f)]=p
            m.parallel[f]=p
    merged=[]
    while True:
        groups=ps.combine([m.rows[f][0]for f in m.parallel])
        extensions=[]
        for f,(ids,n,choices)in m.rows.items():
            if f in m.parallel or not set(ids).intersection(m.initial):
                continue
            for g in groups:
                if len(set(ids)&set(g))!=2:
                    continue
                s,=set(ids)-set(g)
                scores=[(ps.gradient(m,f,c)[s],c)for c,(t,z)in enumerate(choices)if dot(n,t)>0]
                if scores and min(scores)[0]<=0<=max(scores)[0]:
                    row=dict(face=f,free=s,extremes=[min(scores)[1],max(scores)[1]])
                    m.parallel[f]=row
                    extensions.append(row)
                    break
        if not extensions:
            break
        merged.append(extensions)
    return m,dict(mix=witness,derived=merged,clusters=groups)


def adverse_seed(job,key,width):
    """Finite differences propose signs. Do not infer a bound from a derivative."""
    d=job.demand
    x=job.motion(key)
    h=np.zeros(job.n)
    def score():
        target=job.goal.copy()
        target[:,2]+=job.sign*h
        area=stroke.area(target,job.patch)
        return (stroke.mass_error(d+h,job.patch,area)-
                stroke.mass_error(d+h-x,job.patch,area))
    signs=np.zeros_like(h)
    for i in np.unique(job.patch):
        h[i]=1.e-7
        a=score()
        h[i]=-1.e-7
        b=score()
        h[i]=0.
        signs[i]=np.sign(b-a)
    step=np.maximum(-d,signs*float(width))
    prior=job.target[:,2]
    z=(prior+job.sign*step/1000.).astype('<f4')
    for i in np.flatnonzero(z!=prior):
        while abs(F(float(z[i]))-F(float(prior[i])))*1000>width:
            z[i]=np.nextafter(z[i],np.float32(prior[i]))
    return pack.change(job,z)


def challenge(jobs,width,arm,surface):
    """Use a single, independently checked member of the target set in the objective."""
    need(arm in (0,1))
    j=jobs[arm]
    m=se.Tube(jobs,width,'independent')
    z=io.key(j.xyz,surface)
    need(set(np.flatnonzero(z!=j.target[:,2]).tolist())<=set(m.base))
    perturb=max(abs(F(float(x))-F(float(y)))*1000 for x,y in zip(j.target[:,2],z))
    need(0<perturb<=width)
    target=j.target.copy()
    target[:,2]=z
    alt=stroke.Problem(j.xyz,target,j.tri,np.flatnonzero(j.moving),j.support,j.sign)
    need(np.array_equal(alt.free,j.free) and np.array_equal(alt.support,j.support))
    need(np.array_equal(alt.protected,j.protected))
    # Only the objective array changes. The allowed columns, caps and
    # normal supports are those of the original tube, which includes alt.
    m.jobs=tuple(alt if k==arm else item for k,item in enumerate(jobs))
    return m,dict(changed=int(np.count_nonzero(z!=j.target[:,2])),maximum=str(perturb))


def price(m):
    bound=tr.outer(m,2048,se.TubeLayout(m))
    need(bound['upper']['upper_mm']<=.021)
    return dict(upper=bound['upper'],price=bound['price'])


def close(root,dep,which):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    need(Path(which).name==which and which.startswith('uncertainty_close'))
    out=root/which
    out.mkdir()
    q=list(questions())
    need(len(q)==5)
    methods=sources_lock(list(HERE.glob('*.py'))+[HERE/'UNCERTAINTY.md'])
    lock=save(out/'LOCK.json',dict(time_ns=time.time_ns(),prior=ORIGINAL,methods=methods,
        phase="exploratory resolution after original disclosure",sites={k:str(w)for k,j,w,a in q}))
    rows={}
    for k,jobs,w,old in q:
        start=time.perf_counter()
        if k in ('G23-smooth','H41-smooth'):
            m,evidence=contracted(jobs,w)
            row=dict(status='excluded',method='convex',witnesses=evidence,**price(m))
        elif k=='L305v-smooth':
            y=io.key(jobs[0].xyz,old['key'])
            field=adverse_seed(jobs[0],y,w)
            m,evidence=challenge(jobs,w,0,field)
            row=dict(status='excluded',method='field',surface=field,perturbation=evidence,
                     original_step_gain=io.independent(m.jobs[0],y)['gain'],**price(m))
        else:
            m=se.Tube(jobs,w,'independent')
            layout=se.TubeLayout(m)
            walk,y=tr.inner(m,layout.start,512,layout=layout)
            need(y is not None)
            result=study.record(m,y)
            need(result['proved'])
            vis=study.approval(m,y,study.snapshot(root,k))
            need(vis['ok'])
            row=dict(status='constructed',method='polygon',visible=vis,
                     attempt_count=len(walk['steps']),sides=512,
                     key=pack.change(jobs[0],y),nominal=walk['state']['minimum_gain_mm'],after=result)
        row.update(radius=str(w),seconds=time.perf_counter()-start)
        rows[k]=row
        print(k,w,row['status'],row.get('nominal',row.get('upper')),flush=True)
    verify_sources(methods)
    item=save(out/'RESULTS.json',dict(lock=lock,sites=rows))
    pack.export(out/'additional.json.gz',dict(schema=1,units='metres',source=item['sha256'],cases=rows))
    return item


if __name__=='__main__':
    ensure_isolated()
    print(close(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
