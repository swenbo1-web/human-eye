"""A placement-specific area envelope, including completely fixed faces."""
from pathlib import Path
from fractions import Fraction as F
import math,sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import observed_fit as fit
import price_bound as pb
import value_price as vp
import finite_cells as fc
import agreement as ag


def proposals(jobs,y,record):
    """A single signed realization per target. Fix *before* re-ranking."""
    return [fc.Residual(jobs,y,s,()).minimize(record['pins'])for s in range(2)]


class Coupled(fit.Pick):
    def __init__(self,jobs,words,seed):
        super().__init__(jobs,F(1,500))
        self.pricer=vp.Prices(jobs)
        self.charge=[]
        self.fields=[vp.Arc(self.pricer.domain,s,w)for s,w in enumerate(words)]
        missing=[i for i in self.pricer.sites if i not in self.q]
        start=self.lp.getNumCol()
        outside=[f for f in self.pricer.all if f not in self.pricer.tris]
        self.extra=[]
        self.all_local=dict(zip(self.faces,self.local))
        size=len(missing)+8*len(outside)
        obj=np.r_[np.ones(len(missing)),np.zeros(8*len(outside))]
        top=np.r_[np.ones(len(missing)),np.full(8*len(outside),np.inf)]
        need(self.lp.addCols(size,obj,np.zeros(size),top,0,[],[],[])==self.ok)
        for i in missing:
            self.nodes.append(i)
            self.q[i]=start
            start+=1
        for f in outside:
            loc=[(start+h,{})for h in range(8)]
            self.all_local[f]=loc
            self.add([(w,1.)for w,g in loc],1.,True)
            transfer=[]
            for k,i in enumerate(self.pricer.all[f]):
                transfer.append(self.add([(self.q[i],-1.)]+
                   [(w,bits[k])for bits,(w,g) in zip(pb.BITS,loc)],0.,True))
            self.extra.append((f,transfer))
            start+=8
        need(start==self.lp.getNumCol())
        self.pressure(seed)
        self.cache=[None for i in self.fields]

    def solve(self):
        result=super().solve()
        self.Q=self.values[[self.q[i]for i in self.nodes]]
        return result

    def prices(self):
        out=super().prices()
        dual=self.sol.row_dual
        for f,indices in self.extra:
            out['faces'].append(dict(face=f,x=[0,0,0],q=[-float(dual[i])for i in indices],planes=[]))
        out['fields']=[dict(side=q.id,signs=q.signs)for q in self.fields]
        out['arcs']=[dict(index=q,probe=point,weight=-float(dual[i]))
            for q,i,point in self.charge if dual[i]<-1.e-10]
        return out

    def pressure(self,x,separate=False):
        p={int(i):round(float(q)*vp.HEIGHT) for i,q in zip(self.free,x)}
        need(all(p[i]>=-100 for i in p))
        minimum=np.inf
        for index,field in enumerate(self.fields):
            den,table=field.support(p)
            row=[]
            for f,vals in table.items():
                tri=self.pricer.all[f]
                for t,(z,w)in zip(vals,self.all_local[f]):
                    row.append((z,-t[0]/den))
                    row.extend((w[i],-h/den)for i,h in zip(tri,t[1:])if i in w)
            if separate:
                value=-math.fsum(self.values[i]*v for i,v in row)
                minimum=min(minimum,value)
                if value>=-1.e-6 or self.cache[index]==p:
                    continue
                self.cache[index]=p
            i=self.add(row+[(self.slack,-1.)],0.)
            self.charge.append((index,i,{str(k):v for k,v in p.items()}))
        return minimum

    def separate(self,tol=1.e-6):
        result=super().separate(tol)
        return dict(**result,motion_margin=self.pressure(self.X,True))
