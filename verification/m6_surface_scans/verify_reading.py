"""Reconstruct the two bracketing radii and both finite-precision experiments."""
from pathlib import Path
import sys
from fractions import Fraction as F
from itertools import product
from statistics import median
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,ensure_isolated,need
import verify_band as vb
import certified_band as cb
import reading_close as rc
import finite_reading as fr
import proof_io as io

CLOSE='3d245f1a2306b7889e42709bfb9f2cce664d79b6c1283a70febc2dbf70d6e1c8'


def fails(jobs,key,pins,r):
    """Independent integer normal evaluation. Metres, a common denominator
    and no interpolation of container normals between extreme radii.
    """
    j=jobs[0]
    old=j.xyz[:,2]
    end=io.endpoint(j,key)
    t=set(j.patch.ravel().tolist())
    radii={i:(r if i in pins else cb.EPS)for i in t}
    for z in [key,end]:
        for i in np.flatnonzero(z!=old).tolist():
            for a in jobs:
                if F(j.sign*1000)*(F(float(a.target[i,2]))-F(float(z[i])))<radii[i]:
                    return True
    before=io.fixed_rows(j,old)
    after=io.fixed_rows(j,end)
    for job in jobs:
        goal=io.fixed_rows(j,job.target[:,2])
        # Recover the scale from any nonzero world coordinate.
        i=next(v for v in t if j.xyz[v,0])
        den=F(goal[i][0])/F(float(job.target[i,0]))
        need(den.denominator==1)
        for v in t:
            need(all(F(q,den)==F(float(x))for q,x in zip(goal[v],job.target[v])))
        offsets={v:d*den/1000 for v,d in radii.items()}
        # All offsets have a denominator dividing the product below.
        scale=(r*den/1000).denominator*(cb.EPS*den/1000).denominator
        zm={i:(*tuple(v*scale for v in p[:2]),p[2]*scale-int(offsets[i]*scale))for i,p in goal.items()}
        zp={i:(x,y,z+2*int(offsets[i]*scale))for i,(x,y,z) in zm.items()}
        for tri in j.patch.tolist():
            a=io.chart_normal(before,tri)
            b=io.chart_normal(after,tri)
            if a[0]*b[2]==a[2]*b[0] and a[1]*b[2]==a[2]*b[1]:
                continue
            for corners in product((zm,zp),repeat=3):
                z=io.chart_normal({i:g[i]for i,g in zip(tri,corners)},tri)
                if not io.no_loss(a,b,z):
                    return True
    return False


def verify():
    data=io.unbox(HERE/'reading.json.gz',rc.READING)['cases']
    more=io.unbox(HERE/'read_close.json.gz',CLOSE)['cases']
    extra=set()
    cases={}
    for k,jobs,pins,key in fr.arms():
        entry=data[k]
        a=entry['bracket']
        need(pins==entry['pins'] and a['denominator']==fr.N and 0<=a['through']<fr.N)
        e0=cb.EPS*a['through']/fr.N
        e1=e0+cb.EPS/fr.N
        need(float(e0)==a['mm'] and not fails(jobs,key,pins,e0)and fails(jobs,key,pins,e1))
        tests={}
        top=False
        for r in fr.RADII:
            d=entry['tests'][str(r)]
            m=fr.reading(jobs,pins,r)
            before=m.check(key)
            need(before==d['before']['affected'] and r>=e1)
            need(not before['feasible_normals']or not before['monotone'])
            note=d['result']
            state=note['status']
            summary=dict(initial_fail_faces=len(before['faces']))
            if state=='constructed':
                need(not top)
                y,measurement=vb.result_key(m,note,False)
                need(not fails(jobs,y,pins,r))
                summary.update(success=True,action=measurement,signature=note['key']['sha256'])
            elif state=='subset_of_excluded':
                need(top)
                summary.update(success=False,monotonicity=True)
            else:
                amended=state=='unknown'
                if amended:
                    name=k+'_'+str(r)
                    extra.add(name)
                    note=more[name]
                    m,info=rc.context(jobs,pins,r,note['side'],note['field'])
                    need(info==note['info']and note['state']=='excluded')
                else:
                    need(state=='excluded')
                upper=vb.disprove(m,note)
                summary.update(success=False,upper=upper,refined=amended)
                top=True
            tests[str(r)]=summary
        cases[k]=dict(locations=pins,tests=tests,lo_mm=float(e0),hi_mm=float(e1),first_loss=a['limiting'])
        print(k,round(a['mm']*1.e9,5),flush=True)
    need(extra==set(more)and set(cases)==set(data)and len(cases)==25)
    radii=[d['lo_mm']for d in cases.values()]
    summary=dict(reused=False,inherited_excluded=7,initially_valid=len(cases),
       median_until=median(radii),lo=min(radii),hi=max(radii),
       counts={str(r):sum(row['tests'][str(r)]['success']for row in cases.values()) for r in fr.RADII})
    return dict(summary=summary,cases=cases)


if __name__=='__main__':
    ensure_isolated()
    d=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]).resolve(),d))
    print(d['summary'])
