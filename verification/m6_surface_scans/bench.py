"""Local scratch experiment driver and independent endpoint / image census."""
from collections import Counter
from pathlib import Path
import math
import sys
import time
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (need,save,read,pin,loaded,verify,HERE,sources_lock,verify_sources,
                   ensure_isolated,hashed)
import lab
from stroke_run import load_problem
import trajectory
import duality

BASE_ROLES = ('base','split','smooth')


def reopen(problem,source):
    job = load_problem(loaded(problem["request"]),loaded(problem["input"]),source)
    q = {}
    with np.load(verify(problem["keys"]),allow_pickle=False) as z:
        need(np.array_equal(z["vertices"],job.free))
        for name in z.files:
            if name=="vertices":
                continue
            key = job.xyz[:,2].astype('f')
            key[job.free] = z[name]
            need(hashed(key.tobytes())==problem[name]["stats"]["key_sha"])
            q[name] = key
    return job,q


def revisit(folder,site,row):
    mid = read(folder/'trial01'/site/'base/workspace/PROFILE.json')["profile"]["stations"][2]["point"]
    return reopen(row,mid)


def seal_both(root,expected):
    formula = pin(root/'FORMULA.json')
    need(formula["sha256"]==expected)
    verify_sources(loaded(formula)['files'])
    blocks = {}
    index = {}
    for group in ('G','H'):
        folder = root if group=='G' else root/'transfer'
        blocks[group] = pin(folder/'stroke01/RESULTS.json')
        block = loaded(blocks[group])
        need(block['formula']==formula and block["group"]==group and len(block["applications"])==18)
        cases = {}
        for site,evidence in block['applications'].items():
            roll = loaded(evidence)['plans']
            for arm in BASE_ROLES:
                line = roll[arm]
                if line["status"]!="guarded":
                    continue
                job,q = revisit(folder,site,line)
                for name,k in q.items():
                    audit = trajectory.proof(job,k)
                    need(audit["ok"] and abs(job.statistics(k)["rms_mm"]-line[name]["stats"]["rms_mm"])<1e-13)
                upper = trajectory.uniform_limit(job,line["A"]["step"])
                need(upper==line["upper_scalar"])
                lower = duality.bounds(job,q['B'],line['multipliers'],upper.get('rational','1'))
                need(lower==line["lower"])
                for name in ('A','B','E'):
                    step = line[name]
                    need((step.get("fallback") or step["endpoint"]["ok"]) and
                         (not step.get("fallback") or np.array_equal(q['A'],q[name])))
                if arm=='base':
                    cases[site] = evidence
        index.update(cases)
    return save(root/'NATIVE_LOCK.json',dict(groups=blocks,primary=index,formula=formula,
            procedures="A, E, B. Withdraw all. Repeat and save B only. Fresh cold read, 17 slider states.",
            prospective=sources_lock([HERE/n for n in ('native_probe.py','bench.py','lab.py')]),
            stamp=time.time_ns()))


def inputs(root,site,experiment,newest=None):
    folder = root if site.startswith("G") else root/"transfer"
    version = loaded(experiment["primary"][site])['plans']['base']
    job,keys = revisit(folder,site,version)
    current = folder/'trial01'/site/'sources/current/SOURCE.json'
    target = folder/'trial01'/site/'sources/base/SOURCE.json'
    paid = loaded(version['input'])
    sources = loaded(loaded(paid['registration'])['input'])['sources']
    for name,p in zip(["current","historical"],[current,target]):
        need(sources[name]['source']==read(p)['source'])
        need(sources[name]['native']==read(p)['native'])
    data = dict(experiment="axial_self_generated",site=site,formula=experiment["formula"],
           source=experiment['primary'][site],current=pin(current),target=pin(target),
           active=np.flatnonzero(job.moving).tolist(),free=job.free.tolist(),
           worker=pin(HERE/"native_probe.py"),render=True)
    if newest is None:
        return dict(data,methods=['A','E','B'],keep='B',keys=version['keys'],
                signatures={k:version[k]["stats"]["key_sha"] for k in keys})
    return dict(data,methods=['D'],keep='D',keys=newest["keys"],signatures={"D":newest["stats"]["key_sha"]})


def one(root,folder,site,lock,plan):
    start = time.perf_counter()
    folder.mkdir()
    dep = read(root/'runtime/DEPLOY.json')
    request = save(folder/'BENCH.json',dict(plan,lock=lock))
    results = {}
    for mode in ('preview','cold'):
        lab.batch(folder,mode,dep['blender'],HERE/'native_probe.py',folder,request['sha256'],mode)
        runtime = pin(folder/(mode+'.receipt.json'))
        reply = pin(folder/(mode.upper()+'.json'))
        need(loaded(reply)['pid']==loaded(runtime)['pid'] and loaded(reply)["plan"]==request)
        results[mode] = dict(wrapper=runtime,actual=reply)
    result = dict(runs=results,elapsed_s=time.perf_counter()-start,plan=request)
    print(site,plan["keep"],round(result['elapsed_s'],3),flush=True)
    return save(folder/'RUN.json',result)


