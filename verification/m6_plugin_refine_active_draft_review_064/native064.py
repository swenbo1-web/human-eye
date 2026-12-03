"""Independent ordinary active-draft, native-state and no-previous-result checks."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns

import numpy as np


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_current_mark_readback_063"))
from native063 import (ROOT as PRIOR, RUNS, approved, loaded, measure_state,
                       near, pin, same, must, read, dump, checked, BASE_FIELD, GEOMETRY_FIELD)
from numerical062 import camera_transform


ROOT=RUNS/"M6-PLUGIN-REFINE-ACTIVE-DRAFT-REVIEW-064"
ARCHIVE=ROOT/"geometry/FROZEN_063_SOURCE_001.json"
HISTORY=PRIOR/"geometry/FROZEN_HISTORICAL_001.json"
HISTORY_SHA="243d578bdaa9885782c95056a6e3b049cd1fb955022680bf34279c43f465407e"
RANGES={"light":("light_half","s01","13b853327cd85edba8bfab85680bb13923e7db8bb0e9ca99ac91fc1d2af3bd16"),
        "moderate":("moderate_full","s02","18501aa2127cb906dd020c0c0728cc6632cd92633880657d1e87a513bd1d850a")}
REF_FORMAT=re.compile(r"local-refine-(?:preview|scope):[0-9a-f]{32}\b")
MARK_VALUES={"current_mark_readback","actual_outward_since_bind_mm","actual_lateral_since_bind_mm",
             "actual_remaining_to_authored_interval_mm","authored_outward_interval_mm","marked_target_measurement",
             "lower_endpoint_within_arrival_tolerance","whole_interval_within_arrival_tolerance"}
CURRENT_REQUEST={"op":"measure_sparse","session_id":"local-refine-064","preview_ref":"current",
                 "measurement_detail":"points"}
NUMERICAL=("actual_outward_since_bind_mm","actual_lateral_since_bind_mm","authored_outward_interval_mm",
           "actual_remaining_to_authored_interval_mm")
DECISIONS=("lower_endpoint_within_arrival_tolerance","whole_interval_within_arrival_tolerance")


def freeze():
    started=perf_counter_ns()
    hist=pin(HISTORY)
    must(hist["sha256"]==HISTORY_SHA,"Independent 063 source proof changed before 064")
    prior=read(HISTORY)
    shared,proof,points=approved()
    result={}
    for kind,(kind_name,slot,expected_sha) in RANGES.items():
        leaf=PRIOR/"formal/formal_001"/slot
        file=PRIOR/"geometry"/(kind_name.upper()+"_FORMAL_001.json")
        source=pin(file)
        must(source["sha256"]==expected_sha,"Archived true formal shape receipt changed")
        former=read(file)
        snapshot,preview,reverted=(loaded(former[key]) for key in ("before","active","after_revert"))
        must(same(snapshot,reverted) and same(preview,loaded(former["after_actual_model_turn"]))
             and not same(snapshot,preview),"Archived test did not start and end on expected genuine native geometry")
        exact=measure_state(snapshot,preview,proof,points,prior["actual_camera_shapes"])
        must(exact==former["actual_measured"],"Remeasure of prior native points differs")
        authored=read(leaf/"OPERATOR_PREVIEW.json")["body"]
        handoff=read(leaf/"ACTUAL_LIVE_HANDOFF.json")
        previous=authored["next_actions"]["measure_points"]
        types=previous["arguments"]
        must(previous["tool"]=="human_eye_local_refine" and types["op"]=="measure_sparse"
             and types["measurement_detail"]=="points"
             and all(types[k]==handoff["actual_issued_refs"][k] for k in ("scope_ref","preview_ref","target_id")),
             "Old actual authoring result did not provide the established same-draft explicit measurement")
        stale=read(leaf/"CONFIRM_EXPIRED_CURRENT_DRAFT.json")
        must(stale["is_error"] and not nested_marks(stale["body"]),"Old archived expired reference supplied a mark reading")
        result[kind]={"ordinary_archive":source,"active_native":former["active"],"exact_revert":former["after_revert"],
                      "opaque_handoff_operator_only":pin(leaf/"ACTUAL_LIVE_HANDOFF.json"),
                      "archived_prev_action_has_full_explicit_measure":True,"operator_trial":pin(leaf/"OPERATOR_PREVIEW.json"),
                      "old_after_revert_refused":pin(leaf/"CONFIRM_EXPIRED_CURRENT_DRAFT.json"),
                      "evaluated_geometry_sha256":authored[GEOMETRY_FIELD],"actual_truth":exact}
    dump(ARCHIVE,{"status":"063_independent_existing_shapes_frozen_for_064","prior_fixed_native_truth":hist,
                  "same_input":shared["asset"],"same_baseline_native":prior["base_native"],
                  "same_base_geometry_sha256":prior["same_base_geometry_sha256"],
                  "same_camera_registration_sha256":prior["same_camera_registration_sha256"],
                  "same_native_registration_sha256":prior["same_native_registration_sha256"],
                  "same_camera_receipts":prior["actual_camera_shapes"],"controls":result,
                  "healthy_surface_read":False,"elapsed_ns":perf_counter_ns()-started})


def nested_marks(node):
    if isinstance(node,dict):
        return MARK_VALUES.intersection(node) | {key for value in node.values() for key in nested_marks(value)}
    if isinstance(node,list):
        return {key for item in node for key in nested_marks(item)}
    return set()


def physical(leaf,about,kind):
    before=leaf/"NATIVE_BEFORE.npz"
    selected=leaf/"NATIVE_ACTIVE_DRAFT.npz"
    original,draft=loaded(before),loaded(selected)
    expected=loaded(about["controls"][kind]["active_native"])
    must(same(original,loaded(about["same_baseline_native"])) and same(draft,expected) and not same(original,draft),
         "New ordinary write did not make the specified real shape from the same original")
    _,proof,points=approved()
    score=measure_state(original,draft,proof,points,about["same_camera_receipts"])
    must(score==about["controls"][kind]["actual_truth"],"Current draft's independently recomputed mark facts differ")
    return original,draft,score,{"original":pin(before),"active":pin(selected),"actual_mark_truth":score}


def old_read_gap(leaf,kind,state):
    about=read(ARCHIVE)
    original,draft,_,native=physical(leaf,about,kind)
    closure=read(leaf/"RESULT.json")
    must(closure["gui_close"]["status"]=="pass" and closure["status"]=="old_reader_gap",
         "Original ordinary host did not close with the actual discovery result")
    tags=("MEASURE_CURRENT","MEASURE_CURRENT_LITERAL","MEASURE_GENERIC","REVIEW_CURRENT","CONNECTION","DIRECTORY")
    known=[leaf/f"READER_{tag}.json" for tag in tags]
    results=[]
    for file in known:
        body=read(file)
        emitted=body.get("body",body)
        must(not nested_marks(emitted) and not REF_FORMAT.search(json.dumps(emitted)),
             "Exposed ordinary A read permits previously unavailable reference discovery")
        results.append({"receipt":pin(file),"ordinary_status":emitted.get("status"),
                        "error":emitted.get("error"),"is_error":body.get("is_error")})
    must(all(row["is_error"] for row in results[:4]) and not any(row["is_error"] for row in results[4:]),
         "Actual ordinary A reads no longer reproduce the current reference gap")
    book=leaf/"TOOLS.json"
    tools=read(book)["tools"]
    declared,=(tool for tool in tools if tool["name"]=="human_eye_local_refine")
    must(len(tools)==7 and declared["inputSchema"]["properties"]["session_id"]["const"]=="local-refine-064"
         and not REF_FORMAT.search(json.dumps(tools)),"Public catalog did not supply the expected session without opaque refs")
    read_after=leaf/"NATIVE_AFTER_READER.npz"
    must(same(loaded(read_after),draft if state=="active" else original),"A reader modified its actual starting shape")
    restored=leaf/"NATIVE_AFTER_REVERT.npz"
    must(same(loaded(restored),original),"A normal revert changed original coordinates")
    native.update(restored=pin(restored),read_after=pin(read_after),ordinary_catalog=pin(book))
    return {"status":"actual_A_read_discovery_gap","state":state,"kind":kind,**native,
            "readable_paths_exercised":results,"old_opt_in_handoff_positive":about["controls"][kind]["operator_trial"]}


def typed_review(body,scope_target,expected,archive,kind,state):
    _,proof,_=approved()
    summary=body["current_draft_review"]
    base=archive["same_base_geometry_sha256"]
    must(body["read_only"] is True and body["writes"]==0 and not body["wrote_shape_key"]
         and summary["object"]==proof["object_name"] and summary["frame"]==proof["frame"]
         and summary["source_triangle"]==proof["source_triangle"]
         and summary["input_sha256"]==archive["same_input"]["sha256"]
         and summary[BASE_FIELD]==base and not REF_FORMAT.search(json.dumps(body)),
         "The shorthand body is not bound to the correct source, or revealed a write selector")
    cost=body["read_cost"]
    must(cost["native_geometry_reads"]==1 and all(cost[k]==0 for k in ("full_scene_captures","solver_calls","renders")),
         "A read acquired additional work outside numeric qualification")
    if state=="reverted":
        must(body["status"]=="no_active_draft" and summary["status"]=="none"
             and summary[GEOMETRY_FIELD]==base and "draft_identity_sha256" not in summary
             and not nested_marks(body) and cost["projection_wall_ns"]==0,
             "A reverted scope claimed mark values, historical identity or a live draft")
        return {"state":"no_active_draft","source_geometry_sha256":base,"mark_projection":False}
    geometry=archive["controls"][kind]["evaluated_geometry_sha256"]
    identity=sha256(json.dumps([scope_target["scope_ref"],scope_target["preview_ref"],geometry],
                              separators=(",",":"),sort_keys=True).encode("utf8")).hexdigest()
    if state=="ambiguous":
        must(body["status"]=="insufficient_evidence" and summary["status"]=="active"
             and summary[GEOMETRY_FIELD]==geometry and summary["draft_identity_sha256"]==identity
             and summary["marked_read_reason"]=="current_sparse_target_not_unique"
             and not nested_marks(body) and cost["projection_wall_ns"]==0,
             "A nonunique target bank was incorrectly read or mistaken for no active geometry")
        return {"state":"active_but_target_ambiguous","draft_identity_sha256":identity,"native_mark_count":0}
    pack=body["current_mark_readback"]
    must(body["status"]=="measured" and summary["status"]=="active" and summary[GEOMETRY_FIELD]==geometry
         and pack["current_state"]=="active_preview" and pack["target_id"]==scope_target["target_id"]
         and pack["trial_attempts_remaining"]==0 and pack["measured_mark_count"]==pack["registered_mark_count"]==2
         and pack["registration_sha256"]==archive["same_native_registration_sha256"]
         and pack["camera_registration_sha256"]==archive["same_camera_registration_sha256"]
         and pack["draft_identity_sha256"]==summary["draft_identity_sha256"]==identity
         and pack[BASE_FIELD]==base and pack[GEOMETRY_FIELD]==geometry
         and pack["healthy_ideal_depth"]["status"]=="unknown"
         and "scope_ref" not in pack and "preview_ref" not in pack and "next_actions" not in body,
         "Shorthand returned mismatched current geometry, authority, target, or draft identity")
    front,half,factors,_=camera_transform(archive["same_camera_receipts"]["front"])
    image_rows=[]
    for mark,truth in zip(pack["marks"],expected["marks"],strict=True):
        position=np.asarray(truth["actual_world"],dtype=float)
        full_xy=half+np.linalg.solve(front[:3,:3],position-front[:3,3])[:2]*factors
        must(mark["triangle"]==truth["triangle"] and mark["vertices"]==truth["vertices"]
             and near(mark["barycentric"],truth["barycentric"],1e-13)
             and mark["visibility"]["status"]=="verified" and "write_support" not in mark
             and near(mark["front_current_full_xy"],full_xy,2e-8)
             and all(near(mark[k],truth[k]) for k in NUMERICAL)
             and all(mark[k]==truth[k] for k in DECISIONS),
             "Shorthand returned unauthenticated mark identities, displacement, write support or arrival verdicts")
        image_rows.append({"native_triangle":mark["triangle"],"front_current_full_xy":full_xy.tolist()})
    must(image_rows[0]["front_current_full_xy"][1]<image_rows[1]["front_current_full_xy"][1],
         "Original registered source order no longer gives an upper then lower mark in the front image")
    return {"state":"active","draft_identity_sha256":identity,"same_exact_native_geometry_sha256":geometry,
            "native_mark_count":2,"front_upper_then_lower":image_rows}


def compare_explicit(short,explicit):
    mark_packet=short["current_mark_readback"]
    original=explicit["current_mark_readback"]
    fields=(BASE_FIELD,GEOMETRY_FIELD,"registration_sha256","camera_registration_sha256","target_id","arrival_tolerance_mm")
    must(all(mark_packet[k]==original[k] for k in fields),"Existing explicit path used a different material identity")
    correspond=[(without,old) for without,old in zip(mark_packet["marks"],original["marks"],strict=True)]
    must(all(all(a[k]==b[k] for k in ("triangle","polygon","vertices","corner_loops","barycentric",*NUMERICAL,*DECISIONS))
             for a,b in correspond),"Same actual live draft differs between existing explicit and shorthand reads")


def no_stale_values(file):
    payload=read(file)
    must(payload["is_error"] and not nested_marks(payload["body"])
         and not REF_FORMAT.search(json.dumps(payload["body"])),"An invalid request or stale state returned previous mark values")
    return {"original":pin(file),"error":payload["body"].get("error")}


def candidate_b(leaf,kind,state):
    start=perf_counter_ns()
    archive=read(ARCHIVE)
    original,draft,expected,geometry=physical(leaf,archive,kind)
    stage=read(leaf/"RESULT.json")
    must(stage["status"]=="current_draft_contract_verified" and stage["gui_close"]["status"]=="pass",
         "B owner did not finish its ordinary active-stage evidence suite")
    identities=read(leaf/"REAL_ACTIVE_DRAFT.json")["scoped_current_identity"]
    rolled=leaf/"NATIVE_AFTER_REVERT.npz"
    must(same(loaded(rolled),original),"B genuine revert did not restore origin")
    geometry["exact_revert"]=pin(rolled)
    if state=="external":
        foreign=leaf/"NATIVE_FOREIGN_SHAPE_CHANGE.npz"
        after=leaf/"NATIVE_AFTER_EXTERNAL_READ.npz"
        repaired=leaf/"NATIVE_EXTERNAL_RESTORED_ACTIVE.npz"
        altered=loaded(foreign)
        must(not same(altered,draft) and not same(altered,original)
             and same(altered,loaded(after)) and same(draft,loaded(repaired)),"Foreign actual edit not preserved or restored independently")
        refusal=no_stale_values(leaf/"READER_EXTERNAL_UNVERIFIED.json")
        geometry.update(unverified_current_geometry=pin(foreign),unchanged_by_reader=pin(after),
                        operator_removed_external_change=pin(repaired))
        return {"status":"external_actual_native_change_refused_no_previous_values","kind":kind,
                "native":geometry,"refusal":refusal,"elapsed_ns":perf_counter_ns()-start}
    call=leaf/"READER_MEASURE_CURRENT.json"
    section=read(call)
    must(not section["is_error"] and section["arguments"]==CURRENT_REQUEST,"Actual shorthand used opaque operator selectors")
    body=section["body"]
    checked_review=typed_review(body,identities,expected,archive,kind,state)
    extra={}
    if state=="reverted":
        after=leaf/"NATIVE_AFTER_NO_DRAFT_READ.npz"
        must(same(loaded(after),original),"Read after normal revert changed original native geometry")
        extra["prior_explicit_refusal"]=no_stale_values(leaf/"OPERATOR_OLD_DRAFT_REF.json")
    elif state=="ambiguous":
        after=leaf/"NATIVE_AFTER_READER.npz"
        actual_bank=leaf/"LIVE_TWO_REGISTERED_TARGETS_064.json"
        a,b=read(actual_bank)["local_refine"]["sparse_targets"]["guides"]
        _,_,approved_points=approved()
        must(a["target_id"]==identities["target_id"]!=b["target_id"]
             and a["registration"]==b["registration"] and a["points"]==b["points"]==approved_points
             and same(loaded(after),draft),"Ambiguous control lacks two real configured IDs with the same original marks")
        extra["same_public_marks_two_distinct_registered_ids"]=pin(actual_bank)
    else:
        after=leaf/"NATIVE_AFTER_READER.npz"
        must(same(loaded(after),draft),"Shorthand modified the physical current draft")
        explicit=leaf/"OPERATOR_EXPLICIT_POINTS.json"
        old=read(explicit)
        must(not old["is_error"] and all(old["arguments"][key]==identities[key] for key in identities),
             "Existing explicit guard does not target this native current trial")
        compare_explicit(body,old["body"])
        extra.update(explicit_control=pin(explicit),
                     foreign_session=no_stale_values(leaf/"READER_FOREIGN_SESSION.json"),
                     mixed_authority=no_stale_values(leaf/"READER_CURRENT_WITH_SCOPE.json"))
    geometry["unchanged_by_reader"]=pin(after)
    return {"status":"valid_actual_current_reader","kind":kind,"state":state,"native":geometry,
            "ordinary_current_receipt":pin(call),"verified_review":checked_review,**extra,
            "elapsed_ns":perf_counter_ns()-start}


def app_b(leaf,kind,state,formal):
    start=perf_counter_ns()
    archive=read(ARCHIVE)
    origin,draft,expected,geometry=physical(leaf,archive,kind)
    result_path=leaf/"RESULT.json"
    owned=read(result_path)
    claimed=owned.get("observed_turn_submissions")
    must(claimed is None or claimed==int(formal),"App model allowance or genuine formal denominator changed")
    empty=leaf/"EMPTY_READER_HISTORY.json"
    history=read(empty)
    app_tx=leaf/"app_protocol/TX.jsonl"
    actual=tuple(map(json.loads,app_tx.read_bytes().splitlines()))
    startups=[m["params"] for m in actual if m.get("method")=="thread/start"]
    user=[m["params"] for m in actual if m.get("method")=="turn/start"]
    thread=read(checked(history["thread_start"]))
    must(thread["thread"]["id"]==history["thread"] and not thread["thread"]["turns"] and not thread["instructionSources"]
         and not history["user_context_seeded"] and not history["developer_context_seeded"]
         and not REF_FORMAT.search(json.dumps(history)) and len(startups)==1
         and not any(name in startups[0] for name in ("input","developerInstructions","baseInstructions"))
         and len(user)==int(formal)
         and all(m["threadId"]==history["thread"] and len(m["input"])==1
                 and m["input"][0]["type"]=="text" and not REF_FORMAT.search(json.dumps(m["input"])) for m in user),
         "Reader dialogue was seeded or given previous operator refs")
    rolled=leaf/"NATIVE_AFTER_REVERT.npz"
    after=leaf/"NATIVE_AFTER_READER.npz"
    must(same(loaded(rolled),origin) and same(loaded(after),draft if state=="active" else origin),
         "App did not preserve native current state through read and original through rollback")
    geometry.update(exact_revert=pin(rolled),unchanged_by_reader=pin(after))
    identities=read(leaf/"REAL_ACTIVE_DRAFT.json")["scoped_current_identity"]
    proofs=[]
    if formal:
        ledger=leaf/"PHASE_AND_BUDGET.json"
        observed=read(ledger)
        operator={item["provider"]["sequence"] for item in observed["operator"]}
        model={row["sha256"]:row for row in observed["all"] if row["sequence"] not in operator}
        for input_path in sorted((leaf/"service_wire").glob("*/IN.jsonl")):
            output=input_path.with_name("OUT.jsonl")
            responses={row.get("id"):row["result"] for row in map(json.loads,output.read_bytes().splitlines()) if "result" in row}
            for raw in input_path.read_bytes().splitlines(keepends=True):
                line_sha=sha256(raw).hexdigest()
                if line_sha not in model:
                    continue
                request=json.loads(raw)
                params=request.get("params",{})
                args=params.get("arguments",{})
                if (request.get("method")!="tools/call" or params.get("name")!="human_eye_local_refine"
                        or args.get("op")!="measure_sparse" or args.get("preview_ref")!="current"):
                    continue
                response=responses[request["id"]]
                if response["isError"]:
                    continue
                required={k:v for k,v in CURRENT_REQUEST.items() if k!="session_id" or "session_id" in args}
                must(model[line_sha]["admitted"]==1 and model[line_sha]["wire_returned_ns"] is not None and args==required,
                     "Formal proof got a successful current reading outside the exact qualified request")
                body=json.loads(response["content"][0]["text"])
                report=typed_review(body,identities,expected,archive,kind,state)
                proofs.append({"input":pin(input_path),"output":pin(output),"request_id":request["id"],
                               "request_line_sha256":line_sha,"arguments":args,"result":report})
    else:
        wire=leaf/"READER_MEASURE_CURRENT.json"
        direct=read(wire)
        must(not direct["is_error"] and direct["arguments"]==CURRENT_REQUEST,"App direct reader did not use the published shorthand")
        proofs.append({"wire":pin(wire),"result":typed_review(direct["body"],identities,expected,archive,kind,state)})
    return {"status":"actual_app_native_and_current_response_verified","scenario":state,"expected_dose":kind,
            "formal_model_round":formal,"native":geometry,"empty_reader_history":pin(empty),"actual_app_tx":pin(app_tx),
            "actual_reader_turns":len(user),"owner_summary_observed_turns":claimed,"owner_summary":pin(result_path),
            "actual_current_provider_replies":len(proofs),"provider_evidence":proofs,
            "model_consumption_not_derived_from_this_audit":True,"elapsed_ns":perf_counter_ns()-start}


if __name__=="__main__":
    command=argparse.ArgumentParser(description=__doc__)
    command.add_argument("--a",type=Path)
    command.add_argument("--b",type=Path)
    command.add_argument("--app",type=Path)
    command.add_argument("--formal",action="store_true")
    command.add_argument("--kind",choices=tuple(RANGES))
    command.add_argument("--state",choices=("active","reverted","external","ambiguous"))
    command.add_argument("--output",type=Path)
    opts=command.parse_args()
    if opts.a:
        must(opts.kind and opts.state and opts.output,"A audit requires exact live owner, expected state, and destination")
        dump(opts.output,old_read_gap(opts.a,opts.kind,opts.state))
    elif opts.b:
        must(opts.kind and opts.state and opts.output,"B audit requires exact live owner, expected state, and destination")
        dump(opts.output,candidate_b(opts.b,opts.kind,opts.state))
    elif opts.app:
        must(opts.kind and opts.state in {"active","reverted"} and opts.output,"App audit requires actual reader scenario")
        dump(opts.output,app_b(opts.app,opts.kind,opts.state,opts.formal))
    else:
        freeze()
