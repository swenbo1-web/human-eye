"""Seal the two measured workflows and produce neutral, locally held review files."""
from pathlib import Path
import hashlib
import json
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from native import BASE,CYCLE,HERE,PLAN_COMMIT,PRIVATE,SOURCE,SOURCE_SHA,arrays,artifact,np,read,write


def classify(folder, final, model):
    calls=model.get("bridge_calls",[])
    state=final["state"]
    operation=state["operations"][-1] if state["operations"] else None
    successful=[row for row in calls if row.get("status")=="completed"]
    readbacks=[row for row in successful if row["name"]=="save_readback"]
    submissions=[row for row in successful if row["name"]=="submit_edit"]
    previews=[row for row in successful if row["name"]=="preview"]
    active=submissions[-1] if submissions else None
    candidate_previews=0
    for call in previews:
        if active is None or call["index"]>=active["index"]:
            continue
        request=read(folder/"bridge"/f"tool_{call['index']:02}"/"REQUEST.json")
        candidate_previews+=request["arguments"].get("payload_id")==active.get("payload_id")
    final_reread=False
    for row in readbacks:
        if active is None or row["index"]<=active["index"]:
            continue
        receipt=read(folder/"bridge"/f"tool_{row['index']:02}"/"CALLBACK_RESULT.json")
        final_reread|=receipt["version"]==state["version"] and receipt["independently_reopened"] is True
    if not operation:
        status="no_delivery"
    elif operation["public"]["technical"]["changed_points"]==0:
        status="zero"
    elif (final["status"]!="saved_nonzero_and_completed" or not final_reread or not candidate_previews
            or not active or not operation["public"]["independently_reopened"]):
        status="failed"
    else:
        status="delivered"
    optional=[row for row in calls if row["name"]=="m6_preview"]
    adoption=active.get("payload_origin") if active else None
    return dict(status=status,actual_model_lifecycle_completed=model.get("model_lifecycle_completed",False),
        actual_first_common_input_delivery=model.get("actual_initial_images_verified",False),
        final_candidate_was_previewed=candidate_previews>0,
        final_candidate_model_requested_independent_readback=final_reread,
        final_committed_payload_origin=adoption, optional_tool_calls=len(optional),
        optional_payloads_available=sum(row.get("status")=="completed" for row in optional),
        optional_direct_adoption=adoption=="m6_preview", successful_submissions=len(submissions),
        successful_previews=len(previews), numeric_tool_calls=sum(row["name"]=="execute_python" for row in calls),
        images_read_count=sum(row.get("public_image_count",0) for row in calls), tool_calls=len(calls),
        tool_status_counts={status:sum(row["status"]==status for row in calls)
                            for status in sorted({row["status"] for row in calls})})


def scoped_cost(model, end_path, final, session, folder, plan):
    before=model.get("prompt_submitted_perf_ns")
    endpoint_epoch=end_path.stat().st_mtime_ns/1e9
    start_epoch=model["deadline_epoch"]-plan["consumer"]["max_session_seconds"]
    epoch_dispatched=(start_epoch+(before-model["started_perf_ns"])/1e9) if before is not None else None
    t=endpoint_epoch-epoch_dispatched if epoch_dispatched is not None else None
    setup=read(session/"PREPARATION.json")["wall_s"]
    operations=[]
    scan=[*session.rglob("PROCESS.json"),*end_path.parent.rglob("PROCESS.json")]
    for item in scan:
        process=read(item)
        operation=read(item.parent/"job.json")["operation"]
        receipt=item.parent/"receipt.json"
        frame_count=len(read(receipt).get("views",[])) if operation=="render" and receipt.is_file() else 0
        operations.append(dict(operation=operation,process=artifact(item),wall_s=process["wall_s"],
                               returncode=process["returncode"],frames=frame_count))
    if t is not None and t<0:
        raise ValueError("invalid_cross_phase_clock")
    return dict(prompt_to_artifacts_ready_wall_s=t,model_dispatch_epoch=epoch_dispatched,endpoint_receipt_epoch=endpoint_epoch,
        frame_readiness_scope="Final stage receipt timestamp on NTFS. Dispatch aligned to paired wall and monotonic counters.",
        prompt_to_final_text_s=model.get("prompt_to_final_s"),
        isolated_session_preparation_wall_s=setup,cli_outer_wall_s=model.get("wall_s"),
        completion_audit_wall_s=model.get("completion_audit_wall_s"),
        independent_finalization_wall_s=final["after_consumer_wall_s"],actual_model_turns_completed=model["model_turns_completed"],
        provider_internal_requests=model["provider_requests"],model_provider_fees=model["fees"],
        token_usage=model["usage"],provider_retry_observations=model["provider_retry_observations"],
        actual_tool_breakdown=[artifact(item) for item in sorted((folder/"bridge").glob("tool_*/COST.json"))],
        actual_native_operations=operations,
        Blender_actual_processes=len(operations),new_render_frames=sum(row["frames"] for row in operations),
        inner_rows_are_nested_in_outer_wall=True)


