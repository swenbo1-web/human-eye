"""Enumerate boundary polygons by an interval recurrence independent of the LP.

For each price we allow all incident faces to disagree, then maximize
the price-adjusted reward separately per face and per edge. The values
times 2**24 are exact integers. No LP or integer solver is called.
"""
from pathlib import Path
from itertools import combinations
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,pin,encoded,hashed,ensure_isolated
import numpy as np
import verify_refinement as vr
import coverage_run as cr
from coverage_run import mg,ma,rs,b,ms,ba
import density_audit as da

DIGEST='0cd849e8c2817851bc695dfcc6a8abb1a3e48d92277e30033935564408e26725'
POLYGON=[(0,0),(1,0),(2,0),(1,1),(0,2),(0,1)]


def ways(ring):
    if len(ring)==2:
        yield []
        return
    i,k=ring[0],ring[-1]
    for h,j in enumerate(ring[1:-1],1):
        a,d,c=[POLYGON[v]for v in (i,j,k)]
        det=(d[0]-a[0])*(c[1]-a[1])-(d[1]-a[1])*(c[0]-a[0])
        if det>0:
            for u in ways(ring[:h+1]):
                for v in ways(ring[h:]):
                    yield [(i,j,k,det)]+u+v


def patterns():
    out={}
    for code in range(8):
        ring=[i for i in range(6)if i%2==0 or code>>(i//2)&1]
        candidates=list(ways(ring))
        need(len(candidates)==[1,1,2,4][code.bit_count()])
        for cells in candidates:
            need(sum(f[-1]for f in cells)==4 and (not code or max(f[-1]for f in cells)<=2))
        out[code]=candidates
    return out


def shape(faces):
    return sorted(tuple(sorted(f[:3]))for f in faces)


def validate(board,row,seal):
    r=board.R
    need(np.array_equal(r.y[:r.j.n],row[4]))
    test=vr.material(r,row[5],row[6])
    vr.support(r,test)
    protected=set()
    for ids in r.j.tri[r.j.protected[r.j.tri].any(1)].tolist():
        for u,v in combinations(sorted(ids),2):
            if (u,v)in board.ids:
                protected.add(board.ids[u,v])
    need(protected==board.forbid)
    need(np.array_equal(r.base,mg.xyz(mg.interpolate(r.j.xyz,r.P))))
    q=1<<24
    bound=0
    edges={e:-q for e in board.edges}
    plan=seal['plan']
    need(hashed(encoded(plan)+b'\n')==seal['selection'])
    prices=plan['price']
    need(all(type(x)is int for x in prices)and len(prices)==3*len(board.active))
    table=patterns()
    free=0
    counts=0
    for n,p in enumerate(board.active):
        vc=r.j.tri[p].tolist()
        path=[]
        for i,a in enumerate(vc):
            c=vc[(i+1)%3]
            w=board.mid[p][i]
            need(r.P[w].tolist()==sorted([a,c,a,c]))
            path.extend((a,w))
            edges[w]+=prices[3*n+i]
        reward=[]
        options={}
        for code,sets in table.items():
            valid=[]
            used=[i for i in range(3)if code>>i&1]
            for tiling in sets:
                cells=[[path[t]for t in f[:3]]for f in tiling]
                states=[]
                for cell in cells:
                    key=tuple(sorted(cell))
                    if key not in options:
                        options[key]=vr.tri_options(p,r,cell,test)
                        counts+=1
                    states.append(options[key])
                if all(states)and all(path[2*i+1]not in protected|r.unusable for i in used):
                    valid.append(shape(cells))
            need(bool(valid)==(code in board.allowed[p]))
            if valid:
                need(shape(board.allowed[p][code])in valid)
                reward.append((q*(len(edges)+1)if code else 0)-sum(prices[3*n+i]for i in used))
        need(len(reward)>0)
        free+=int(len(reward)==1)
        bound+=max(reward)
    bound+=sum(max(x,0)for x in edges.values())
    need(bound//q==plan['bound']==board.value(plan['sets']['joint']))
    return free,counts


def inspect(row,seal):
    board=b.Board(rs.assemble(row))
    blocked,count=validate(board,row,seal)
    size=len(board.active)
    need(size==seal['affected'])
    assignments=seal['plan']['sets']
    need(assignments['longest']==board.longest() and assignments['full']==board.edges)
    need(cr.greedy(board,board.edges)==assignments['greedy'])
    need(cr.greedy(board,board.longest())==assignments['constrained'])
    for name,keep in assignments.items():
        need(keep==sorted(set(keep)))
        raw=name in ('full','longest')
        obj=cr.assess(row,board,keep,raw)
        need(obj==seal['score'][name])
        if raw and obj['failures']:
            continue
        need(not obj['failures']and obj['audit'])
        S,T,p,x,_=board.emit(keep)
        L=board.R
        g=mg.xyz(mg.interpolate(row[7],L.P[S]))
        need(da.shape_test(L.base[S],L.y[S],g,T,obj['actual'])==0)
        need(obj['covered']==sum(np.bincount(p)[board.active]>1))
        need(x<=2*len(keep))
        if name=='joint':
            need(x<=size-blocked and x*board.W-len(keep)==seal['plan']['bound'])
    joint=seal['score']['joint']
    return dict(total=size,forced=blocked,lost=size-joint['covered'],tested=count)


def verify():
    start=time.perf_counter()
    doc=ms.io.unbox(HERE/'coverage.json.gz',DIGEST)
    vr.verified(doc['methods'])
    total=Counter()
    results={}
    for row in ms.cases():
        k=row[0]
        rec=inspect(row,doc['cases'][k])
        total.update(rec)
        results[k]=rec
        print(k,rec['total'],rec['lost'],rec['forced'],flush=True)
    need(len(results)==29 and results.keys()==doc['cases'].keys())
    print(total)
    return dict(results=results,total=dict(total),seconds=time.perf_counter()-start,proof=DIGEST)


if __name__=='__main__':
    ensure_isolated()
    answer=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),answer))
