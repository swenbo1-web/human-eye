"""Price verification with a legal, placement-dependent adverse reference.

q is binary. Every face uses its own true area for each realization. Only
the numeric search relaxes those constraints. All classification arithmetic
in this file is rational or integer, including the chord endpoints.
"""
from pathlib import Path
from fractions import Fraction as F
import math,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import observed_price as op
import price_bound as pb
import surface_error as se
from trajectory import dot,chord_vectors
from coherence import TAU

GRID=10**9
ROOT=1<<16
HEIGHT=10**8


def ms(d):
    return sum(d)**2+dot(d,d)


def question(q):
    return tuple(int(b)for b in q)


class Arc:
    """Plan-independent enclosure of sqrt(A/S) in scene millimetres."""
    def __init__(self,domain,side,signs):
        need(side in (0,1)and len(signs)==len(domain.base))
        need(all(type(v)is int and abs(v)==1 for v in signs))
        self.id=side
        self.signs=signs
        self.tris={}
        m=domain
        j=m.jobs[side]
        U=m.unit//1000
        need(1000*U==m.unit and U%500==0)
        self.U=U
        h={i:v*(U//500)for i,v in zip(sorted(m.base),signs)}
        current=m.base
        d={i:j.sign*(m.nominal[side][i]-p[2])for i,p in current.items()}
        upper=lower=large=small=0
        for f,(tri,_,_)in m.rows.items():
            row=[]
            for bits in pb.BITS:
                height=[d[i]+h[i]*(4-3*b)for i,b in zip(tri,bits)]
                z={i:(*current[i][:2],current[i][2]+j.sign*delta)for i,delta in zip(tri,height)}
                norm=chord_vectors(z,tri)
                area=math.isqrt(dot(norm,norm)*ROOT**2)
                need(norm[2]>0 and area>0)
                energy=ms(height)
                row.append((height,area,energy))
            self.tris[f]=(tri,row)
            upper+=max((a+1)*e for v,a,e in row)
            lower+=min(a*e for v,a,e in row)
            large+=max(a for v,a,e in row)+1
            small+=min(a for v,a,e in row)
        self.lo=l=F(math.isqrt(lower*GRID**2//(large*12*U**2)),GRID)
        self.hi=u=F(1+math.isqrt(upper*GRID**2//(small*12*U**2)),GRID)
        need(0<l<u)
        self.a=2*TAU/(l+u)
        self.b=TAU**2-self.a*l*u

    def support(self,probe):
        """Upper bound of the necessary score. Deltas are always nonnegative."""
        need(all(type(x)is int for x in probe.values()))
        U=self.U
        # Use a single denominator for all four coefficients in the local cell.
        v=math.lcm(U,HEIGHT)
        z=v//U
        y=v//HEIGHT
        scale=math.lcm(self.a.denominator,self.b.denominator)
        ga=int(scale*self.a)*z*z
        gb=int(scale*self.b)*12*v**2
        denominator=12*v**2*scale*2*ROOT*U**2
        table={}
        for f,(tri,data)in self.tris.items():
            sample=[probe.get(i,0)*y for i in tri]
            peak=gb+scale*ms(sample)
            row=[]
            for d,area,incident in data:
                residual=[q*z-t for q,t in zip(d,sample)]
                total=sum(residual)
                values=[peak-ga*incident]+[2*scale*v*(h+total)for h in residual]
                row.append([w*(area+int(w>0))for w in values])
            table[f]=row
        return denominator,table


class Prices(op.Costs):
    def __init__(self,jobs):
        super().__init__(jobs,F(1,500))
        self.domain=se.Tube(jobs,F(1,500),'independent')
        self.all={f:list(tri)for f,(tri,_,_)in self.domain.rows.items()}
        self.sites=sorted(self.domain.base)
        need(set(self.sites)>=set(self.ids))

    def proof(self,record):
        constant,global_x=pb.motion_price(self.jobs,self.xyz,self.free,record['energy'])
        cost={i:F(1)for i in self.sites}
        seen=set()
        local=[]
        family=[Arc(self.domain,row['side'],row['signs'])for row in record['fields']]
        driven=[]
        for term in record['arcs']:
            ix=term['index']
            need(type(ix)is int and 0<=ix<len(family) and term['weight']>=0)
            p={int(i):v for i,v in term['probe'].items()}
            need(set(p)<=set(self.free))
            den,table=family[ix].support(p)
            driven.append((F(term['weight'])/den,table))
        for row in record['faces']:
            f=row['face']
            need(f in self.all and f not in seen)
            seen.add(f)
            tri=self.all[f]
            a,q=list(map(F,row['x'])),list(map(F,row['q']))
            need(len(a)==len(q)==3)
            for i,x,r in zip(tri,a,q):
                cost[i]-=r
                if i in self.cap:
                    global_x[i]-=x
                else:
                    need(not x)
            slopes=[{i:x for i,x in zip(tri,a)if i in self.cap}for bits in pb.BITS]
            intercept=[dot(q,bits)for bits in pb.BITS]
            for code,side,signs,w,weight in row['planes']:
                need(f in self.tris and type(code)is int and 0<=code<8 and weight>=0)
                normal,bound=self.support(f,pb.BITS[code],side,signs,w)
                intercept[code]-=F(weight)*bound
                for i in slopes[code]:
                    slopes[code][i]+=F(weight)*normal[i]
            values=[]
            for h,bits in enumerate(pb.BITS):
                c=intercept[h]
                y=slopes[h]
                for w,mat in driven:
                    z=mat[f][h]
                    c-=w*z[0]
                    for i,t in zip(tri,z[1:]):
                        if i in y:
                            y[i]-=w*t
                if (f,h)in self.equal:
                    c+=min(0,sum(y.values()))*self.equal[f,h]
                else:
                    c+=sum(min(0,y[i])*self.cap[i][b]for i,b in zip(tri,bits) if i in y)
                values.append(c)
            local.append((tri,values))
        need(seen==set(self.all))
        for i in self.sites:
            x=min(0,global_x.get(i,0))
            local.append(([i],[x*c+cost[i]*b for b,c in enumerate(self.cap.get(i,(0,0)))]))
        factors=[]
        for t,vals in local:
            k=min(vals)
            constant+=k
            terms=[math.floor((v-k)*op.UNIT)for v in vals]
            if max(terms):
                factors.append((t,terms))
        return dict(variables=self.sites,constant=math.floor(constant*op.UNIT),factors=factors)

    def verify(self,record):
        model=self.proof(record)
        return dict(minimum=max(0,-(-model['constant']//op.UNIT)),integer=model['constant'],
                    arcs=len(record['arcs']),fields=len(record['fields']),sites=len(model['variables']))
