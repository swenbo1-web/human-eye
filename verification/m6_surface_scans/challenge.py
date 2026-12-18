"""Preregistered third set, one prescribed target per surface, no user files."""
import datetime
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (ensure_isolated,HERE,GEN,BASE,HOST,HARNESS,need,pin,save,read,loaded,verify,
                   verify_sources,sources_lock,hashed)
import normal_run
import lab
import obtain
import decode
import specimens
import stroke_run
import intake
import ledger
import partial_ledger
import bench
import cones

SEED = 83046512
LENGTHS = [(87840,87886),(80344,80344),(77368,77368),(88556,88559),(77820,77820),
           (93184,93184),(95554,95554),(80909,80909),(76908,76908),(77168,77168)]
ZERO = [301,0,0,14,0,3677,3691,0,0,0]
SOURCES = {"challenge_sources.json":"48f747ca9bcf17bd42a3348fcebaf7fd31dc4f05626c76742239d82d1ae6ea96",
           "challenge_extra.json":"4d65d8478216a20a88622440151ff3995b2bc9136a605b34f8fa72cd4318569f"}


def entries():
    collection = {}
    for n,stamp in SOURCES.items():
        need(hashed((HERE/n).read_bytes().replace(b"\r\n",b"\n"))==stamp)
        for r in read(HERE/n):
            need(r["name"].replace("_","").isalpha() and r["name"] not in collection)
            need(r["url"].startswith("https://3d-api.si.edu/content/document/3d_package:"+r["id"]+"/"))
            need(r["url"].endswith("1024-low.glb") and r["bytes"]<5000000)
            collection[r["name"]]=r
    need(len(collection)==10)
    return collection


def lock(root):
    dest = root/"challenge"
    dest.mkdir()
    sources = {}
    for name,row in entries().items():
        source = pin(root/'challengeinputs'/(name+".glb"))
        need(source['bytes']==row['bytes'] and source['sha256']==row['sha256'])
        sources[name]=source
    files = normal_run.method()
    files.update(sources_lock([HERE/k for k in (
        'challenge.py','challenge_factory.py','NORMAL_PLAN.md','STROKE_PLAN.md','registry.py','decode.py',
        'obtain.py','specimens.py','partial_ledger.py','ledger.py',*SOURCES)]))
    files.update(sources_lock([GEN/'generate.py',HOST/'live.py',HOST/'build_kit.py',*HARNESS.glob("*.py")]))
    dep = pin(root/'runtime/DEPLOY.json')
    need(loaded(dep)['base']==BASE)
    for k in ('installation','package','blender'):
        verify(loaded(dep)[k])
    stages = {}
    for script in ("contact","normal_tests","stroke_tests"):
        r = lab.python(dest,script,HERE/(script+".py"))
        need(r["returncode"]==0)
        stages[script]=r
    verify_sources(files)
    return save(dest/'START.json',dict(files=files,prechecks=stages,
           prefix=BASE,assets=sources,order=list(sources),native_lengths=LENGTHS,
           seed=SEED,numpy=np.__version__,python=sys.version,trial=dep,
           time_ns=time.time_ns(),case_count=30,
           method="independent validation of shape estimate, angle budgets and impossibility certificates"))


