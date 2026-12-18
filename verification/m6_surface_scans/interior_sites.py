"""One interior address per face, no modification to any edge of the old mesh."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from functools import lru_cache
from collections import Counter
import numpy as np
import trajectory as tr
import mesh_grid as mg
import refine_cones as rc
import balanced as b
import verify_coverage as vc
import coverage_run as cr
from paths import HERE,pin,need,save,sources_lock,verify_sources,ensure_isolated
import pack

WIDTH=128


@lru_cache(maxsize=1)
def candidates():
    items=[]
    for k in range(2,8):
        width=1<<k
        options=[]
        for u in range(1,width//2+1):
            for v in range(1,width//2+1):
                triple=(u,v,width-u-v)
                if not (min(triple)>=1 and max(triple)<=width//2)or not any(n%2 for n in triple):
                    continue
                options.append((sum(n*n for n in triple),triple))
        items.extend([(tuple(n*(WIDTH//width)for n in row),width)for c,row in sorted(options)])
    need(len({q for q,k in items})==len(items))
    return items


def blend(points,tests):
    # Each binary32 input lies exactly on the 2^-50 m lattice.
    raw=cr.ma.units(points)
    need(max(map(abs,raw.ravel().tolist()))*WIDTH<2**53)
    return (tests@raw)/(mg.UNIT*WIDTH)


def pool(R,face):
    weights=np.array([d for d,p in candidates()],'i8')
    ids=list(face)
    raw=blend(R.j.xyz[ids],weights)
    stop=blend(R.y[ids],weights)
    base=mg.xyz(raw)
    allowance=stop[:,2]-raw[:,2]
    proxy=base.copy()
    proxy[:,2]+=allowance
    key=mg.encode(base,allowance,proxy,R.j.sign)
    end=mg.state(base,key)
    need(np.all(abs(end[:,2]-base[:,2])<=abs(allowance)))
    return base,key,end


def scalar(h,c):
    a=sum(x*y for x,y in zip(h,c,strict=True))
    need(a%WIDTH==0)
    return a//WIDTH


def child(R,face,weights,i,base,key,end):
    start=tuple(map(rc.component,base[i]))
    stop=tuple(map(rc.component,end[i]))
    cz=[R.mean[v]for v in face]
    r=[R.radius[v]for v in face]
    ref=scalar(cz,weights)
    spread=scalar(r,weights)
    pad=rc.half_step(abs(ref)+spread)
    bound=R.j.sign*(ref-start[2])-spread-pad
    top=max(abs(stop[2]-start[2]),abs(rc.component(key[i])-start[2]))
    if top and top>bound:
        return 'dose'
    no_round=True
    for k in range(3):
        a,e=face[k],face[(k+1)%3]
        p,q=R.x0[a],R.x0[e]
        n=tr.chord_vectors((p,q,start),(0,1,2))
        m=tr.chord_vectors((R.x1[a],R.x1[e],stop),(0,1,2))
        if n[2]<=0:
            return 'flip'
        if n==m:
            continue
        g=rc.gradients(p,q,start)
        # G_t is the covector of variation with respect to each root height.
        at=[]
        for t in range(3):
            add=g[0] if t==k else g[1] if t==(k+1)%3 else (0,0)
            vec=tuple(g[2][ax]*weights[t]+WIDTH*add[ax]for ax in range(2))
            at.append(cz[t]+(-1 if rc.orientation(n,m,(*vec,0))>0 else 1)*r[t])
        z=scalar(at,weights)
        x=(p[0],p[1],at[k])
        y=(q[0],q[1],at[(k+1)%3])
        # First determine if even exact latent interpolation would fail.
        def sign(height):
            tri=tr.chord_vectors((x,y,(*start[:2],height)),(0,1,2))
            return rc.orientation(n,m,tri)
        if sign(z)<0:
            return 'normal'
        if sign(z+(-1 if rc.orientation(n,m,g[2])>0 else 1)*pad)<0:
            no_round=False
    return 'usable' if no_round else 'pad'


def missing(R):
    board=b.Board(R)
    return {p:tuple(board.faces[p])for p in board.active if len(board.allowed[p])==1}


def plan(R):
    out={}
    for face,ids in missing(R).items():
        data=pool(R,ids)
        choices=[child(R,ids,d,i,*data)for i,(d,p)in enumerate(candidates())]
        good=[i for i,z in enumerate(choices)if z=='usable']
        idx=good[0] if good else None
        out[str(face)]=dict(counts=dict(Counter(choices)),first=idx,order=candidates()[idx][1]if good else None,
             profile=[sum(z=='usable' for z,(d,n)in zip(choices,candidates())if n<=k)for k in [4,8,16,32,64,128]])
    return out


def run(root,label):
    out=root/label
    need(out.resolve().parent==root)
    out.mkdir()
    methods=sources_lock([HERE/q for q in ['INTERIOR.md','interior_sites.py','verify_coverage.py','refine_cones.py']])
    save(out/'LOCK.json',methods)
    items={}
    for row in cr.ms.cases():
        k=row[0]
        R=cr.rs.assemble(row)
        answers=plan(R)
        if answers:
            save(out/(k+'.json'),answers)
            print(k,{p:v['order']for p,v in answers.items()},flush=True)
        items[k]=answers
    verify_sources(methods)
    pack.export(out/'interior.json.gz',dict(schema=1,units='metres',cases=items,methods=methods))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
