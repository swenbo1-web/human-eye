"""An integer-only read-side consumer. No Blender, optimizer or file paths
in its request. Inputs are heights on the declared ring in any common unit.
The answers are conditional on a registered bounded bicubic and a fault
confined to one of the four two-row strips. They never authorize an edit.
"""
from pathlib import Path
from fractions import Fraction as F
import sys,gzip,hashlib,json,math
from functools import lru_cache
from typing import NamedTuple

HERE=Path(__file__).resolve().parent
def grid(n):
    return [(i,j)for j in range(-n,n+1)for i in range(-n,n+1)]


CENTRE=grid(2)
OUTER=[p for p in grid(4)if max(map(abs,p))>=3]
PROBES=set(grid(8))-set(grid(4))
FAULTS=[{p for p in OUTER if (p[0]<=-3,p[1]<=-3,p[0]>=3,p[1]>=3)[i]}for i in range(4)]
LIMIT=F(28835,1092)
PROBE=(-2,-5)
METHODS={'adaptive':1,'unassisted':0,'fixed4':4,'fixed8':8}
PINS={'schedule':'6a7d73717906f1b40345b11e7063bd2a7a829083f6c14424754acef2b1babf3f',
      'bounds':'5f3cbccce333c6247c8a3d9aa8301fc52280ded68bd612e68d6e1caa2aff3c79'}


def require(ok,msg='bad evidence'):
    if not ok:
        raise ValueError(msg)


@lru_cache(None)
def rules(name):
    raw=gzip.decompress((HERE/(name+'.json.gz')).read_bytes())
    require(hashlib.sha256(raw).hexdigest()==PINS[name],'bad proof table')
    return json.loads(raw)


def turn(site,k,flip=1):
    u,v=site
    u*=flip
    for _ in range(k%4):
        u,v=-v,u
    return u,v


def cubic(x):
    refs=(-4,-3,3,4)
    w=[F(math.prod(x-u for u in refs if u!=t),math.prod(t-u for u in refs if u!=t)) for t in refs]
    d=math.lcm(*(u.denominator for u in w))
    v=[int(i*d)for i in w]
    return refs,v,sum(map(abs,v)),d


BASIS={x:cubic(x)for x in range(-2,3)}


class Result(NamedTuple):
    reason:str
    considered:tuple
    extra:tuple
    # Enclosures of the original material samples, not of the polynomial alone.
    ranges:dict

    def midpoint(self,site):
        a,b=self.ranges[site]
        return (a+b)/2

    def width(self):
        return max(b-a for a,b in self.ranges.values())


