"""For fixed current and proposed shading, retain the shared target slope.

If current & proposed normals are lit throughout the cone, the irradiance
difference d is known from the mean. The only correction to the linear
gain is -2*d times the mean of [-T.p]+. Convexity bounds this term by
corner amplitudes. Keep each per-height coefficient until after adding
the signed part from all the other triangles. Everything is scaled by
integers, including the extrema over the mean rectangle.
"""
from itertools import product
from lamp_proof import dot,vdiff,fixed,lift,box,up,matrix


def chart(f,w):
    for p in box(w):
        s=sum(abs(x)for x in p)
        if min(dot(n,p)for n in (f.n,f.w))<s:
            return None
    terms=[]
    for p in box(w):
        if dot(f.raw,p)>=sum(abs(dot(r,p))for r in f.noise):
            continue
        a=dot(f.z,p)-dot(f.rm,fixed(p))
        g=tuple(dot(y,p)for y in f.h)
        terms.append((p,a,g))
    return terms


def extra(groups,pts,w):
    terms=[]
    for f,receivers in groups:
        h=vdiff(f.n,f.w)
        d=max(dot(h,p)+2*s for p,_,s in pts)
        if d<=0:
            continue
        for (x,y,_),a,g in receivers:
            # Max mass assigned to this corner cannot exceed the marginal
            # mass on either its horizontal or vertical side.
            r=min(max(w*p[2]+(1 if t>0 else -1)*p[j]for p,_,_ in pts)
                 for j,t in enumerate((x,y)))
            price=up(4*f.a*d*r,2*w)
            if price:
                terms.append((f.verts,price*a,[price*c for c in g]))
    return terms


def tree(terms):
    # Each term is min(0, a + g.s). Expand only the uncertain signs.
    initial=0
    base={}
    either=[]
    for ids,a,v in terms:
        extent=sum(abs(x)for x in v)
        if a>=extent:
            continue
        if a+extent<=0:
            initial+=a
            for i,y in zip(ids,v):
                base[i]=base.get(i,0)+y
        else:
            either.append((ids,a,v))
    for mask in product((0,1),repeat=len(either)):
        z=initial
        g=base.copy()
        for t,(ids,a,v)in zip(mask,either):
            if t:
                z+=a
                for i,y in zip(ids,v):
                    g[i]=g.get(i,0)+y
        yield z,g


def lower(base,pts,terms,constant,sharp=None):
    from lamp_proof import CORNERS
    options=list(tree(terms))
    best=None
    for i,j in CORNERS:
        u,x,_=pts[i]
        v,y,_=pts[j]
        e=matrix(base.err,x,y)
        if sharp is not None:
            e=min(e,upper_error(i,j,pts,sharp))
        value=constant+matrix(base.val,u,v)-e
        allv={k:matrix(q,u,v)for k,q in base.cost.items()}
        for a,g in options:
            test=value+a-sum(abs(t+g.get(v,0))for v,t in allv.items())
            if test<=0:
                return test
            best=test if best is None else min(best,test)
    return best


def sharp_errors(faces,pts):
    # Second expansion around the very same signed slopes. Bound the
    # actual normalization error after projection, not separately per axis.
    from lamp_proof import D,add
    table=[]
    for f in faces:
        if f.curves is None:
            return None
        alpha,beta=f.curves
        row=[]
        for p,a,L in pts:
            d=dot(vdiff(f.n,f.w),p)
            z=dot(f.z,p)
            m=dot(add(f.n,f.w),p)-2*z
            g=sum(abs(dot(r,p))for r in f.h)
            # Rounding both current and key contributes 2L. The target
            # contributes 2 * (nominal and three derivative roundings).
            e=10*L+2*up(beta*(g+3*L))
            lo=e+2*up(alpha*max(0,L-z))
            hi=e+2*up(alpha*max(0,L+z))
            # m_true in m + linear + [-lo,hi]
            row.append((d,abs(m)+2*g+max(lo,hi),lo,hi))
        table.append((f.a,row))
    return table


def upper_error(i,j,pts,errors):
    e=0
    l=2*pts[i][2]
    r=2*pts[j][2]
    for area,row in errors:
        a,b,c,d=row[i]
        f,g,h,k=row[j]
        e+=area*(l*g+r*b+max(a*h,-a*k)+max(f*c,-f*d))
    return e
