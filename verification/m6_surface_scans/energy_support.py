"""The marginal LP proposes a compensator, not a success condition.

For every vertex, the incident faces must agree on their value at that
vertex. Multipliers on these equalities give an exactly cancellable transfer
of energy between the separate face lower bounds.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import cones
from coherence import DEN


def prices(m,costs):
    import highspy as hp
    solver=cones.make_solver()
    n=len(m.choices)
    size=n*len(costs)
    scale=10**10
    values=np.array(list(costs.values()),float).ravel()/scale
    ok=hp.HighsStatus.kOk
    need(solver.addCols(size,values,np.zeros(size),np.ones(size)*np.inf,0,[],[],[])==ok)
    first={}
    row=list(np.arange(len(costs)+1)*n)
    cols=list(range(size))
    val=[1.]*size
    rhs=[1.]*len(costs)
    links=[]
    starts={f:i*n for i,f in enumerate(costs)}
    for f in costs:
        for s,i in enumerate(m.rows[f][0]):
            if i not in first:
                first[i]=(f,s)
                continue
            g,q=first[i]
            for k,t in enumerate(m.choices):
                if t[q]:
                    cols.append(starts[g]+k)
                    val.append(-t[q]/m.d)
                if t[s]:
                    cols.append(starts[f]+k)
                    val.append(t[s]/m.d)
            row.append(len(cols))
            rhs.append(0.)
            links.append((g,q,f,s))
    need(solver.addRows(len(rhs),rhs,rhs,len(cols),row,cols,val)==ok)
    need(solver.run()==ok and solver.getModelStatus()==hp.HighsModelStatus.kOptimal)
    dual=solver.getSolution().row_dual[len(costs):]
    need(len(dual)==len(links))
    support={f:[0,0,0]for f in costs}
    for x,(g,q,f,s)in zip(dual,links):
        mass=round(scale*float(x))
        support[g][q]+=mass
        support[f][s]-=mass
    return {str(f):item for f,item in support.items() if any(item)}


def certify(m,key):
    s=[j.statistics(key) for j in m.jobs]
    best=None
    values=[q['rms_mm']for q in s]
    order=[i for _,i in sorted((v["improved_mm"],i) for i,v in enumerate(s))]
    sequence=[sum(values)*.5,*(values[i] for i in order)]
    for mid in dict.fromkeys(sequence):
        k=max(F(1,10**4),F(round(mid*10**6),10**6))
        costs=m.terms(key,k)
        floor=sum(min(row)for row in costs.values())
        price=dict(k=str(k),raw_lower_numerator=floor,raw_denominator=DEN)
        if floor<=0:
            try:
                price["compensation"]=prices(m,costs)
            except (ValueError,ArithmeticError) as error:
                price['reason']=str(error)
        cert=m.verify_energy(key,price)
        if best is None or cert['margin_numerator']>best['proof']['margin_numerator']:
            best=dict(support=price,proof=cert)
        if cert["verified"]:
            return best
    return best
