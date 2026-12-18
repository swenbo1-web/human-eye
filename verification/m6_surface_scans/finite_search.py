from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import price_design as pd
import price_bound as pb
import finite_price as fp
from paths import need


class Precise(pd.Mix):
    def __init__(self,jobs,level=2):
        need(level in [0,1,2])
        self.level=level
        super().__init__(jobs)

    def balance(self):
        super().balance()
        self.equal=fp.masks(self.jobs)
        pos={f:i for i,f in enumerate(self.faces)}
        self.sharing=[]
        for (f,c),lim in self.equal.items():
            w,vec=self.local[pos[f]][c]
            ids=list(vec.values())
            self.add([(ids[0],1.),(w,-float(lim))],0.)
            for i in ids[1:]:
                self.add([(i,1.),(ids[0],-1.)],0.,True)
        for f,g,(q,x)in fp.links(self.jobs[0],self.cap,self.level):
            items=[]
            for face,sign in [(f,1.),(g,-1.)]:
                tri=self.t[pos[face]].tolist()
                ids=[tri.index(i)for i in q]
                for b,(w,v)in zip(pb.BITS,self.local[pos[face]]):
                    if all(b[k]for k in ids):
                        items.append((w if x is None else v[x],sign))
            row=self.add(items,0.,True)
            self.sharing.append((row,f,g,q,x))

    def prices(self):
        d=super().prices()
        dual=np.asarray(self.sol.row_dual)
        d["balanced"]=[[f,g,list(q),x,-float(dual[row])]for row,f,g,q,x in self.sharing if abs(dual[row])>1.e-11]
        return d

    def evaluate(self,max_steps=25,tol=1.e-6):
        d=super().run(max_steps,tol)
        lower=fp.verify(self.jobs,d['prices'])
        d['unused_weaker_bound']=d.pop('proof')
        return dict(**d,proof=lower,level=self.level)
