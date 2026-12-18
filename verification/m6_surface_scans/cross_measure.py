"""Replicate each fresh owner's measurement and test three independent targets with identical hard limits."""
from pathlib import Path
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (HERE,ensure_isolated,save,need,pin,verify,loaded,read,
                   sources_lock,verify_sources,hashed)
import intake
import stroke_run
import normal_run
import normal_barrier
import ledger
import contact
import frontier
import cones


def measured(site,root):
    if site[0]=='G':
        return root/'trial01'/site/'base'
    if site[0]=='H':
        return root/'transfer/trial01'/site/'base'
    x=root/'challenge/trial01'
    return (x if site=='J021' else x/site)/'base'


def active_points(folder):
    return [s["point"] for s in read(folder/'workspace/PROFILE.json')['profile']['stations']]


def evaluate(current,study,pair,at,out):
    job=stroke_run.load_problem(study,pair,at)
    need(np.array_equal(job.xyz,current.world) and np.array_equal(job.tri,current.faces))
    t=time.perf_counter()
    start=job.xyz[:,2].astype('f')
    meta=dict(n=len(job.free),free=job.free.tolist(),support=job.support.tolist(),
          shaded_vertices=job.protected.sum().item(),desired_sum_mm=float(job.hi.sum()),area_mm2=float(job.areas.sum()),
          initial_mm=job.initial,sign=job.sign,initial_angle=job.statistics(start)['mean_angle_to_target_deg'])
    if not len(job.free):
        return dict(meta,status='no_free_vertices')
    meta["collision"]=contact.check(job)
    if not meta["collision"]['ok']:
        return dict(meta,status="collision_unknown")
    y,d=frontier.test(job,start,0.)
    d['eligibility']=normal_barrier.propagate(job,start)
    need(d['orientation']['ok'] and not d['orientation']['worse'] and d['interval']['ok'])
    d['visibility']=stroke_run.endpoint(job,current,y)
    d['can_reach']=("constructive" if d['proof']['proved_gain_mm']>frontier.STEP and d['visibility']['ok']
                    else "excluded" if d["proof"]["max_gain_mm"]<=frontier.STEP else "unknown")
    need(d['proof']['proved_gain_mm']<=d['proof']['max_gain_mm'])
    keys=normal_run.save_keys(out,job,dict(D=y))
    return dict(meta,status='checked',post=dict(D=d,keys=keys,collision=meta['collision']),elapsed_s=time.perf_counter()-t)


def process(root,site,dest,entry):
    from human_eye_plugin.reference_snapshot import open_snapshot
    folder=root/'crossover'/site
    raw=pin(folder/'RAW.json')
    res=loaded(raw)
    need(loaded(res["build"])==entry)
    if res['stage']!='closed':
        return dict(status=res['stage'],raw=raw)
    parent=folder/'base'
    record=res["receipts"]["base"]
    wire=ledger.inspect(parent,record)
    info,snap=intake.inspect(parent,record)
    if not snap:
        return dict(status='no_profile',raw=raw,wire=wire)
    cur,_=open_snapshot(**snap)
    old=measured(site,root)
    x,y=active_points(parent),active_points(old)
    need(x==y and len(x)==5)
    reg=loaded(res['plans'])
    src=loaded(reg['current']['current'])['current']
    for k in ('frame','views','object_name','units_m','skin_material_slots','rendered_meshes'):
        if k=='views':
            for pose,view in src[k].items():
                prior=entry['original']['current'][k][pose]
                need(view.keys()==prior.keys() and all(view[f]==prior[f] for f in view
                     if f not in ("file","image_ref")),"camera changed")
                from PIL import Image
                pixels=[]
                for val in (view,prior):
                    need(val["image_ref"]=="reference-image:"+val["file"]["sha256"])
                    with Image.open(verify(val["file"])) as native_image:
                        pixels.append(native_image.convert("RGBA").tobytes())
                need(pixels[0]==pixels[1],"raw RGBA changed")
        else:
            need(src[k]==entry['original']['current'][k])
    with np.load(verify(entry['original']['current']['native']),allow_pickle=False) as z:
        with np.load(verify(src['native']),allow_pickle=False) as f:
            need(sorted(z.files)==sorted(f.files) and all(np.array_equal(z[k],f[k]) for k in z.files))
    rows={}
    for name,p in reg['pairs'].items():
        label=entry['roles'][name]
        out=dest/(site+'-'+label)
        pair=loaded(p)
        st,duration=intake.estimate(snap,pair)
        source="native_and_replay" if name=="base" else "same_snapshot"
        if name=='base':
            point=pin(parent/'workspace/STUDY.json')
            need(st==loaded(point))
        else:
            point=save(out.with_suffix(".json"),st)
        item=dict(request=point,input=p,assess_s=duration,link=source)
        if st["status"]!="bounded_estimate":
            need(st.get("candidate") is None)
            item.update(status="unissued_scope",reason=st['reason'])
        else:
            item.update(evaluate(cur,st,pair,x[2],out.with_suffix('.npz')))
        rows[label]=item
    return dict(status='measured',raw=raw,wire=wire,profiles_equal=True,cameras_equal=True,pixels_equal=True,
           current_native_equal=True,admitted=entry['admitted'],prior=entry['prior'],alternates=rows)


def run(root,sha,dep,start,end):
    src=root/'crossover'
    fixed=pin(src/'LOCK.json')
    need(fixed['sha256']==sha)
    reg=loaded(fixed)
    verify_sources(reg['files'])
    cones.runtime(Path(dep).resolve(strict=True))
    intake.install(read(root/'runtime/DEPLOY.json'))
    scripts=sources_lock([HERE/'cross_measure.py',HERE/'ledger.py'])
    target=src/('numerical_%s_%s'%(start,end))
    target.mkdir()
    op=save(target/'LOCK.json',dict(method=scripts,source=fixed,since_ns=time.time_ns()))
    cases={}
    for site in sorted(reg['sites'])[int(start)-1:int(end)]:
        began=time.perf_counter()
        d=process(root,site,target,reg['sites'][site])
        cases[site]=save(target/(site+'.json'),d)
        print(site,round(time.perf_counter()-began,2),d['status'],
              {k:r.get("post",{}).get('D',{}).get('can_reach',r['status'])for k,r in d.get('alternates',{}).items()},flush=True)
    verify_sources(scripts)
    return save(target/'REPORT.json',dict(inputs=op,cases=cases))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
