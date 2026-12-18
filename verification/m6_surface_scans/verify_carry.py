"""Verify all transfers and independently bound per-child angular variation."""
from pathlib import Path
from itertools import product
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated,encoded
import carry as ca
from carry import S,K,ms,vm,vs
from math import isqrt
from trajectory import chord_vectors

DIGEST='d5510654caaa691e8b0214b3912f9a6a2e78186655f06d8e72453dec0a425b4c'


def top(a,b):
    return -((-a)//b)


def distance(a,b):
    det=a[2]*b[2]
    need(det>0)
    ds=sum((p*b[2]-q*a[2])**2 for p,q in zip(a,b))
    # Smallest integer with squared value greater than or equal
    # to the independently recomputed squared slope difference.
    n=isqrt(ds*K*K//(det*det))
    return n+int(n*n*det*det<ds*K*K)


def independent(plates):
    R,D,m,target,T,parent=plates
    g=[tuple(ca.rc.component(w)for w in v)for v in target]
    price=0
    known=0
    corners=0
    ratio_total=Counter()
    for t,f in zip(T.tolist(),parent.tolist(),strict=True):
        r=R.j.tri[f].tolist()
        weights=[[int(sum(R.P[u]==v))for v in r] for u in t]
        need(all(sum(w)==128 for w in weights))
        aa,bb,cc=weights
        q=chord_vectors([aa,bb,cc],(0,1,2))
        need(q[0]==q[1]==q[2]>0)
        frac=q[0]
        ratio_total[f]+=frac
        if t==r:
            continue
        a,b,c=[chord_vectors(x,r)for x in (m.start,m.stop,g)]
        u,v,w=[chord_vectors(x,t)for x in (m.start,m.stop,g)]
        if a==b and u==v:
            continue
        need(a[2]==b[2]==c[2]>0 and u[2]==v[2]==w[2]>0)
        delta=distance(a,b)
        motion=distance(a,u)+distance(b,v)
        area=128**2*u[2]
        doffset=abs(area-frac*a[2])
        def cost(d,e):
            # |d's'-ds| <= |d'-d||s| + |d'||s'-s|.
            return doffset*delta*d+area*(motion*d+(delta+motion)*(motion+2*e))
        known+=cost(distance(a,c)+distance(b,c),distance(c,w))
        root=child=0
        new=[j for j,i in enumerate(t)if i>=D.j.n]
        for sign in product((-1,1),repeat=3):
            z=[D.mean[i]+s*D.radius[i]for s,i in zip(sign,r)]
            normal=chord_vectors({i:(*m.start[i][:2],h)for h,i in zip(z,r)},r)
            root=max(root,distance(a,normal)+distance(b,normal))
            codes=[sum(v*h for v,h in zip(row,z))for row in weights]
            need(all(x%128==0 for x in codes))
            for noise in product((-1,1),repeat=len(new)):
                h=[x//128 for x in codes]
                for slot,s in zip(new,noise):
                    h[slot]+=s*m.pad[t[slot]]
                xyz={v:(*m.start[v][:2],y)for v,y in zip(t,h)}
                child=max(child,distance(normal,chord_vectors(xyz,t)))
                corners+=1
        price+=cost(root,child)
    need(len(ratio_total)==len(R.j.support)and all(v==128**2 for v in ratio_total.values()))
    def amounts(q):
        return [top(q*10**18*(1+2*r*r),2*(128*K*S)**2)for r in (1,2,3)]
    return dict(fixed=amounts(known),unknown=amounts(price),corners=corners)


def run():
    import json,gzip
    from hashlib import sha256
    data=(HERE/'carry.json.gz').read_bytes()
    need(sha256(data).hexdigest()==DIGEST)
    book=json.loads(gzip.decompress(data))
    need(book['basis']==vm.DATA and book['illumination']==vs.SOURCES)
    vm.verified(book['sources'])
    plans=ms.io.unbox(HERE/'reached.json.gz',vm.DATA)['cases']
    t=time.perf_counter()
    baseline=vs.verify()
    start=time.perf_counter()
    raw=vs.load()
    groups=Counter()
    methods=Counter()
    n=Counter()
    debit={}
    high={}
    for row in ms.cases():
        k=row[0]
        plan=plans[k]['plan']
        rec=ca.carry_case(row,plan,baseline['cases'][k],raw)
        need(encoded(rec)==encoded(book['cases'][k]))
        plates=ca.triangles(row,plan)
        B,T,p,g,hits=ca.mt.product(row,plan)
        R=B.R
        need(ca.mt.mg.token(R.P,T,p,R.base,R.key,R.y,g)==plans[k]['evaluation']['whole']['digest'])
        need(hits==plan['active'])
        item=independent(plates)
        for key in ('unknown','fixed'):
            need(all(u<=v for u,v in zip(item[key],rec['fees'][key]['fees'],strict=True)))
        cost=rec['single']
        need(cost['net']>0)
        n[cost['strategy']]+=1
        for a in rec['results']:
            need(a['known']in (True,False) and a['result']==a['prior']and a['prior']in ('covered','adverse'))
            if a['prior']=='covered':
                decision=('fixed'if a['known']else'unknown')+'_'+str(a['width'])
                groups[decision]+=1
                gain=a['net']if'net'in a else a['check']['lower']
                need(gain>0)
            else:
                gain=-a['check']['mixed'][1]
                need(gain>0)
            m=a['strategy']
            methods[m]+=1
            high[m]=min(high.get(m,gain),gain)
        debit[k]=item
    need(len(debit)==len(book['cases'])==29)
    return dict(proof=DIGEST,original_s=start-t,further_s=time.perf_counter()-start,
                singles=dict(n),positive=dict(groups),strategy=dict(methods),
                minimum_by_strategy=high,independent=debit,
                endpoints=sum(r['corners']for r in debit.values()))


if __name__=='__main__':
    ensure_isolated()
    z=run()
    print(z['positive'],z['strategy'],z['endpoints'],z['minimum_by_strategy'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),z))
