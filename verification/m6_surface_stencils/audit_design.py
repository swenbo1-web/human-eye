"""Integer audit for the entire family of registered static probe layouts.

No search modules, optimizer or matrix library imported. Coefficient order
is 1,y,y^2,y^3,x,xy,...,x^3 y^3, with coordinates in grid indices.
"""
from fractions import Fraction as F
from itertools import product, combinations
from pathlib import Path
import json,gzip,hashlib


def check(b,msg='static certificate'):
    if not b:
        raise ArithmeticError(msg)


def rot(p,k):
    a,b=p
    for _ in range(k):
        a,b=-b,a
    return a,b


def stencil(seeds):
    return [rot(p,k) for p in seeds for k in range(4)]


def square(n):
    return [(x,y)for y in range(-n,n+1)for x in range(-n,n+1)]


def common(seeds):
    # If the missing sides are x=-4,-3 and y=-4,-3, these points remain.
    sites=[v for v in square(4) if max(v)>=3 and min(v)>=-2]
    check(len(sites)==24)
    return sites+stencil(seeds)


def val(coef,p):
    x,y=p
    s=0
    for i in (12,8,4,0):
        a,b,c,d=coef[i:i+4]
        s=s*x+a+y*(b+y*(c+y*d))
    return s


def check_floor(sites,row):
    c=row['poly']
    den=row['den']
    t=tuple(row['t'])
    check(len(c)==16 and all(type(i)is int for i in c) and type(den)is int and den>0)
    check(t in square(2) and max(abs(val(c,g))for g in sites)<=den)
    return F(val(c,t),den)


def check_ceil(sites,row):
    t=tuple(row['t'])
    w=row['weights']
    d=row['scale']
    check(type(d)is int and d>0 and all(type(i)is type(v)is int and 0<=i<len(sites) for i,v in w))
    for a,b in product(range(4),repeat=2):
        def mon(p):
            return p[0]**a*p[1]**b
        check(d*mon(t)==sum(n*mon(sites[i])for i,n in w))
    return F(sum(abs(n)for _,n in w),d)


def on_axis():
    # Opposite bad sides still leave four complete cross sections.
    taps=[-4,-3,3,4]
    amp=[]
    for t in range(-2,3):
        w=[]
        for q in taps:
            a=F(1)
            for u in taps:
                if q!=u:
                    a*=F(t-u,q-u)
            w.append(a)
        for e in range(4):
            check(sum(z*p**e for z,p in zip(w,taps))==t**e)
        amp.append(sum(map(abs,w)))
    check(max(amp)==F(25,7))
    return max(amp)


def ambiguous(seeds):
    # +/- an arbitrary multiple of this polynomial give identical evidence
    # outside the union of the two faults, at all axial probes as well.
    def h(x,y):
        return (x-3)*(x-4)*(y-3)*(y-4)*x*y
    check(all(h(*p)==0 for p in common(seeds)))
    check(h(-2,-2)==3600)


def family(doc,n):
    outer=set(square(8))-set(square(4))
    possibilities={frozenset(stencil([p]))for p in outer}
    check(len(possibilities)==52 and all(len(k)==4 for k in possibilities))
    wanted={frozenset.union(*s)for s in combinations(possibilities,n)}
    count=len(wanted)
    best=doc['best']
    award=F(*doc['worst'])
    check(award>=on_axis())
    ties=[]
    for r in doc['lower']:
        g=frozenset(stencil(r['placed']))
        check(g in wanted)
        wanted.remove(g)
        f=check_floor(common(r['placed']),r)
        check(f>=award)
        if f==award:
            ties.append(r['placed'])
    check(not wanted and best in ties)
    sites=common(best)
    check(len(doc['upper'])==25 and {tuple(r['t'])for r in doc['upper']}==set(square(2)))
    for r in doc['upper']:
        check(check_floor(sites,r)==check_ceil(sites,r)<=award)
    return dict(layouts=count,seeds=best,amplification=str(award),decimal=float(award),
                worst_estimation_mm=float(1+award)/8000,ties=ties)


def run(path):
    buf=gzip.decompress(Path(path).read_bytes())
    check(hashlib.sha256(buf).hexdigest()=='5f3cbccce333c6247c8a3d9aa8301fc52280ded68bd612e68d6e1caa2aff3c79')
    doc=json.loads(buf)
    ambiguous([])
    ambiguous([(0,b)for b in range(5,9)])
    return [family(doc[str(4*n)],n)for n in (1,2)]


if __name__=='__main__':
    for row in run(Path(__file__).with_name('bounds.json.gz')):
        print(row)