def common_cost():
    steps={}
    for section in ("acquisition","orientation_check","public_initial"):
        process=PRIVATE/section/"PROCESS.json"
        details=read(process)
        receipt=read(process.parent/"receipt.json")
        steps[section]=dict(native_process=artifact(process),wall_s=details["wall_s"],frames=len(receipt.get("views",[])))
    steps["local_geometry_packet_and_source_preparation"]=dict(wall_s=read(PRIVATE/"shared/BUNDLE.json")["wall_s"])
    C=sum(steps[k]["wall_s"] for k in ("acquisition","public_initial","local_geometry_packet_and_source_preparation"))
    return C,steps


def crops(packet, views):
    f=packet["faces"][packet["reference_face_ids"]]
    ids=np.union1d(packet["I_ids"],np.unique(f))
    world=packet["vertices_world"][ids]
    result={}
    for view in views:
        cam=view["camera"]
        px=world@np.asarray(cam["world_to_image_affine_2_by_3"]).T+cam["world_to_image_offset"]
        w,h=cam["specification"]["resolution"]
        x0,y0=np.clip(np.floor(px.min(axis=0))-[28,24],0,[w-1,h-1]).astype(int)
        x1,y1=np.clip(np.ceil(px.max(axis=0))+[28,24],[x0+1,y0+1],[w,h]).astype(int)
        result[view["role"]]=[int(x) for x in (x0,y0,x1,y1)]
    return result


def lifecycle_counts(records):
    return dict(final_response_received=sum(bool(row.get("final_received_perf_ns")) for row in records),
        provider_turn_completed=sum(bool(row.get("turn_completed_perf_ns")) for row in records),
        frozen_lifecycle_pass=sum(bool(row.get("model_lifecycle_completed")) for row in records),
        frozen_lifecycle_not_passed=sum(not row.get("model_lifecycle_completed") for row in records),
        stream_reconnect_seen=sum(any("reconnect" in str(error).lower() for error in row["errors"]) for row in records))


def refresh_public_lifecycle():
    index_path = HERE / "INDEX.json"
    index = read(index_path)
    sealed = PRIVATE / "SEALED.json"
    if artifact(sealed)["sha256"] != index["private_seal_sha256"]:
        raise ValueError("public_index_seal_binding_changed")
    receipts = [row["consumer_result"] for row in read(sealed)["both_lanes"].values()]
    if any(artifact(row["path"]) != row for row in receipts):
        raise ValueError("sealed_consumer_receipts_changed")
    index["session_lifecycle"] = lifecycle_counts([read(row["path"]) for row in receipts])
    write(index_path, index, replace=True)


