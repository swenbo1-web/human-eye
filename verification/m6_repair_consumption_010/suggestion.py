"""Invoke the fixed 009 research proposal on the active neutral copy only."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from background import run_job
from common import PYTHON,identity,read,write
from evaluate import packet
from image_inputs import image_inputs
from probe_jobs import TAGS,WORKERS,absolute,absolute_identity,candidate_results,exclusive_run,recover_prior_attempts,require,same_payload
import numpy as np

VIEWS=("forearm_side","forearm_45")
PUBLIC_VIEWS=("view1","view2")
CAMERA_KEYS=("specification","camera_matrix_world","world_to_image_affine_2_by_3","world_to_image_offset","pixel_convention")


def current_input(folder,session,state):
    public=HERE/"private/consumer_cases"/session.name
    spec=read(Path(state["source_spec"]))
    baseline_path=Path(state["initial_npz"])
    edited_path=Path(state["current_npz"])
    current=packet(edited_path)
    baseline=packet(baseline_path)
    domains=("F_source_ids","I_ids","B0_ids","B1_ids","protected_ids","local_edges")
    current.update({key:baseline[key] for key in domains})
    edges=current["local_edges"]
    ell=float(np.linalg.norm(current["vertices_world"][edges[:,0]]-current["vertices_world"][edges[:,1]],axis=1).mean())
    if not np.isfinite(ell) or ell<=0:
        raise ValueError("current_mesh_scale_unavailable")
    stored=folder/"current.npz"
    stored.parent.mkdir(parents=True,exist_ok=True)
    if not stored.exists():
        np.savez_compressed(stored,**current)
    else:
        retained=packet(stored)
        if retained.keys()!=current.keys() or any(not np.array_equal(value,retained[key]) for key,value in current.items()):
            raise ValueError("owned_suggestion_input_changed")
    owned_blend=absolute_identity(Path(state["current_blend"]))
    views=[]
    by_side={"normal":[],"current":[]}
    rows=image_inputs(public)
    for index,(native_name,alias) in enumerate(zip(PUBLIC_VIEWS,VIEWS)):
        for role,candidates in (("normal",("normal","reference","r")),("current",("current","c"))):
            source=next(row for row in rows if row["role"] in {prefix+"_"+native_name for prefix in candidates})
            camera=copy.deepcopy(source["camera"])
            camera["specification"]["name"]=alias
            bound=dict(absolute_identity(Path(source["path"])),role=role+"_"+alias,camera=camera)
            by_side[role].append(bound)
            if role=="current":
                views.append(camera["specification"])
    if state["version"]>0:
        binding=dict(blend=owned_blend,views=views)
        root=folder/"baseline_render"
        cache=root/"RENDER.json"
        if cache.exists():
            cached=read(cache)
            if cached["binding"]!=binding:
                raise ValueError("active_baseline_render_binding_changed")
            by_side["current"]=cached["images"]
            for row in by_side["current"]:
                require(row)
        else:
            prefix="s_"+session.name+"_v"+str(state["version"])+"_base"
            attempt=recover_prior_attempts(root,prefix)
            run=run_job("blender_render.py",dict(current_blend=owned_blend["path"],source_original=owned_blend["path"],
                object_name=spec["object_name"],output_dir=str(root/("images"+str(attempt))),views=views),prefix+"_"+str(attempt).zfill(2))
            by_side["current"]=[]
            for view in run["receipt"]["views"]:
                by_side["current"].append(dict(view["image"],role="current_"+view["specification"]["name"],
                    camera={key:view[key]for key in CAMERA_KEYS}))
            write(cache,dict(binding=binding,images=by_side["current"],receipt=absolute_identity(Path(run["receipt_path"]))))
    dep=HERE.parent/"m6_calibration_transfer_007"
    return dict(case_id=folder.name,cycle_id="M6-REPAIR-CONSUMPTION-010",unit=spec["unit"],ell=ell,
        view_names=list(VIEWS),views=views,initial=dict(blend=owned_blend,packet=absolute_identity(stored)),original=owned_blend,
        images=by_side,domains={key:len(current[field])for key,field in (("F","F_source_ids"),("I","I_ids"),("B0","B0_ids"),("B1","B1_ids"))},
        correspondence_reference=absolute_identity(dep/"correspondence.py"),RGB_decoder_reference=absolute_identity(dep/"image_inputs.py"),
        probe_RGB_decoder_reference=absolute_identity(HERE/"fast_png.py"))


def measured(folder,phase,script):
    prefix="s_"+folder.name+"_"+phase+"_"
    elapsed=len(list((HERE/"private/measured").glob(prefix+"*.json")))
    label=prefix+str(elapsed).zfill(2)
    subprocess.run([str(PYTHON),"-I","-B","-X","utf8",str(HERE/"run_measured.py"),"--label",label,script,"--case",str(folder)],
        cwd=HERE.parents[1],capture_output=True,check=True)
    return absolute_identity(HERE/"private/measured"/(label+".json"))


def perturbations(folder,source):
    step=.08*source["ell"]
    with np.load(require(read(folder/"WEIGHTS.json")["fields"]),allow_pickle=False)as arrays,          np.load(require(source["initial"]["packet"]),allow_pickle=False)as actual:
        ids,values=arrays["source_ids"],arrays["weights"]
        chosen=ids[values>0]
        if not len(chosen):
            chosen=np.asarray([actual["I_ids"].min()],dtype=ids.dtype)
    directory=folder/"probe"
    rows=[]
    for index,tag in enumerate(TAGS):
        axis,sign=index//2,1 if index%2==0 else -1
        delta=np.zeros((len(chosen),3),dtype=np.float64)
        delta[:,axis]=sign*step*values[chosen]
        output=directory/tag
        payload=output/"delta.npz"
        same_payload(payload,chosen,delta)
        rows.append(dict(tag=tag,axis=axis,sign=sign,directory=str(output),operation_id="probe_"+tag,
            initial_blend=source["initial"]["blend"],initial_packet=source["initial"]["packet"],payload=absolute_identity(payload),
            output_blend=str(output/"model.blend"),object_name="surface",source_original=source["original"]["path"],views=source["views"]))
    workers={kind:absolute_identity(HERE/name)for kind,name in WORKERS.items()}
    binding=dict(candidates=rows,workers=workers,original=source["original"],input_binding=absolute_identity(folder/"INPUTS.json"))
    digest=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    prefix="s_"+folder.name+"_probe"
    attempt=recover_prior_attempts(directory,prefix)
    label=prefix+"_"+str(attempt).zfill(2)
    run=run_job("response_worker.py",dict(binding,binding_sha256=digest,batch_job_label=label,current_blend=source["initial"]["blend"]["path"],
        state_path=str(directory/"state.json")),label)
    state=read(require(run["receipt"]["state"]))
    complete=candidate_results(rows,state,source["images"]["current"])
    write(folder/"PROBES.json",dict(status="complete",candidates=complete,step_source_unit=step,images=sum(len(x["images"])for x in complete),
        worker_invocations=run["receipt"]["operation_counts"]["worker_invocations"],worker_receipt=absolute_identity(Path(run["receipt_path"])),
        worker_run=absolute_identity(HERE/"private/jobs"/label/"run.json")))
    return absolute_identity(folder/"PROBES.json")


def propose(session_dir,state):
    """Return an opaque artifact for common submission. Never change session state."""
    start,cpu=time.perf_counter(),time.process_time()
    session=Path(session_dir).resolve()
    if session.parent!=HERE/"private/sessions" or state.get("pending"):
        raise ValueError("requires_ready_owned_session")
    before_state=absolute_identity(session/"session.json")
    before=absolute_identity(Path(state["current_blend"]))
    folder=HERE/"private/cases"/(session.name+"_v"+str(state["version"]))
    with exclusive_run(folder):
        receipt=folder/"SUGGESTION.json"
        if receipt.exists():
            saved=read(receipt)
            if saved["initial_blend"]!=before or saved["initial_state"]!=before_state:
                raise ValueError("suggestion_reuse_identity_mismatch")
            path=require(saved["payload"])
            for row in saved["evidence"]:
                require(row)
            return dict(payload_path=str(path),facts=dict(saved["facts"],reused=True),audit_path=str(receipt))
        input_path=folder/"INPUTS.json"
        if input_path.exists():
            source=read(input_path)
            if source["initial"]["blend"]!=before:
                raise ValueError("cannot_resume_changed_suggestion_input")
        else:
            source=current_input(folder,session,state)
            write(input_path,source)
        stages=[]
        if not (folder/"WEIGHTS.json").exists():
            stages.append(measured(folder,"weights","weights.py"))
        if not (folder/"PROBES.json").exists():
            perturbations(folder,source)
        if not (folder/"SOLUTION.json").exists():
            stages.append(measured(folder,"solve","solver.py"))
        solution=read(folder/"SOLUTION.json")
        payload=require(solution["payload"])
        files=[absolute_identity(folder/name)for name in ("INPUTS.json","WEIGHTS.json","PROBES.json","SOLUTION.json")]
        if absolute_identity(Path(state["current_blend"]))!=before or absolute_identity(session/"session.json")!=before_state:
            raise ValueError("suggestion_changed_session_or_initial_blend")
        facts=dict(points=int(solution["submitted_points"]),rank=int(solution["rank"]),zero=not any(solution["displacement_world"]),
            maximum_displacement_over_local_edge=float(solution["maximum_requested_vertex_displacement_over_ell"]),
            meaning="Optional image-driven proposal. No edit has been applied.")
        write(receipt,dict(status="proposed",session=session.name,version=state["version"],initial_blend=before,initial_state=before_state,
            payload=absolute_identity(payload),facts=facts,evidence=files,stages=stages,cold=True,actual_new_algorithm_runs=1,
            wall_s=time.perf_counter()-start,CPU_s=time.process_time()-cpu,holdout_read=False,private_target_read=False,
            no_previous_solution_reads=True))
        return dict(payload_path=str(payload),facts=dict(facts,reused=False),audit_path=str(receipt))
