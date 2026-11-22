"""Frozen exact-enumeration plan and positive synthetic scheduling workloads."""
from pathlib import Path
import hashlib
import json
import platform
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
PRIVATE=HERE/"private"
CYCLE="M6-SHARED-CANDIDATE-TRAVERSAL-022"
BASE="f8197111a991da97b94e1275f42a344ca06f0222"
ORIGINAL_CONTRACT="0b4243f91e6c69f730eb0fd58e201ef7542bf16a"
CONTRACT="7da1793d9bade35d14bcc6bb43ea757d3bc98f34"
CONTRACT_PATH="docs/M6_SHARED_CANDIDATE_TRAVERSAL_022_TASK.md"

sys.path.insert(1,str(ROOT/"m6_local_reference_016"))
from common import PYTHON
import numpy as np

WORKLOAD_ORDER=("neutral","arms_up","reach_forward","single_arms_up","high_overlap","low_overlap")
REPETITIONS=4
PATCHES_HIGH=((15,15),(15,15),(15,15),(15,15))
PATCHES_LOW=((8,8),(22,8),(8,22),(22,22))
POSES=("neutral","arms_up","reach_forward")


def artifact(path):
    p=Path(path).resolve(strict=True)
    b=p.read_bytes()
    return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())


def verify(ref):
    p=Path(ref["path"])
    if artifact(p)!=ref:
        raise ValueError("frozen_bytes_changed")
    return p


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path,record):
    p=Path(path)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x",encoding="utf8",newline="\n") as out:
        json.dump(record,out,indent=2,ensure_ascii=False,allow_nan=False)
        out.write("\n")
    return artifact(p)


def build_pressures(level):
    """Two separate layers. Each candidate moves a distinct dyadic-height field."""
    if level not in ("high_overlap","low_overlap"):
        raise ValueError(level)
    side=32
    x,y=np.meshgrid(np.arange(side),np.arange(side),indexing="xy")
    xy=np.column_stack((x.ravel(),y.ravel())).astype(np.float64)
    planes=np.vstack((np.column_stack((xy,np.zeros(len(xy)))),
                      np.column_stack((xy+.25,np.full(len(xy),.125)))))
    faces=[]
    for iy in range(side-1):
        for ix in range(side-1):
            v0=side*iy+ix
            faces.extend(((v0,v0+1,v0+side+1),(v0,v0+side+1,v0+side)))
    f=np.asarray(faces,dtype=np.int64)
    f=np.vstack((f,f+len(xy)))
    group=np.repeat(np.arange(2),len(faces))
    ids=np.arange(len(planes),dtype=np.int64)
    patch=PATCHES_HIGH if level=="high_overlap" else PATCHES_LOW
    after=[]
    for version,(cx,cy) in enumerate(patch):
        decay=np.maximum(0,4-np.maximum(np.abs(x.ravel()-cx),np.abs(y.ravel()-cy)))
        values=planes.copy()
        values[:len(xy),2]=decay*(8+version*3)/128.
        after.append(values)
    counts=len(faces)
    pairs=len(f)*(len(f)-1)//2
    return dict(vertices=np.stack([planes,*after]),faces=f,polygon_ids=np.arange(len(f),dtype=np.int64),
        source_ids=ids,native_triangle_rows=np.tile(np.arange(len(f),dtype=np.int64),(5,1)),
        condition_order=("original","s1","s2","s3","s4"),
        groups={"lower":np.arange(counts,dtype=np.int64),"upper":np.arange(counts,len(f),dtype=np.int64)},
        domains=[dict(name="lower_self",left_group="lower",right_group="lower",
                      full_declared_pair_count=counts*(counts-1)//2,stable_pair_count=counts*(counts-1)//2,
                      outside_stable_unknown_pair_count=0),
                 dict(name="layers",left_group="lower",right_group="upper",
                      full_declared_pair_count=counts*counts,stable_pair_count=counts*counts,
                      outside_stable_unknown_pair_count=0),
                 dict(name="upper_self",left_group="upper",right_group="upper",
                      full_declared_pair_count=counts*(counts-1)//2,stable_pair_count=counts*(counts-1)//2,
                      outside_stable_unknown_pair_count=0)],
        expected_total_pair_count=pairs,group_labels=group)


def scopes():
    return {name:[["B","C"] if (k+i)%2==0 else ["C","B"] for k in range(REPETITIONS)]
            for i,name in enumerate(WORKLOAD_ORDER)}


def register():
    begin=time.perf_counter()
    current=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE).decode().strip()
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=HERE).decode().strip()
    contract=subprocess.check_output(["git","show",CONTRACT+":"+CONTRACT_PATH],cwd=HERE)
    if (current,branch)!=(BASE,"codex/m6-model-selection-001"):
        raise ValueError("wrong_022_implementation_base")
    original=subprocess.check_output(["git","show",ORIGINAL_CONTRACT+":"+CONTRACT_PATH],cwd=HERE)
    pressure={}
    for label in ("high_overlap","low_overlap"):
        loaded=build_pressures(label)
        p=PRIVATE/"synthetic"/(label+".npz")
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("xb") as file:
            np.savez_compressed(file,**{k:loaded[k] for k in ("vertices","source_ids","faces","polygon_ids")})
        pressure[label]=artifact(p)
    plan=dict(cycle_id=CYCLE,base=BASE,fixed_contract=CONTRACT,original_contract=ORIGINAL_CONTRACT,
        final_contract_sha256=hashlib.sha256(contract).hexdigest(),original_contract_sha256=hashlib.sha256(original).hexdigest(),
        real_pose_batch_order=list(WORKLOAD_ORDER),conditioning_mode="complete enumeration, never an early-witness shortcut",
        real_paired_rounds=REPETITIONS,order=scopes(),
        single_candidate="arms_up historical only; same native stable scope as the real two-candidate batch.",
        control="012 Spot A, real independent reopens; 009 replaced by revised contract; controls are never throughput evidence.",
        synthetic=dict(identities=pressure,grid=32,patch_chebyshev_support_radius=3,high_centers=PATCHES_HIGH,
            low_centers=PATCHES_LOW,distinct_version_height_coefficients=[8,11,14,17],
            notes="No copies at one amplitude; no after-results workload substitution."),
        methodology=dict(timing="Warm prepared source/tree and baseline; each invocation starts with equivalent cache. Refit, traversal, and exact classification measured.",
            memory="Peak working set from isolated worker or declared monotonic process-life profile.",
            primary="Each original real pose with two candidates. Report range and all paired deltas, retain slow results.",
            decision="Require exact equivalence and repeatable real-batch wall gain with lowered substantive work; synthetic-only benefit does not qualify.",
            retained_unknown="Every excluded native identity and invalidity removes only proof for its incident domain pairs."),
        host=dict(os=platform.platform(),python=sys.version,python_executable=str(PYTHON),numpy=np.__version__,
            thread_limits=1,filesystem_cache="normal host cache; not flushed"),
        start_utc_epoch=time.time(),initial_registration_wall_s=time.perf_counter()-begin)
    return fresh(PRIVATE/"PLAN.json",plan)


if __name__=="__main__":
    print(register()["sha256"])
