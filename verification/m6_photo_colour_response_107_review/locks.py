"""Validate the prediction/score boundary and witnesses in the sealed 107 records."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
from zipfile import ZipFile

import numpy as np
from engineering import ROOT, A, B, checked, read, wire

PRIOR=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
SIX=Path("D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
TREE=Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
PIN="c4ce663e15f621b1dbb8477d7f9dfcf7ff2a3619"
TASK="d865ed0784bc6a0b3eb3afbd03a09f91bd627a90"
RULE="docs/M6_PLUGIN_PHOTO_COLOUR_RESPONSE_107_TASK.md"
LOCK="3228bb9dfcf410f6e6e363307ed638adbcf5cdde1de3c0b457dd36a20bff3399"


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def score_identity():
    path=ROOT/"fixture/SCORING_LOCK.json"
    lock=read(path)
    assert sha(path)==LOCK
    assert lock["base"]=="dcba9c1f087585df5c54806f0739b0f0f3052d0e" and lock["product_A"]==A
    assert lock["contract"]==TASK and lock["working_head_at_freeze"]=="dcba9c1f087585df5c54806f0739b0f0f3052d0e"
    assert sha256(subprocess.check_output(["git","show",TASK+":"+RULE])).hexdigest()==lock["sha256_contract"]
    for key, expected in lock["private_manifests_as_reported_by_custodian_only"].items():
        prefix,rest=key.split("/")
        assert sha({"105":PRIOR,"106":SIX,"107":ROOT}[prefix]/"vault"/rest)==expected
    archive=checked(lock["immutable_copy"])
    locked={checked(k).relative_to(TREE).as_posix():k["sha256"] for k in lock["scripts"]}
    assert len(locked)==len(lock["scripts"])==103
    with ZipFile(archive) as z:
        assert len(z.namelist())==len(locked) and set(z.namelist())==set(locked)
        for name,digest in locked.items():
            assert sha256(z.read(name)).hexdigest()==digest
    later=[]
    for name,digest in locked.items():
        actual=sha256(subprocess.check_output(["git","show",PIN+":"+name])).hexdigest()
        if actual!=digest:
            later.append(name)
    for x in lock["data"]+lock["runtime"]["binaries"]:
        checked(x)
    return lock,locked,later


def pins():
    freeze=read(ROOT/"vault/FREEZE.json")
    for k in ("rule","input","qualified","score","indices","prepared"):
        checked(freeze[k])
    for row in freeze["files"]:
        assert sha(Path(row["path"]))==row["sha256"]
    proof,locked,diff=score_identity()
    stamp=read(ROOT/"START.json")
    assert stamp["pins"]["fixture/SCORING_LOCK.json"]==LOCK
    for name,digest in stamp["pins"].items():
        assert sha(ROOT/name)==digest
    clocks=[freeze["unix_ns"],proof["frozen_unix_ns"],stamp["frozen_unix_ns"]]
    stages={}
    for file,product in [("B_LOCK",B),("TEST_LOCK",B)]:
        path=ROOT/(file+".json")
        rec=read(path)
        assert rec["commit"]==product
        assert read(checked(rec['product']))['product']['commit']==product
        assert read(checked(rec['files']['original']))['product']['commit']==A
        assert rec["files"]["operative"]["sha256"]==LOCK
        assert rec["files"]["scoring_archive"]==proof["immutable_copy"]
        for row in rec["files"].values():
            checked(row)
        if file=="TEST_LOCK":
            auth=read(ROOT/"vault/AUTHORIZED.json")
            assert checked(auth["development_lock"])==ROOT/"B_LOCK.json"
            assert checked(rec["files"]["released"])==ROOT/"source/NEW.json"
            clocks.extend([auth["unix_ns"],checked(rec["files"]["released"]).stat().st_mtime_ns])
        for k,v in rec["outputs"].items():
            for key in ("inputs","forecast","native_readback","time"):
                checked(v[key])
            forecast=checked(v["forecast"])
            assert clocks[-1]<=forecast.stat().st_mtime_ns<=rec["frozen_unix_ns"]
            value=read(forecast)["value"]
            assert v["groups"]==value["footprint"]["coherent_support"]
            assert v["count"]==len(value["footprint"]["proposed"])
            assert bool(value.get("assessment_ref"))==v["eligible"]
            for role in ("front","oblique"):
                u=value["surround_reference"]
                assert v["final"][role]==u["views"][role]["rgb_sha256"]
                assert v["first"][role]==u.get("uniform_half",{}).get("initial_views",u["views"])[role]["rgb_sha256"]
            old=read(checked(v["A"]))["value"]
            first=old["surround_reference"]
            orig=first.get("uniform_half",{}).get("initial_views",first["views"])
            for role in ("front","oblique"):
                assert orig[role]['rgb_sha256']==v['first'][role]
            def paths(f):
                return [{field:row.get(field) for field in ('texel_top_left','native_faces','hops','from_top_left','component')}
                        for row in f["footprint"]["proposed"]]
            assert paths(old)==paths(value)
            copies=read(checked(v["inputs"]))
            assert len(copies)==7
            assert not any("vault" in str(p["source"]["path"]) for p in copies)
            assert sum(Path(p["source"]["path"]).suffix==".png" for p in copies)==4
            tasks=list(forecast.parent.rglob("RENDER_REQUEST.json"))
            for task in tasks:
                payload=read(task)
                assert "vault" not in str(payload).lower()
                assert "healthy" not in str(payload).lower()
            stages[v["id"]]=dict(key=k,observed=forecast.stat().st_mtime_ns,accepted=v["eligible"],
                                 registered=len(copies),renderer_requests=len(tasks),step=v["groups"]["components"][0])
        clocks.append(rec["frozen_unix_ns"])
    scores=[]
    for p in sorted((ROOT/"fixture").glob("*_001/DIAGNOSTIC.json")):
        witness=read(p)
        proc=read(p.with_name("PROCESS.json"))
        for x in (witness["script"],proc["script"]):
            assert locked[checked(x).relative_to(TREE).as_posix()]==x["sha256"]
        assert proc["reaped"] and not proc["terminated"] and proc["exit_code"]==0
        sample=witness['actual_case']
        receipt=witness['private_scoring']['vault_receipt']
        verified=checked(receipt)
        assert verified.is_relative_to({'fresh':ROOT,'new':SIX}.get(sample,PRIOR)/'vault')
        start=p.with_name('JOB.json').stat().st_mtime_ns
        scores.append(dict(folder=p.parent.name,sample=sample,vault=receipt['sha256'],job=start,
                           observed=p.stat().st_mtime_ns,seconds=proc["wall_s"]))
    # The order requirement on the two locked unseen outputs applies to fresh.
    # Explicitly report any earlier independent scores. Do not claim a global lock.
    early=[r['folder'] for r in scores if r['observed']<clocks[-1]]
    assert early==['B_new_001'] and min(r['job'] for r in scores)>clocks[3]
    fresh=[r for r in scores if r['sample']=='fresh']
    assert {r['folder'] for r in fresh}=={'A_fresh_001','B_fresh_001'}
    clocks.append(min(s["job"] for s in fresh))
    assert all(a<b for a,b in zip(clocks,clocks[1:]))
    ar=np.load(PRIOR/"vault/artec.npz")["yx"]
    new=np.load(ROOT/"vault/new.npz")["yx"]
    old=np.load(SIX/"vault/new.npz")["yx"]
    assert not (set(map(tuple,ar))|set(map(tuple,old))) & set(map(tuple,new))
    baseline=read(ROOT/"engineering/A_REPLAY.json")
    historical={}
    for label,row in baseline["records"].items():
        paths={checked(p).name:checked(p) for p in row["wire"]}
        tx,rx=paths["TX.jsonl"],paths["RX.jsonl"]
        assert tx.parent==rx.parent and tx.is_relative_to(SIX)
        original=list(wire(tx.parent))
        q,=[v for v in original if v[1].get("compare_surround_reference")]
        assert q[2]["footprint"]["proposed"]==row["proposed"]
        historical[label]=dict(calls=len(original),proposal=len(row["proposed"]),reason=q[2]["reason"])
    assert sum(r["calls"] for r in historical.values())==14
    replayed=0
    for row in baseline['controls'].values():
        paths={checked(p).name:checked(p) for p in row['wire']}
        if 'TX.jsonl' in paths:
            tx=paths['TX.jsonl']
            assert tx.is_relative_to(SIX)
            replayed+=len(list(wire(tx.parent)))
    assert replayed==baseline['control_prior_calls']
    return dict(before_test_lock=early,baseline_controls=replayed,lock_sha256=LOCK,checked_scripts=len(locked),script_byte_mismatches_vs_delivery=diff,
                checked_public_pins=len(proof["data"]),binaries=len(proof["runtime"]["binaries"]),
                order_ns=dict(zip(["specimen","scoring","start","development","authorized","released",
                                   "test","earliest_fresh_scoring_job"],clocks)),forecasts=stages,scored=scores,
                new_and_old_artec_texels_in_common=0,previous_arm_replay=historical,
                limits="Local records and file times. No claim about OS-wide secrecy or an external timestamp.")


if __name__=="__main__":
    report=pins()
    print(report["script_byte_mismatches_vs_delivery"])
    Path(__file__).with_name("LOCKS.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
