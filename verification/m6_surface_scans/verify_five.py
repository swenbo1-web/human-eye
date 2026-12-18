"""Prove exhaustion of all choices of up to five vertices on two charts.

Checks a partition of the Boolean incidence vectors, not a ranking. Include
the empty set, any number of unsensed vertices, and arbitrary filler outside
the moving domain. Does not cover general linear measurement functionals.
"""
from pathlib import Path
import math,sys
from itertools import product
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import proof_io as io
import verify_design as vd
import price_table as pt
import finite_price as fp
import uncertainty_run as study

CERT='4c866ada433bc38d3dab58d521057e9a98be11f155f3ac7980d576c045ff1378'


def check_bound(jobs,record,yes,no):
    table=pt.conditional(jobs,record['price'])
    valid=set(table['variables'])
    need(yes|no<=valid)
    charge=table['constant']
    for ids,costs in table['factors']:
        cells=[]
        for bits,v in zip(product((0,1),repeat=len(ids)),costs,strict=True):
            touched={i for i,bit in zip(ids,bits)if bit}
            if (not no&touched and yes.intersection(ids)<=touched):
                cells.append(v)
        charge+=min(cells)
    need(charge==record['lower']and charge>5*pt.UNIT)
    return charge


def count(n,r):
    return sum(math.comb(n,i)for i in range(min(n,r)+1))


def exhaustive(jobs,records):
    j=jobs[0]
    variable=set(j.tri[j.actual_faces].ravel().tolist())
    tiers=[]
    exhausted=[]
    pending=iter(records)
    def visit(yes,no):
        item=next(pending)
        need(item['yes']==sorted(yes)and item['no']==sorted(no))
        n=len(variable)-len(yes)-len(no)
        valid=count(n,5-len(yes))
        tag=item['state']
        if tag=='branch':
            i=item['vertex']
            need(i in variable-yes-no and len(yes)<5)
            a=visit(yes|{i},no)
            b=visit(yes,no|{i})
            need(a+b==valid)
        elif tag=='bound':
            cost=check_bound(jobs,item,yes,no)
            tiers.append(dict(count=valid,integer_cost=cost))
        else:
            need(tag=='capacity' and len(yes)==5 and valid==1)
            probe=item['check']
            need(probe['status']=='unknown')
            top=vd.refute(jobs,yes,probe['refutation'])
            exhausted.append(dict(yes=sorted(yes),upper_mm=top))
        return valid
    total=visit(set(),set())
    need(next(pending,None)is None)
    need(sum(r['count']for r in tiers)+len(exhausted)==total)
    return dict(relevant=len(variable),subsets=total,nodes=len(records),
                pricing=tiers,full_cases=exhausted)


def verify():
    prior,a,b,_=vd.files()
    trees=io.unbox(HERE/'five.json.gz',CERT)['cases']
    labels=set()
    rows={}
    for k,jobs,_ in study.inputs():
        # Use a single valid price per root, choosing the largest hinted
        # threshold for speed. Prove it again. Ignore the other prices.
        offers=dict(P=prior[k],**b[k]['prices'])
        n=max(offers,key=lambda n:offers[n]['proof']['minimum'])
        record=offers[n]
        evaluator=vd.price_bound if n=='P' else fp
        result=evaluator.verify(jobs,record['prices'])
        need(result==record['proof'])
        r=dict(price=n,minimum=result['minimum'])
        if r['minimum']<=5:
            r['exhaustive']=exhaustive(jobs,trees[k])
            labels.add(k)
            r['minimum']=6
        rows[k]=r
    need(set(trees)==labels and len(rows)==32)
    name='G23-smooth'
    js=next(jobs for k,jobs,_ in study.inputs()if k==name)
    offer=b[name]['tests']['F']
    entry=vd.check(js,offer,None)
    need(entry['success']and len(set(offer['pins']))==rows[name]['minimum']==6)
    return dict(count=len(rows),roots=len(rows)-len(trees),branches=sorted(labels),cases=rows,
              exact_example=dict(label=name,locations=sorted(offer['pins']),**entry))


if __name__=='__main__':
    ensure_isolated()
    d=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]).resolve(),d))
    print({k:r for k,r in d.items()if k!='cases'})