def main():
    from presentation import build_presentation
    start=time.perf_counter()
    plan=read(HERE/"PLAN.json")
    exec_freeze=read(HERE/"EXECUTION_FREEZE.json")
    assignment=read(PRIVATE/"ASSIGNMENT.json")
    registered=read(PRIVATE/"RUN_REGISTRATION.json")
    if (plan["assign"]!=artifact(PRIVATE/"ASSIGNMENT.json")
            or registered["experiment_freeze"]!=artifact(HERE/"EXECUTION_FREEZE.json") or artifact(SOURCE)["sha256"]!=SOURCE_SHA):
        raise ValueError("frozen_identity_changed")
    for row in exec_freeze["files"]:
        if artifact(row["path"])!=row:
            raise ValueError("frozen_execution_input_changed")
    summary,ends={},{}
    for row in plan["sequence"]:
        method,cell=row["route"],row["cell_id"]
        folder=PRIVATE/"consumers"/cell
        end_path=PRIVATE/"final"/cell/"FINAL.json"
        session=PRIVATE/"sessions"/cell
        final, model=read(end_path),read(folder/"CONSUMER.json")
        if final["consumer_result"]!=artifact(folder/"CONSUMER.json") or not model["safe_to_continue"]:
            raise ValueError("incomplete_closed_session_accounting")
        finished=final["native_finish"]
        if not finished["independently_reopened"] or artifact(finished["saved_model"])!=finished["readback"]["initial"]:
            raise ValueError("final_saved_native_asset_identity_changed")
        end_proof=artifact(end_path)
        ends[method]=final
        summary[method]=dict(outcome=classify(folder,final,model),
            technical=finished["technical"],cost=scoped_cost(model,end_path,final,session,folder,plan),
            selected_state=end_proof,consumer_result=final["consumer_result"],
            has_real_provider_thread=bool(model.get("thread_id")),actual_model_used=model.get("resolved_model"),
            actually_launched=read(folder/"CLAIM.json")["launch_state"]=="launched")
    verification_wall=time.perf_counter()-start
    C,common=common_cost()
    before=[row for row in read(PRIVATE/"public_initial/VIEWS.json") if row["role"] in ("front","angled")]
    for final in ends.values():
        if [row["camera"] for row in final["frames"]]!=[row["camera"] for row in before]:
            raise ValueError("whole_comparison_cameras_must_match")
    display=PRIVATE/"review"
    desc=dict(cycle_id=CYCLE,guide=dict(image=artifact(PRIVATE/"shared/images/portrait.png")),
        roles=["front","angled"],panels={"before":before},
        statuses={},models={},crops=crops(arrays(PRIVATE/"shared/input.npz"),before),output_dir=str(display))
    for number,method in assignment["blind_labels"].items():
        status=summary[method]["outcome"]["status"]
        desc["statuses"][number]=status
        desc["panels"][number]=ends[method]["frames"] if status!="no_delivery" else []
        desc["models"][number]=artifact(ends[method]["native_finish"]["saved_model"]) if status!="no_delivery" else None
    since=time.perf_counter()
    descriptor=write(PRIVATE/"PRESENTATION_INPUT.json",desc)
    gallery=build_presentation(desc)
    gallery_receipt=write(PRIVATE/"PRESENTATION.json",gallery)
    layout_wall=time.perf_counter()-since
    since=time.perf_counter()
    members=[artifact(path) for path in sorted(PRIVATE.rglob("*")) if path.is_file()]
    inventory=write(PRIVATE/"INVENTORY.json",dict(cycle_id=CYCLE,files=members,count=len(members)))
    inventory_wall=time.perf_counter()-since
    for lane in summary.values():
        q=lane["cost"]
        t=q["prompt_to_artifacts_ready_wall_s"]
        q["standalone_same_start_wall_s"]=C+q["isolated_session_preparation_wall_s"]+t+layout_wall if t is not None else None
    baseline=summary["native"]["cost"]["standalone_same_start_wall_s"]
    augmented=summary["m6"]["cost"]["standalone_same_start_wall_s"]
    comparable=all(row["outcome"]["status"]=="delivered" for row in summary.values()) and baseline and augmented
    preflight_cost=read(plan["frozen_preflight"]["path"])
    study_cost=dict(C_measured_shared_s=C,shared_stages=common,layout_and_verification_distinct=True,
        board_composition_s=layout_wall,post_candidate_verification_s=verification_wall,inventory_s=inventory_wall,
        preregistration_with_two_isolated_session_preparations_s=registered["wall_s"],
        full_same_start_delta_s=baseline-augmented if baseline and augmented else None,
        full_same_start_fraction_saving=(baseline-augmented)/baseline if comparable else None,
        comparison_status="pending_user_outcome" if comparable else "timing_not_comparable_deliverables",
        threshold_fraction=.20,preflight_session_walls={key:row["wall_s"] for key,row in preflight_cost["results"].items()},
        original_historical_production_cost=None,owner_approval_wait_excluded=True)
    study_cost["total_measured_formal_pair_wall_s"] = (C + registered["wall_s"] + layout_wall + verification_wall
        + inventory_wall + sum((row["cost"]["prompt_to_artifacts_ready_wall_s"] or 0.) for row in summary.values()))
    study_cost["prototype_and_preflight_additional_measured_s"] = (common["orientation_check"]["wall_s"]
        + read(PRIVATE/"NUMERIC_PREFLIGHT.json")["wall_s"] + sum(study_cost["preflight_session_walls"].values()))
    exact_startups=sum(row["actually_launched"] for row in summary.values())
    tech=sum(row["technical"] is not None and row["technical"]["status"]=="pass" for row in summary.values())
    seal=write(PRIVATE/"SEALED.json",dict(cycle_id=CYCLE,assignment=assignment,plan=artifact(HERE/"PLAN.json"),
        source_unchanged=True,final_review=gallery_receipt,presentation_input=descriptor,inventory=inventory,
        both_lanes=summary,costs=study_cost,two_session_denominator=2,actual_model_process_launches=exact_startups,
        artistic_judgment_pending=True,added_paid_API=0,training=0,deployment=0))
    files=[artifact(path) for path in sorted(display.iterdir())]
    outcomes={status:sum(row["outcome"]["status"]==status for row in summary.values())
              for status in ("delivered","zero","failed","no_delivery")}
    index=dict(cycle_id=CYCLE,base=BASE,planning_commit=PLAN_COMMIT,expected_cells=2,actual_model_process_launches=exact_startups,
        real_stdio_preflight="passed_both",protected_native_saved_assets=tech,terminal_counts=outcomes,
        artistic_review="pending",private_seal_sha256=seal["sha256"],private_inventory_sha256=inventory["sha256"],
        local_files=[dict(ref,path="private/review/"+Path(ref["path"]).name) for ref in files],
        session_lifecycle=lifecycle_counts([read(row["consumer_result"]["path"]) for row in summary.values()]),
        added_paid_API=0,training=0,deployment=0)
    write(HERE/"INDEX.json",index)
    print(json.dumps(dict(cycle_id=CYCLE,actual_model_sessions=exact_startups,protected_native_saved_assets=tech,
        terminal_counts=outcomes,blind_review="pending")))


if __name__=="__main__":
    if sys.argv[1:] == ["--refresh-public-lifecycle"]:
        refresh_public_lifecycle()
    else:
        main()
