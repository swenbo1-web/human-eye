"""Solver-free, private-directory-free sensitivity and counterexample verification."""
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import math
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,pin,ensure_isolated,save
import surface_error as se
import proof_io as io
import uncertainty_run as study
import uncertainty_close as plus
from verify_math import validate
import contact

ADDITIONAL='477d10f9f8319e307fc96a34ff25cc0c48206c701943faac7defa75453735ea0'


def signed_challenge(m,v):
    """Independently reconstruct all signed height extremes and angular losses."""
    job=m.jobs[0]
    a=io.fixed_rows(job,job.xyz[:,2])
    b=io.fixed_rows(job,io.endpoint(job,v))
    bad=[]
    for f,tri in zip(job.support.tolist(),job.patch.tolist()):
        x,y=io.chart_normal(a,tri),io.chart_normal(b,tri)
        for index,(side,bits)in enumerate(m.choices):
            tgt=m.jobs[side].target
            values={}
            # Use exact metres rather than the tube's normalization.
            for i,bit in zip(tri,bits):
                values[i]=[F(float(t))for t in tgt[i]]
                values[i][2]+=(2*bit-1)*job.sign*m.width/1000
            if not io.no_loss(x,y,io.chart_normal(values,tri)):
                bad.append([f,index])
    need(bad==m.violations(v))
    return bad


def extremes(jobs,v,r):
    """Float angles only for magnitude diagnostics. No classifications use them."""
    def angle(x,y):
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(x,y),axis=-1),np.sum(x*y,axis=-1)))
    def N(x):
        return np.cross(x[...,1,:]-x[...,0,:],x[...,2,:]-x[...,0,:])
    j=jobs[0]
    p=j.mm.copy()
    p[:,2]=io.endpoint(j,v)*1000
    X=N(j.mm[j.patch])
    Y=N(p[j.patch])
    target=np.stack([t.goal[t.patch]for t in jobs])
    perturb=(np.array(se.CORNERS)*2-1)[:,None,:]*float(r)*j.sign
    samples=np.repeat(target[:,None],len(perturb),axis=1)
    samples[...,2]+=perturb
    Z=N(samples)
    values=angle(Y,Z)-angle(X,Z)
    i,h,g=np.unravel_index(np.argmax(values),values.shape)
    top=values.max(axis=(0,1))
    return dict(at_most_one_face_at_once=True,maximum_deg=float(top.max()),side=int(i),
       face=int(j.support[g]),offsets=[2*w-1 for w in se.CORNERS[h]],
       over_0_1_deg=int((top>.1).sum()),over_0_01_deg=int((top>.01).sum()),over_1_deg=int((top>1.).sum()))


def evidence(m,v,d):
    check=m.check(v)
    need(check==d['affected'])
    if check["feasible_normals"] and check["monotone"]:
        energy=d['energy']
        need(len(energy)==2)
        for i,row in enumerate(energy):
            actual=se.Budget(m,i).verify_energy(v,row['support'])
            need(row['proof']==actual)
        yes=all(row['proof']['verified']for row in energy)
        need(d['proved']==yes)
        return yes
    need(not d.get('proved'))
    return False


def measure(key,jobs,c):
    out=[]
    for j in jobs:
        r=validate(j,key)
        need(r['gain_mm']>.021)
        out.append(r)
    need(abs(c-min(q['gain_mm'] for q in out))<1.e-11)
    return dict(moved=out[0]['moved'],peak=out[0]['peak_mm'],total=out[0]['total_mm'],
                gain_nominal_mm=c,added_deg=out[0]['added_deg'])


def bound(m,doc):
    l=se.TubeLayout(m)
    upper=m.bounds(doc['price'],l)
    need(upper==doc['upper'])
    return upper['upper_mm']


