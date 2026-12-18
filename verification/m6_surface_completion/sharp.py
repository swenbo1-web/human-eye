"""An exact, single-tick transition. Generate two existential certificates and
one universal certificate, then independently check them without a numerical solver.
"""
from pathlib import Path
import math, sys
from fractions import Fraction as F
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import oracle as o
from oracle import UNIT, must


def controlled():
    # A cylinder plus an offset and a tensor-product bulge.
    z = []
    for j in range(-4,5):
        for i in range(-4,5):
            base = F(2*i+j,10)+F(2*i*i,25)
            add = F(27,25)*F(9-i*i,9)**2*F(9-j*j,9)**2 if max(abs(i),abs(j))<=2 else 0
            z.append(round(base*UNIT)+round(add*UNIT))
    return z


def generate():
    import plate as p
    import certificate as ce
    import gain as gg
    z = controlled()

    def proposal(r):
        b = p.Problem(z,2,r)
        cut = ce.necessary(b)
        must(len(cut['groups'])==1)
        ix,sign,cap = cut['groups'][0]
        unit = np.zeros(25,dtype=int)
        unit[ix] = sign
        def m(n):
            return (n*unit).tolist()
        left,right = 0,cap
        while left<right:
            k = (left+right+1)//2
            if 'normal' in ce.test(b,m(k))['failed']:
                right = k-1
            else:
                left = k
        move = m(left)
        ok = gg.prove(b,move)
        return b,cut,move,ok,m(left+1)

    # Bracket the critical radius. Verify both ends independently below.
    lo,hi = 266600,266800
    while hi-lo>1:
        k = (lo+hi)//2
        if proposal(k)[3]:
            lo=k
        else:
            hi=k
    b,c,m,ok,_ = proposal(lo)
    rec = ce.test(b,m)
    must(rec['failed']=={'area':[-1]})
    rec.update(ok=True,failed={},quadratic=ok,guaranteed=float(F(*ok['goal'])))
    yes = dict(result='construct',model='joint',upper=c['upper'],sites=c['sites'],
               forced_faces=len(c['pins']),move=m,certificate=rec)
    b,_,m,_,bigger=proposal(hi)
    f = ce.test(b,bigger)['failed']['normal'][0]
    d = p.unit(p.normals(b.after(bigger),2)[f])-b.u[f]
    q=d[:2]@p.H[f]
    normal = b.r*p.INV@q/np.linalg.norm(p.TRSAFE.T@q)
    area = gg.stationary(b,m,gg.GOAL)[2]

    def encode(x):
        return np.rint(x*((1<<44)*(1-2.e-10))).astype(np.int64).tolist()
    return dict(z=z,pitch=2,last_radius=lo,yes=yes,
                no=dict(radius=hi,beta=max(map(abs,m)),face=f,
                        angular=encode(normal),integral=encode(area),scale_mm=1<<44))


def force_classes(z,rad):
    # All registered exterior sites have identically zero displacement.
    e = -o.R@(o.K@np.array(z,dtype=object))
    links = {i:{i}for i in range(81)}
    def bind(nodes):
        for i in nodes:
            links[i].update(nodes)
    bind([i for i in range(81) if i not in o.J])
    for i in range(25):
        if e[i]*e[i]<=rad*rad*o.D*o.R[i,i]:
            bind([0,o.I[i]])
    # Construct exact witnesses. Use any two independent height differences
    # on this oriented face, or their single independent row in rank one.
    used = []
    for f in o.ACTIVE:
        tri,_,op,_ = o.cells[f]
        gram = op@o.R@op.T
        (a,b),(_,c) = gram
        target = op@e
        if a*c>b*b:
            det=a*c-b*b
            x = (o.R@op.T)@(np.array([[c,-b],[-b,a]],dtype=object)@target)
        else:
            k = 0 if a else 1
            det = gram[k,k]
            x = (o.R@op[k])*target[k]
        must(det>0 and (op@x==target*det).all())
        if x@o.H@x <= (det*o.D*rad)**2:
            used.append(f)
            bind(tri)
    out = []
    remaining=set(links)
    while remaining:
        root=min(remaining)
        comp={root}
        while True:
            added=set.union(*(links[i]for i in comp))-comp
            if not added:
                break
            comp.update(added)
        remaining-=comp
        if 0 not in comp:
            out.append(sorted(o.J[i]for i in comp))
    must(len(out)==1)
    idx=out[0]
    # Negative and equal moves are the only possibility for the free component.
    must(all(e[i]<0 for i in idx))
    return idx,len(used),e


def verify(doc):
    z,h,r,c=doc['z'],doc['pitch'],doc['last_radius'],doc['no']
    must(h==2 and z==controlled() and c['radius']==r+1)
    o.validate(dict(z=z,pitch=h,radius=r),doc['yes'])
    f,limit,scale=c['face'],c['beta'],c['scale_mm']
    must(type(limit) is int and limit>0 and type(scale) is int and scale>0)
    idx,forced,mean_delta=force_classes(z,r+1)
    direction = np.array([-int(i in idx)for i in range(25)],dtype=object)
    ratio = math.lcm(scale,o.D)
    def witness(field):
        values = c[field]
        must(len(values)==25 and all(type(a) is int for a in values))
        delta = np.array(values,dtype=object)*UNIT
        must(delta@o.H@delta<=((r+1)*scale)**2,'reference outside set')
        return mean_delta*(ratio//o.D)+delta*(ratio//scale)
    # The integral witness bounds ALL moves through 'limit'.
    e = witness('integral')
    trial = e-limit*direction*ratio
    must(trial@o.gram@direction>=0,'beyond minimum')
    a,b = [F(x@o.gram@x,o.AREADEN*ratio*ratio) for x in (e,trial)]
    must(a-b<=o.TERR**2 or (a-b-o.TERR**2)**2<=4*b*o.TERR**2)
    # For this second witness the original cosine is positive. Its superlevel
    # set is a convex cone. If 'limit+1' lies outside, no larger step is valid.
    bad = witness('angular')
    u = o.normal(z,f,h)
    n = list(z)
    for i,d in zip(o.I,direction):
        n[i]+=d*(limit+1)
    v = o.normal(n,f,h)
    x,y=o.cells[f][2]@bad
    t=(u[0]*ratio+x,u[1]*ratio+y,u[2]*ratio)
    old,new=o.component(u,t),o.component(v,t)
    must(old>0 and o.compare(old,o.lengths(u),new,o.lengths(v))>0)
    def angle(dot,n):
        return math.degrees(math.atan2(math.sqrt(o.lengths(n)*o.lengths(t)-dot*dot),dot))
    return dict(last_radius=r,first_excluded=r+1,forced_faces=forced,
                active=idx,max_small_move_mm=limit/UNIT,threshold_mm=.021,
                gain_at_cap_mm=(math.sqrt(a)-math.sqrt(b))/UNIT,
                normal_at_next=f,worsens_deg=angle(new,v)-angle(old,u),
                certified_gain_mm=doc['yes']['certificate']['guaranteed'])


if __name__=='__main__':
    if len(sys.argv)==2:
        rec = generate()
        print(verify(rec))
        print(o.write(sys.argv[1],rec))
    else:
        print(verify(o.data(Path(__file__).with_name('threshold.json'))))
