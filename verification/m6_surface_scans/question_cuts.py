"""Proof reuse for counterfactual single-edge constraints. Offline only."""
from pathlib import Path
from fractions import Fraction as F
from itertools import combinations
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from coherence import Atlas
from one_edge import R
from tie_certificate import verified_layout
import transition_search as tr


class Together(Atlas):
    """Same mixing ratio on a specified edge or a single triangle."""
    def __init__(self,jobs,group):
        super().__init__(jobs,R)
        self.edge=tuple(sorted(set(group)))
        self.spread=F(0)
        need(len(self.edge)in (2,3))
        self.special={}
        for f,(tri,n,vertices) in self.rows.items():
            shared=[tri.index(i) for i in self.edge if i in tri]
            if len(shared)<2:
                continue
            chosen=[k for k,t in enumerate(self.choices) if len({t[i]for i in shared})==1]
            self.rows[f]=tri,n,[vertices[k]for k in chosen]
            self.special[f]=[tuple(F(v,self.d)for v in self.choices[k])for k in chosen]
        need(self.special)
        self.slots={}
        for f,(_,_,table)in self.rows.items():
            used=set()
            for k,(v,_)in enumerate(table):
                if v not in used:
                    self.slots[f,k]=v
                    used.add(v)

    def terms(self,*a,**k):
        raise ValueError("keep the energy bound for the whole prior")


def union(m):
    return {e for tri,n,t in m.rows.values() for e in combinations(sorted(tri),2)}


def witness(m,f,k):
    if f in getattr(m,"special",{}):
        return m.special[f][k]
    return tuple(F(w,m.d) for w in m.choices[k])


def cut(m,guard,charge,flat):
    """Return edges on which co-variation could invalidate this proof.

    A witness constrains a possible triple on just its own face. If the
    queried edge shares at most one vertex, the rest of the connected
    region can all take that vertex's value. No joint choice of all proof
    witnesses at once is needed for necessary inequalities.
    """
    support=set()
    terms={(f,k)for layer in guard['layers'] for f,k in layer.values()}
    terms.update((line['face'],line['code'])for line in charge["face"])
    def record(f,t):
        tri=m.rows[f][0]
        for i,j in combinations(range(3),2):
            if t[i]!=t[j]:
                support.add(tuple(sorted((tri[i],tri[j]))))
    for f,k in terms:
        record(f,witness(m,f,k))
    for f,row in flat.items():
        record(int(f),tuple(map(F,row)))
    return support


def bound(m):
    layout,flat=verified_layout(m)
    if layout is None:
        flat={}
    # A nonnegative-price proof is valid at any stage of linear separation.
    high=tr.outer(m,layout=layout)
    active=cut(m,high["guard"],high["price"],flat)
    coeff=high['upper']['upper_mm']
    result=dict(uses_layout=layout is not None,flat=flat,upper=coeff,guard=high["guard"],
                price=high['price'],support=[list(p)for p in sorted(active)])
    if coeff<=.021:
        if len(m.edge)==2:
            need(m.edge not in active)
        return result,active,layout
    return result,None,layout
