"""Tangent/endpoint bound for continuous scalar obstructions.

The linear term in a common strength need only be bounded at two
endpoints AFTER summing over triangles. A midpoint chooses a tangent,
never a veto. Irradiance is linear after the directional positive part.
"""
from math import isqrt
from fractions import Fraction as F
import mixed_bounds as mb
import uniform_lamp as ul
from paths import need

S=10**16


def ceil(a,b):
    return -((-a)//b)


def dot(a,b):
    return sum(i*j for i,j in zip(a,b,strict=True))


def amp(n,vec,z,mask=None):
    # A signed dot product against just the active lamps is a lower
    # support even when the mask is partly hidden. Otherwise sum the
    # exact positive parts before enclosing the square root.
    if mask is None:
        a=sum(max(0,dot(n,l))for l in vec)
    else:
        a=dot(n,mask)
    h=isqrt((a*S)**2//(dot(n,n)*z*z))
    return h if a>=0 else -h-1


def norm2(x):
    return dot(x,x)


class Panel:
    def __init__(self,row,scene):
        self.vec=vec=scene['lights']
        edges,self.unit=mb.edges(row,scene['flags'],False)
        z=self.z=sum(l[2]for l in vec)
        need(z>0 and all(p>0 and max(abs(x),abs(y))<=3*p for x,y,p in vec))
        j,y=row[2],row[4]
        tri=[t for t in j.patch.tolist()if any(j.xyz[i,2]!=y[i,2]for i in t)]
        pts=mb.mesh(j.xyz,set(v for f in tri for v in f),self.unit)
        self.cells=[]
        for (i,j0,k),(x,y0,t)in zip(tri,edges,strict=True):
            x0=amp(x,vec,z)
            target=amp(t,vec,z)
            before=(abs(x0-target)+1)**2
            h=tuple(b-a for a,b in zip(x,y0))
            need(h[2]==0 and x[2]>0)
            total=sum(norm2([pts[a][d]-pts[b][d]for d in (0,1)])
                      for a,b in ((i,j0),(j0,k),(k,i)))
            # Norm of any angular direction <= sqrt(19). The full
            # Lipschitz debit for independent height errors <= 1e-9 m.
            rounding=ceil(self.unit*(isqrt(19*3*total*S*S)+1),10**9*x[2])
            # ||(n/||n||)''|| <= 2*||h||^2 / n_z^2.
            # Linear interpolation costs max |f''| * length^2 / 8.
            curvature=ceil(109*S*norm2(h),100*x[2]**2)
            self.cells.append((x,h,target,before,rounding,curvature))
        self.denom=2*self.unit**2*S**2

    def margin(self,lo,hi):
        z=self.z
        vec=self.vec
        mid=(lo+hi)/2
        length=hi-lo
        a=length.numerator**2
        b=length.denominator**2
        out=[0,0]
        def normal(p):
            return tuple(u*p.denominator+v*p.numerator for u,v in zip(x,h))
        for x,h,t,prior,r,q in self.cells:
            err=r+ceil(q*a,b)
            p=normal(mid)
            g=amp(p,vec,z)-t
            mask=None
            if g>=0:
                selected=[v for v in vec if dot(p,v)>0]
                mask=tuple(sum(v[i]for v in selected)for i in range(3))
            for i,u in enumerate([lo,hi]):
                diff=amp(normal(u),vec,z,mask)-t
                d=diff-1-err if g>=0 else diff+1+err
                out[i]+=x[2]*(2*g*d-g*g-prior)
        return min(out)*10**18//self.denom


def certify(row,markers,maxdepth=13):
    start,limit=ul.mass(row)
    checks=[Panel(row,s)for s in markers]
    todo=[(F(start,ul.TICKS),F(1),0)]
    leaves=[]
    while todo:
        a,b,k=todo.pop()
        for i,check in enumerate(checks):
            gap=check.margin(a,b)
            if gap>0:
                leaves.append((a,b,i,gap))
                break
        else:
            if k==maxdepth:
                return dict(status='open',location=float((a+b)/2))
            m=(a+b)/2
            todo.extend(((a,m,k+1),(m,b,k+1)))
    return dict(status='excluded',through=start,uniform_low_pm=limit,min_pm=min(x[3]for x in leaves),
           panels=[[str(a),str(b),i]for a,b,i,gap in reversed(leaves)])


def verify(row,markers,result):
    start,limit=ul.mass(row)
    need(result['through']==start and result['uniform_low_pm']==limit)
    a=F(start,ul.TICKS)
    table={}
    gaps=[]
    for low,high,i in result['panels']:
        b=F(high)
        need(a==F(low)and a<b<=1 and type(i)is int and 0<=i<len(markers))
        if i not in table:
            table[i]=Panel(row,markers[i])
        gaps.append(table[i].margin(a,b))
        a=b
    need(a==1 and min(gaps)==result['min_pm'] and min(gaps)>0)
    return dict(maximum_low_pm=limit,low_end=start,panels=len(gaps),used=len(table),gap_pm=min(gaps))
