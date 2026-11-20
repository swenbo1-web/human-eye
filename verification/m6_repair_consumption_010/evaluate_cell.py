"""Evaluate the actual saved consumer result after the common eight-cell cutoff."""

import argparse
import re
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from background import run_job
from common import identity,read,write
from evaluate import evaluate_packets,packet
from fast_png import read_png_rgb
from freeze import inspect_seal
from probe_jobs import absolute,absolute_identity,recover_prior_attempts,require
from score import score_packet
import numpy as np

PRIOR=HERE.parent/"m6_render_transfer_009"
CAMERA_FIELDS=("specification","camera_matrix_world","world_to_image_affine_2_by_3","world_to_image_offset","pixel_convention")
ARRAY_STRUCTURE=("vertices_local","matrix_world","faces","poly_offsets","poly_vertices","triangle_polygon_ids","source_ids")


def same(first,second):
    return first.dtype==second.dtype and first.shape==second.shape and first.tobytes()==second.tobytes()


def prior_path(row):
    path=(PRIOR/row["path"]).resolve()
    return require(dict(row,path=str(path)))


def archived_case(name):
    seal=read(PRIOR/"ALL_PROPOSALS_FREEZE.json")
    match=next(row for row in seal["cases"] if row["case_id"]==name)
    return read(prior_path(match["evaluation_binding"]))


def find_reader(record,blend,readback):
    root=HERE/"private/jobs"
    labels=[row["reader_job"] for row in reversed(record["operations"])if row.get("reader_job")]
    for label in labels:
        file=root/label/"receipt.json"
        if not file.exists():
            continue
        reader=read(file)
        if absolute(reader["input_blend"]["path"])==blend and absolute(reader["readback_npz"]["path"])==readback:
            require(reader["input_blend"]);require(reader["readback_npz"])
            return file
    return None


def actual_readback(cell,state,spec,folder):
    blend=absolute(state["current_blend"])
    readback=absolute(state["current_npz"])
    reader=find_reader(state,blend,readback)
    if reader:
        return reader,readback,require(read(reader)["scene_signature_json"])
    root=folder/"actual"
    prefix="assess_"+cell+"_read"
    attempt=recover_prior_attempts(root,prefix)
    scratch=root/("a"+str(attempt))
    run=run_job("blender_read.py",dict(current_blend=str(blend),object_name=spec["object_name"],base_npz=state["initial_npz"],
        source_original=spec["source_original"],expected_input_sha256=identity(blend)["sha256"],readback_npz=str(scratch/"readback.npz"),
        scene_signature_json=str(scratch/"scene.json")),prefix+"_"+str(attempt).zfill(2))
    return Path(run["receipt_path"]),require(run["receipt"]["readback_npz"]),require(run["receipt"]["scene_signature_json"])


