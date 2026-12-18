"""Continuous attached-shadow proof. No optimization packages, no source assets.

Values are in 1e-6 mm². Matrices use K units per such value. Work with
the 1-normalized nonnegative mixture on a finite arrangement. On closed
cells use one consistent lit/dark choice, including either side at zero.
Any ambiguity introduced by arithmetic is charged against the gain.
"""
import sys,itertools
from pathlib import Path
from fractions import Fraction as F
from math import isqrt,ceil
import numpy as np
import lamp_proof as lp
import mixed_bounds as mb
import ray_space as rs
import proof_io as io
from paths import hashed,encoded,need

K=1<<31
S=1<<60
N=8
CODES=list(itertools.product(range(-4,5),repeat=3))
NODES=np.asarray(CODES,np.int64)
# p = T^T z, z = (1,10*p.x-1,10*p.y-2/5)
TNUM=((5,2,50),(5,0,0),(0,5,0))
CHARGE=K//10000
GRAM=K//1000


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def integer_matrix(a,m):
    e=io.unpack(a,'<i8').reshape(m)
    need(e.min()>-(1<<57)and e.max()<(1<<57))
    return e


def quant(v,metric):
    num=S*abs(v)
    val=isqrt((num*num)//metric)
    return val if v>=0 else -val


def regular_dir(t):
    q=dot(t,t)*2500
    return [quant(dot(t,r),q)for r in TNUM]


def signed(v,rays):
    z=dot(v,v)
    return [quant(dot(v,p),z*p[2]**2)for p in rays]


def targets(f):
    # Exactly n_f + sum_i h_i e_i in a common denominator, with h_i=k_i/4.
    return [tuple(4*v+r for v,r in zip(f.raw,lp.metric(f.noise,code)))for code in CODES]


def always_lit(f,old,new):
    def test(n):
        return n[2]>3*(abs(n[0])+abs(n[1]))
    return test(old)and test(new)and all(test(lp.add(f.raw,lp.metric(f.noise,a)))for a in lp.BITS)


def envelope(f,new,rays):
    # At any direction p, if T0 = <raw,p> / (p.z * raw.z), the true
    # signed dot lies between min(0,lo) and max(0,hi) using raw.z <= |raw|.
    # The positive part lies below the secant through these endpoints.
    shape=[]
    for r in rays:
        v=dot(f.raw,r)
        a=sum(abs(dot(q,r))for q in f.noise)
        z=dot(new,r)
        upper=max(0,v+a)
        lower=min(0,v-a)
        den=f.raw[2]*r[2]
        corner=abs(r[0])==abs(r[1])==3*r[2]
        shape.append((lower,upper,den,corner,z))
    return shape


def envelopes(n,rays,form):
    # At a horizon use a value below *both* admissible lower supports.
    # For noncorner rays the same secant is used for the upper bound.
    hi=[]
    lo=[]
    for w,(a,b,d,corner,z)in zip(signed(n,rays),form,strict=True):
        if corner:
            q=max(w,0)
        elif b==0:
            q=0
        else:
            q=(b*(w*d-a*S))//((b-a)*d)
        hi.append(q)
        lo.append(w if z>0 else 0 if z<0 else w-q)
    return hi,lo


def coefficients(old,new,f,unit,rays,rho):
    """A complete h-grid plus a continuous interpolation allowance."""
    area=F(10**12*old[2],2*unit*unit)
    need(old[2]==new[2]==f.raw[2]>0 and 0<area<=5_000_000)
    need(all(q[2]==0 for q in f.noise))
    # Second derivative length <= 2/sqrt(3)*|e_i|²/t.z². The sum of
    # one-dimensional interpolation errors uses interval width 2/N.
    r=F(rho,10**12)
    eps=F(59*sum(dot(d,d)for d in f.noise),100*f.raw[2]**2*N*N)
    need(F(1,1000)<=r<=1 and 0<eps<=F(1,50))
    reg=always_lit(f,old,new)
    if reg:
        x,y=map(regular_dir,(old,new))
        t=[regular_dir(n)for n in targets(f)]
        P=[[F(dot(a,b),2500)for a in TNUM]for b in TNUM]
    else:
        x,y=(list(map(lambda a:max(0,a),signed(w,rays)))for w in (old,new))
        form=envelope(f,new,rays)
        t=[z for w in zip(*(envelopes(n,rays,form)for n in targets(f))) for z in w]
        P=[[1]*len(x)for _ in x]
        eps*=F(109,25)
    d=[a-b for a,b in zip(x,y)]
    both=[a+b for a,b in zip(x,y)]
    size=len(x)
    # Young's inequality on 2*|d|*eps*||p||, including the angular
    # interpolation penalty (sqrt(19) < 4.36) on a partially lit face.
    i,j=np.tril_indices(size)
    ij=list(zip(i.tolist(),j.tolist()))
    outer=area*K*eps
    penalty=[ceil(outer*(F(d[a]*d[b],S*S)/r+r*P[a][b]))for a,b in ij]
    denom=2*area.denominator*S*S
    ad=[a*K*area.numerator for a in d]
    def terms(values):
        for goal in values:
            b=[v-2*w for v,w in zip(both,goal)]
            yield [(ad[r]*b[s]+ad[s]*b[r])//denom for r,s in ij]
    rows=np.asarray(list(terms(t)),np.int64)-np.asarray(penalty,np.int64)
    need(np.max(abs(rows))<1<<55)
    h=np.empty((len(t),size,size),dtype=np.int64)
    h[:,i,j]=rows
    h[:,j,i]=rows
    # Per-face debit CHARGE/K. At most 64 l1 norm in z coordinates.
    # Scalar projection errors <1/S, secant <2/S and horizon <3/S.
    # Hence |d_err|<=128/S, |b_err|<=640/S inclusive of interpolation.
    # |d|<=9, |b|<=18; eps after scaling <0.09. Two per-entry
    # roundings in K plus the conversion of conditional coefficients.
    err=5_000_000*F(128*18+9*640+90*128*18, S)+F(2*4096+12,K)
    need(err< F(CHARGE,K))
    return h


def check_symmetric(a):
    need(np.array_equal(a,a.swapaxes(-1,-2)))


def three(a):
    """Strict Sylvester minors, Python integers."""
    check_symmetric(a)
    for row in a.tolist():
        (p,b,c),(_,q,d),(_,_,r)=row
        s=p*q-b*b
        need(p>0 and s>0 and s*r+2*b*c*d-p*d*d-q*c*c>0,'regular minor')


def gram(a):
    """Prove a + GRAM*I is PSD. Cholesky only suggests integer factors.

    Products are split at 20 bits. Truncate the resulting Gram matrix and
    use diagonal dominance for the entire residual. No BLAS tolerance is
    involved in acceptance.
    """
    n=a.shape[-1]
    need(a.dtype==np.int64 and n<=40 and a.ndim==3)
    check_symmetric(a)
    for y in range(0,len(a),100):
        m=a[y:y+100]+np.eye(n,dtype=np.int64)*(GRAM//2)
        f=np.rint(np.linalg.cholesky(m.astype(float))*(1<<15)).astype(np.int64)
        need(f.max()<(1<<43)and f.min()>-(1<<43))
        c=f>>20
        d=f&((1<<20)-1)
        p=c@c.swapaxes(1,2)
        v=d@c.swapaxes(1,2)
        w=v+v.swapaxes(1,2)
        r=d@d.swapaxes(1,2)
        # 40 * 2^46 * 2^10 < 2^62, and cross sum < 80 * 2^43.
        exact=(p<<10)+(w>>10)+((((w&1023)<<20)+r)>>30)
        residual=m-exact
        need(np.max(abs(residual))<GRAM)
        need((abs(residual)+1).sum(axis=2).max()<GRAM//2,'Gram remainder')


def prod(m,v):
    # Floor of (m @ v) / 2^31. All entries of v are nonnegative and
    # sum exactly to 2^31. |m| < 2^57 so both partial products are safe.
    need(m.dtype==v.dtype==np.int64 and np.max(abs(m))<1<<57)
    s=(m>>27)@v[:,:,None]
    t=(m&((1<<27)-1))@v[:,:,None]
    return ((s>>4)+((((s&15)<<27)+t)>>31))[:,:,0]


def conditional(m,point):
    # q(lambda) = 2*lambda' M p - p'Mp + (lambda-p)' M (lambda-p)
    # Difference has zero sum and squared norm at most two.
    need(len(m)==len(point) and point.shape==m.shape[:2])
    need(point.min()>=0 and point.max()<=K and (point.sum(1)==K).all())
    need(np.max(abs(m))<1<<56)
    restricted=m[:,1:,1:]-m[:,:1,1:]-m[:,1:,:1]+m[:,:1,:1]
    gram(restricted)
    v=prod(m,point)
    c=prod(v[:,None,:],point)[:,0]+2
    return int((2*v.min(1)-c-2*GRAM).min())


def lifted(rays,weights):
    # Convert a K-scaled quadratic on z to rays, one tick lost at most.
    z=[]
    for a,b,c in rays:
        z.append((5*c,50*a-5*c,50*b-2*c))
    need(weights.shape==(3,3)and max(abs(weights.ravel()))<1<<45)
    rows=weights.tolist()
    pre=[[dot(s,v)for s in rows]for v in z]
    return np.asarray([[dot(b,w)//(a[0]*w[0])for w in z]for a,b in zip(z,pre)],np.int64)


def angular_price(rays,price):
    # The sum of linear incidence prices must vanish at every h.
    # Each of the shared edge extras occurs once with each sign.
    q=price
    need(q.shape==(3,3,3))
    return np.stack([lifted(rays,p)for p in q])


def validate_partition(tree,nrays):
    need(len(tree['split'])==2)
    for vector in tree['split']:
        need(len(vector)==nrays and all(type(a)is int and abs(a)<=1_000_000 for a in vector))
    # Independent of units/observables. Split any simplectic coordinates
    # satisfying w >= 0, 1'w = 1 by sign of a public linear functional.
    edges=[[(0,300000,1)],[(0,300000,-1),(0,150000,1)],
           [(0,150000,-1),(1,-15000,1)],[(0,150000,-1),(1,-15000,-1)]]
    expected=[[list(j)for j in x]for x in edges]
    need([x['branch']for x in tree['leaves']]==expected)


def prepare(row,tree):
    lights=tree['anchor']
    _,_,j,ans,on,c,rad,real=row
    sample,unit=mb.edges(row,lights,False)
    faces,unit0=lp.face_table(j.xyz,on,c,j.patch,set(ans),False)
    # Some helpers take different common denominators. Require the same
    # order and orientation. No vertex is rounded to a replacement.
    rays=rs.horizon(sample,3)
    need(len(rays)==40 and hashed(encoded(rays))==tree['rays'])
    tri=[tuple(s)for s in j.patch.tolist()if any(j.xyz[k,2]!=on[k,2]for k in s)]
    ids=sorted(set(p for f in tri for p in f))
    need(len(ids)==64 and len(faces)==len(sample)==103)
    validate_partition(tree,len(rays))
    p={}
    for k,(t,f,ph,rho)in enumerate(zip(tri,faces,sample,tree['ratios'],strict=True)):
        need(t==tuple(f.verts)and not f.zero)
        old,new=[lp.det(*(lp.units(a[i],unit0)for i in t))for a in (j.xyz,on)]
        need(all(tuple(b*unit**2 for b in v)==tuple(b*unit0**2 for b in w)
                 for v,w in zip((old,new),ph)))
        p[k]=coefficients(old,new,f,unit0,rays,rho)
    shadow=[k for k,r in p.items()if r.shape[-1]>3]
    need(shadow==[2,3,31,78,82,85])
    index={p:i for i,p in enumerate(ids)}
    em=np.asarray([[index[i]for i in face]for face in tri])
    need(list(em[2,[1,2]])==list(em[3,[0,2]]))
    return rays,p,em,shadow


def branch(context,tree,leaf):
    rays,mats,dst,ir=context
    n=len(rays)
    rates=integer_matrix(leaf['transfers'],(len(dst),3,3,3))
    reg=integer_matrix(leaf['regular'],(len(dst)-len(ir),3,3))
    rim=integer_matrix(leaf['partial'],(len(ir),n,n))
    share=integer_matrix(leaf['pair'],(2,n,n))
    gram0=integer_matrix(leaf['gram'],(1,n,n))
    active=integer_matrix(leaf['signs'],(len(leaf['branch']),n))
    for m in (rates,reg,rim,share,gram0):
        check_symmetric(m)
    need(max(abs(rates).max(),abs(reg).max())<1<<45)
    need(max(abs(rim).max(),abs(share).max(),abs(active).max(),abs(gram0).max())<1<<55)
    need(active.min()>=0)
    for i in range(dst.max()+1):
        need(not rates[dst==i].sum(0).any())
    gram(gram0)
    # The sums of shadow lower matrices re-enter a single common form.
    # The light-indexed sign prices disappear by the inequalities of this leaf.
    final=lifted(rays,reg.sum(0))+rim.sum(0)-gram0[0]
    for weights,(column,limit,polarity)in zip(active,leaf['branch'],strict=True):
        vector=[(v-limit)*polarity for v in tree['split'][column]]
        w=weights.tolist()
        sub=[[(a*d+b*c)//2_000_000 for b,d in zip(w,vector)]for a,c in zip(w,vector)]
        final-=np.asarray(sub,np.int64)+1
    initial=int(final.min())-GRAM
    total=initial-len(mats)*CHARGE
    # Each vertex has the same mean h under every incident interpolation.
    # Uniform nodes are a convenience, no statistical assumption.
    t=0
    worst={}
    for i,raw in mats.items():
        if i not in ir:
            bound=reg[t].reshape(1,9)*4+NODES@rates[i].reshape(3,9)
            # Keep all three-by-three tests on integer matrices.
            three(raw*4-bound.reshape(-1,3,3))
            t+=1
            continue
        j=ir.index(i)
        p=angular_price(rays,rates[i])
        if i==2:
            p[1]+=share[0]
            p[2]+=share[1]
        if i==3:
            p[0]-=share[0]
            p[2]-=share[1]
        need(np.max(abs(p))<1<<54)
        q=(NODES@p.reshape(3,n*n)//4).reshape(-1,n,n)
        h=raw-rim[j]
        h[:len(q)]-=q
        h[len(q):]-=q
        supp=io.unpack(leaf['vertices'][str(i)],'<u4').astype(np.int64).reshape(len(h),n)
        floor=conditional(h,supp)
        worst[str(i)]=floor
        total+=floor
    need(t==len(reg))
    need(total>0,'mixture envelope not conclusive')
    return dict(primary=initial,extra=worst,certified=total,lower_pm=total*10**6//K)


def audit(row,tree):
    ctx=prepare(row,tree)
    out=[branch(ctx,tree,leaf)for leaf in tree['leaves']]
    return dict(lower_pm=min(x['lower_pm']for x in out),leaves=out,
                regular_matrices=(103-6)*len(CODES)*len(out),
                partial_matrices=6*2*len(CODES)*len(out),
                rays=len(ctx[0]),faces=len(ctx[1]),grid=N)
