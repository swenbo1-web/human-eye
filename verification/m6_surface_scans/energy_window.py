"""Simultaneous support for improvements in the area RMS.

Let u be a constant residual field, e = d-a, y a prospective movement, a a
previously held movement, and b > 0 a scalar. In the actual triangular mass,
 ||e||-||d-y|| <= (<u,y-a> + ||e-bu||²/(2b)) / ||u||.
This follows by Cauchy and Young, even if the area also depends on d.
The linear part has *no unknown d other than the mass*. Only positive gains
are screened. All quantities below use integer or rational enclosures.
"""
from fractions import Fraction as F
from itertools import product
from math import isqrt,lcm
from paths import need
import anticipation as az
from trajectory import dot,chord_vectors

SIZE=10**10


def bounds(m,mode):
    """Center completions certify a planning limit. Physical uses the whole prior."""
    need(mode in ('nominal','centers','physical','favorable','adverse'))
    low={}
    high={}
    for i in m.base:
        d=m.jobs[0].sign*(m.nominal[0][i]-m.base[i][2])
        if mode=='physical':
            low[i],high[i]=d-m.pulses[i],d+m.pulses[i]
        elif i in m.pending:
            codes=az.pc.ps.alphabet(m.jobs[0],i)
            q=F(m.unit,az.pc.ps.period)
            need(q.denominator==1)
            endpoints=[m.jobs[0].sign*(int(q)*v-m.base[i][2])for v in (codes[0],codes[-1])]
            low[i],high[i]=min(endpoints),max(endpoints)
            if mode in ('adverse','favorable'):
                step=F(m.unit)*az.R/1000
                need(step.denominator==1)
                delta=int(step)*(-1 if mode=='adverse'else 1)
                low[i]+=delta
                high[i]+=delta
        elif mode in ('adverse','favorable'):
            s=(-1 if mode=='adverse'else 1)
            low[i]=high[i]=d+s*m.pulses[i]
        else:
            low[i]=high[i]=d
    return low,high


def case(m,tri,low,high):
    goal=m.jobs[0]
    sign=goal.sign
    points={i:(*m.base[i][:2],m.nominal[0][i])for i in tri}
    mid=chord_vectors(points,tri)
    ceiling=isqrt(dot(mid,mid)*az.ROOT**2)+1
    cap=0
    proj=None
    vals=[]
    for zs in product(*[(low[i],high[i])if low[i]!=high[i]else (low[i],)for i in tri]):
        q={i:(*m.base[i][:2],m.base[i][2]+sign*x)for i,x in zip(tri,zs)}
        w=chord_vectors(q,tri)
        cap=max(cap,dot(w,w))
        term=dot(w,mid)
        proj=term if proj is None else min(proj,term)
        vals.append(zs)
    lo=max(mid[2]*az.ROOT,proj*az.ROOT**2//ceiling)
    hi=isqrt(cap*az.ROOT**2)+1
    need(0<lo<=hi)
    return tri,lo,hi,vals


def quadratic(a,b):
    return sum(a)*sum(b)+dot(a,b)


class Energy:
    def __init__(self,m,mode='centers',a=None):
        self.m=m
        lo,hi=bounds(m,mode)
        self.rows=[case(m,tri,lo,hi)for tri,n,_ in m.original_rows.values()]
        self.A=sum(r[1]for r in self.rows)
        self.d={i:m.jobs[0].sign*(v-m.base[i][2])for i,v in m.nominal[0].items()}
        self.old=a if a is not None else {}
        self.den=lcm(*(v.denominator for v in self.old.values()))
        need(set(self.old)<=set(m.base))

    def choose(self,p):
        """Positive rational approximation to ||d0-a||/||d0-p||. No tightness assumed."""
        n=r=0
        for tri,lo,hi,_ in self.rows:
            u=[self.d[i]-p.get(i,0)for i in tri]
            t=[self.d[i]*self.den-int(self.den*self.old.get(i,0))for i in tri]
            n+=(lo+hi)*quadratic(t,t)
            r+=(lo+hi)*quadratic(u,u)*self.den**2
        need(n>0 and r>0)
        return max(1,isqrt((n*SIZE**2)//r))

    def cut(self,ids,p):
        need(p.keys()<=set(ids)and all(type(v)is int for v in p.values()))
        beta=self.choose(p)
        B=self.den
        power=offset=0
        weights={i:0 for i in ids}
        for tri,lo,hi,vals in self.rows:
            u=[self.d[i]-p.get(i,0)for i in tri]
            a=[int(self.old.get(i,0)*B)for i in tri]
            power+=lo*quadratic(u,u)
            for i,x in zip(tri,u):
                if i in weights:
                    v=sum(u)+x
                    weights[i]+=(hi if v>=0 else lo)*v
            res=[a[k]*SIZE+beta*u[k]*B for k in range(3)]
            err=0
            for values in vals:
                w=[z*B*SIZE-y for z,y in zip(values,res)]
                err=max(err,quadratic(w,w))
            bias=err-2*B*beta*SIZE*quadratic(u,a)
            offset+=(hi if bias>=0 else lo)*bias
        den=isqrt(12*self.A*power)
        need(den>0)
        return F(1000*offset,den*self.m.unit*2*beta*SIZE*B*B),{i:F(v,den)for i,v in weights.items()}
