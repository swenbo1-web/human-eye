"""Recount all single interior-point candidates by checking the joint extremes."""
from pathlib import Path
from types import SimpleNamespace
from itertools import product
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import numpy as np
import trajectory as tr
import density_audit as da
import interior_sites as it
from interior_sites import vc,cr,b,mg,rc
from coverage_run import ba,ma,ms

ID='7dd2d63620abe7bcb8ba3711111026861f877e7b112e228395d52890d2816146'


def check(R,f,data,actual):
    q=it.candidates()
    tri=list(f)
    base,key,on=data
    w=np.array([x for x,n in q],'i8')
    need(len(w)==len(set(d for d,n in q))==sum(1 for i in range(1,65)for v in range(1,65)if 1<=128-i-v<=64))
    need(np.all((w>0)&(w<=64))and np.all(w.sum(1)==128))
    goal=mg.xyz(it.blend(actual[tri],w))
    numerator=[R.mean[x]for x in tri]
    radius=[R.radius[x]for x in tri]
    cloud=[tuple(z+s*r for z,r,s in zip(numerator,radius,sign)) for sign in product((-1,1),repeat=3)]
    high=rc.S
    rootx=[R.x0[i]for i in f]
    rootz=[rc.component(actual[i,2])for i in f]
    rooty=[R.x1[i]for i in f]
    need(all(abs(z-v)<=rad for z,v,rad in zip(rootz,numerator,radius)))
    counts=Counter()
    first=None
    per=Counter()
    good=0
    for idx,(weight,den)in enumerate(q):
        s,t=(tuple(map(rc.component,p[idx]))for p in (base,on))
        target=tuple(map(rc.component,goal[idx]))
        def along(l):
            value=weight[0]*l[0]+weight[1]*l[1]+weight[2]*l[2]
            need(value%128==0)
            return value//128
        values=[along(x)for x in cloud]
        ub=max(map(abs,values))
        e=0
        while (ub<<e)<high:
            e+=1
        pad=(high>>(24+e))
        need(pad<<(24+e)==high and abs(target[2]-along(rootz))<=pad)
        top=max(abs(s[2]-t[2]),abs(s[2]-rc.component(key[idx])))
        need(top<=abs(along([z[2]-x[2]for x,z in zip(rootx,rooty)])))
        cap=min(R.j.sign*(u-s[2])for u in values)-pad
        need(top<=cap)
        unpadded=padded=real=True
        for i,j in ((0,1),(1,2),(2,0)):
            x,y=rootx[i],rootx[j]
            a,b=rooty[i],rooty[j]
            n=tr.chord_vectors((x,y,s),(0,1,2))
            m=tr.chord_vectors((a,b,t),(0,1,2))
            need(n[2]>0)
            def ok(z,v):
                q0=tr.chord_vectors(((*x[:2],z[i]),(*y[:2],z[j]),(*s[:2],v)),(0,1,2))
                return da.cosine(n,m,q0)<=0
            real=real and ok(rootz,target[2])
            if not real and not unpadded:
                break
            for corner,val in zip(cloud,values):
                if unpadded and not ok(corner,val):
                    unpadded=padded=False
                    break
                if padded:
                    padded=ok(corner,val-pad)and ok(corner,val+pad)
        if padded:
            need(real)
            if first is None:
                first=idx
            per[den]+=1
        good+=int(real)
        counts['normal'if not unpadded else 'pad' if not padded else 'usable']+=1
    return dict(counts=dict(counts),first=first,order=q[first][1]if first is not None else None,
           profile=[sum(v for d,v in per.items()if d<=k)for k in [4,8,16,32,64,128]]),good