def prepare(root,expected):
    folder = root/'challenge'
    plan = pin(folder/'START.json')
    need(plan["sha256"]==expected)
    meta = loaded(plan)
    verify_sources(meta['files'])
    output = folder/'specimens'
    output.mkdir()
    decoder = decode.bridge(verify(loaded(meta['trial'])['blender']))
    rawparse = decode.parse
    decode.entries = entries
    def correct(buf):
        payload,a,b,k = rawparse(buf)
        need(hashed(buf)==meta["assets"][name]["sha256"] and a["count"]==LENGTHS[i-1][0])
        return payload,dict(a,count=LENGTHS[i-1][1]),b,k
    decode.parse = correct
    assets = {}
    positions = {}
    for i,name in enumerate(meta["order"],1):
        verify(meta["assets"][name])
        xyz,t = decode.get_mesh(root/'challengeinputs',name,decoder)
        v = xyz.astype(float)
        a,b,c = v[t].transpose(1,0,2)
        keep = np.flatnonzero((np.cross(b-a,c-a)!=0).any(axis=1))
        need(len(t)-len(keep)==ZERO[i-1])
        block = assets[name] = dict(original_triangles=len(t),omitted=ZERO[i-1],
            original_positions=len(v),raw_eligible=not ZERO[i-1],index_sha=hashed(keep.astype('<i4').tobytes()))
        try:
            groups,choices = specimens.candidates(name,v,t[keep],np.random.default_rng([SEED,i]))
        except ValueError as exc:
            for j in (1,2,3):
                positions[f"J{i:02d}{j}"]=dict(source=name,reason="blocked_during_sampling",detail=str(exc))
            continue
        block.update(rankings=choices)
        for desc,data in groups:
            k = f"J{i:02d}{desc['site']}"
            # Restore exact original stream face identity in the local map.
            data["raw_faces"]=keep[data["raw_faces"]].astype('<i4')
            desc["raw_face"]=int(keep[desc["raw_face"]])
            need(desc["raw_face"]==data["raw_faces"][desc["face_at_anchor"]])
            path=output/(k+".npz")
            with path.open('xb') as f:
                np.savez_compressed(f,**data)
            positions[k]=dict(desc,data=pin(path))
    need(len(positions)==30)
    verify_sources(meta["files"])
    (folder/'trial01').mkdir()
    return save(folder/'trial01/LOCK.json',dict(plan=plan,records=assets,locations=positions,
           order=list(positions),files=meta["files"],deployment=meta["trial"],time_ns=time.time_ns()))


def make(trial,site,spec,runtime):
    folder = trial/site
    folder.mkdir()
    src = folder/"sources"
    src.mkdir()
    result = {}
    stage = "source"
    t0 = time.perf_counter()
    if "reason" in spec:
        return save(folder/'RAW.json',dict(stage="input",reason=spec["reason"],elapsed_s=0.))
    need(verify(spec['data']).stem==site)
    plug = loaded(runtime)
    factory = HERE/'challenge_factory.py'
    build = save(src/"BUILD_PLAN.json", dict(key=site,specimen=spec['data'],shapes=["current","base"],
        deployment=runtime,installation=plug["installation"],factory=pin(factory),binary=plug["blender"]))
    result["build"]=build
    try:
        closed = lab.batch(src,"factory",plug["blender"],factory,src,build["sha256"])
        result["closed"]=save(src/"CLOSED.json",closed)
        stage = "register"
        reg = lab.python(folder,"register",HERE/"registry.py",folder,build["sha256"])
        need(reg["returncode"]==0,"registration stopped")
        result["plans"]=pin(folder/"plans/INDEX.json")
        stage = "measurement"
        result["receipts"]={"base":lab.capture(trial,result,"base")}
        stage = "closed"
    except (ValueError,OSError) as err:
        result.update(reason=str(err))
    return save(folder/'RAW.json',dict(result,stage=stage,elapsed_s=time.perf_counter()-t0))


def record(root,expected):
    trial = root/'challenge/trial01'
    stamp = pin(trial/'LOCK.json')
    need(stamp['sha256']==expected)
    meta = loaded(stamp)
    verify_sources(meta['files'])
    entries = {}
    start = time.perf_counter()
    for site in meta["order"]:
        ref = make(trial,site,meta["locations"][site],meta["deployment"])
        entries[site]=ref
        status = loaded(ref)
        print(site,status["stage"],round(status["elapsed_s"],2),flush=True)
    verify_sources(meta['files'])
    return save(trial/'MEASURED.json',dict(lock=stamp,cases=entries,elapsed_s=time.perf_counter()-start))


def case(folder,site,pointer):
    slot = loaded(pointer)
    if slot['stage']!='closed':
        return dict(status='not_issued',reason=slot['stage'],source=pointer)
    out = folder/'trial01'/site/'base'
    work = out/'workspace'
    r = slot['receipts']['base']
    if not (work/'REGION.json').is_file():
        return dict(status='not_issued',reason='session_no_result',source=pointer)
    handler = partial_ledger.partial if read(work/"PROFILE.json").get("reason")=="m6_read_refused" else ledger.inspect
    wire = handler(out,r)
    _,snap = intake.inspect(out,r)
    if not snap:
        return dict(status='no_profile',reason=wire['reason'],wire=wire,source=pointer)
    raw = pin(work/'STUDY.json')
    inp = loaded(slot['plans'])['pairs']['base']
    again,duration = intake.estimate(snap,loaded(inp))
    need(loaded(raw)==again)
    res = dict(source=pointer,wire=wire,request=raw,input=inp,reassess_s=duration)
    if again["status"]!="bounded_estimate":
        need(again["status"]=="unknown" and again["candidate"] is None)
        return dict(res,status="unissued_scope",reason=again["reason"])
    from human_eye_plugin.reference_snapshot import open_snapshot
    current,_ = open_snapshot(**snap)
    at = read(work/'PROFILE.json')["profile"]["stations"][2]["point"]
    job = stroke_run.load_problem(again,loaded(inp),at)
    need(np.array_equal(job.xyz,current.world) and np.array_equal(job.tri,current.faces))
    prior = stroke_run.solve(job,current,again,folder/'results'/(site+'-base'))
    prior.update(request=raw,input=inp)
    if prior['status']!="guarded":
        return dict(res,status="not_guarded",reason=prior['status'],prior=prior)
    check,keys = bench.revisit(folder,site,prior)
    need(np.array_equal(job.xyz,check.xyz))
    post = normal_run.examine(job,keys,current,folder/'results'/site)
    return dict(res,status=post["status"],prior=prior,post=post)