def drive(root,version,lock_sha,choice=None,prior=None):
    lock = pin(root/'NATIVE_LOCK.json')
    need(lock['sha256']==lock_sha)
    data = loaded(lock)
    verify_sources(data["prospective"])
    out = root/version
    out.mkdir()
    live = {}
    names = [choice] if choice else sorted(data['primary'])
    for site in names:
        plan = inputs(root,site,data)
        previous = root/prior/site/'RUN.json' if prior else None
        if previous and previous.is_file():
            old = pin(previous)
            need(loaded(loaded(old)["plan"])==dict(plan,lock=lock))
            live[site]=old
        else:
            live[site]=one(root,out/site,site,lock,plan)
    return save(out/'SUMMARY.json',dict(hosts=live,lock=lock,comparison_only=bool(choice)))


def rgba(file):
    with Image.open(verify(file)) as img:
        need(img.format=="PNG" and img.size==(640,640))
        img.load()
        return np.array(img.convert("RGB"),dtype=np.int16)


def evaluate_view(start,after,target):
    """Count RGB max differences and error to the registered target under identical lights."""
    a,b,c = [rgba(k) for k in (start,after,target)]
    dm = abs(a-b)
    u,v = abs(a-c),abs(b-c)
    d = dm.max(axis=2)
    any_gain = (v<u).any(axis=2)
    any_loss = (v>u).any(axis=2)
    return dict(peak=int(d.max()),changed=int((d>0).sum()),at_least_3=int((d>=3).sum()),
          better_only=int((any_gain&~any_loss).sum()),worse_only=int((any_loss&~any_gain).sum()),
          mixed=int((any_gain&any_loss).sum()),l1_before=int(u.sum()),l1_after=int(v.sum()),
          squared_before=int((u.astype("i")**2).sum()),squared_after=int((v.astype("i")**2).sum()))


def assess(raw):
    run = loaded(raw)
    spec = loaded(run['plan'])
    now,goal = [loaded(spec[k]) for k in ('current','target')]
    preview,cold = [loaded(run['runs'][k]["actual"]) for k in ('preview','cold')]
    need(preview['model']==cold['model'] and preview['pid']!=cold['pid'])
    verify(preview['model'])
    out = dict(elapsed_s=run['elapsed_s'],arms={},model_sha256=cold['model']['sha256'],
         payload_bytes=cold['model']['bytes'],held_vertices=preview["held"],
         held_corners=preview["held_corner_count"],samples=len(cold['samples']))
    need(out["samples"]==17)
    for name,row in preview['keys'].items():
        actual = row['on']
        need(row["withdrawal"] and not actual['different_from_predicted'] and not actual["vertex"]["held_changed"]
             and not actual["corner"]["held_changed"] and not actual["held_incident_changed"])
        cell = dict(vertex=actual['vertex'],corner=actual['corner'],changed=actual['changed'],
                    preview_s=row['seconds'],world_sha256=actual['stamps']['world'],views={})
        out['arms'][name]=cell
        for view,p in row['images'].items():
            v = evaluate_view(now['views'][view]['file'],p,goal['views'][view]['file'])
            if name==spec['keep']:
                f = cold['cold_images'][view]
                v.update(cold_same_pixels=bool(np.array_equal(rgba(f),rgba(p))),
                         cold_same_file=f['sha256']==p['sha256'])
                need(v['cold_same_pixels'])
            cell['views'][view] = v
    keep = preview['keys'][spec['keep']]['on']
    need(keep==cold["restored"] and keep==cold["samples"]["16"])
    out.update(trajectory_max_difference_mm=max(k['max_difference_mm'] for k in cold['samples'].values()),
               changed_weights=sum(bool(k["different_from_predicted"]) for k in cold["samples"].values()))
    for k in cold["samples"].values():
        need(not k["vertex"]["held_changed"] and not k["corner"]["held_changed"] and
             not k["held_incident_changed"] and not k["held_moved"])
    return out


def score(folder):
    data = pin(folder/'SUMMARY.json')
    result = {key:assess(v) for key,v in loaded(data)['hosts'].items()}
    return save(folder/'NATIVE.json',dict(summary=data,measured=result))


if __name__=='__main__':
    ensure_isolated()
    mode,root,*args = sys.argv[1:]
    path = Path(root).resolve(strict=True)
    print(dict(seal=seal_both,drive=drive,score=score)[mode](path,*args))
