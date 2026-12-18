"""Independent integer proof of a worst-case one-probe radius.
Only the Python standard library and audit_design.py are required.
"""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import hashlib,json,gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_design import square, check, val, on_axis

L=F(28835,1092)
EXTRA=(-2,-5)
BORDER=[p for p in square(4) if p not in square(2)]
SITES=set(square(8))-set(square(4))
FILES={'schedule':'6a7d73717906f1b40345b11e7063bd2a7a829083f6c14424754acef2b1babf3f',
       'adversary':'05e96f54ea00d254251668f89f5a8c655ec89e9e5170841269c36f4e21d95112'}


def document(name):
    buf=gzip.decompress(Path(__file__).with_name(name+'.json.gz').read_bytes())
    check(hashlib.sha256(buf).hexdigest()==FILES[name])
    return json.loads(buf)


def valid(k,p):
    x,y=p
    return (x>=-2,y>=-2,x<=2,y<=2)[k]


def lower(doc):
    # Scale has tolerance 1/2. The output hidden heights may deviate by
    # another 1/2 each at the target. All comparisons below are cross-products.
    y,u=doc['initial'],doc['den']
    t=tuple(doc['target'])
    check(t in square(2) and len(y)==56 and type(u)is int and u>0)
    check(all(type(x)is int for x in y))
    floor=[]
    sites=set()
    for item in doc['models']:
        g=tuple(item['site'])
        d=item['denominator']
        a=item['numerators'][:16]
        b=item['numerators'][16:]
        check(g not in sites and g in SITES and len(a)==len(b)==16)
        sites.add(g)
        check(type(d)is int and d>0 and all(type(x)is int for x in a+b))
        for i,k in enumerate((a,b)):
            for p,v in zip(BORDER,y):
                if valid(i,p):
                    check(2*abs(val(k,p)*u-v*d)<=d*u,'a different first observation')
        check(abs(val(a,g)-val(b,g))<=d,'no common answer at the extra vertex')
        floor.append(F(val(a,t)-val(b,t),d))
    check(sites==SITES and min(floor)==L)
    return len(sites),min(floor)+1


def verify_combination(r,third):
    # Each slot belongs to one possible spline polynomial. A real reading
    # contributes once to the input across all slots, with cancelling signs.
    t,den=tuple(r['t']),r['scale']
    ghost=list(map(tuple,r['probes']))
    arms=r['links']
    slots=r['slots']
    check(type(den)is int and den>0 and all(type(x)is int for x in arms))
    if third:
        check(len(slots)==3 and not ghost and not arms)
        tags=[0,1,2]
    else:
        check(len(slots)==2*(len(ghost)+1) and len(arms)==len(ghost)+1)
        check(set(ghost)<=SITES and EXTRA in SITES)
        tags=[0,1]*len(arms)
    acc=[0]*56
    cost=2*sum(map(abs,arms))
    for side,terms in zip(tags,slots):
        for k,c in terms:
            check(type(k)is type(c)is int and 0<=k<56 and valid(side,BORDER[k]))
            acc[k]+=c
            cost+=abs(c)
    check(not any(acc),'common evidence does not cancel')
    for a,b in product(range(4),repeat=2):
        def m(p):
            return p[0]**a*p[1]**b
        for n,row in enumerate(slots):
            s=sum(c*m(BORDER[k])for k,c in row)
            if not third:
                j=n//2
                s+=(-1)**n*arms[j]*m(([EXTRA]+ghost)[j])
            rhs=(1 if n==0 else -1 if n==1 else 0)*den*m(t)
            check(s==rhs,'wrong moment identity')
    ratio=F(cost,2*den)
    check(ratio==F(*r['twice']) and ratio<=L)
    return ratio


def upper(doc):
    u=[on_axis()]
    for name in ('third','adaptive'):
        check(len(doc[name])==25 and set(tuple(v['t'])for v in doc[name])==set(square(2)))
        u.append(max(verify_combination(r,name=='third')for r in doc[name]))
    check(max(u)==L)
    return u,1+max(u)


def audit():
    n,lo=lower(document('adversary'))
    caps,hi=upper(document('schedule'))
    check(hi==lo)
    return dict(extra_sites=n,opposite=str(caps[0]),triple=str(caps[1]),pair=str(caps[2]),
                minimax_width_factor=str(hi),guaranteed_radius_mm=float(hi)/8000)


if __name__=='__main__':
    print(audit())