def images_for(cell,state,spec,folder,source):
    blend=absolute(state["current_blend"])
    root=folder/"render"
    prefix="assess_"+cell+"_render"
    attempt=recover_prior_attempts(root,prefix)
    run=run_job("blender_render.py",dict(current_blend=str(blend),object_name=spec["object_name"],source_original=spec["source_original"],
        output_dir=str(root/("images"+str(attempt))),views=source["views"]),prefix+"_"+str(attempt).zfill(2))
    receipt=run["receipt"]
    if require(receipt["current_blend"])!=blend or receipt["scene_changes_saved"]:
        raise ValueError("actual_monitor_render_bound_to_wrong_saved_file")
    rendered={row["specification"]["name"]:row for row in receipt["views"]}
    original={category:{row["camera"]["specification"]["name"]:row for row in items} for category,items in source["images"].items()}
    details={}
    for name,row in rendered.items():
        normal,initial=original["normal"][name],original["current"][name]
        camera={field:row[field]for field in CAMERA_FIELDS}
        if normal["camera"]!=camera or initial["camera"]!=camera:
            raise ValueError("saved_final_cameras_differ_from_matched_reference")
        expected=read_png_rgb(prior_path(normal).read_bytes()).astype(np.int16)
        baseline=read_png_rgb(prior_path(initial).read_bytes()).astype(np.int16)
        actual=read_png_rgb(require(row["image"]).read_bytes()).astype(np.int16)
        if expected.shape!=(640,640,3) or baseline.shape!=expected.shape or actual.shape!=expected.shape:
            raise ValueError("unexpected_frozen_RGB_shape")
        before=int(np.abs(expected-baseline).sum(dtype=np.int64))
        after=int(np.abs(expected-actual).sum(dtype=np.int64))
        details[name]=dict(initial_absolute_sum=before,final_absolute_sum=after,sample_count=expected.size,initial_MAE_DN=before/expected.size,
            final_MAE_DN=after/expected.size,normalized_to_initial=after/before if before else None,actual_PNG=row["image"])
    if set(details)!=set(("forearm_front","forearm_side","forearm_45")):
        raise ValueError("three_frozen_assessment_views_required")
    sides=[details[name]for name in ("forearm_side","forearm_45")]
    return dict(per_view=details,actual_render_receipt=absolute_identity(Path(run["receipt_path"])),
        fitting_absolute_sum=dict(initial=sum(row["initial_absolute_sum"]for row in sides),final=sum(row["final_absolute_sum"]for row in sides),sample_count=2457600),
        heldout=details["forearm_front"],scope="Actual saved render vs matched reference, complete RGB image. Independent of private geometry restoration.")


def adoption(cell,state,initial,actual):
    saved=[x for x in state["operations"] if x["status"]=="saved_and_independently_read"]
    proposals=[]
    for q in sorted((HERE/"private/cases").glob(cell+"_v*/SUGGESTION.json")):
        row=read(q)
        payload=packet(require(row["payload"]))
        submitted=[x for x in saved if x["expected_version"]==row["version"]and x["payload_sha256"]==row["payload"]["sha256"]]
        exact_final=None
        if row["version"]==0:
            ids=payload["source_ids"];delta=payload["displacements_world"]
            target=initial["vertices_local"].copy()
            active=np.any(delta!=0.,axis=1)
            if active.any():
                inverse=np.linalg.inv(initial["matrix_world"])
                world=initial["vertices_world"][ids[active]]+delta[active]
                target[ids[active]]=(world@inverse[:3,:3].T+inverse[:3,3]).astype(np.float32)
            exact_final=same(target,actual["vertices_local"])
        proposals.append(dict(receipt=absolute_identity(q),version=row["version"],cold_compute_wall_s=row["wall_s"],
            points=row["facts"]["points"],rank=row["facts"]["rank"],zero=row["facts"]["zero"],
            payload=absolute_identity(require(row["payload"])),persisted_exact_submission_operation_ids=[x["operation_id"]for x in submitted],
            initial_version_proposal_world_result_exactly_matches_actual_final_native=exact_final))
    directly_accepted=any(row["persisted_exact_submission_operation_ids"]for row in proposals)
    if directly_accepted:
        status="proposal_submitted_exactly"
    elif proposals:
        status="proposal_computed_no_exact_submission"
    else:
        status="no_successful_suggestion_computation"
    return dict(status=status,proposals=proposals,direct_acceptance=directly_accepted,
        saved_operation_count=len(saved),all_operations_seen=len(state["operations"]),
        lattice_marker_notes="Numerical CODE and access logs audited separately. Matching a proposal by final native bytes alone does not establish tool adoption.")