def confirm(jobs,w,item,prev):
    need(str(w)==item['radius'])
    decision=item['status']
    if item['method']=='polygon':
        m=se.Tube(jobs,w,'independent')
        v=io.key(jobs[0].xyz,item['key'])
        need(evidence(m,v,item['after']) and item['visible']['ok'] and decision=='constructed')
        return dict(status=decision,action=measure(v,jobs,item['nominal'])),v
    if item['method']=='field':
        m,body=plus.challenge(jobs,w,0,item['surface'])
        need(body==item['perturbation'])
        old=io.key(jobs[0].xyz,prev['key'])
        need(abs(io.independent(m.jobs[0],old)['gain']-item['original_step_gain'])<1.e-13)
    else:
        need(item['method']=='convex')
        m,how=plus.contracted(jobs,w)
        need(item['witnesses']==how)
    up=bound(m,item)
    need(decision=='excluded'and up<=.021)
    return dict(status=decision,upper_mm=up),None


def check(k,jobs,v,case,more,full):
    need(case['seen']['ok'])
    need(all(contact.check(j)['ok']for j in jobs))
    limits=case['initial']
    if full:
        need(se.local_tolerance(jobs,v)==limits)
    info={}
    for kind in se.KINDS:
        results=info[kind]={}
        accepted={}
        for w in se.RADII:
            d=case['arms'][kind][str(w)]
            need(d['width']==str(w)and d['kind']==kind)
            m=se.Tube(jobs,w,kind)
            if full and kind=='independent'and w==se.RADII[0]:
                signed_challenge(m,v)
            first=evidence(m,v,d['before'])
            original=d['before']['affected']
            need((kind=='bias' or w<=F(limits['normals_through']))==original['feasible_normals'])
            need((w<=F(limits['depth_until']))==original['monotone'])
            result=results[str(w)]=dict(original=d['status'],status=d['status'],
                 affected=len(original["faces"]),overshooting=len(original['depth_exceeded']))
            if kind=='independent':
                result['angular']=extremes(jobs,v,w)
            status=d['status']
            if status=='retained':
                need(first)
                accepted[w]=v
                continue
            need(not first)
            if status=='inherits':
                larger=F(d['larger'])
                need(larger>w and larger in accepted)
                z=accepted[larger]
                need(m.check(z)['monotone'] and not m.violations(z))
                accepted[w]=z
                result['status']='constructed'
                result['wider']=d['larger']
                continue
            if 'upper'in d:
                up=bound(m,d)
                if status=='excluded':
                    need(up<=.021)
                    result['upper_mm']=up
                    continue
                need(up>.021)
            if 'key'in d:
                y=io.key(jobs[0].xyz,d['key'])
                good=evidence(m,y,d['after'])
                if status=='constructed':
                    need(good and d['visibility']['ok'])
                    result['action']=measure(y,jobs,d['nominal'])
                    accepted[w]=y
                    if full:
                        need(not signed_challenge(m,y))
                    continue
            need(status=='unknown' and kind=='independent')
            result2,y=confirm(jobs,w,more[k],d)
            result.update(result2)
            if y is not None:
                accepted[w]=y
                if full:
                    need(not signed_challenge(m,y))
        need(list(accepted)==list(se.RADII[-len(accepted):])if accepted else True)
    return info


def tally(notes):
    return {k:{str(t):dict(raw=Counter(r[k][str(t)]['original']for r in notes.values()),
          final=Counter(r[k][str(t)]['status']for r in notes.values()))
          for t in se.RADII}for k in se.KINDS}


def verify(full=False):
    data=plus.frozen()
    more=io.unbox(HERE/'additional.json.gz',ADDITIONAL)['cases']
    checked={}
    for k,jobs,v in study.inputs():
        checked[k]=check(k,jobs,v,data[k],more,full)
        print(k,*[d['status']for d in checked[k]['independent'].values()],flush=True)
    need(len(checked)==32 and set(checked)==set(data)and len(more)==5)
    summary=tally(checked)
    for t,n in zip(se.RADII,[0,8,28]):
        a,b=map(lambda s:summary[s][str(t)]['final'],se.KINDS)
        need(a['retained']+a['constructed']==32)
        need(b['excluded']==32-n and b['constructed']==n)
    return dict(summary=summary,measurements=checked,extra_cosines=full)


if __name__=='__main__':
    ensure_isolated()
    out=verify('--full'in sys.argv[1:])
    files=[q for q in sys.argv[1:]if q!='--full']
    if files:
        need(len(files)==1)
        save(Path(files[0]),out)
    print(out['summary'])
