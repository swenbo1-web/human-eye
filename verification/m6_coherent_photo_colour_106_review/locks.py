"""Validate the prediction/score boundary and witnesses in the sealed 106 records."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
from zipfile import ZipFile

import numpy as np
from engineering import ROOT, A, B, B1, checked, read, wire

PRIOR=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
TREE=Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
PIN="dcba9c1f087585df5c54806f0739b0f0f3052d0e"
TASK="94e6947899d1aef0f6c42950aa5c96709b672e9c"
RULE="docs/M6_PLUGIN_COHERENT_PHOTO_COLOUR_106_TASK.md"
LOCK="077be865c5275c51b11e0c6cf0be7f729e5dcfb365b9062989b19b8262b886fd"


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def score_identity():
    path=ROOT/"fixture/SCORING_LOCK.json"
    lock=read(path)
    assert sha(path)==LOCK
    assert lock["base"]=="c9d1d1180259e2dec707d7f3e152b7b220f9f26b" and lock["product_A"]==A
    assert lock["contract"]==TASK and lock["working_head_at_freeze"]==B1
    assert sha256(subprocess.check_output(["git","show",TASK+":"+RULE])).hexdigest()==lock["sha256_contract"]
    for key, expected in lock["private_manifests_as_reported_by_custodian_only"].items():
        prefix,rest=key.split("/")
        assert sha((ROOT if prefix=="106" else PRIOR)/"vault"/rest)==expected
    archive=checked(lock["immutable_copy"])
    locked={checked(k).relative_to(TREE).as_posix():k["sha256"] for k in lock["scripts"]}
    assert len(locked)==len(lock["scripts"])==88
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
    clocks=[freeze["unix_ns"],proof["frozen_unix_ns"],stamp["unix_ns"]]
    stages={}
    for file,product in [("FIRST_LOCK",B1),("B_LOCK",B),("TEST_LOCK",B)]:
        path=ROOT/(file+".json")
        rec=read(path)
        assert rec["commit"]==product==read(checked(rec["product"]))["product"]["commit"]
        assert rec["files"]["operative"]["sha256"]==rec["files"]["first_score"]["sha256"]==LOCK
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
                assert v["images"][role]==value["surround_reference"]["views"][role]["rgb_sha256"]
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
        scores.append(dict(folder=p.parent.name,observed=p.stat().st_mtime_ns,seconds=proc["wall_s"]))
    clocks.append(min(s["observed"] for s in scores))
    assert all(a<b for a,b in zip(clocks,clocks[1:]))
    ar=np.load(PRIOR/"vault/artec.npz")["yx"]
    new=np.load(ROOT/"vault/new.npz")["yx"]
    assert not set(map(tuple,ar)) & set(map(tuple,new))
    baseline=read(ROOT/"engineering/A_REPLAY.json")
    historical={}
    for row in baseline["records"]:
        tx,rx=map(checked,row["wire"])
        assert tx.parent==rx.parent and tx.is_relative_to(PRIOR)
        original=list(wire(tx.parent))
        q,=[v for v in original if v[1].get("compare_surround_reference")]
        assert len(q[2]["footprint"]["proposed"])==row["proposed"]
        historical[row["case"]]=dict(calls=len(original),proposal=row["proposed"],reason=q[2]["reason"])
    assert sum(r["calls"] for r in historical.values())==12
    return dict(lock_sha256=LOCK,checked_scripts=len(locked),script_byte_mismatches_vs_delivery=diff,
                checked_public_pins=len(proof["data"]),binaries=len(proof["runtime"]["binaries"]),
                order_ns=dict(zip(["specimen","scoring","start","first","development","authorized","released",
                                   "test","earliest_scoring_record"],clocks)),forecasts=stages,scored=scores,
                new_and_old_artec_texels_in_common=0,previous_arm_replay=historical,
                limits="Local records and file times. No claim about OS-wide secrecy or an external timestamp.")


if __name__=="__main__":
    report=pins()
    print(report["script_byte_mismatches_vs_delivery"])
    Path(__file__).with_name("LOCKS.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
