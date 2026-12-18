"""Second implementation, standalone. Uses the clamped 13-point stencil,
intervals on the two normalization factors, and exact symmetric elimination.
No optimizer or search code is imported."""
from fractions import Fraction as F
import math, json, hashlib
from pathlib import Path
import numpy as np

UNIT = 262144
I = [i for i in range(81) if 2<=i%9<=6 and 2<=i//9<=6]
N = len(I)
J = {i:k for k,i in enumerate(I)}
ST = {0:20,1:-8,-1:-8,9:-8,-9:-8,2:1,-2:1,18:1,-18:1,10:2,-10:2,8:2,-8:2}
K = np.array([[ST.get(k-i,0) for k in range(81)] for i in I],dtype=object)
H = K[:,I]


def must(ok,what='independent check'):
    if not ok:
        raise ArithmeticError(what)


def definite(table):
    """Fraction-free check of all leading minors of a symmetric integral matrix."""
    h = np.array(table,dtype=object)
    must((h==h.T).all())
    prev = 1
    for n in range(len(h),0,-1):
        pivot = h[0,0]
        if type(pivot) is not int or pivot<=0:
            return False
        rem = h[1:,1:]*pivot-np.outer(h[0,1:],h[0,1:])
        if n>1:
            h = rem//prev
        prev = pivot
    return True


def covariance():
    vals = H.copy()
    out = np.eye(N,dtype=object)
    prev = 1
    for i in range(N):
        cur = vals[i,i]
        must(cur>0,'Hessian not positive')
        take = np.arange(N)!=i
        out[take] = (cur*out[take]-np.outer(vals[take,i],out[i]))//prev
        vals[take] = (cur*vals[take]-np.outer(vals[take,i],vals[i]))//prev
        prev = cur
    must((out@H==np.eye(N,dtype=object)*prev).all(),'inverse')
    common = math.gcd(*out.flat)
    return out//common,prev//common


R,D = covariance()
# Backward and forward horizontal and vertical edges on each oriented half-cell.
cells = []
edges = {}
pairs = []
gram = np.zeros((N,N),dtype=object)
for y in range(8):
    for x in range(8):
        a = 9*y+x
        for i,j,k in [(a,a+1,a+10),(a,a+9,a+10)]:
            tri = (i,j,k)
            u = np.zeros((2,81),dtype=object)
            u[0 if j-i==1 else 1,[i,j]] = [1,-1]
            u[0 if k-j==1 else 1,[j,k]] = [1,-1]
            for edge in [(i,j),(i,k),(j,k)]:
                if edge in edges:
                    pairs.append((edges[edge],len(cells)))
                edges[edge] = len(cells)
            for s in tri:
                for t in tri:
                    if s in J and t in J:
                        gram[J[s],J[t]] += 1+int(s==t)
            IDS = [J[q] for q in tri if q in J]
            cells.append((tri,u,u[:,I],IDS))
AREADEN = 864
LAMBDA = F(4392816,100000000)
must(definite(LAMBDA.numerator*AREADEN*H - LAMBDA.denominator*gram))
ACTIVE = [i for i,t in enumerate(cells) if t[3]]
TERR = F(21*UNIT,1000)


def data(f,digest=None):
    buf = Path(f).read_bytes()
    must(not digest or hashlib.sha256(buf).hexdigest()==digest,'digest')
    return json.loads(buf)


def write(f,doc):
    buf = (json.dumps(doc,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode()
    with Path(f).open('xb') as stream:
        stream.write(buf)
    return hashlib.sha256(buf).hexdigest()


def excess(z):
    v = K@np.array(z,dtype=object)
    return F(int(v@R@v),D)


def ceilroot(x):
    i = math.isqrt(x.numerator//x.denominator)
    return i+int(x>i*i)


def upper(x):
    return F(ceilroot(x*(1<<108)),1<<54)


def component(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def lengths(v):
    return component(v,v)


def normal(z,f,h):
    (i,j,k),_,_,_ = cells[f]
    a,b = z[i]-z[j],z[j]-z[k]
    return (a,b,h*UNIT) if j==i+1 else (b,a,h*UNIT)


def order(a,b):
    return (a>b)-(a<b)


def compare(a,aa,b,bb):
    """Compare a/sqrt(aa) with b/sqrt(bb)."""
    if a<0<=b:
        return -1
    if b<0<=a:
        return 1
    return order(a*a*bb,b*b*aa)*(1 if a>=0 else -1)


def folded(a,b,x,y):
    ab,xy = component(a,b),component(x,y)
    aa,xx = lengths(a)*lengths(b),lengths(x)*lengths(y)
    if compare(xy,xx,ab,aa)>=0:
        return True
    unit = 10**30
    lo = ab*xy*unit+math.isqrt((aa-ab*ab)*(xx-xy*xy)*unit**2)
    hi = math.isqrt(aa*xx*unit**2)+1
    return lo*10**15 >= 990268068741571*hi


def invlength(a):
    x = math.isqrt((1<<280)//lengths(a))
    return (x,x+1)


def strict_orientation(a,b,f,target,rad,box):
    """The four endpoint combinations enclose the true linear comparison."""
    if a==b:
        return True
    _,_,G,ids = cells[f]
    gx,gy = G@target
    u = [a[0]*D+gx,a[1]*D+gy,a[2]*D]
    local = R[np.ix_(ids,ids)]
    for v in invlength(a):
        for w in invlength(b):
            vec = [right*w-left*v for left,right in zip(a,b)]
            nom = component(vec,u)
            if nom<0:
                return False
            dual = np.array([G[0,i]*vec[0]+G[1,i]*vec[1] for i in ids],dtype=object)
            if box is None:
                if nom*nom < rad**2*D*(dual@local@dual):
                    return False
            elif nom < D*sum(abs(z)*box[i] for i,z in zip(ids,dual)):
                return False
    return True


def radius_deficit(delta,rad,s,box):
    # Uniformly bound old RMS and minimum difference of squared RMS.
    e,st = delta,np.array(s,dtype=object)
    x,y = gram@e,gram@st
    if box is None:
        mx = upper(F(x@R@x*rad**2,D))
        my = upper(F(y@R@y*rad**2,D))
        tail = rad**2*LAMBDA
    else:
        mx,my = abs(x)@box,abs(y)@box
        tail = F(box@gram@box,AREADEN)
    ab = F(e@x,AREADEN*D**2) + F(2*mx,D*AREADEN)+tail
    diff = F(2*st@x-2*D*my-D*(st@y),D*AREADEN)
    must(ab>=diff)
    if diff<=0:
        return None
    return diff/(upper(ab)+upper(ab-diff))


def quadratic(delta,rad,s,record):
    """Rebuild the scalar polynomial in *integer-scaled error coordinates*."""
    n,q = record['goal']
    mu,md = record['multiplier']
    must(all(type(i) is int for i in [n,q,mu,md]) and md>0 and q>0 and mu>=0 and 1000*n>=21*q)
    z = np.array(s,dtype=object)*D
    v = gram@z
    w = 2*q*q*v
    length = UNIT*D
    t2 = n*n*AREADEN*length**2
    c = q*q*(2*v@delta-v@z)+t2
    must(c>2*t2 and (c-2*t2)**2>rad*rad*D*(w@R@w),'sign')
    y = 4*t2*q*q
    k = mu*q**4*length**2*AREADEN**2
    wide = np.empty((N+1,N+1),dtype=object)
    wide[0,0] = md*(c*c-y*(delta@gram@delta))-k*rad**2*D**2
    wide[0,1:] = wide[1:,0] = md*(c*w-y*(gram@delta))
    wide[1:,1:] = md*(np.outer(w,w)-y*gram)+k*H
    must(definite(wide),'gain polynomial')
    return F(n*UNIT,q)


def forced(delta,rad,box):
    """A graph on vertices joined by exact local no-change witnesses."""
    spans = [None]*N
    for i in range(N):
        spread = (box[i]*D if box is not None else ceilroot(F(rad**2*D*R[i,i])))
        spans[i] = (delta[i]-spread,delta[i]+spread)
    fixed = [0]
    graph = [set()for _ in range(81)]
    for i in range(81):
        if i not in J or spans[J[i]][0]<=0<=spans[J[i]][1]:
            graph[i].add(0)
            graph[0].add(i)
    count = 0
    for f in ACTIVE:
        tri,_,op,idx = cells[f]
        if box is not None:
            windows = [spans[J[i]] if i in J else (0,0) for i in tri]
            yes = max(w[0] for w in windows)<=min(w[1] for w in windows)
        else:
            # Minimum energy of an interpolant taking exactly the current face normal.
            a,b = op@delta
            u,v,_,t = (op@R@op.T).flat
            if u*t>v*v:
                yes = a*a*t+b*b*u-2*a*b*v<=D*rad*rad*(u*t-v*v)
            else:
                must(a*t==b*v and a*v==b*u)
                yes = a*a+b*b<=D*rad*rad*(u+t)
        if yes:
            for v in tri:
                graph[v].update(tri)
            count += 1
    unseen,caps = set(range(81)),[0]*N
    while unseen:
        bag = {min(unseen)}
        while True:
            added = set.union(*[graph[i]for i in bag])-bag
            if not added:
                break
            bag.update(added)
        unseen -= bag
        if 0 in bag:
            continue
        dirs = set()
        cap = 3*UNIT//5
        for i in bag:
            lo,hi = spans[J[i]]
            dirs.add(lo>0)
            cap = min(cap,max(lo,-hi)//D)
        if len(dirs)==1:
            for i in bag:
                caps[J[i]]=cap
    bound = F(int(caps@gram@caps),AREADEN)
    return count,sum(i>0 for i in caps),bound


def truth_metrics(z,end,target,h):
    a = np.array([z[i]-target[i] for i in I],dtype=object)
    b = np.array([end[i]-target[i] for i in I],dtype=object)
    d = a-b
    crossed = [i for i in range(N) if d[i] and a[i]*d[i]<d[i]**2]
    old,new = F(a@gram@a,AREADEN),F(b@gram@b,AREADEN)
    success = (old-new>TERR*TERR and (old-new-TERR*TERR)**2>4*new*TERR*TERR)
    worse,changed = [],0
    delta = 0.
    for f in ACTIVE:
        u,v = normal(z,f,h),normal(end,f,h)
        if u==v:
            continue
        changed += 1
        w = normal(target,f,h)
        if compare(component(u,w),lengths(u),component(v,w),lengths(v))>0:
            worse.append(f)
            def ang(n):
                return math.degrees(math.atan2(math.sqrt(lengths(n)*lengths(w)-component(n,w)**2),
                                               component(n,w)))
            delta = max(delta,ang(v)-ang(u))
    return dict(qualified=bool(success and not crossed and not worse),
                area=bool(success),normal=worse,overstep=crossed,
                held_contaminated=sum(a[i]==0 and d[i]!=0 for i in range(N)),
                gain=(math.sqrt(old)-math.sqrt(new))/UNIT,
                max_excess=max([abs(b[i])/UNIT for i in crossed]+[0.]),
                max_angle_error_increase=delta,changed_normals=changed)


def validate(job,result,truth=None):
    z,rad,h = job['z'],job['radius'],job['pitch']
    must(len(z)==81 and all(type(i) is int and abs(i)<1<<24 for i in z))
    must(type(rad) is int and rad>=0 and type(h) is int and h>0)
    mode = result['model']
    must(mode in ('joint','box','mean'))
    if mode=='mean':
        rad=0
    delta = -R@(K@np.array(z,dtype=object))
    box = None if mode!='box' else np.array([ceilroot(F(rad*rad*i,D))for i in R.diagonal()],dtype=object)
    nf,sites,ub = forced(delta,rad,box)
    must(sites==result['sites'] and nf==result['forced_faces'])
    must(abs(math.sqrt(ub)/UNIT-result['upper'])<1.e-11)
    tag = result['result']
    must(tag in ('construct','excluded','unknown') and (ub<=TERR*TERR)==(tag=='excluded'))
    if tag!='construct':
        must('move' not in result)
        return None
    xs,proof = result['move'],result['certificate']
    must(proof['ok'] and len(xs)==N and all(type(i) is int for i in xs))
    must(5*max(map(abs,xs))<=3*UNIT and sum(map(abs,xs))<=16*UNIT)
    must(sum(x!=0 for x in xs)==proof['moved'] and max(map(abs,xs))/UNIT==proof['peak']
         and sum(map(abs,xs))/UNIT==proof['total'])
    end = list(z)
    for i,move in enumerate(xs):
        end[I[i]] += move
        if move:
            gap = abs(delta[i])-abs(move)*D
            must(move*delta[i]>0 and gap>=0)
            must(gap>=D*box[i] if box is not None else gap**2>=rad**2*D*R[i,i])
    must(max(map(abs,end))<1<<24)
    u = [normal(z,f,h) for f in range(128)]
    v = [normal(end,f,h) for f in range(128)]
    must(all(folded(u[i],u[j],v[i],v[j]) for i,j in pairs),'fold')
    must(all(strict_orientation(u[f],v[f],f,delta,rad,box)for f in ACTIVE),'normal')
    if 'quadratic' in proof:
        must(mode=='joint')
        floor = quadratic(delta,rad,xs,proof['quadratic'])
        must(floor>=TERR)
    else:
        floor = radius_deficit(delta,rad,xs,box)
        must(floor is not None and floor>TERR)
    must(float(floor)/UNIT+1e-7>=proof['guaranteed'],'claimed lower bound')
    if truth is None:
        return True
    must(all(z[i]==truth[i] for i in range(81) if i not in J))
    score = truth_metrics(z,end,truth,h)
    if excess(truth)<=rad*rad:
        must(score['qualified'] and score['gain']+1e-10>=proof['guaranteed'],'in-domain violation')
    return score
