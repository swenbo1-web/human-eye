"""A permitted non-uniform response for upper bounds on remaining questions."""
from pathlib import Path
from fractions import Fraction as F
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,loaded,need,sources_lock,verify_sources,ensure_isolated
import finite_reading as fr
import transition_search as tr
import certified_band as cb
import uncertainty_close as ext
import proof_io as io
import pack,cones

READING='5944a0ec5987f79ebef5b776dff9b6673be83baccb22b6384992e33dbab7c99f'


def context(jobs,pins,width,side,field):
    m=fr.reading(jobs,pins,width)
    candidate,info=ext.challenge(jobs,m.width,side,field)
    j=jobs[side]
    z=candidate.jobs[side].target
    for i in pins:
        need(abs(F(float(z[i,2]))-F(float(j.target[i,2])))*1000<=width)
    m.jobs=candidate.jobs
    return m,info


def adverse(jobs,pins,width,side,v):
    j=jobs[side]
    field=io.key(j.xyz,ext.adverse_seed(j,v,cb.EPS))
    for i in pins:
        old=F(float(j.target[i,2]))
        direction=int(np.sign(field[i]-float(old)))
        p=np.float32(float(old+direction*width/1000))
        while abs(F(float(p))-old)*1000>width:
            p=np.nextafter(p,np.float32(float(old)))
        field[i]=p
    invalid=(j.sign*(field.astype('d')-j.xyz[:,2])*1000<=.021)&j.moving
    field[invalid]=j.target[invalid,2]
    return pack.change(j,field)


def test(jobs,pins,r,note):
    y=io.key(jobs[0].xyz,note['key'])
    side=min((q['proof']['margin_mm4'],i)for i,q in enumerate(note['proof']['energy']))[1]
    z=adverse(jobs,pins,r,side,y)
    m,info=context(jobs,pins,r,side,z)
    d=tr.outer(m,4096,layout=cb.Strict(m))
    check=cb.dual(m,d['price'])
    return dict(price=d['price'],side=side,field=z,upper=check,info=info,
                state='excluded'if check['upper_mm']<=.021 else 'unknown')


def run(root,dep,name):
    need(Path(name).name==name and name.startswith('read_close'))
    out=root/name
    out.mkdir()
    original=io.unbox(HERE/'reading.json.gz',READING)['cases']
    methods=sources_lock([HERE/'FINITE.md']+list(HERE.glob('*.py')))
    plan=save(out/'LOCK.json',dict(method=methods,original=READING,time_ns=time.time_ns(),posthoc=True))
    cones.runtime(dep)
    rows={}
    for k,jobs,pins,key in fr.arms():
        for label,d in original[k]['tests'].items():
            note=d['result']
            if note['status']=='unknown':
                item=test(jobs,pins,F(label),note)
                print(k,label,item['upper']['upper_mm'],flush=True)
                rows[k+'_'+label]=save(out/(k+'.json'),item)
    verify_sources(methods)
    index=save(out/'RESULTS.json',dict(lock=plan,rows=rows))
    pack.export(out/'read_close.json.gz',dict(schema=1,units='metres',source=index['sha256'],
                cases={k:loaded(r)for k,r in rows.items()}))
    print(index)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
