"""Reconstruct the three real 029 decisions, saved native geometry and one-stroke limits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "m6_joint_refine_target_027_review"),
                str(HERE.parent / "m6_sparse_refine_target_026_review")]
from audit import arrays, checked
from model_calls import client, jsonl, native_state, png, production
from verify_delivery import blob_id, git, hash_file, read, trees

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
FOLDER = "verification/m6_plugin_partial_light_stroke_029"
A = "9e91f6fab6fd4dbc16e5764859255a0e5c47134c"
PARENT = "04db0c967edeb46de95fe7f15bd1ab0739bb8321"
B = "df9d757a2921e96e16d71efd45ce5bfb639f4435"
HEAD = "c760edc1c2c3807270ba58c490ea76aaf32fbcb9"
INVENTORY = "178fd5ba7608370e58ffb4dc68294fc247b34c856dec3df4e215020459a43d86"


def seal():
    evidence = read(REPO / FOLDER / "EVIDENCE.json")
    index = checked(evidence["inventory"])
    assert index == RAW/"RAW_INVENTORY.json" and hash_file(index) == INVENTORY
    manifest = read(index)
    files = {checked(item) for item in manifest["files"]}
    assert files == {(RAW/item["relative"]).resolve() for item in manifest["files"]}
    assert all(p.is_relative_to(RAW) for p in files)
    assert len(files) == len(manifest["files"]) == manifest["entries"] == 2381
    assert sum(p.stat().st_size for p in files) == manifest["file_bytes"]
    assert all(checked(pin) == RAW/key and RAW/key in files for key,pin in evidence["primary_evidence"].items())
    assert evidence["parent"] == PARENT
    for commit,parent in ((HEAD,B),(B,PARENT),(PARENT,A)):
        assert git(REPO,"rev-parse",commit+"^").decode().strip() == parent
    tracked = trees(REPO,HEAD)
    for item in evidence["source_files"]:
        assert tracked[FOLDER+"/"+item["relative"]] == blob_id(checked(item).read_bytes())
    changed = git(REPO,"diff","--name-only",B,HEAD).decode().splitlines()
    assert changed and all(name.startswith(FOLDER+"/") and tracked[name]==blob_id((REPO/name).read_bytes()) for name in changed)
    sources = {}
    for arm,commit in (("original",A),("candidate",B)):
        pin = read(RAW/arm/"PRODUCT.json")
        assert pin["product"]["commit"] == pin["commit"] == commit
        tree = trees(REPO,commit)
        identity = pin["product"]["identity"]
        with tarfile.open(checked(pin["archive"])) as archive:
            for item in identity["source_files"]:
                name = item["path"]
                data = archive.extractfile(name).read()
                assert sha256(data).hexdigest()==item["sha256"] and blob_id(data)==tree[name]
                assert (RAW/arm/"src"/name).read_bytes()==data
        sources[arm] = {"revision":commit, "digest":identity["source_sha256"], "files":len(identity["source_files"])}
    assert sources["candidate"]["digest"]=="d1bb3a803df78d6b9e0e63a343da05700eddd012e352404bd6f7ee969c99b693"
    return {"raw_sha256":INVENTORY, "raw_files":len(files), "raw_bytes":manifest["file_bytes"], "sources":sources}


def decision_time(slot, turn, view_hashes, phrase):
    """Time the full evidence at the model input and the first streamed occurrence of the choice."""
    root = slot/"app_protocol"
    messages, seen = {}, set()
    image_time = choice_time = None
    with (root/"RX.jsonl").open("rb") as stream:
        for tag,line in zip(jsonl(root/"RX_TIMES.jsonl"),stream,strict=True):
            assert tag["bytes"] == len(line) and tag["offset"] == stream.tell()-len(line)
            event = json.loads(line)
            params = event.get("params") or {}
            if params.get("turnId") != turn["turn_id"]:
                continue
            elapsed = (tag["at_ns"]-turn["posted_ns"])/1e9
            if event.get("method")=="item/agentMessage/delta":
                item = params["itemId"]
                messages[item] = messages.get(item,"")+params["delta"]
                if choice_time is None and phrase in messages[item]:
                    choice_time = elapsed
            if event.get("method")=="rawResponseItem/completed":
                output = (params.get("item") or {}).get("output")
                if isinstance(output,list):
                    for block in output:
                        if block.get("type")=="input_image":
                            seen.add(png(block["image_url"].split(",",1)[1])[0])
                if view_hashes and image_time is None and view_hashes <= seen:
                    image_time = elapsed
    assert choice_time is not None and (not view_hashes or image_time is not None and image_time < choice_time)
    return image_time,choice_time


def optimistic_rms(depth, dose):
    """Optimistic residual, allocating even the marked vertices' dose freely to unmarked points."""
    assert np.all(depth>=0) and dose>=0
    if dose>=float(depth.sum()):
        return 0.0
    low, high = 0.0,float(max(depth))
    for _ in range(64):
        level = (low+high)/2
        if np.maximum(depth-level,0).sum() > dose:
            low=level
        else:
            high=level
    assert abs(np.maximum(depth-high,0).sum()-dose)<1e-8
    return float(np.sqrt(np.mean(np.minimum(depth,high)**2)))


