"""A separate resolution study for unclassified pairs. No edit path or sample replacement."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import ensure_isolated,verify_sources,loaded,save,pin,read,need
import agreement as ag
import agreement_bound as proof
import agreement_run as driver
import cones
import paired_inputs as inputs
import stroke_run
import intake


def recheck(root,dep):
    origin=pin(root/'common01/DECISIONS.json')
    need(origin['sha256']=="119093d1298f84660d9e9d3a0a8245633fee225f11a3720bc8428f63f2797bcf")
    raw=loaded(origin)
    verify_sources(loaded(raw['lock'])['files'])
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    target=root/'inner128'
    target.mkdir()
    study=save(target/'LOCK.json',dict(origin=origin,procedure=pin(Path(__file__)),
                    coverage="post hoc unresolved only",sides=128,quantization='unchanged'))
    reports={}
    for name,r in raw['cases'].items():
        record=loaded(r)
        if record['status']!='unknown':
            continue
        key,tag=name.split('-')
        jobs,_,_=driver.pair(root,key,tag)
        need(ag.SIDES==64)
        try:
            ag.SIDES=128
            new,res=ag.evaluate_pair(jobs,None,include_controls=False)
        finally:
            ag.SIDES=64
        need(res["verified_mm"]<=record["coupled_upper_mm"])
        reverse=proof.upper(jobs[::-1],{k:[dict(x,side=1-x["side"]) for x in res['charges'][k]]
                                   for k in ("objective","face")})
        need(reverse["upper_mm"]==res["upper"]["upper_mm"])
        res.update(swapped=reverse,original=r,source_label=key,geometry_edit_authorized=False)
        if res['classification']=='common':
            cur=inputs.current(root,key)
            res['visibility']=[stroke_run.endpoint(j,cur,new) for j in jobs]
            need(all(q['ok']for q in res['visibility']))
            need(res['state']['verified'] and res['verified_mm']>.021)
        res['motion']=driver.normal_run.save_keys(target/(name+'.npz'),jobs[0],dict(D=new))
        reports[name]=save(target/(name+'.json'),res)
        print(name,res['classification'],res['verified_mm'],res['upper']['upper_mm'],res.get('mixture',{}).get('worst_mm'))
    return save(target/'RESOLUTION.json',dict(cases=reports,source=study))


if __name__=='__main__':
    ensure_isolated()
    print(recheck(*[Path(s).resolve(strict=True) for s in sys.argv[1:]]))
