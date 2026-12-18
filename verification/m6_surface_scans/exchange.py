"""Experimental question set search. Integer address changes, no edits.

Maximization utility is just a cheap forecast. Scenes and actual responses
are never inputs to that objective. No solver status is a proof.
"""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import locks,sensing,arc_tables
from screen_gate import region


def scale(v):
    x=np.array(v,dtype=float)
    return float(np.mean(np.minimum(x,.030))+.2*min(v)+.02*max(v))


class Model:
    def __init__(self,j,quota=16,codes=(0,),fixed=None):
        self.b=b=sensing.DiskBank(j,codes,fixed=fixed)
        self.test=[locks.Test(b,k)for k in range(len(codes))]
        self.force=frozenset(int(b.columns[i])for i in (fixed or {}))
        self.keep=min(len(b.nodes),quota)
        need(0<self.keep<=16 and len(self.force)<=self.keep)
        self.all=frozenset(range(b.m))
        self.dist=np.linalg.norm(j.mm[b.nodes,:2],axis=1)
        self.j=j

    def key(self,ids):
        p=self.b.columns[list(ids)]
        need(min(p)>=0)
        return frozenset(int(i)for i in p)

    def ordered(self,choice):
        return [self.b.nodes[i]for i in sorted(choice)]

    def slots(self,choice):
        return sorted(choice,key=lambda v:(round(self.dist[v],9),v))

    def values(self,choice,rounds=0):
        return [float(t.run(sorted(choice),rounds)[0])for t in self.test]

    def rate(self,options):
        return sorted(((q,self.values(q))for q in options),key=lambda r:(-round(scale(r[1]),10),
            round(float(sum(self.dist[i]for i in r[0])),9),tuple(sorted(r[0]))))

    def options(self):
        free=self.all-self.force
        current=self.force|frozenset(self.slots(free)[:self.keep-len(self.force)])
        yield current
        b=self.b
        engine=arc_tables.Refine(b,res=1,goal=.027,quota=self.keep,penalty=3000.)
        order=self.key(engine.disk_order(4)['ids'])
        yield order

    def best(self,options):
        a=self.rate(options)
        return a[0]

    def search(self,steps=5,beam=1,first=True):
        initial=list(self.options())
        if not first:
            initial=initial[:1]
        trace=[]
        current=None
        for group in initial:
            self.values(group,1)
        visited=set()
        current,v=self.best(set(initial))
        trace.append(dict(chosen=self.ordered(current),forecast=v))
        for it in range(steps):
            proposals={}
            for added,values in self.rate([current|{i}for i in sorted(self.all-current)])[:beam]:
                removed=[added-{i}for i in sorted(added-self.force)if (added-{i})not in visited]
                if not removed:
                    continue
                nxt,rez=self.best(removed)
                proposals[nxt]=rez
            if not proposals:
                break
            row=self.rate(proposals)
            chosen,ev=row[0]
            if scale(ev)<scale(v)-1.e-8:
                break
            if chosen==current and len(row)>1:
                chosen,ev=row[1]
            if chosen==current or scale(ev)<scale(v)-1.e-8:
                break
            visited.add(current)
            current,v=chosen,ev
            trace.append(dict(chosen=self.ordered(current),forecast=v))
        return dict(ids=self.ordered(current),initial=[self.ordered(t)for t in initial],
              steps=trace,solves=sum(m.num for m in self.test))


def propose(j,**kw):
    start=time.perf_counter()
    st=kw.pop('steps',5)
    beam=kw.pop('beam',1)
    model=Model(j,**kw)
    result=model.search(st,beam)
    result.update(seconds=time.perf_counter()-start)
    return result