def native_geometry(sid, case, evidence, reviewed, restored):
    # The healthy mesh is offline scoring evidence. Neither sparse repair nor model received it.
    s = read(RAW/"model_scoring"/sid/"post_native/INDEPENDENT_SCORE.json")
    q = read(RAW/"scoring"/case/"QUALITY.json")
    fixture = read(checked(s["before_input"]))
    before = arrays(fixture["native_before"]["arrays"])
    model = arrays(s["independent_reopen"]["arrays"])
    healthy = arrays(s["healthy_truth"])
    engineer = read(RAW/"scoring"/case/"native/INDEPENDENT_SCORE.json")
    engineering_mesh = arrays(engineer["independent_reopen"]["arrays"])
    for field in ("matrix","world","local","triangles","loops","polygons"):
        np.testing.assert_array_equal(model[field],engineering_mesh[field])
    for field in ("matrix","triangles","loops","polygons"):
        np.testing.assert_array_equal(before[field],model[field])
        np.testing.assert_array_equal(before[field],healthy[field])
    proof = read(checked(s["independent_reopen"]["proof"]))
    assert len({proof["pid"],s["previous_native_reopen_pid"],s["product_writer_pid"]})==3
    assert proof["source_sha256"] == restored["sha256"]
    reg = read(checked(fixture["native_before"]["proof"]))["registration"]
    unit = 1000*reg["units_m"]
    axis = np.asarray(reg["view_direction_outward"],dtype=float)
    axis /= np.linalg.norm(axis)
    current = before["world"].astype(float)
    delta = (model["world"].astype(float)-current)*unit
    depth = ((healthy["world"].astype(float)-current) @ axis)*unit
    axial = delta @ axis
    remaining = depth-axial
    amount = np.linalg.norm(delta,axis=1)
    np.testing.assert_allclose(delta-np.outer(axial,axis),0,rtol=0,atol=1e-8)
    assert np.min(axial)>=-1e-8
    m = arrays(s["pointwise_arrays"])
    for name,computed in (("before_axial_mm",depth),("after_axial_mm",remaining),("movement_mm",amount)):
        np.testing.assert_allclose(m[name],computed,rtol=0,atol=1e-8)
    selected = np.unique([before["triangles"][p["triangle"]] for p in evidence["points"]])
    assert np.array_equal(selected,np.flatnonzero(m["marked_native_vertices"]))
    unmarked = (before["weights"]>0) & ~m["marked_native_vertices"]
    assert np.array_equal(unmarked,m["unmarked_comparable_brush_vertices"])
    hard = np.zeros(len(current),dtype=bool)
    for label in ("lower_lid","contralateral_eye"):
        ids = np.array(reg["hard_regions"][label])
        assert np.array_equal(np.sort(ids),np.flatnonzero(m[label]))
        hard[ids]=True
    brush = before["weights"]>0
    np.testing.assert_array_equal(model["local"][hard | ~brush],before["local"][hard | ~brush])
    assert amount[m["entire_known_normal"]].max() <= s["score_bands"]["metrology_error_mm"]
    assert reviewed["checks"]["status"]=="pass" and reviewed["checks"]["outside_support_changes"]==0
    assert reviewed["checks"]["contact_and_face_orientation"]["status"]=="pass"
    # Recompute from actual source corners in the file, not the selected preset name.
    marks = []
    for point, quality in zip(evidence["points"],q["actual"],strict=True):
        vertices=before["triangles"][point["triangle"]]
        np.testing.assert_array_equal(vertices,point["vertices"])
        bary=np.asarray(point["barycentric"])
        step=float(bary@axial[vertices])
        assert abs(0.5*(point["interval_mm"][0]-.002)-step)<.002
        assert abs(step-quality["axial_step_mm"])<1e-8
        marks.append({"triangle":point["triangle"],"step_mm":step,"healthy_residual_mm":float(bary@remaining[vertices]),
                      "remaining_operator_goal_interval_mm":[x-step for x in point["interval_mm"]]})
    tol=s["score_bands"]["healthy_axial_mm"]
    err=s["score_bands"]["metrology_error_mm"]
    assert (tol,err)==(.105,.003)
    cap=float(q["forecast_budget_mm"])
    fixed=q["fixed_equal_planned_dose_counterfactual"]
    assert abs(amount.sum()-fixed["actual_rounded_total_mm"])<.00002
    section=remaining[unmarked]
    actual_rms=float(np.sqrt(np.mean(section**2)))
    fixed_rms=fixed["unmarked"]["rms_axial_mm"]
    return {"model_file":restored,"writer_pid":s["product_writer_pid"],"reopen_pid":s["previous_native_reopen_pid"],
            "independent_scoring_pid":proof["pid"],"native_marks":marks,"peak_mm":float(amount.max()),
            "sum_of_displacements_mm":float(amount.sum()),"one_stroke_sum_cap_mm":cap,"known_normal_max_move_mm":float(amount[m["entire_known_normal"]].max()),
            "unmarked_vertices":int(unmarked.sum()),"before_above_tolerance":int(np.sum(depth[unmarked]>tol)),
            "remaining_above_tolerance":int(np.sum(section>tol)),"unmarked_before_rms_mm":float(np.sqrt(np.mean(depth[unmarked]**2))),
            "unmarked_after_rms_mm":actual_rms,"same_dose_fixed_rms_mm":fixed_rms,
            "same_dose_fixed_control":"archived numerical allocation; no Blender write",
            "minimum_total_mm_to_reach_tolerance_on_unmarked_allowing_error":float(np.maximum(depth[unmarked]-tol-err,0).sum()),
            "optimistic_unmarked_rms_at_spent_dose_mm":optimistic_rms(depth[unmarked],amount.sum()),
            "optimistic_unmarked_rms_at_max_dose_mm":optimistic_rms(depth[unmarked],cap),
            "above_tolerance_plus_error_before_whole_mesh":int(np.sum(depth>tol+err)),
            "above_tolerance_plus_error_outside_brush":int(np.sum((depth>tol+err) & ~brush)),
            "above_tolerance_plus_error_in_hard_lid":int(np.sum((depth>tol+err) & m["lower_lid"])),
            "numerical_scope":"Same pose, registered axis, archived private healthy mesh for evaluation only. Lower bounds relax peak, per-edge, visibility, hard, and marker constraints; no new solver or file."}


