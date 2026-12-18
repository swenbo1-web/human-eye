"""Recheck all 174 illumination choices, including undisclosed height intervals."""
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,need,save,encoded,hashed,HERE
import numpy as np
import several as ms,ray_check,ray_tubes,shadow_proof
import audit_lamp as al,mixed_bounds as mb,sky_bound

SOURCES={'cross_lights':'d95ffc716095e74c04653fb5f28753b3d1746c920326f8d777825ed560da9751',
         'sky':'7e959017975e725c0f0cc89b20ecdb5f1b69df30f9b2e7a30ee5cd3aa19cadb1',
         'sky_attack':'45605be04deb7c561df1c4a2675695fc0dd87b6fdf5afe4f47b671a77fc15e44',
         'tube':'3ebb4db974ac50979ce04cddf796e10b934c9908e942c2c0c9cd8bfaae0e5425',
         'shadow':'3d297affd9e3df5c67f40290eb09d6cb6ce4f082fd37c4878fb4091d651c2289'}


def same(a,b):
    need(encoded(a)==encoded(b),'receipt mismatch')


def load():
    a,b,c,d,e=(ms.io.unbox(HERE/(k+'.json.gz'),v)for k,v in SOURCES.items())
    for l,tag in zip((b,c,d),('cross_lights','sky','sky_attack')):
        need(l['prior']==SOURCES[tag])
    return a['values'],b['values'],c['records'],d['values'],e


def test_one(row):
    _,_,j,ans,y,c,r,real=row
    need(np.array_equal(real[:,:2],c[:,:2]))
    for i in np.flatnonzero(real[:,2]!=c[:,2]):
        need(abs(F(float(real[i,2]))-F(float(c[i,2])))<=F(1,2_000_000 if i in ans else 125_000))
    # A single effective direction is sufficient only if every relevant
    # response has the same sign. Check the single direction prerequisite
    # independently on the entire allowed square first.
    faces,s=al.prepare(j,y,c,ans,False)
    test=al.box(faces,s,'square_3')
    need(test['status']=='covered'and test['lower_pm']>0)
    return test['lower_pm']


def adverse(row,r,known,record,note,tag):
    q=mb.verify(row,record,r,known)
    same(q,note)
    return dict(result='adverse',method=tag,lights=record['lights'],check=q)


def trial(row,t,u,further,advanced,last):
    k=row[0]
    r=t['width']
    known=t['known']
    n,h=ms.whole(row,r,known)
    need((n,h)==(t['n'],t['shading']))
    if t['claim']=='linear':
        need(h==0 and t['data']is None and u==dict(status='linear',method='prior'))
        return dict(result='covered',method='linear')
    need(h>0)
    if t['claim']=='adverse':
        need(u==dict(status='adverse',method='prior'))
        return adverse(row,r,known,t['data']['search'],t['data']['validation'],'pair')
    need(t['claim']=='unresolved')
    if u['method']=='extreme':
        need(known)
        if u['status']=='covered':
            value=ray_check.audit(row,r,u['note'])
            same(value,u['validation'])
            return dict(result='covered',method='Gram',check=value)
        need(u['status']=='adverse')
        return adverse(row,r,known,u['note'],u['validation'],'arrangement')
    need(u['method']=='first')
    if u['status']=='covered':
        proof=sky_bound.compute(row,r,known)
        same(proof,u['report'])
        need(proof['status']=='covered'and proof['minimum_pm']>=0)
        return dict(result='covered',method='moment',check=proof)
    need(u['status']=='open'and not known)
    key=f'{k}_{r}'
    p=further.pop(key)
    if p['status']=='adverse':
        return adverse(row,r,False,p['record'],p['audit'],'alternating')
    need(p['status']=='open')
    z=advanced.pop(key)
    if z['status']=='verified':
        audit=ray_tubes.check(row,r,z['trial'])
        same(audit,z['check'])
        return dict(result='covered',method='tubes',check=audit)
    need(k==last['case']and r==last['width']and not last['known']and z['status']=='open')
    return dict(result='covered',method='height_partition',check=shadow_proof.audit(row,last['proof']))


def verify():
    t0=time.perf_counter()
    rows={row[0]:row for row in ms.cases()}
    ordered,sky,a,b,c=load()
    need(len(rows)==29 and set(rows)==set(ordered)==set(sky))
    cases={}
    methods=Counter()
    good=[[0]*3 for _ in range(2)]
    for k,row in rows.items():
        doc=ordered[k]
        need(row[1]==doc['variant'])
        minimum=test_one(row)
        out=[]
        for i,(t,u)in enumerate(zip(doc['rows'],sky[k],strict=True)):
            need(t['width']==1+i%3 and t['known']is(i<3))
            result=trial(row,t,u,a,b,c)
            ok=result['result']=='covered'
            if i>=3 and ok:
                need(out[i-3]['result']=='covered')
            if i%3 and ok:
                need(out[-1]['result']=='covered')
            methods[result['method']]+=1
            good[i//3][i%3]+=ok
            result.update(width=t['width'],known=t['known'])
            out.append(result)
        need(len(out)==6)
        cases[k]=dict(method=row[1],alone_minimum_pm=minimum,outputs=out)
    need(not a and not b and good==[[29,26,17],[29,17,11]])
    return dict(inputs=SOURCES,total=len(cases),single_3=len(cases),disclosed=good[0],
                uncertain=good[1],methods=dict(methods),cases=cases,elapsed_s=time.perf_counter()-t0)


if __name__=='__main__':
    ensure_isolated()
    z=verify()
    print(z['disclosed'],z['uncertain'],z['methods'],z['elapsed_s'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),z))