def main(cell):
    started,cpu=time.perf_counter(),time.process_time()
    seal=inspect_seal()
    item=next(row for row in seal["cells"]if row["cell_id"]==cell)
    decision=read(require(item["decision"]))
    state=read(require(item["session_state"]))
    q=HERE/"private/assessment"/cell
    out=q/"EVALUATION.json"
    if out.exists():
        r=read(out)
        if r["decision"]!=item["decision"]:
            raise ValueError("evaluation_bound_to_changed_terminal_decision")
        print(dict(cell=cell,status="verified_existing_assessment"))
        return
    opened=time.time()
    source=archived_case(item["source_case"])
    spec=read(absolute(state["source_spec"]))
    initial=packet(absolute(state["initial_npz"]))
    prior_initial=packet(prior_path(source["initial"]["packet"]))
    for field in (*ARRAY_STRUCTURE,"vertices_world","F_source_ids","I_ids","B0_ids","B1_ids","protected_ids"):
        if not same(initial[field],prior_initial[field]):
            raise ValueError("neutral_initial_geometry_or_boundary_not_equivalent_"+field)
    receipt,actual_path,scene=actual_readback(cell,state,spec,q)
    native=packet(actual_path)
    lengths=np.linalg.norm(native["vertices_world"]-initial["vertices_world"],axis=1)
    changed=np.flatnonzero(np.any(native["vertices_local"].view(np.uint32)!=initial["vertices_local"].view(np.uint32),axis=1))
    rendered=images_for(cell,state,spec,q,source)
    private_started=time.time()
    target=prior_path(source["target"])
    truth=packet(target)
    if not same(truth["initial_vertices_world"],initial["vertices_world"]):
        raise ValueError("private_target_from_other_initial_mesh")
    support=truth["support_ids"]
    stats=score_packet(actual_path,target,q/"SCORE.json",ell=source["ell"],condition=source["condition"],receipt_path=receipt)
    tech=evaluate_packets(absolute(state["initial_npz"]),actual_path,absolute(state["initial_npz"]),absolute(state["source_spec"]),
        before_state_path=Path(spec["baseline_scene"]),after_state_path=scene)
    write(q/"QUALITY.json",tech)
    operations=[row for row in state["operations"] if row["status"]=="saved_and_independently_read"and row["version"]==state["version"]]
    model_valid=bool(decision.get("valid_completion",False))
    technical_pass=tech["status"]=="pass"
    geometric_gate=bool(stats["restoration_quality_pass"]) if source["condition"]=="damaged" else not len(changed)
    done=bool(model_valid and operations and not state.get("pending"))
    accepted=bool(done and technical_pass and geometric_gate)
    write(out,dict(cycle_id=seal["cycle_id"],status="measured",cell_id=cell,route=item["route"],source_case=item["source_case"],condition=source["condition"],
        decision=item["decision"],decision_status=decision["status"],model_valid_completion=model_valid,final_saved_edit_evidence=bool(operations),
        terminal_execution_gate=done,technical_status=tech["status"],contract_pass=accepted,condition_geometry_pass=geometric_gate,
        actual_saved_blend=absolute_identity(Path(state["current_blend"])),actual_readback=absolute_identity(actual_path),actual_reader_receipt=absolute_identity(receipt),
        actual_scene=absolute_identity(scene),final_version=state["version"],operation_status="zero_operation" if not len(changed) else "modified",
        activity=dict(changed_points=len(changed),TP=len(np.intersect1d(changed,support)),FP=len(np.setdiff1d(changed,support)),FN=len(np.setdiff1d(support,changed)),
            recall=len(np.intersect1d(changed,support))/len(support) if len(support) else None,maximum_source_native=float(lengths.max())),
        geometry=stats,technical=absolute_identity(q/"QUALITY.json"),image=rendered,tool_adoption=adoption(cell,state,initial,native),
        all_decisions_frozen_epoch=seal["frozen_epoch"],assessment_input_open_epoch=opened,private_target_open_epoch=private_started,
        artistic_acceptance=None,new_model_consumers=0,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu))
    print(dict(cell=cell,technical=tech["status"],geometry=geometric_gate,completed=done,accepted=accepted,final_version=state["version"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cell",choices=tuple(f"c{i:02d}" for i in range(1,9)),required=True)
    main(parser.parse_args().cell)
