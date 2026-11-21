"""Finish publication after one requested dent tail quantized to zero on disk."""

from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import read
from engine import artifact
from fixture import (PRIVATE, TRUTH, VIEW_NAMES, CAMERA_KEYS, CYCLE, STRUCTURE, copy_views, exact,
                     fresh, load_npz, neutral_render, require, store_npz)
from fast_png import read_png_rgb
from png_neutral import neutral_png
import hashlib
import numpy as np


def saved_job(label):
    path=PRIVATE/"jobs"/label
    run=read(path/"run.json")
    receipt=read(path/"receipt.json")
    process=PRIVATE/"processes"/("b_"+label+".json")
    if (run["receipt"]!=receipt or run["process"]!=read(process) or run["process"]["returncode"]!=0
            or Path(run["receipt_path"])!=path/"receipt.json"):
        raise ValueError("original_worker_receipt_does_not_prove_completed_state_"+label)
    return receipt,dict(receipt=artifact(path/"receipt.json"),run=artifact(path/"run.json"),
        job=artifact(path/"job.json"),monitor=artifact(process),process=run["process"],wall_s=run["wall_s"])


def state(label):
    r,c=saved_job(label)
    if r["status"]!="read_actual_saved_blend" or not r["input_unchanged"] or r["writer_arrays_or_receipts_read"]:
        raise ValueError("no_independent_reader_for_recovery")
    row=dict(c,blend=r["input_blend"],readback=r["readback_npz"],scene=r["scene_signature_json"])
    for key in ("blend","readback","scene"):
        require(row[key])
    return row


def existing_reference():
    r,meta=saved_job("clean_views")
    result=[]
    for row in r["views"]:
        raw=require(row["image"]).read_bytes()
        role=row["specification"]["name"]
        path=TRUTH/"reference/neutral"/(role+".png")
        data=path.read_bytes()
        if neutral_png(raw)!=data:
            raise ValueError("existing_reference_does_not_match_clean_render")
        pixels=read_png_rgb(data)
        result.append(dict(role=role,image=artifact(path),camera={key:row[key] for key in CAMERA_KEYS},
            RGB_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),samples=int(pixels.size)))
    return result,dict(meta,blend=r["current_blend"],views=r["views"])