def merged(R,ids,picks,target):
    board=b.Board(R)
    keep,T,parent,n,lost=board.emit(ids,False)
    need(lost==0)
    P=R.P[keep].tolist()
    n0=len(P)
    x=R.base[keep].tolist()
    y=R.y[keep].tolist()
    keys=R.key[keep].tolist()
    goal=mg.xyz(mg.interpolate(target,R.P[keep])).tolist()
    field=[row*32 for row in P]
    field=[sorted(row)for row in field]
    faces=[]
    ancestry=[]
    for tri,p in zip(T.tolist(),parent.tolist()):
        if p in picks:
            ids=tuple(tri)
            need(ids==board.faces[p])
            h=picks[p]
            weights=it.candidates()[h][0]
            z=len(x)
            suffix=sorted(i for i,w in zip(ids,weights)for _ in range(w))
            q,c,d=it.pool(R,ids)
            field.append(suffix)
            x.append(q[h].tolist())
            keys.append(float(c[h]))
            y.append(d[h].tolist())
            goal.append(np.mean(target[suffix],axis=0).astype('f').astype('d').tolist())
            for a,e in zip(tri,tri[1:]+tri[:1]):
                faces.append([a,e,z])
                ancestry.append(p)
        else:
            faces.append(tri)
            ancestry.append(p)
    x,y,goal=map(np.asarray,(x,y,goal))
    T,p,F=(np.asarray(l,'i4')for l in (faces,ancestry,field))
    need(len(F)-n0==len(picks)and len(T)==len(R.j.tri)+2*(len(F)-R.j.n))
    prev=F[T]
    tri=R.j.tri[p]
    a,h,c=((prev==tri[:,None,i,None]).sum(2)for i in range(3))
    need(np.all(a+h+c==128))
    det=(h[:,1]-h[:,0])*(c[:,2]-c[:,0])-(h[:,2]-h[:,0])*(c[:,1]-c[:,0])
    need((det>0).all()and np.all(np.bincount(p,det)==128**2))
    maxima=np.zeros(len(R.j.tri),int)
    np.maximum.at(maxima,p,det)
    need(sum(maxima[board.active]<=128**2//2)==n+len(picks))
    keys=np.asarray(keys,'<f4')
    need(np.array_equal(mg.state(x,keys),y))
    r=SimpleNamespace(base=x,key=keys,y=y,P=F,j=R.j)
    return SimpleNamespace(R=r),T,p,goal,n+len(picks)


def native_state(row,rec,front):
    R=cr.rs.assemble(row)
    ids=front['plan']['sets']['joint']
    picks={int(k):v['first']for k,v in rec.items()if v['first']is not None}
    args=merged(R,ids,picks,row[7])
    return args


def verify():
    tick=time.perf_counter()
    archive=ms.io.unbox(HERE/'interior.json.gz',ID)
    vc.vr.verified(archive['methods'])
    coverage=ms.io.unbox(HERE/'coverage.json.gz',vc.DIGEST)['cases']
    tasks=archive['cases']
    out={}
    counts=Counter()
    for row in ms.cases():
        k=row[0]
        R=cr.rs.assemble(row)
        ids=it.missing(R)
        need(set(map(str,ids))==set(tasks[k]))
        if not ids:
            continue
        old=coverage[k]
        post={}
        for p,face in ids.items():
            rec,disclosed=check(R,face,it.pool(R,face),row[7])
            need(tasks[k][str(p)]==rec)
            counts.update(rec['counts'])
            post[str(p)]=disclosed
        verified=None
        if any(z['first']is not None for z in tasks[k].values()):
            board,T,p,g,n=native_state(row,tasks[k],old)
            L=board.R
            audit=ba.safety(board,np.ones(len(L.base),bool),T,p,g)
            support=T[np.isin(p,L.j.support)]
            gain=ba.rms_interval(L.base,L.y,g,support)
            measures=ma.angles(L.base,L.y,g,T,L.base[:,2]!=L.y[:,2])
            need(not measures['worse']and gain>21*10**9)
            verified=dict(gain_mm=gain/1.e12,covered=n,faces=len(support),audit=audit,actual=measures)
        out[k]=dict(true_safe=post,updated=verified)
        print(k,post,flush=True)
    return dict(cases=out,counts=dict(counts),interior=ID,seconds=time.perf_counter()-tick)


if __name__=='__main__':
    ensure_isolated()
    result=verify()
    print(result['counts'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),result))
