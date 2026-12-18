"""Full-coverage charts on the original positions, with explicit source conditions."""
from pathlib import Path
from dataclasses import dataclass
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,HERE,encoded,hashed,ensure_isolated,sources_lock,verify_sources
import reachable as rb
import verify_interior as vi
from reachable import it,nb,vc,b,rc,pc
from verify_interior import ma,mg,ba,ms
import numpy as np
import pack

CONTRACT='bdeec531781c261ffa40d7665cb80e1be96406263a951f7d832b7878ce12170e'
SPECIAL={'P230v-smooth':2852,'P221v-smooth':1241}
NAMED=['P180v-smooth','X382v-base','X282v-base',*SPECIAL]
METHODS=['MATCH.md','REACHABLE.md','match_plates.py','native_bounds.py','reachable.py','verify_interior.py',
         'balanced.py','coverage_run.py','balanced_audit.py','refine_cones.py','target_steps.py']


@dataclass(frozen=True)
class Domain:
    """Internal evidence labels. No deserialisation of user or model requests."""
    chart_sha:str
    representation:str
    measurement:str
    unit:str
    frame:str
    interpolation:str
    additional_noise:bool
    lineage:str


def digest(j,answers,on):
    return hashed(encoded([mg.token(j.xyz,j.tri,j.target,j.support,j.locked,on),
                           j.sign,sorted(answers.items())]))


def registered(stamp):
    return Domain(stamp,'binary32','nearest_even_2^-20','m','direct_local_Z',
                  'affine_once_nearest_binary32',False,'same_original_order')


def accepts(label,stamp):
    # The host must be able to establish every one of these preconditions.
    return (type(label)is Domain and type(stamp)is str and len(stamp)==64 and
            all(ch in '0123456789abcdef'for ch in stamp)and label.additional_noise is False and
            label==registered(stamp))


def certified(R,answers,old,label):
    stamp=digest(R.j,answers,old)
    need(accepts(label,stamp),'unproved source, no contraction')
    need(np.array_equal(old,R.y[:R.j.n]))
    for i,x in answers.items():
        need(type(i)is int and type(x)is int and x in pc.ps.alphabet(R.j,i))
    return rb.bounds(R,answers,'combined')


def build(R,selected):
    B=b.Board(R)
    S,T,parent,hits,lost=B.emit(selected)
    need(not lost)
    missing=sorted(set(B.active)-{p for p,t in zip(parent.tolist(),T.tolist())
                     if max(t)>=R.j.n})
    need(hits+len(missing)==len(B.active))
    return B,missing


def objective(row,old):
    k,role,j,ans,on,c,r,_=row
    R0=rc.Layout(j,on,c,r)
    stamp=digest(j,ans,on)
    R=certified(R0,ans,on,registered(stamp))
    B=b.Board(R)
    plan=it.cr.select(B)
    inside={}
    for name in ('constrained','greedy','joint'):
        g,missing=build(R,plan['sets'][name])
        if name=='joint':
            inside={str(p):old[str(p)]['first']for p in missing}
            need(all(idx is not None for idx in inside.values()))
    return dict(scheme=plan,inside=inside,root=stamp,active=len(B.active))


def product(row,plan):
    k,role,j,ans,on,c,r,actual=row
    R=certified(rc.Layout(j,on,c,r),ans,on,registered(plan['root']))
    mids=plan['scheme']['sets']['joint']
    addr={int(p):idx for p,idx in plan['inside'].items()}
    return vi.merged(R,mids,addr,actual)


def score(row,plan):
    B,T,p,g,hits=product(row,plan)
    R=B.R
    start,end=R.base,R.y
    j=R.j
    group=np.isin(p,j.support)
    patch=T[group]
    size=len(patch)
    health=ba.safety(B,np.ones(len(start),bool),T,p,g)
    actual=ma.angles(start,end,g,T,start[:,2]!=end[:,2])
    need(not actual['worse']and not actual['fold_more'])
    need(hits==plan['active']and np.array_equal(row[4],end[:j.n]))
    need(size==len(j.support)+2*(len(start)-j.n))
    gain=ba.rms_interval(start,end,g,patch)
    need(gain>21*10**9)
    key=R.key
    return dict(covered=hits,added=len(start)-j.n,faces=size,health=health,
             digest=mg.token(R.P,T,p,start,key,end,g),gain_fm=gain,actual=actual)


def compare(row,plan):
    k,role,j,ans,on,c,r,actual=row
    R=certified(rc.Layout(j,on,c,r),ans,on,registered(plan['root']))
    B=b.Board(R)
    checks={name:it.cr.assess(row,B,ids,name in ('longest','full')) for name,ids in plan['scheme']['sets'].items()}
    return dict(parts=checks,whole=score(row,plan))


def cases(root,label):
    out=root/label
    need(out.resolve().parent==root)
    out.mkdir()
    src=ms.io.unbox(HERE/'interior.json.gz',vi.ID)['cases']
    ms.io.unbox(HERE/'calibration.json.gz',CONTRACT)
    methods=sources_lock([HERE/p for p in METHODS])
    save(out/'LOCK.json',methods)
    book={}
    tick=time.perf_counter()
    for row in ms.cases():
        k=row[0]
        start=time.perf_counter()
        plan=objective(row,src[k])
        elapsed=time.perf_counter()-start
        h=save(out/(k+'-picks.json'),plan)
        proof=compare(row,plan)
        book[k]=dict(plan=plan,evaluation=proof,selection_s=elapsed,commitment=h['sha256'])
        print(k,plan['active'],proof['whole']['added'],round(elapsed,4),flush=True)
    verify_sources(methods)
    pack.export(out/'reached.json.gz',dict(schema=1,units='metres',methods=methods,
                  cases=book,seconds=time.perf_counter()-tick))


if __name__=='__main__':
    ensure_isolated()
    b.cones.runtime(Path(sys.argv[2]).resolve())
    cases(Path(sys.argv[1]).resolve(),sys.argv[3])
