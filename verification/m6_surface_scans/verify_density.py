"""Recompute the complete subdivision comparison and binary shift ceilings."""
from pathlib import Path
import sys,time,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import density_audit as da
import mesh_grid as g
import stroke
import several as ms
from paths import need,HERE,save,ensure_isolated,verify_sources
import lattice
from fractions import Fraction as F

DENSITY='230d5a585824eb29f0215fb309e6a9a304878c7e9beec3ca9fe4045721d6a5a8'
FLAT='89c901f10c642c12b9547df64fcaf1ad864cfc639fdf77b24f339dc7be0c8f9a'


def test_geometry():
    # 8 x 12 movable plateau on a regular triangulated domain. A symmetric
    # down/up pair lies at two isolated edge midpoints in the interior.
    x,y=12,16
    faces=[]
    for j in range(y-1):
        for i in range(x-1):
            a=j*x+i
            faces.extend([(a,a+1,a+x+1),(a,a+x+1,a+x)])
    d=7/4096
    root=np.asarray([[(i-2.5)*d,(j-7.5)*d,0]for j in range(y)for i in range(x)])
    rootmask=np.array([2<=i<10 and 2<=j<14 for j in range(y)for i in range(x)])
    need(len(root[rootmask])==96 and np.linalg.norm(root[rootmask],axis=1).max()<.015)
    faces=np.array(faces,'i4')
    small,p,i,j=g.midpoint(faces,None,len(root))
    ids=np.arange(len(root))
    P=np.column_stack([np.r_[ids,i],np.r_[ids,j]]).astype('i4')
    da.mapping(small,p,P,faces,len(root))
    level=F(178956,1<<30)
    delta=F(1,65536)
    shift=rootmask.astype(float)*float(level)
    before=da.material(root,P)
    after=before.copy()
    after[:,2]=np.mean(shift[P],axis=1)
    detail=after.copy()
    picked=[]
    for v,sg in [(6*x+4,1),(9*x+6,-1)]:
        s,=np.flatnonzero((P==[v,v+1]).all(1))
        detail[s,2]+=sg*float(delta)
        picked.append(int(s))
    need(np.all(detail[:,2]>=0)and max(detail[:,2])<.0006)
    need(np.array_equal(detail[:len(root)],after[:len(root)]))
    need(np.array_equal(detail,da.near(detail))and np.array_equal(after,da.near(after)))
    need(sum(detail[:,2])==sum(after[:,2]))
    vol=[da.projection(small,b[:,2],before)for b in [after,detail]]
    need(vol[0]==vol[1])
    # A plateau is flat before and in the coarse action. Only the two
    # fine nodes vary. Take detail as a reference for angular comparison.
    for pts in (after,detail):
        n=[da.normals(v,small)for v in (before,pts,detail)]
        need(all(da.cosine(*triple)<=0 for triple in zip(*n)))
        adjacency={}
        for a,f in enumerate(small.tolist()):
            for r,u in zip(f,f[1:]+f[:1]):
                adjacency.setdefault(tuple(sorted([r,u])),[]).append(a)
        k,l=np.array([e for e in adjacency.values()if len(e)==2]).T
        n=stroke.normals(pts,small)
        angle=max(stroke.angle(n[k],n[l]))
        need(angle<8.)
    # Independent feasible cover and dual lower bound. Replace two
    # unit root multipliers by twice the price at their exact midpoint.
    eq=[]
    for pts,sg in [(after,False),(detail,True)]:
        u=pts[:,2]
        a,b=P[picked[0]]
        w=shift.copy()
        w[a]+=int(sg)*2*float(delta)
        need(np.all(w[P].mean(1)>=u))
        primal=sum(map(F,w))
        dual=sum(F(m)for i,m in enumerate(u[:len(root)])if i not in (a,b))+2*F(u[picked[0]])
        need(primal==dual==96*level+int(sg)*2*delta)
        eq.append(float(primal*1000))
    need(eq[0]<16<eq[1])
    return dict(point_sum_mm=float(sum(after[:,2])*1000),root_bounds_mm=eq,
        area_cost_mm3=vol[0]*1e9/(6*g.UNIT**3),max_fold_degrees=float(angle),
        total_roots=len(root),child_points=len(P),changes_mm=[float(delta*1000),-float(delta*1000)])


def controls(row,fine):
    T,p,P=fine[:3]
    bad=T.copy()
    bad[0]=bad[0,::-1]
    bad2=p.copy()
    bad2[0]=(p[0]+1)%len(row[2].tri)
    bad3=P.copy()
    bad3[0]=P[-1]
    wrong=[(bad,p,P),(T,bad2,P),(T,p,bad3),(T[1:],p[1:],P)]
    for t,q,r in wrong:
        try:
            da.mapping(t,q,r,row[2].tri,row[2].n)
        except ValueError:
            continue
        raise AssertionError('corrupt registration should stop')
    return len(wrong)


def verify():
    start=time.perf_counter()
    book,phase=[ms.io.unbox(HERE/(k+'.json.gz'),h)for k,h in [('density',DENSITY),('translation',FLAT)]]
    need(phase['density']==DENSITY and phase['scale']==lattice.GRID and book['scale']==g.UNIT)
    verify_sources(book['methods'])
    verify_sources(phase['source'])
    demo=test_geometry()
    stats=book['cases']
    table={}
    nbad=0
    parts=0
    total=0
    strict={}
    seen=set()
    for row in ms.cases():
        name=row[0]
        seen.add(name)
        q=stats[name]
        need(set(q)==set(g.STAGES)and len({t['exact']['volume_six']for t in q.values()})==1)
        for k,data in q.items():
            d,pairs=da.chart(row,k,data)
            parts+=pairs
            if k=='local2':
                switches=phase['cases'][name]
                if not nbad:
                    nbad+=controls(row,d)
                total+=da.verify_group(row,d,switches)
                for item in switches['groups']:
                    if item['largest']<item['prior']:
                        strict[name]={k:item[k]*1000/lattice.GRID for k in ('largest','prior')}
    need(len(seen)==29 and seen==set(phase['cases'])==set(stats))
    need(len(strict)==3)
    for mode in g.STAGES:
        rows=[v[mode]for v in stats.values()]
        tab=table[mode]={}
        for k in ('exact','N0','N1'):
            r=[v[k]for v in rows]
            marks={n:sum(int(z.get(n,0)>0)for z in r)for n in (
                     'over','scaled_over','excess','over_goal','fold_more','worse')}
            tab[k]=dict(totals=marks,negative_faces=sum(z.get('worse',0)for z in r),
                largest_deficit_mm=max(z.get('max_cost_gap',0)for z in r)*1000/g.UNIT,
                peak_mm=max(z.get('max_excess',0)for z in r)*1000/g.UNIT,
                max_volume_change_fraction=max(abs(a['volume_six']/b['exact']['volume_six']-1)
                    for a,b in zip(r,rows)))
    print({k:v['exact']['totals']['over']for k,v in table.items()},strict,demo)
    return dict(methods=[DENSITY,FLAT],count=len(seen),breakdown=table,flat=total,excluded=strict,
           spike=demo,within_edges=parts,rejections=nbad,seconds=time.perf_counter()-start)


if __name__=='__main__':
    ensure_isolated()
    record=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),record))
