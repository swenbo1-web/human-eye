"""A posterior check of a fixed key. Adapt the mixed-height range to the curvature proof."""
from fractions import Fraction as F
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,loaded,need,read,save,sources_lock,verify_sources,ensure_isolated
from possible_extra import pc,ck,REF
import curved_budget as cv
import finite_cells as fc
import energy_support as es
import agreement as ag
from trajectory import chord_vectors
from itertools import product
import proof_io as io

K='P222v-base'


def mixed(m):
    b=cv.Band(m.jobs,[],pc.ps.rt.R)
    r=m.unit//b.unit
    need(r*b.unit==m.unit and r>0)
    for f,(tri,n,_)in b.rows.items():
        rows=[]
        for v,z in m.rows[f][2]:
            need(not any(x%r for x in z) and not any(x%(r*r) for x in v))
            rows.append((tuple(x//(r*r)for x in v),tuple(x//r for x in z)))
        check=set()
        for sign in product((-1,1),repeat=3):
            z=tuple(b.nominal[0][i]+s*(b.pulse if i in m.known else b.pulse*16)for i,s in zip(tri,sign))
            check.add((chord_vectors({i:(*b.base[i][:2],x)for i,x in zip(tri,z)},tri),z))
        need(set(rows)==check and rows[:8]==rows[8:])
        b.rows[f]=tri,n,rows
    return cv.Curved(b,0)


def prove(m,r,y,k=None):
    c=mixed(m)
    ratio=k or F(r['proof']['energy'][0]['support']['k'])
    terms=c.terms(y,ratio)
    cert=dict(k=str(ratio),compensation=es.prices(c,terms))
    proof=fc.verify(c,cv.Band(m.jobs,[]),y,cert)
    return dict(receipt=cert,proof=proof)


def item():
    a=io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    sample=io.unbox(HERE/'refined.json.gz',REF)['cases'][K]['attempts'][0]
    j=pc.job(a,K)
    query=dict(sample['reply'])
    need(set(query)==set(pc.window(j)))
    m=pc.ps.model(j,query)
    row=sample['validation']['row']
    need(sample['validation']['status']=='unknown'and row['status']=='unknown')
    key=io.key(j.xyz,row['key'])
    return a,j,m,row,key


def run(root,dep,folder):
    need(folder.startswith('possible_margin')and Path(folder).name==folder)
    p=root/'prospect'/folder
    p.mkdir()
    lock=save(p/'LOCK.json',dict(script=sources_lock(list(HERE.glob('*.py'))),case=K,input=REF))
    a,j,m,r,y=item()
    capture=pin(root/'prospect/intake_001/REGISTERED.json')
    need(capture['sha256']==a['source'])
    pc.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    pc.ps.rt.cones.runtime(dep)
    view=pc.ps.ic.inf.view(root,loaded(capture),K)
    energy=prove(m,r,y)
    need(energy['proof']['verified'])
    guard=m.check(y)
    need(guard==r['proof']['affected'] and guard['monotone']and guard['feasible_normals'])
    state=ag.state(m.jobs,y)
    need(state['verified'])
    sight=pc.ps.rt.br.study.approval(m,y,view)
    need(sight['ok'])
    print(energy['proof']['margin_mm4'],state['minimum_gain_mm'])
    verify_sources(loaded(lock)['script'])
    return save(p/'MARGIN.json',dict(schema=1,development=True,counterfactual=REF,
                 lock=lock['sha256'],case=K,key=r['key']['sha256'],energy=energy,guard=guard,
                 nominal=state,visibility=sight))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
