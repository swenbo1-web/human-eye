"""Face-safe study. Strict grants no angular loss at the stored endpoint.

Only synthetic benchmark copies can enter the later cold-open stage, and only
on an unchanged original scope, visibility, geometry and independent gain gate.
All trade-off search points are numerical, never sent to a live document.
"""
from pathlib import Path
import time
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,save,pin,loaded,need,verify_sources,sources_lock,read,verify,HERE
import cones
import bench
import contact
import frontier
import normal_barrier
import normal_bound
import stroke_run
import intake

FILES = ('normal_barrier.py','normal_bound.py','face_progress.py','frontier.py','normal_run.py',
         'normal_tests.py','contact.py','bench.py','native_probe.py','lab.py')


def method():
    versions = stroke_run.method()
    versions.update(sources_lock(HERE/v for v in FILES))
    return versions


def save_keys(file,job,keys):
    with file.open("xb") as f:
        np.savez_compressed(f,vertices=job.free.astype('<i4'),
                **{q:key[job.free].astype('<f4') for q,key in keys.items()})
    return pin(file)


def examine(job,keys,current,output):
    began = time.perf_counter()
    collision = contact.check(job)
    if not collision["ok"]:
        return dict(status="swept_box_unproved",collision=collision)
    original = job.xyz[:,2].astype("f")
    meta = dict(collision=collision,initial_mm=job.initial,reference_faces=len(job.patch),
        reference_key="base",mean_normal_initial_deg=job.statistics(original)["mean_angle_to_target_deg"])
    store = {}
    for label in ("A","B","E"):
        meta[label] = frontier.assess_normals(job,original,keys[label],0.)
    for label,origin in (("D",original),("from_scalar",keys["A"])):
        y,row = frontier.test(job,origin,0.)
        need(row["orientation"]["ok"] and not row["orientation"]["worse"])
        store[label]=y
        row['eligibility'] = normal_barrier.propagate(job,origin)
        need(normal_bound.exact(job,origin,y,row["money"])==row["proof"])
        started = time.perf_counter()
        if row['accepted']:
            row['visibility'] = stroke_run.endpoint(job,current,y)
        else:
            row['visibility'] = dict(ok=True,unchanged=True)
        row['visibility_s'] = time.perf_counter()-started
        row['can_reach'] = ("constructive" if row["proof"]["proved_gain_mm"]>frontier.STEP
              and row['visibility']['ok'] else
              "excluded" if row["proof"]["max_gain_mm"]<=frontier.STEP else "unknown")
        meta[label]=row
    rec = meta["D"]
    candidate,search = frontier.bracket(job,store["D"],rec)
    if candidate is not None:
        store["numerical"]=candidate
        s = search["upper_deg"]
        started = time.perf_counter()
        search["endpoint"] = rec["visibility"] if s==0 else stroke_run.endpoint(job,current,candidate)
        search["endpoint_s"] = time.perf_counter()-started
        if search["endpoint"]["ok"]:
            search["verified_upper_deg"]=s
    meta["tradeoff_only"]=search
    # Keep the D vector separate from the analytical feasibility probes.
    meta.update(keys=save_keys(output.with_suffix('.npz'),job,{"D":store.pop("D")}),
       alternatives=save_keys(output.with_name(output.name+"-analysis.npz"),job,store),
       status="checked",elapsed_s=time.perf_counter()-began,authorization=False,source_writes=0)
    return meta


def compute(root,dep,version,expected):
    native = pin(root/'NATIVE_LOCK.json')
    need(native["sha256"]==expected)
    data = loaded(native)
    verify_sources(loaded(data["formula"])["files"])
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    out = root/version
    out.mkdir()
    study = save(out/'LOCK.json',dict(analytical=True,derived_on="G/H",source=native,files=method(),
                                     no_user_assets=True,stamp=time.time_ns()))
    cases = {}
    for site,record in data["primary"].items():
        folder = (root if site[0]=="G" else root/'transfer')
        panel = loaded(record)
        current,*_ = stroke_run.prepare(folder/'trial01'/site,panel['source'])
        job,keys = bench.revisit(folder,site,panel['plans']['base'])
        row = examine(job,keys,current,out/site)
        cases[site]=save(out/(site+'.json'),dict(row,source=record))
        print(site,row["status"],row.get("D",{}).get("can_reach"),
              row.get("tradeoff_only",{}).get("verified_upper_deg"),flush=True)
    verify_sources(loaded(study)["files"])
    return save(out/'MEASURED.json',dict(comparison=study,sites=cases))


def native(root,folder,evidence,dest):
    source = pin(folder/"MEASURED.json")
    need(source['sha256']==evidence)
    dataset = loaded(source)
    study = loaded(dataset['comparison'])
    verify_sources(study["files"])
    data = loaded(study['source'])
    out = root/dest
    out.mkdir()
    cases = {}
    for site,item in dataset['sites'].items():
        row = loaded(item)
        if row["status"]!="checked" or row["D"]["can_reach"]!="constructive":
            continue
        plan = bench.inputs(root,site,data,dict(keys=row["keys"],stats=dict(key_sha=row["D"]["key_sha"])))
        need(plan["methods"]==['D'])
        cases[site]=bench.one(root,out/site,site,source,plan)
    return save(out/'SUMMARY.json',dict(hosts=cases,lock=source))


if __name__=="__main__":
    ensure_isolated()
    mode,path,other,*args = sys.argv[1:]
    print(dict(compute=compute,native=native)[mode](Path(path).resolve(strict=True),
                                 Path(other).resolve(strict=True),*args))