class Reader:
    def __init__(self,values,eta,ask,policy):
        require(policy in METHODS and type(eta)is int and eta>=0)
        require(len(values)==56 and set(values)==set(OUTER))
        require(all(type(v)is int for v in values.values()))
        self.policy=policy
        self.y=values.copy()
        self.extra=[]
        self.ask=ask
        self.eta=eta
        self.alive=set(range(4))
        self.interval={}
        for axis in (0,1):
            box={}
            for t in CENTRE:
                refs,coeff,factor,scale=BASIS[t[axis]]
                s=sum(k*self.y[(r,t[1])if axis==0 else(t[0],r)]for r,k in zip(refs,coeff))
                box[t]=(F(s-eta*factor,scale),F(s+eta*factor,scale))
            # Missing side along X -> use vertical data, and conversely.
            self.interval[1-axis]=box
            self.interval[3-axis]=box.copy()

    def observe(self,g):
        require(g in PROBES and len(self.extra)<METHODS[self.policy]and g not in self.y)
        self.extra.append(g)
        v=self.ask(g)
        require(type(v)is int,'bad auxiliary measurement')
        self.y[g]=v
        return v

    def trim(self,side,t,value,cost,den):
        low,high=self.interval[side][t]
        edge=self.eta*cost
        a=max(low,F(value-edge,den))
        b=min(high,F(value+edge,den))
        if a>b:
            self.alive.discard(side)
        self.interval[side][t]=a,b

    def hull(self):
        if not self.alive:
            return {}
        return {p:(min(self.interval[i][p][0]for i in self.alive)-self.eta,
                   max(self.interval[i][p][1]for i in self.alive)+self.eta)for p in CENTRE}

    def enough(self):
        upper=2*(1+LIMIT)*self.eta
        return all(b-a<=upper for a,b in self.hull().values())

    def finish(self,reason):
        a=self.hull()
        if not a:
            reason='inconsistent'
        if self.policy=='adaptive':
            require(self.enough(),'broken conditional enclosure')
        return Result(reason,tuple(sorted(self.alive)),tuple(self.extra),a)

    @staticmethod
    def score(signal,terms):
        return (sum(v*signal[i]for i,v in terms),sum(abs(v)for _,v in terms))

    def three(self):
        # For a triple of possible bad sides, the third identity has zero target.
        for r in range(4):
            for flip in (1,-1):
                a,b,c=((r+1-flip)%4,(r+1)%4,(r+1+flip)%4)
                y=[self.y[turn(i,r,flip)]for i in OUTER]
                for row in rules('schedule')['third']:
                    target=turn(row['t'],r,flip)
                    first,second,other=row['slots']
                    v,k=self.score(y,other)
                    if abs(v)>k*self.eta:
                        self.alive.discard(c)
                    for label,sgn,terms in [(a,1,first),(b,-1,second)]:
                        v,k=self.score(y,terms)
                        self.trim(label,target,v*sgn,k,row['scale'])

    def two(self):
        r,= [k for k in self.alive if (k+1)%4 in self.alive]
        a,b=r,(r+1)%4
        y=[self.y[turn(i,r)]for i in OUTER]
        pending=[]
        for row in rules('schedule')['adaptive']:
            t=turn(row['t'],r)
            slots=row['slots']
            arms=row['links']
            for i,pg in enumerate(row['probes'],1):
                x,u=self.score(y,slots[2*i])
                z,v=self.score(y,slots[2*i+1])
                link=arms[i]
                if abs(x+z)<=self.eta*(u+v+2*abs(link)):
                    continue
                # The two predictions for this trusted guard are disjoint.
                meas=self.observe(turn(pg,r)) if link else 0
                if abs(x+link*meas)>self.eta*(u+abs(link)):
                    self.alive.discard(a)
                if abs(z-link*meas)>self.eta*(v+abs(link)):
                    self.alive.discard(b)
                require(len(self.alive)<2)
                return self.finish('separated' if link else 'discarded')
            for side,n,sgn in [(a,0,1),(b,1,-1)]:
                s,c=self.score(y,slots[n])
                if not arms[0]:
                    self.trim(side,t,s*sgn,c,row['scale'])
                else:
                    pending.append((side,t,s*sgn,c,arms[0],row['scale']))
        if self.enough():
            return self.finish('conditioned')
        value=self.observe(turn(PROBE,r))
        for side,t,s,c,g,den in pending:
            self.trim(side,t,s+g*value,c+abs(g),den)
        return self.finish('shared_probe')

    def fixed(self,n):
        doc=rules('bounds')[str(n)]
        extra=[turn(seed,i)for seed in doc['best']for i in range(4)]
        for p in extra:
            self.observe(p)
        pts=[v for v in OUTER if v not in FAULTS[0]|FAULTS[1]]+extra
        for r in range(4):
            values=[self.y[turn(i,r)]for i in pts]
            for row in doc['upper']:
                v,c=self.score(values,row['weights'])
                target=turn(row['t'],r)
                for k in (r,(r+1)%4):
                    self.trim(k,target,v,c,row['scale'])
        out=self.finish('static')
        require(not out.ranges or out.width()<=2*(1+F(*doc['worst']))*self.eta)
        return out

    def run(self):
        if self.policy.startswith('fixed'):
            return self.fixed(METHODS[self.policy])
        if self.policy=='unassisted' or self.enough():
            return self.finish('axes')
        self.three()
        if self.enough():
            return self.finish('identities')
        require(len(self.alive)==2,'unexpected unresolved alternatives')
        return self.two()


def recover(values,eta,ask,policy='adaptive'):
    return Reader(values,eta,ask,policy).run()
