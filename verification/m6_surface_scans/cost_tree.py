"""A small branching proof for the best-case known 5-location problem.

Re-use valid tangents across nodes and add a costly slack column to avoid
relying on floating point infeasibility. None of the LP bounds is final
until the local tables are checked with their original rational inputs.
"""
from pathlib import Path
import time,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from finite_search import Precise
import agreement as ag
import price_table as pt


def lower(table,yes,no):
    """Restricted binary vertices. Unfixed assignments separated by factor."""
    value=table['constant']
    for row,values in table['factors']:
        choices=[]
        for index,v in enumerate(values):
            sel=lambda k:bool(index>>(len(row)-1-k)&1)
            if all((i not in yes or sel(k))and (i not in no or not sel(k))
                   for k,i in enumerate(row)):
                choices.append(v)
        value+=min(choices)
    return value


class Elastic(Precise):
    def __init__(self,jobs,level=2):
        self.slack=None
        super().__init__(jobs,level)

    def tangents(self,x):
        if self.slack is None:
            self.slack=self.lp.getNumCol()
            need(self.lp.addCol(1.e5,0.,.1,0,[],[])==self.ok)
        for side,j in enumerate(self.jobs):
            gradient,r=ag.scoring(j,self.ids,x)
            index=self.add([(h,-v)for h,v in enumerate(gradient)]+[(self.slack,-1.)],r-.021)
            self.energy.append((index,side,x.copy()))

    def solve_node(self,yes,no,budget,steps=9):
        for i,q in self.q.items():
            need(self.lp.changeColBounds(q,float(i in yes),float(i not in no))==self.ok)
        trace=[]
        for step in range(steps):
            obj=self.solve()
            trace.append(obj)
            if obj>budget+1.e-6:
                return dict(state='bound',trace=trace,price=self.prices())
            self.separate(3.e-6)
            if not self.hi:
                break
        if len(yes)==budget:
            return dict(state='capacity',trace=trace)
        free=set(self.q)-yes-no
        pivot=min(free,key=lambda i:(abs(self.values[self.q[i]]-.5),i))
        choice=float(self.values[self.q[pivot]])
        if choice<1.e-6:
            return dict(state='spare',trace=trace)
        return dict(state='branch',trace=trace,vertex=pivot,value=choice)


def tree(jobs,budget,limit=128):
    lp=Elastic(jobs)
    lp.run(24)
    stack=[(set(),set())]
    tree=[]
    while stack and len(tree)<limit:
        yes,no=stack.pop()
        result=lp.solve_node(yes,no,budget)
        tree.append(dict(yes=sorted(yes),no=sorted(no),**result))
        if result['state']=='branch':
            v=result['vertex']
            stack.extend([(yes,no|{v}),(yes|{v},no)])
    return tree,stack