def solve(root,expected,runtime):
    folder = root/'challenge'
    measurement = pin(folder/'trial01/MEASURED.json')
    need(measurement["sha256"]==expected)
    inputs = loaded(measurement)
    lock = loaded(inputs['lock'])
    verify_sources(lock['files'])
    cones.runtime(Path(runtime).resolve(strict=True))
    intake.install(loaded(lock['deployment']))
    results = folder/'results'
    results.mkdir()
    data = {}
    for site,v in inputs["cases"].items():
        t0 = time.perf_counter()
        result = case(folder,site,v)
        t = time.perf_counter()-t0
        data[site]=save(results/(site+'.json'),dict(result,elapsed_s=t))
        print(site,result['status'],result.get('post',{}).get('D',{}).get('can_reach',result.get('reason')),
              round(t,2),flush=True)
    verify_sources(lock['files'])
    return save(results/'PREDICTIONS.json',dict(index=measurement,sites=data))


def physical(root,expected):
    folder = root/'challenge'
    pointer = pin(folder/'results/PREDICTIONS.json')
    need(pointer['sha256']==expected)
    result = loaded(pointer)
    stamp = loaded(result['index'])['lock']
    verify_sources(loaded(stamp)['files'])
    out = folder/'physical'
    out.mkdir()
    entries = {}
    for site,k in result["sites"].items():
        issue = loaded(k)
        if issue['status']!='checked' or issue["post"]["D"]["can_reach"]!="constructive":
            continue
        job,keys = bench.revisit(folder,site,issue["prior"])
        d = issue['post']
        with np.load(verify(d["keys"]),allow_pickle=False) as f:
            need(np.array_equal(f['vertices'],job.free))
            out_key=job.xyz[:,2].astype("f")
            out_key[job.free] = f["D"]
        need(hashed(out_key.tobytes())==d["D"]["key_sha"])
        keys = {k:keys[k] for k in ('A','E','B')}
        keys["D"]=out_key
        sums = {name:hashed(ids.tobytes()) for name,ids in keys.items()}
        p = normal_run.save_keys(out/(site+'.npz'),job,keys)
        pair = loaded(loaded(loaded(issue['input'])['registration'])['input'])
        files = folder/'trial01'/site/'sources'
        current,target = pin(files/'current/SOURCE.json'),pin(files/'base/SOURCE.json')
        for label,v in zip(['current','historical'],[current,target]):
            need(pair['sources'][label]['source']==loaded(v)['source'] and
                 pair['sources'][label]['native']==loaded(v)['native'])
        plan = dict(experiment="axial_self_generated",site=site,formula=stamp,source=k,current=current,
              target=target,active=np.flatnonzero(job.moving).tolist(),free=job.free.tolist(),
              worker=pin(HERE/"native_probe.py"),render=True,methods=['A','E','B','D'],keep='D',
              keys=p,signatures=sums)
        entries[site] = bench.one(root,out/site,site,pointer,plan)
    return save(out/'SUMMARY.json',dict(hosts=entries,lock=pointer))


if __name__=="__main__":
    ensure_isolated()
    mode,path,*args = sys.argv[1:]
    root=Path(path).resolve(strict=True)
    if mode=="fetch":
        obtain.entries=entries
        obtain.obtain(root/'challengeinputs')
    else:
        print(dict(lock=lock,prepare=prepare,record=record,solve=solve,physical=physical)[mode](root,*args))