def model_slot(sid,case,phrase):
    slot=RAW/"runtime/formal_001"/sid
    turn=read(slot/"turn_1/TURN.json")
    actual=read(slot/"RESULT.json")
    assert actual["observed_turn_submissions"]==1 and actual["app_close"]["readers_joined"]
    assert actual["gui_close"]["process_reaped"] and actual["gui_close"]["exit_code"]==0
    calls,sent,_=production(slot)
    public,received,_,terminal,usage=client(slot,turn["turn_id"])
    assert [(r["name"],r["args"]) for r in calls]==public and sent==received and terminal[0]=="completed"
    model=read(RAW/"MODEL_RESULT.json")["actual_formal_slots"][sid]
    assert usage==model["usage"]
    success=[r for r in calls if not r["error"]]
    measures=[r for r in success if r["body"].get("status")=="measured"]
    previews=[r for r in success if r["body"].get("status")=="previewed"]
    assert measures and len(previews)==(sid!="s03")
    initial=native_state(slot,"BEFORE")
    final=native_state(slot,"AFTER")
    delivery=read(slot/"ACTUAL_DELIVERY.json")
    seconds=lambda r:(r["back"]-turn["posted_ns"])/1e9
    data={"requests":len(calls),"rejected":sum(r["error"] for r in calls),"raw_images":len(received),
          "images_identical_at_server_and_model":True,"usage":usage,"first_measure_s":seconds(measures[0])}
    if not previews:
        m=measures[0]
        f=m["body"]["strength_feasibility"]
        assert m["args"]["allowed_strengths"]==["light"] and m["args"]["target_completion"]=="full_only"
        assert f["dose_lower_bound"]["required_native_total_at_least_mm"]>f["options"][0]["total_displacement_cap_mm"]
        assert initial==final and delivery["status"]=="no_saved_draft"
        assert not any(r["args"].get("op") in ("preview","commit") for r in calls)
        _,data["stopped_s"]=decision_time(slot,turn,set(),phrase)
        data.update({"status":"correctly_kept_original","required_minimum_mm":f["dose_lower_bound"]["required_native_total_at_least_mm"],
                     "allowed_mm":f["options"][0]["total_displacement_cap_mm"]})
        return data
    pr=previews[0]
    assert pr["args"]==measures[0]["body"]["next_actions"]["preview_light_half"]["arguments"]
    assert pr["body"]["stroke_mode"]=="half" and pr["body"]["original_target_complete"] is False
    assert final["base"]==initial["base"] and final["evaluated"]!=initial["evaluated"]
    same=pr["body"]["preview_ref"]
    complete,=[r for r in success if r["body"].get("status")=="preview_view"]
    reviewed,=[r for r in success if r["body"].get("status")=="reviewed"]
    saved,=[r for r in success if r["body"].get("status")=="saved"]
    verified,=[r for r in success if r["body"].get("status")=="verified"]
    assert all(r["args"]["preview_ref"]==same for r in [complete,reviewed,saved])
    assert not any(r["args"].get("view_set")=="closeup" for r in calls)
    assert saved["body"]["operation_id"]==verified["args"]["operation_id"] and delivery["status"]=="verified"
    reopened=verified["body"]["verification"]["readback"]
    assert all(reopened["checks"].values()) and reopened["pid"]!=saved["body"]["saved_host_pid"]
    assert delivery["file"]["sha256"]==saved["body"]["saved_sha256"]==hash_file(checked(delivery["file"]))
    full=complete["body"]["images"]
    expected={role+"_"+when for role in ("front","target_angle","portrait") for when in ("before","preview")}
    assert {r["role"] for r in full}==expected
    dims={}
    for img in full:
        role=img["role"]
        idx=calls.index(complete)+1
        folder=RAW/"runtime/formal_audit_001"/sid
        assert img["sha256"]==hash_file(folder/f"view_{idx:02d}"/(role+".png"))
        if img["state"]=="preview":
            assert img["sha256"]==hash_file(folder/"saved_view"/(role.removesuffix("_preview")+".png"))
        dims[role]=[img["width"],img["height"]]
    image_time,choice=decision_time(slot,turn,{i["sha256"] for i in full},phrase)
    assert choice<(saved["sent"]-turn["posted_ns"])/1e9
    later=[seconds(r) for r in measures if r["args"].get("preview_ref")==same]
    geometry=native_geometry(sid,case,measures[0]["body"]["target_evidence"],reviewed["body"],delivery["file"])
    data.update({"status":"model_saved_selected_half","model_received_comparison_dimensions":dims,"complete_comparison_s":image_time,
                 "first_conditional_or_actual_keep_s":choice,"same_preview_remeasured_s":later,"save_reply_s":seconds(saved),
                 "verify_reply_s":seconds(verified),"optional_optical_closeup_requested":False,"geometry":geometry})
    return data