def resume():
    begin,cpu=time.perf_counter(),time.process_time()
    plan=read("PLAN.json")
    for ref in plan["code"]:
        require(ref)
    clean=state("clean_reopen")
    damaged=state("damaged_reopen")
    a,b=(load_npz(r["readback"]) for r in (clean,damaged))
    original_write,write_meta=saved_job("single_dent")
    if require(original_write["output_blend"])!=require(damaged["blend"]):
        raise ValueError("saved_dent_does_not_match_its_reader")
    fixed=read(TRUTH/"FIXTURE.json")
    domains=load_npz(fixed["domains"])
    requested=load_npz(original_write["submitted_payload"])
    original_ids=requested["source_ids"]
    if any(not exact(a[key],b[key]) for key in STRUCTURE):
        raise ValueError("saved_dent_topology_changed")
    expected=a["vertices_local"].copy()
    inverse=np.linalg.inv(a["matrix_world"])
    current_world=a["vertices_world"][original_ids]+requested["displacements_world"]
    expected[original_ids]=(current_world@inverse[:3,:3].T+inverse[:3,3]).astype(np.float32)
    if not exact(b["vertices_local"],expected):
        raise ValueError("saved_dent_differs_from_frozen_native_quantization")
    support=np.flatnonzero(np.any(a["vertices_local"].view(np.uint32)!=b["vertices_local"].view(np.uint32),axis=1))
    omissions=np.setdiff1d(original_ids,support)
    if (len(support)<3 or np.intersect1d(support,fixed["marked_vertex_ids"]).size
            or not np.isin(support,original_ids).all() or not np.isin(support,domains["I_ids"]).all()
            or not len(omissions)):
        raise ValueError("saved_dent_failed_original_quality_and_scope_preconditions")
    ref,ref_trace=existing_reference()
    if [row["role"] for row in ref]!=list(VIEW_NAMES) or require(ref_trace["blend"])!=require(clean["blend"]):
        raise ValueError("historical_reference_role_or_binding_changed")
    damage_views=neutral_render(require(damaged["blend"]),fixed["views"],TRUTH/"damage_views","damage_views")
    target=store_npz(TRUTH/"score_target.npz",support_ids=support,F_source_ids=domains["F_source_ids"],
        I_ids=domains["I_ids"],clean_vertices_world=a["vertices_world"])
    descriptor=TRUTH/"TRUTH.json"
    fresh(descriptor,dict(clean=clean,target=target,fixture=artifact(TRUTH/"FIXTURE.json")))
    marker={k:fixed[k] for k in ("edge","faces")}
    cases={}
    for name,saved,raw,current in (("normal",clean,a,ref),("damage",damaged,b,damage_views["views"])):
        root=PRIVATE/"public"/name
        data=store_npz(root/"geometry.npz",**raw,**domains)
        refs=copy_views(ref,root,"reference")
        cur=copy_views(current,root,"current")
        if any(x["camera"]!=y["camera"] for x,y in zip(refs,cur,strict=True)):
            raise ValueError("shared_view_camera_changed")
        edge=domains["local_edges"]
        ell=float(np.linalg.norm(raw["vertices_world"][edge[:,0]]-raw["vertices_world"][edge[:,1]],axis=1).mean())
        spec=root/"geometry_spec.json"
        fresh(spec,dict(object_name="surface",unit="source_native",ell=ell,
             max_operation_displacement_m=ell,max_cumulative_displacement_m=ell,world_preservation_tol=1e-6,
             require_scene_preservation=True,geometry_gates={},quality_gate={}))
        public=dict(public_packet=data,spec=artifact(spec),reference=refs,current=cur,marker=marker)
        path=root/"INPUT.json"
        fresh(path,public)
        cases[name]=dict(public,public_entry=artifact(path),initial=saved)
    if any(x["image"]["sha256"]!=y["image"]["sha256"] for x,y in zip(
            cases["normal"]["reference"],cases["normal"]["current"],strict=True)):
        raise ValueError("normal_images_not_exact")
    failed=PRIVATE/"measured/prepare_001.json"
    fresh("PREPARATION_RECOVERY.json",dict(cycle_id=CYCLE,status="publication_resumed_without_rebuilding",
        first_attempt=artifact(failed), first_stderr=artifact(PRIVATE/"processes/prepare_001.stderr.log"),
        reason="The old preparation assertion required every nonzero requested tail to remain nonzero after native float32 storage. That invented condition conflicts with actual saved support as scoring ground truth.",
        requested_native_reconstruction_exact=True, original_save_retained=damaged["blend"],
        fixed_payload=original_write["submitted_payload"], originally_requested=len(original_ids),
        native_quantized_to_zero=omissions.tolist(), actual_support=len(support), marked_vertices_unchanged=True,
        omitted_motion_magnitudes=np.linalg.norm(requested["displacements_world"][np.isin(original_ids,omissions)],axis=1).tolist(),
        repeated_damage_writes=0,repeated_clean_renders=0))
    fresh("PREPARED.json",dict(cycle_id=CYCLE,status="prepared_once",cases=cases,truth_descriptor=artifact(descriptor),
        marker=marker,views=fixed["views"],clean_reference_trace=ref_trace,damaged_current_trace=damage_views["trace"],
        damage_write=dict(write_meta,blend=damaged["blend"]),marker_geometry_setup_wall_s=fixed["marker_wall_s"],
        recovery=artifact(HERE/"PREPARATION_RECOVERY.json"),wall_s=time.perf_counter()-begin,CPU_s=time.process_time()-cpu))
    print(dict(status="prepared",marker=marker["edge"],support=len(support),omitted=omissions.tolist(),
               one_existing_dent_preserved=True))


if __name__=="__main__":
    resume()
