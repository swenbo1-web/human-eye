"""Register, run and seal the four physical 015 cells and one optional diagnostic."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import PYTHON, read
from engine import artifact, edit, read_blend
from fixture import CYCLE, BASE, ACQ, PRIVATE, ARCHIVE_SHA, OBJ_SHA, FIXTURE, exact, fresh, load_npz, neutral_render, require, store_npz
from fit import public_model_spec, synthetic_preflight
from solve_public import LOCALIZER
import numpy as np

CONTRACT="f111ab8cbde9c7f6043d39c741b77ede7c5de3dd:docs/M6_CONSTRAINED_REPAIR_015_TASK.md"
CELLS=("normal_A","normal_B","damage_A","damage_B")


def register():
    start=time.perf_counter()
    archive,mesh=(artifact(ACQ/name) for name in ("crumpleddevelopable.zip","CrumpledDevelopable.obj"))
    if (archive["sha256"],mesh["sha256"],archive["bytes"],mesh["bytes"])!=(ARCHIVE_SHA,OBJ_SHA,189591,28356):
        raise ValueError("fixed_author_source_changed")
    with ZipFile(require(archive)) as z:
        if z.read("CrumpledDevelopable.obj")!=require(mesh).read_bytes():
            raise ValueError("local_OBJ_not_the_exact_official_member")
    old=artifact(PRIVATE/"legacy_reproduction/RESULT.json")
    old_data=read(require(old))
    if not old_data.get("status") in ("exact_numeric_reproduction",):
        raise ValueError("legacy_reference_reproduction_required")
    contract=subprocess.check_output(["git","show",CONTRACT],cwd=HERE.parents[1])
    if (HERE/"CONTRACT.md").read_bytes()!=contract:
        raise ValueError("fixed_015_contract_changed")
    previous=subprocess.run(["git","grep","-i","-l","crumpleddevelopable\\|crumpled developable",BASE,
        "--","verification/m6*","docs/M6*"],cwd=HERE.parents[1],capture_output=True,text=True)
    if previous.returncode not in (0,1):
        raise RuntimeError("lineage_check_failed_"+previous.stderr)
    fresh("PLAN.json",dict(cycle_id=CYCLE,baseline=BASE,epoch=time.time(),contract=artifact(HERE/"CONTRACT.md"),
        legacy=old,source=dict(name="Crumpled Developable",author="Keenan Crane",license="CC0-1.0",
            archive=archive,mesh=mesh,author_URL="https://www.cs.cmu.edu/~kmcrane/Projects/ModelRepository/index.html",
            old_M6_literal_source_path_hits=previous.stdout.splitlines(),
            archive_URL="https://www.cs.cmu.edu/~kmcrane/Projects/ModelRepository/crumpleddevelopable.zip"),
        code=[artifact(p) for p in sorted(HERE.glob("*.py"))], inherited_workers=artifact(HERE/"WORKER_SOURCES.json"),
        fixture=FIXTURE,localizer=LOCALIZER,fit=public_model_spec(),weights={"A":0.,"B":1.},
        frame_order=["near_normal","oblique"],nearest_reference_role="near_normal",cells=list(CELLS),
        support_min=.30,normal_limit=.014506080599458708,max_loss_pp=.02,
        registration_notes="One same-side connected context from the more populated of the two fixed marker-face side components; tie by original face row. Main solver inputs omit normal target, true support, synthetic center/radius and OBJ/UV. Both methods share public location, initial model, bounded solver and support taper. Only B gets a nonzero normalized marked-angle residual.",
        diagnostic_policy="At most once, only if neither public damage repair passes. B fixed model plus a true-ID mask; use no target coordinate or magnitude. Main outputs fixed and assessed first.",
        budget=dict(assets=1,regions=1,damage=1,main_cells=4,model=0,training=0,new_paid_API=0,deployment=0),
        wall_s=time.perf_counter()-start))
    print(dict(status="registered",PLAN=artifact(HERE/"PLAN.json")))


def plan_record():
    plan=read("PLAN.json")
    if plan["cycle_id"]!=CYCLE or plan["baseline"]!=BASE or plan["fit"]!=public_model_spec():
        raise ValueError("unexpected_new_fit_registration")
    for x in (*plan["code"],plan["contract"],plan["inherited_workers"]):
        require(x)
    return plan


def preflight():
    plan_record()
    report=synthetic_preflight()
    fresh("FIT_PREFLIGHT.json",report)
    print(report)


def run_solver(condition,method,path,diagnostic):
    argv=[str(PYTHON),"-I","-B","-X","utf8",str(HERE/"solve_public.py"),
        "--case",str(PRIVATE/"public"/condition),"--output",str(path),"--method",method]
    if diagnostic:
        argv+=["--diagnostic"]
    start=time.perf_counter()
    proc=subprocess.run(argv,cwd=path,capture_output=True,timeout=180)
    (path/"solve.stdout.log").write_bytes(proc.stdout)
    (path/"solve.stderr.log").write_bytes(proc.stderr)
    fresh(path/"SOLVE_PROCESS.json",dict(command=argv,returncode=proc.returncode,wall_s=time.perf_counter()-start))
    if proc.returncode:
        raise RuntimeError("owned_cell_process_failed_"+proc.stderr.decode("utf8","replace"))
    return artifact(path/"SOLVE.json")


def apply_saved(cell,label,solve_ref,output):
    solved=read(require(solve_ref))
    initial=cell["initial"]
    old=load_npz(initial["readback"])
    payload=solved["payload"]
    allowed=require(cell["public_packet"])
    result=edit(require(initial["blend"]),require(payload),allowed,output/"saved",label+"_edit")
    actual=read_blend(require(result["blend"]),output/"reopened",label+"_reopen")
    exported=load_npz(actual["readback"])
    submitted=load_npz(payload)
    old_native=old["vertices_local"]
    expected=old_native.copy()
    vectors=submitted["displacements_world"]
    active=np.any(vectors!=0,axis=1)
    idx=submitted["source_ids"][active]
    target=old["vertices_world"][idx]+vectors[active]
    invert=np.linalg.inv(old["matrix_world"])
    expected[idx]=(target@invert[:3,:3].T+invert[:3,3]).astype(np.float32)
    if not exact(exported["vertices_local"],expected):
        raise ValueError("independent_edit_reopen_changed_native_rows_unexpectedly")
    views=[row["camera"]["specification"] for row in cell["reference"]]
    recorded=neutral_render(require(actual["blend"]),views,output/"images",label+"_views")
    return dict(candidate=actual,writer=result,payload=payload,rendered=recorded["views"],render_evidence=recorded["trace"],
        actual_native_changed=int(np.any(old_native.view(np.uint32)!=expected.view(np.uint32),axis=1).sum()))


def bind_cell(label,condition,method,cell,*,oracle=None):
    output=PRIVATE/"runs"/label
    output.mkdir(parents=True,exist_ok=False)
    if oracle is not None:
        store_npz(output/"oracle_mask.npz",support_ids=oracle)
    solve_ref=run_solver(condition,method,output,oracle is not None)
    applied=apply_saved(cell,label,solve_ref,output)
    result=dict(condition=condition,method=method,public_packet=cell["public_packet"],spec=cell["spec"],
        initial=cell["initial"],solve=solve_ref,reference=cell["reference"],current=cell["current"],solve_process=artifact(output/"SOLVE_PROCESS.json"),**applied)
    fresh(output/"CELL.json",result)
    return result


def main_grid():
    plan_record()
    prepared=read("PREPARED.json")
    start,cpu=time.perf_counter(),time.process_time()
    results={}
    for label in CELLS:
        condition,method=label.split("_")
        results[label]=bind_cell(label,condition,method,prepared["cases"][condition])
    fresh("MAIN_FREEZE.json",dict(cycle_id=CYCLE,status="four_main_cells_frozen",epoch=time.time(),
        plan=artifact(HERE/"PLAN.json"),truth_descriptor=prepared["truth_descriptor"],marker=prepared["marker"],
        nearest_reference_role="near_normal",cells=results,wall_s=time.perf_counter()-start,CPU_s=time.process_time()-cpu))
    print(dict(status="sealed",cells={key:read(require(row["solve"]))["status"] for key,row in results.items()}))


def diagnose():
    plan_record()
    lock=read("MAIN_FREEZE.json")
    result=read("RESULTS.json")
    allow=result.get("diagnostic_required")
    if allow is not True or lock["status"]!="four_main_cells_frozen":
        raise ValueError("true_support_stage_only_after_failed_sealed_main_repairs")
    target=read(require(lock["truth_descriptor"]))
    support=load_npz(target["target"])["support_ids"]
    prepared=read("PREPARED.json")
    start=time.perf_counter()
    run=bind_cell("diagnostic_B","damage","B",prepared["cases"]["damage"],oracle=support)
    fresh("DIAGNOSTIC_FREEZE.json",dict(cycle_id=CYCLE,status="diagnostic_frozen",epoch=time.time(),
        main=artifact(HERE/"MAIN_FREEZE.json"), main_results=artifact(HERE/"RESULTS.json"),
        cell=run,wall_s=time.perf_counter()-start))
    print(dict(status="diagnostic_frozen",support_points=len(support)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("register","preflight","grid","diagnose"))
    args=p.parse_args()
    {"register":register,"preflight":preflight,"grid":main_grid,"diagnose":diagnose}[args.phase]()