def engineering():
    result=read(RAW/"ENGINEERING_RESULT.json")
    controls={}
    for name,entry in result["cases"].items():
        lane=read(checked(entry["receipt"]))
        assert lane["status"]==entry["status"] and lane["gui_close"]["process_reaped"] and lane["gui_close"]["exit_code"]==0
        controls[name]=lane["status"]
    assert controls["penetration"]=="physical_fail" and controls["unknown_contact"]=="physical_unknown"
    probe=read(checked(result["app_probe"]))
    assert probe["status"]=="pass" and len(probe["slots"])==3
    c=read(RAW/"closeup_independent_001/SELECTED_AUDIT.json")
    o=c["optical_sampling"]
    assert o["closeup_rerender"] and abs(o["optical_span_mm"]-16)<.00001
    projection={}
    for m in o["marks"]:
        assert all(m[state]["native_source_ray"]=="same_open_triangle" and m[state]["triangle"]==m["triangle"] for state in ("preview","before"))
        steps=[]
        for key in ("original_angle_full_xy","full_xy"):
            steps.append(float(np.linalg.norm(np.subtract(m["preview"][key],m["before"][key]))))
        projection[str(m["triangle"])]=steps
    return {"controls":controls,"ordinary_client_preflights":len(probe["slots"]),"engineering_optical_motion_px_original_then_closeup":projection}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    result={"delivery":HEAD,"archive":seal(),"engineering":engineering(),"formal":{}}
    for sid,case,phrase in (("s01","holdout","若审查通过，就保存"),("s02","new_config","复核结果支持保留"),
                            ("s03","holdout","轻档无法在同一笔内完整达到")):
        result["formal"][sid]=model_slot(sid,case,phrase)
    result["review_new_model_or_blender_processes"]=0
    payload=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n"
    if args.out:
        args.out.write_bytes(payload.encode("utf8"))
    else:
        print(payload,end="")
