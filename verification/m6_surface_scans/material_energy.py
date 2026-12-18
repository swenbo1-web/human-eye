"""Sufficient whole-support RMS gain under coupled stored-height uncertainty.

The area of each reference triangle also varies with the unknown heights.
All integer coordinates here are measured in 1/rc.S metres. A support
vector on an inserted triangle is pulled back to its parent vertices
before taking absolute values. The extra rounding variable is local to
the inserted point, shared by all its incident faces.
"""
from collections import Counter
from math import isqrt
from trajectory import chord_vectors,dot
from paths import need
import refine_cones as rc
S=rc.S
TAU=S*21//10**6
BETA=S*89//10**6
WIDTH=128


def ceil(a,b):
    need(a>=0 and b>0)
    return (a+b-1)//b


def mass(x):
    return sum(t*t for t in x)+sum(x)**2


class Budget:
    def __init__(self,B,domain):
        self.start=a=[tuple(map(rc.component,v))for v in B.base]
        self.stop=z=[tuple(map(rc.component,v))for v in B.y]
        self.origin=B.j.n
        self.radius=domain.radius[:B.j.n]
        self.points=[]
        self.pad=[]
        self.centers=[]
        self.slope=[]
        self.weight=[]
        for i,col in enumerate(B.P.tolist()):
            need(len(col)==WIDTH)
            mid=sum(domain.mean[p]for p in col)
            r=sum(domain.radius[p]for p in col)
            need(mid%WIDTH==r%WIDTH==0)
            mid//=WIDTH
            r//=WIDTH
            loose=rc.half_step(abs(mid)+r)if i>=B.j.n else 0
            self.slope.append(Counter(col))
            self.weight.append(loose+r)
            self.pad.append(loose)
            self.points.append((*a[i][:2],mid))
            self.centers.append(mid)
        need(all(x[:2]==y[:2]for x,y in zip(a,z)))

    def support(self,row):
        # sum_j c_j e_j for e=P*r+pad. Correlations retained until here.
        merged=Counter()
        aux=0
        for i,coef in row.items():
            aux+=abs(coef)*self.pad[i]
            for src,q in self.slope[i].items():
                merged[src]+=q*coef
        return aux+ceil(sum(abs(v)*self.radius[p]for p,v in merged.items()),WIDTH)

    def test(self,T,delta=TAU,y=BETA):
        vector=Counter()
        constant=0
        scale=0
        trivial=0
        for t in T.tolist():
            n=chord_vectors(self.points,t)
            need(n[2]>0)
            g=dot(n,n)
            length=isqrt(g)
            d=[self.centers[i]-self.start[i][2]for i in t]
            u=[self.centers[i]-self.stop[i][2]for i in t]
            base=y*mass(d)-(y+delta)*mass(u)-12*delta*y*(y+delta)
            h=[2*(y*(a+sum(d))-(y+delta)*(b+sum(u)))for a,b in zip(d,u)]
            radius=[self.weight[i]for i in t]
            G=rc.gradients(*(self.points[i]for i in t))
            proj=[dot(n,w)for w in G]
            # A=A0+b·e/A0+rho, 0<=rho<=|Ge|²/(2*A0).
            # H=H0+h·e-delta*mass(e). A0 is the norm of n.
            J=ceil(self.support(dict(zip(t,proj))),length)
            R=ceil(sum(self.support(dict(zip(t,dim)))**2 for dim in zip(*G)),2*length)
            H=self.support(dict(zip(t,h)))
            K=delta*mass(radius)
            C=length*base+min(base,0)-(length+1+J)*K-J*H+min(0,base-H-K)*R
            # Exact linear term A0*(h+H0*b/g). Floor the expression
            # with length in place of A0. Pay one integer rounding unit,
            # plus a bound on (A0-length)*|h+H0*b/g|.
            coeff={}
            for i,a,v in zip(t,h,proj):
                value=a*g+base*v
                coeff[i]=(length*value)//g
                C-=(1+ceil(abs(value),g))*self.weight[i]
                vector[i]+=coeff[i]
            constant+=C
            trivial+=C-self.support(coeff)
            scale+=length+1+J+R
        reserve=constant-self.support(vector)
        need(reserve>=trivial)
        # Integer lower bound in units 10^-15 square scene mm when positive.
        # The unscaled numerator and upper denominator are the proof.
        return dict(joint=reserve,separate=trivial,denominator=scale*(12*y)*S*S,
                    threshold_fm=delta*10**15//S)


def report(B,domain,T):
    grid=Budget(B,domain)
    a=grid.test(T)
    need(a['joint']>0 and a['threshold_fm']==21*10**9)
    return a
