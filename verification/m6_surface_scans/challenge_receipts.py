"""Isolate the harness path error from source and evidence refusals.

Only a stage that failed opening the log in exclusive mode before spawning a
child can launch here. Use the actual first folder for the already delivered slot.
No path, ticket or byte of any earlier measurement is moved or edited.
"""
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (need,save,read,pin,verify,loaded,ensure_isolated,verify_sources,sources_lock,HERE)
import challenge
import lab
import bench
import intake
import cones


class Sessions:
    def __init__(self,trial):
        self.trial=trial

    def __truediv__(self,site):
        return self.trial if site=="J021" else self.trial/site


class Layout:
    """Read the existing subprocess outputs and write only in the separate audit folder."""
    def __init__(self,root,dest):
        self.trial=Sessions(root/"trial01")
        self.dest=dest

    def __truediv__(self,role):
        need(role in ("trial01","results"))
        return self.trial if role=="trial01" else self.dest


def pending(root,expected):
    folder=root/"challenge"
    trial=folder/"trial01"
    ref=pin(trial/"MEASURED.json")
    need(ref['sha256']==expected)
    received=loaded(ref)
    verify_sources(loaded(received['lock'])["files"])
    initial=pin(folder/"results/PREDICTIONS.json")
    need(loaded(initial)["index"]==ref)
    need(not loaded(pin(folder/"physical/SUMMARY.json"))["hosts"])
    first,misses,stops=[],[],[]
    for site,p in received["cases"].items():
        row=loaded(p)
        if row['stage']=="source":
            need("topology_mismatch" in (trial/site/'sources/factory.log').read_text(encoding='utf-8'))
            need(loaded(received["lock"])["locations"][site]['unordered_repeats']>0)
            stops.append(site)
        elif row['stage']=="closed":
            first.append(site)
            slot=row["receipts"]["base"]
            need(verify(slot["launcher"]["log"])==trial/"base.log" and verify(slot["receipt"])==trial/"base/RESULT.json")
            need(loaded(row["plans"])["jobs"]["base"]==slot["issue"])
            copy=read(trial/'base/PLAN.json')["current"]
            source=loaded(loaded(slot["issue"])["current"])["current"]["source"]
            need(verify(copy).read_bytes()==verify(source).read_bytes())
        else:
            need(row['stage']=="measurement" and row["reason"].startswith("[Errno 17] File exists:")
                 and "base.log" in row["reason"] and "receipts" not in row)
            need(not any((trial/site/k).exists() for k in ("base","base.log","base.receipt.json")))
            verify(loaded(row["plans"])["jobs"]["base"])
            misses.append(site)
    need(len(stops)==5 and first==["J021"] and len(misses)==24)
    scope=folder/'recovery01'
    scope.mkdir()
    return save(scope/"RECOVERY.json",dict(source=ref,initial=initial,kept=first,refused=stops,never_launched=misses,
        method=sources_lock([HERE/'challenge_receipts.py']),time_ns=time.time_ns()))


def record(root,expected):
    folder=root/"challenge"
    trial=folder/"trial01"
    receipt=pin(folder/'recovery01/RECOVERY.json')
    need(receipt['sha256']==expected)
    guide=loaded(receipt)
    verify_sources(guide["method"])
    raw=loaded(guide["source"])
    input_data=loaded(raw["lock"])
    verify_sources(input_data["files"])
    completed={}
    t0=time.perf_counter()
    for site,p in raw['cases'].items():
        if site not in guide["never_launched"]:
            completed[site]=p
            continue
        job=loaded(p)
        start=time.perf_counter()
        slot=lab.capture(trial/site,job,"base")
        need(slot["issue"]==loaded(job["plans"])["jobs"]["base"])
        row=dict(job,stage="closed",receipts={"base":slot},initial=p,actual_s=time.perf_counter()-start)
        completed[site]=save(folder/'recovery01'/(site+'.json'),row)
        print(site,round(row['actual_s'],2),flush=True)
    verify_sources(input_data["files"])
    verify_sources(guide['method'])
    return save(folder/'recovery01/MEASURED.json',dict(lock=raw['lock'],recovery=receipt,
           cases=completed,elapsed_s=time.perf_counter()-t0))


def solve(root,expected,package):
    base=root/'challenge'
    scope=base/'recovery01'
    src=pin(scope/'MEASURED.json')
    need(src['sha256']==expected)
    raw=loaded(src)
    lock=loaded(raw["lock"])
    verify_sources(loaded(raw["recovery"])["method"])
    verify_sources(lock["files"])
    cones.runtime(Path(package).resolve(strict=True))
    intake.install(loaded(lock['deployment']))
    dest=scope/'results'
    dest.mkdir()
    cases={}
    paths=Layout(base,dest)
    for site,ref in raw["cases"].items():
        before=time.perf_counter()
        r=challenge.case(paths,site,ref)
        t=time.perf_counter()-before
        cases[site]=save(dest/(site+'.json'),dict(r,elapsed_s=t))
        print(site,r["status"],r.get("post",{}).get("D",{}).get("can_reach",r.get("reason")),round(t,2),flush=True)
    verify_sources(lock["files"])
    return save(dest/'PREDICTIONS.json',dict(index=src,sites=cases))


def physical(root,expected):
    base=root/'challenge'
    scope=base/'recovery01'
    pointer=pin(scope/'results/PREDICTIONS.json')
    need(pointer["sha256"]==expected)
    evidence=loaded(pointer)
    stamp=loaded(evidence["index"])["lock"]
    verify_sources(loaded(stamp)["files"])
    verify_sources(loaded(loaded(evidence['index'])['recovery'])['method'])
    output=scope/'physical'
    output.mkdir()
    items={}
    paths=Layout(base,scope/'results')
    for site,record in evidence['sites'].items():
        item=loaded(record)
        if item['status']!='checked' or item["post"]["D"]["can_reach"]!="constructive":
            continue
        job,keys=bench.revisit(paths,site,item['prior'])
        plan=challenge.normal_run
        import numpy as np
        with np.load(verify(item["post"]["keys"]),allow_pickle=False) as z:
            need(np.array_equal(z['vertices'],job.free))
            y=job.xyz[:,2].astype("f")
            y[job.free]=z['D']
        keep={k:keys[k] for k in ('A','E','B')}
        keep["D"]=y
        sig={k:challenge.hashed(v.tobytes()) for k,v in keep.items()}
        need(sig["D"]==item["post"]["D"]["key_sha"])
        bundle=plan.save_keys(output/(site+'.npz'),job,keep)
        pair=loaded(loaded(loaded(item['input'])['registration'])['input'])
        files=base/'trial01'/site/'sources'
        sources=[pin(files/role/'SOURCE.json') for role in ('current','base')]
        for key,f in zip(('current','historical'),sources):
            need(all(pair['sources'][key][a]==loaded(f)[a] for a in ('source','native')))
        fields=dict(experiment="axial_self_generated",site=site,formula=stamp,source=record,
              current=sources[0],target=sources[1],active=np.flatnonzero(job.moving).tolist(),
              free=job.free.tolist(),worker=pin(HERE/'native_probe.py'),render=True,
              methods=list(keep),keep='D',keys=bundle,signatures=sig)
        items[site]=bench.one(root,output/site,site,pointer,fields)
    return save(output/'SUMMARY.json',dict(hosts=items,lock=pointer))


if __name__=="__main__":
    ensure_isolated()
    mode,path,*args=sys.argv[1:]
    call=dict(pending=pending,record=record,solve=solve,physical=physical)[mode]
    print(call(Path(path).resolve(strict=True),*args))
