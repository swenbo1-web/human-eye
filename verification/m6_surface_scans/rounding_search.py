"""Post-hoc searches, using only already acquired G/H/L panels."""
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,loaded,save,pin,verify_sources,sources_lock,ensure_isolated,HERE,read
from verify_validation import FIELD
from verify_math import CORE
from coherence import Atlas
import joint_rounding as jr
import paired_stress as stress
import transition_search as search
import proof_io as io
import cones
import stroke
import intake
import stroke_run
import validation_run as va


def chart(root):
    return (io.unbox(root/'verified_core.json.gz',CORE),io.unbox(root/'field.json.gz',FIELD))


def entries(sources):
    for data in sources:
        for name,v in data['pairs'].items():
            if name.endswith('-cross') or 'targets' not in v:
                continue
            world=data['worlds'][name.split('-')[0]]
            jobs=tuple(io.parse(world,t) for t in v['targets'])
            yield name,jobs,v


def offer(m,layout):
    ids=np.array(sorted(layout.eligible),dtype=int)
    if not len(ids):
        return dict(face=[],objective=[])
    price,path=search.optimize(m,ids,1024,None,layout)
    return price


def stress_cases(sources):
    cases={}
    for name,jobs,sample in entries(sources):
        before=Atlas(jobs,F(0))
        layout=stress.Collective(before)
        rows=layout.relations
        line=cases[name]=dict(**rows)
        if rows["circuits"]:
            price=offer(before,layout)
            value=stress.recheck(before,price)
            line.update(price=price,upper=value,layout=layout.receipt)
            print(name,len(rows['circuits']),value,flush=True)
    need(len(cases)==60)
    return cases


def difficult(m,y):
    """Choose a *single attainable* comparison from all admissible targets.

    A derivative approximated in floating point is just a suggestion.
    The proposed field itself is validated with integer arithmetic.
    """
    left,right=m.jobs
    vertices=sorted(m.base)
    col={i:k for k,i in enumerate(vertices)}
    edges=sorted({p for row in left.patch.tolist()for p in combinations(sorted(row),2)})
    g=np.zeros((len(edges),len(vertices)))
    for k,(i,j)in enumerate(edges):
        g[k,col[i]]=1.
        g[k,col[j]]=-1.
    x=left.motion(y)
    def evaluate(w):
        p=left.goal.copy()
        p[:,2]+=w*(right.goal[:,2]-left.goal[:,2])
        area=stroke.area(p,left.patch)
        D=left.sign*(p[:,2]-left.mm[:,2])
        return stroke.mass_error(D,left.patch,area)-stroke.mass_error(D-x,left.patch,area)
    w=np.zeros(left.n)
    v0=evaluate(w)
    h=1.e-5
    coef=[]
    for i in vertices:
        w[i]=h
        coef.append((evaluate(w)-v0)*1.e5/h)
        w[i]=0.
    opt,_=cones.optimize(np.vstack((g,-g)),np.full(2*len(g),float(m.r)),
            np.zeros(len(vertices)),np.ones(len(vertices)),np.array(coef))
    n=m.r.denominator
    return {str(i):round(t*n)for i,t in zip(vertices,opt)if round(t*n)}


def verified_gain(cells,choice):
    """Outward interval on the gain for one actual field, including true surface areas."""
    m=cells.m
    labels={int(i):a for i,a in choice.items()}
    need(set(labels)<=set(cells.start) and all(type(v)is int and 0<=v<=cells.n for v in labels.values()))
    # If the zero extension to the unscored exterior is admissible, no path or
    # extension theorem about mesh edges outside the scored domain is needed.
    j=m.jobs[0]
    for tri in j.tri.tolist():
        levels=[labels.get(i,0)for i in tri]
        need(max(levels)-min(levels)<=1,"outside edge")
    lo=[0,0,0]
    hi=[0,0,0]
    index={row:k for k,row in enumerate(cells.codes)}
    for f,(_,_,_,_,_,entries0)in cells.rows.items():
        k=tuple(labels.get(i,0)for i in m.rows[f][0])
        n,p,q=entries0[index[k]]
        for d,v in enumerate([1,p,q]):
            lo[d]+=n*v
            hi[d]+=(n+1)*v
    import duality as du
    c=12*cells.unit*cells.unit
    return dict(lower=du.down(du.lo_root(F(lo[1],hi[0]*c))-du.up_root(F(hi[2],lo[0]*c))),
          upper=du.up(du.up_root(F(hi[1],lo[0]*c))-du.lo_root(F(lo[2],hi[0]*c))))


def advance(root,dep,path):
    cones.runtime(dep)
    inputs=chart(root)
    out=root/path
    out.mkdir()
    files=sources_lock(list(HERE.glob('*.py'))+[HERE/'CIRCUITS.md'])
    lock=save(out/'LOCK.json',dict(programs=files,started_ns=time.time_ns(),source=[CORE,FIELD],
                   design="post hoc. L107 and L205. No new current or registration."))
    started=time.perf_counter()
    rows=stress_cases(inputs)
    need(rows['L107v-smooth']['upper']['upper_mm']<=.021)
    cases=[t for t in entries(inputs)if t[0]=='L205v-smooth']
    (name,jobs,d),=cases
    m=Atlas(jobs,F(1,16))
    y=io.key(jobs[0].xyz,d['variation']['key'])
    need(d['status']=='robust_unresolved' and not m.violations(y))
    cells=jr.Cells(m,y)
    k=F(901,10000)
    p=jr.price(cells,k,F(210028,10**7))
    proof=cells.verify(p)
    need(proof["verified"])
    choice=difficult(m,y)
    actual=verified_gain(cells,choice)
    need(float(F(p["tau"]))<=actual["lower"])
    runtime=read(root/'runtime/DEPLOY.json')
    intake.install(runtime)
    record=loaded(read(root/'validation/eval01/DECISIONS.json')['sites']['L205v'])['registration']
    view,_,at=va.reopen(record['origin'])
    for t,j in zip(['base','smooth'],jobs):
        other=va.get_job(record['inputs'][t],at)
        need(np.array_equal(j.target,other.target) and np.array_equal(j.xyz,view.world)
                and np.array_equal(j.tri,view.faces) and np.array_equal(j.support,other.support))
    status=[stroke_run.endpoint(b,view,y)for b in jobs]
    need(all(q['ok']for q in status))
    energy=dict(name=name,certificate=p,proof=proof,field=choice,score=actual,
              visibility=status,key=d['variation']['key']['sha256'])
    print(name,proof,actual,flush=True)
    verify_sources(files)
    return save(out/'RESULTS.json',dict(cases=rows,checkpoint=lock,shared=energy,elapsed_s=time.perf_counter()-started))


if __name__=='__main__':
    ensure_isolated()
    print(advance(*(Path(p).resolve(strict=True)for p in sys.argv[1:3]),sys.argv[3]))
