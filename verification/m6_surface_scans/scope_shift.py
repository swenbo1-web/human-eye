"""Retrospective. Do differences at the original explanatory position survive the guards?

No dispatch. No ranking across different objectives. Never promote a sub-threshold
proposal, an estimate or a nearby position to trial status.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,loaded,verify,verify_sources,sources_lock,HERE,ensure_isolated,read,hashed
from stroke import evaluate
import frontier
import stroke_run
import contact
import normal_run
import cones
import intake
import bench
import chart
import windows
import box_audit
import replicate


def study_rows(root,site):
    folder = root if site[0]=="G" else root/'transfer'
    locked = read(root/'NATIVE_LOCK.json')
    panel = loaded(locked['primary'][site])
    entry = loaded(panel["source"])
    base = loaded(read(root/'face01/MEASURED.json')["sites"][site])
    need(base["source"]==locked['primary'][site])
    return folder,panel,entry,base


def read_keys(row,j):
    with np.load(verify(row["keys"]),allow_pickle=False) as z:
        need(np.array_equal(z['vertices'],j.free))
        y=j.xyz[:,2].astype('f')
        y[j.free]=z['D']
    need(hashed(y.astype("<f4").tobytes())==row["D"]["key_sha"])
    return y


def supplement(root,site,out):
    folder,panel,entry,base=study_rows(root,site)
    cur,*_ = stroke_run.prepare(folder/'trial01'/site,panel['source'])
    rows={}
    for tag in ('smooth','split'):
        job,_=bench.revisit(folder,site,panel["plans"][tag])
        proof=contact.check(job)
        origin=job.xyz[:,2].astype('f')
        if not proof["ok"]:
            rows[tag]=dict(status="collision_unknown",collision=proof)
            continue
        y,d=frontier.test(job,origin,0.)
        need(d["orientation"]["ok"] and not d["orientation"]["worse"])
        d['visibility']=stroke_run.endpoint(job,cur,y)
        d['can_reach']=("constructive" if d["proof"]["proved_gain_mm"]>frontier.STEP and d['visibility']['ok']
                       else "excluded" if d['proof']['max_gain_mm']<=frontier.STEP else 'unknown')
        rows[tag]=dict(D=d,collision=proof,initial_mm=job.initial,
              keys=normal_run.save_keys(out/(site+'-'+tag+'.npz'),job,{"D":y}),
              status='checked',authorization=False,source_writes=0)
    return rows


def complete(root,dep):
    out=root/"shift01"
    ref=pin(root/'face01/MEASURED.json')
    need(ref["sha256"]=="852003ef08d76e26b349e226ef923e04a11c446d615f1786aa06e18f60e3222d")
    check=loaded(loaded(ref)['comparison'])
    verify_sources(check['files'])
    pins=pin(root/'NATIVE_LOCK.json')
    need(check['source']==pins)
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    out.mkdir()
    inp=save(out/'LOCK.json',dict(inputs=pins,baseline=ref,role='post_hoc',new_code=sources_lock([HERE/'scope_shift.py'])))
    cases={}
    for site in sorted(loaded(pins)['primary']):
        began=time.perf_counter()
        cases[site]=save(out/(site+'.json'),supplement(root,site,out))
        print(site,round(time.perf_counter()-began,2),flush=True)
    verify_sources(check['files'])
    verify_sources(loaded(inp)["new_code"])
    return save(out/'SUPPLEMENT.json',dict(cases=cases,lock=inp))


if __name__=="__main__":
    ensure_isolated()
    print(complete(*[Path(a).resolve(strict=True) for a in sys.argv[1:]]))
