"""Certificates for a fixed stored height stroke. All acceptance tests use integers."""
from fractions import Fraction as F
import math, itertools
import numpy as np
import plate as p
from plate import require, IN, TICK, N, M, A, d, DEN, H, G

LIMIT = F(21*TICK,1000)


def ceil_sqrt(x,scale=1):
    require(x>=0)
    y = x*scale**2
    q = math.isqrt(y.numerator//y.denominator)
    return F(q+int(q*q<y),scale)


def ub(x):
    return ceil_sqrt(x,2**24)


def sign(v):
    return (v>0)-(v<0)


def radical(a,b,t):
    """Exact sign of a+b*sqrt(t)."""
    require(t>=0)
    if b==0 or t==0:
        return sign(a)
    if not a or sign(a)==sign(b):
        return sign(b)
    return sign(a)*sign(a*a-b*b*t)


def width2(r,i):
    return F(r*r*A[i,i],d)


def box_widths(r):
    return np.array([int(ceil_sqrt(width2(r,i))) for i in range(N)],dtype=object)


def mean_delta(board):
    return board.pnum - np.array(board.z,dtype=object)[IN]*d


def matched_height(e,r,i):
    # Some admissible reference has the current height at this vertex.
    return e[i]**2 <= r*r*d*A[i,i]


def matched_normal(e,r,f):
    # Minimum energy for preserving this face's current gradient.
    u,v = H[f]@e
    a,b,_,c = p.COV[f].flat
    det = a*c-b*b
    if det:
        return c*u*u-2*b*u*v+a*v*v <= r*r*d*det
    require(a+c>0 and (c*u==b*v and a*v==b*u))
    return (u*u<=r*r*d*a if a else v*v<=r*r*d*c)


def matched_box(e,widths,f):
    rows = [p.INDEX.get(int(i)) for i in p.TRI[f]]
    lo = max(e[i]-widths[i]*d if i is not None else 0 for i in rows)
    hi = min(e[i]+widths[i]*d if i is not None else 0 for i in rows)
    return lo<=hi


def necessary(board,r=None,box=False):
    """Pairwise equalities forced by witnesses, then signed displacement caps.

    Results apply to every stroke, regardless of how it was generated.
    The witnesses need not be the same for different inequalities.
    """
    r = board.radius if r is None else r
    e = mean_delta(board)
    widths = box_widths(r) if box else None
    nodes = list(range(N+1))
    def root(i):
        while nodes[i]!=i:
            i = nodes[i]
        return i
    def link(a,b):
        nodes[root(a)] = root(b)
    pins = []
    for i in range(N):
        if (abs(e[i])<=widths[i]*d if box else matched_height(e,r,i)):
            link(i,N)
    for f in p.ACTIVE:
        if (matched_box(e,widths,f) if box else matched_normal(e,r,f)):
            ids = [p.INDEX.get(int(x),N) for x in p.TRI[f]]
            link(ids[0],ids[1])
            link(ids[0],ids[2])
            pins.append(f)
    clusters = {}
    for i in range(N):
        clusters.setdefault(root(i),[]).append(i)
    groups = []
    caps = np.zeros(N,dtype=object)
    for key,indices in clusters.items():
        ss = set(sign(e[i]) for i in indices)
        if key==root(N) or len(ss)!=1 or 0 in ss:
            continue
        # Integer tick bound for a member in the signed direction.
        cap = TICK*3//5
        for i in indices:
            m = abs(e[i])-(widths[i]*d if box else int(ceil_sqrt(F(r*r*d*A[i,i]))))
            cap = min(cap,m//d)
        if cap>0:
            groups.append([indices,ss.pop(),cap])
            caps[indices] = cap
    bound = ub(F(int(caps@M@caps),DEN))
    return dict(groups=groups,pins=pins,upper=float(bound/TICK),excluded=bound<=LIMIT,
                sites=int(sum(len(g[0]) for g in groups)),caps=caps.tolist())


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def v2(v):
    return dot(v,v)


def incident(z,h):
    comps = -G@np.array(z,dtype=object)
    return [(x,y,h*TICK) for x,y in comps]


def plane_sign(a,b,mu,cov,r):
    """Compare cosine to any target with common positive z component.

    mu is d times the nominal raw normal. cov is the numerator of the
    projected inverse. Squaring is valid after checking the mean sign.
    """
    aa,bb = v2(a),v2(b)
    ab = aa*bb
    bx,ax = dot(b,mu),dot(a,mu)
    if radical(aa*bx,-ax,ab)<0:
        return False
    def val(u,v):
        return (dot(u,mu)*dot(v,mu)-
                r*r*d*(u[0]*(cov[0,0]*v[0]+cov[0,1]*v[1])+
                       u[1]*(cov[1,0]*v[0]+cov[1,1]*v[1])))
    return radical(aa*val(b,b)+bb*val(a,a),-2*val(a,b),ab)>=0


def box_plane(a,b,mu,Hf,widths):
    aa,bb = v2(a),v2(b)
    delta = [aa*dot(b,mu),-dot(a,mu)]
    for i in np.flatnonzero(np.any(Hf,axis=0)):
        g = Hf[:,i].tolist()
        x,y = -d*widths[i]*aa*dot(g,b),d*widths[i]*dot(g,a)
        s = radical(x,y,aa*bb)
        delta[0] -= s*x
        delta[1] -= s*y
    return radical(*delta,aa*bb)>=0


def fold_ok(x,y,u,v):
    """Test angle(u,v) <= angle(x,y) + 8 deg with outward rounding.

    cos(8 deg)<.990268068742 and sin(8 deg)>.139173100960.
    For negative old dots use a lower cosine bound.
    """
    if (x==u and y==v) or (x==y and u==v):
        return True
    a,b = dot(x,y),dot(u,v)
    e,f = v2(x)*v2(y),v2(u)*v2(v)
    if a>=0 and b>=0 and b*b*e>=a*a*f:
        return True
    if a<0 and (b>=0 or b*b*e<=a*a*f):
        return True
    c = 990268068742 if a>=0 else 990268068741
    s = 139173100960
    D = 10**12
    # Past pi the requested upper bound is automatic.
    if a<0 and a*a*D*D >= e*990268068742**2:
        return True
    L = 1<<80
    lhs = b*D*(math.isqrt(e*L*L)+int(b<0))
    # Compare b*D*sqrt(e) and (a*c-s*sqrt(e-a*a))*sqrt(f).
    rhs = (a*c*L-s*math.isqrt((e-a*a)*L*L))
    return lhs*L >= rhs*(math.isqrt(f*L*L)+int(rhs>0))


def energy(e,move,r,box=None):
    """Return conservative lower bound on RMS improvement, in integer ticks."""
    s = np.array(move,dtype=object)
    me,ms = M@e,M@s
    q = F(int(e@me),d*d*DEN)
    diff = F(2*int(s@me)-d*int(s@ms),d*DEN)
    if box is None:
        rad = lambda a:ub(F(r*r*int(a@A@a),d))
        hi = q + 2*rad(me)/(d*DEN)+r*r*p.R2
        imp = diff - 2*rad(ms)/DEN
    else:
        hi = q + F(2*int(abs(me)@box),d*DEN)+F(int(box@M@box),DEN)
        imp = diff-F(2*int(abs(ms)@box),DEN)
    require(hi>=0 and hi>=imp)
    R = ub(hi)
    if imp<=0:
        return False,None
    low = R - ub(R*R-imp)
    return low>LIMIT,low


def test(board,move,model='joint',r=None,all_errors=True):
    """Public acceptance gate. No float may be used as an acceptance input."""
    require(model in ('joint','box','mean'))
    r = board.radius if r is None else r
    require(type(r) is int and r>=0)
    r = 0 if model=='mean' else r
    require(len(move)==N and all(type(a) is int for a in move))
    z = list(board.z)
    end = list(z)
    e = mean_delta(board)
    total = sum(map(abs,move))
    peak = max(map(abs,move))
    failures = {}
    def failed(name,i):
        failures.setdefault(name,[]).append(i)
    widths = box_widths(r) if model=='box' else None
    if total>16*TICK or 5*peak>3*TICK:
        failed('quota',-1)
    for i,v in enumerate(move):
        if not v:
            continue
        end[int(IN[i])] += v
        left = sign(v)*e[i]-abs(v)*d
        if left<0 or (left<d*widths[i] if widths is not None else left*left<r*r*d*A[i,i]):
            failed('overstep',i)
    if max(map(abs,end))>=1<<24:
        failed('format',-1)
    if failures and not all_errors:
        return {'ok':False,'failed':failures}
    a,b = incident(z,board.pitch),incident(end,board.pitch)
    for f in p.ACTIVE:
        if a[f]==b[f]:
            continue
        change = H[f]@e
        mu = [d*a[f][0]-change[0],d*a[f][1]-change[1],d*a[f][2]]
        ok = (plane_sign(a[f],b[f],mu,p.COV[f],r) if widths is None
              else box_plane(a[f],b[f],mu,H[f],widths))
        if not ok:
            failed('normal',f)
            if not all_errors:
                return {'ok':False,'failed':failures}
    for i,j in p.ADJ:
        if not fold_ok(a[i],a[j],b[i],b[j]):
            failed('fold',[i,j])
    ok,val = energy(e,move,r,widths)
    if not ok:
        failed('area',-1)
    return dict(ok=not failures,failed=failures,guaranteed=None if val is None else float(val/TICK),
                total=total/TICK,peak=peak/TICK,moved=sum(x!=0 for x in move))
