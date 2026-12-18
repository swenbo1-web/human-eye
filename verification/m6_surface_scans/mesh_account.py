"""Count registered motion once. Independently check actual per-child normals."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from collections import Counter
import math
import numpy as np
import mesh_grid as g
from paths import save,need,HERE,pin,sources_lock,verify_sources,ensure_isolated
import trajectory as tr
import stroke
import pack
import several as ms


def units(values):
    need(np.max(np.abs(values))<.125)
    x=(values*g.UNIT).astype('<i8')
    need(np.array_equal(x,g.UNIT*values))
    return x


def angle_ok(x,y,t):
    a=tr.dot(x,t)
    b=tr.dot(y,t)
    if (a>0)!=(b>0):
        return b>a
    return (b*b*tr.dot(x,x)-a*a*tr.dot(y,y))*(1 if a>0 else -1)>=0


def normals(aa,bb,cc,ix):
    return [(int(k),tr.chord_vectors(aa,k0),tr.chord_vectors(bb,k0),
             tr.chord_vectors(cc,k0))for k,k0 in ix]


def angles(aa,bb,cc,t,move):
    incident=np.flatnonzero(move[t].any(1))
    t0=t[incident]
    a,b,c=map(lambda x:stroke.normals(x,t0),(aa,bb,cc))
    original=stroke.angle(a,c)
    delta=stroke.angle(b,c)-original
    fixed=[units(j).tolist()for j in (aa,bb,cc)]
    rows=normals(*fixed,zip(incident,t0))
    need(all(min(x[2],y[2],z[2])>0 for k,x,y,z in rows))
    ids=[k for k,x,y,z in rows if not angle_ok(x,y,z)]
    # Measured additional fold. Keep folds distinct from target normal error.
    neighbors={}
    focus=set(incident.tolist())
    tri=t.tolist()
    for i in focus:
        x,y,z=tri[i]
        for edge in ((x,y),(y,z),(z,x)):
            neighbors.setdefault(tuple(sorted(edge)),[])
    for k,(x,y,z)in enumerate(tri):
        for edge in ((x,y),(y,z),(z,x)):
            pair=neighbors.get((min(edge),max(edge)))
            if pair is not None:
                pair.append(k)
    pair=np.array(list(neighbors.values()),dtype=int)
    need(pair.shape==(len(neighbors),2))
    sub,dup=np.unique(pair.ravel(),return_inverse=True)
    i,j=dup.reshape(-1,2).T
    def folds(points):
        n=stroke.normals(points,t[sub])
        return stroke.angle(n[i],n[j])
    rise=folds(bb)-folds(aa)
    return dict(changed_faces=len(t0),worse=len(ids),first_worse=ids[:6],
            peak_worse_udeg=round(max(0.,np.max(delta))*1.e6),
            fold_more=int(np.sum(rise>8)),fold_peak_udeg=round(np.max(rise)*1.e6))


def integral(points,motion,tri):
    # Exact integral of projected section. All changed heights have one sign.
    p=units(points)
    z=units(motion)
    total=0
    if not len(tri):
        return 0
    for ijk in tri.tolist():
        (a,b),(x,y),(u,v)=p[ijk,:2].tolist()
        area=(x-a)*(v-b)-(y-b)*(u-a)
        need(area>0)
        total+=area*sum(map(abs,z[ijk].tolist()))
    return total # divide by 6*2^150 for metres^3


def rms(faces,abc):
    x,y,t=abc
    weight=stroke.area(t,faces)
    return [round(stroke.mass_error(v[:,2]-t[:,2],faces,weight)*10**15)
                for v in [x,y]]


def extent(x,d,groups,part):
    z=units(d)
    u=abs(z)
    amt=int(u.sum())
    n=len(x)
    amount=(amt*1000>16*g.UNIT)
    scaled=(amt*1000*groups>n*16*g.UNIT)
    return dict(absolute=amt,over=amount,scaled_over=scaled,peak=int(u.max()),
                moved=int(np.sum(z!=0)),volume_six=integral(x,d,part))


def check(row,mode):
    name,role,j,ans,on,c,r,actual=row
    T,ancestry,P,ideal,native,key=g.registered(row,mode)
    root=j.n
    mask=np.zeros(len(j.tri),bool)
    mask[j.support]=True
    part=T[mask[ancestry]]
    x,y,t=ideal
    a,n,w=native
    allowed=np.abs(y[:,2]-x[:,2])
    current=np.abs(on[:,2]-j.xyz[:,2])
    need(np.all(allowed==current[P].mean(1)))
    need(np.all(allowed[j.locked[P].all(1)]==0))
    data=dict(n=len(x),m=len(T),support=len(part),registry=g.token(P,T,ancestry),
         reference=g.token(w),baseline=g.token(a),root_cost=int(units(current).sum()))
    data['exact']=dict(extent(x,y[:,2]-x[:,2],root,part),error=rms(part,ideal))
    need(np.array_equal(allowed[:root],current))
    for code,k in [('N0',n[:,2].astype('<f4')),('N1',key)]:
        b=g.state(a,k)
        d=b[:,2]-a[:,2]
        motion=np.abs(d)>0
        k_shift=k.astype('d')-a[:,2]
        need(np.array_equal(on,b[:root])and np.array_equal(allowed[:root],np.abs(d[:root])))
        need(np.all(d*j.sign>=0))
        excess=np.maximum(abs(k_shift),abs(d))-allowed
        over=np.maximum(k_shift*j.sign,d*j.sign)-(w[:,2]-a[:,2])*j.sign
        locked=j.locked[P].all(1)
        protected=j.protected[P].any(1)
        need(not motion[locked].any()and not motion[protected].any())
        need(not motion[T[~mask[ancestry]]].any())
        bad=(over>0)&motion
        data[code]=dict(extent(a,d,root,part),key=g.token(k),world=g.token(b),locked=int(locked.sum()),
                  excess=int(np.sum(excess>0)),max_excess=int(units(excess).max()),
                  absolute_offset=int(units(np.abs(b-y)).max()),
                  max_cost_gap=int(units(abs(allowed-np.abs(d))).max()),
                  protected_changes=int(np.sum(motion[protected])),over_goal=int(bad.sum()),
                  past_root=not np.array_equal(b[:root],on),error=rms(part,(a,b,w)),
                  **angles(a,b,w,T,motion))
        if code=='N1':
            need(np.all(excess<=0)and not bad.any())
    return data


def collect(root,sub):
    target=root/sub
    need(target.resolve().parent==root)
    target.mkdir()
    labels=['DENSITY.md','mesh_grid.py','mesh_account.py','stroke.py','trajectory.py','several.py']
    lock=sources_lock([HERE/k for k in labels])
    need(pin(HERE/'DENSITY.md')['sha256']=='1cc3758bd5ece3c40a9229225a0a22fc417cda8d9b0e3881e8ba84e1d06b36e8')
    start=time.perf_counter()
    print(save(target/'START.json',dict(files=lock,base='several.cases',stages=g.STAGES)))
    results={}
    for row in ms.cases():
        name=row[0]
        cases={k:check(row,k)for k in g.STAGES}
        need(len({x['exact']['volume_six']for x in cases.values()})==1)
        save(target/(name+'.json'),cases)
        results[name]=cases
        print(name,round(time.perf_counter()-start,2),flush=True)
    verify_sources(lock)
    pack.export(target/'density.json.gz',dict(schema=1,units='metres',scale=g.UNIT,methods=lock,
                               cases=results,seconds=time.perf_counter()-start))


if __name__=='__main__':
    ensure_isolated()
    collect(Path(sys.argv[1]).resolve(),sys.argv[2])
