"""Freeze same-session comparison oracles from independently reopened 041 files."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_stroke_choice_038"))
import audit038 as geometry

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
ORIGINAL = PRIOR / "engineering/candidate_001"
VISUAL = PRIOR / "independent/visual_001"
DESIGN = "fe2abc2ca84f68e3c4e1be958f71e677b74c6d28"
CONTRACT = DESIGN + ":docs/M6_PLUGIN_REFINE_SELECTED_DRAFT_COMPARE_042_TASK.md"
BLOB = "9570d39f0844d129599b2465e6241ecc27fa9d8c"
A = "51ec9456fa736a6e520dfdedf0bacfa5be3fa341"
STATES = ("before", "subtle", "light")
PAIRS = tuple((a, b) for a in STATES for b in STATES)
REQUIRED_VIEWS = ("target_angle", "portrait")
GUARD_MM = .008
SECTION_NAMES = ("horizontal_radius_div_4", "horizontal_radius_div_2",
                 "vertical_radius_div_4", "vertical_radius_div_2")
read, put, pin = geometry.load, geometry.write, geometry.receipt


def same_bytes(a, b):
    return (a["bytes"], a["sha256"]) == (b["bytes"], b["sha256"])


def get_receipt(path):
    wrapper = read(path)
    return wrapper.get("body", wrapper)


def cold_leaf(stage):
    return geometry.CAPTURE / "before" if stage == "before" else ORIGINAL / f"wind_open_{stage}/cold_scene"


def numeric_snapshot(stage):
    return geometry.load_snapshot(cold_leaf(stage))


def official_images(stage):
    site = ORIGINAL / f"wind_open_{'subtle' if stage == 'before' else stage}"
    suffix = "before" if stage == "before" else "preview"
    stored = read(site / "CASE.json")["photos"]
    official = {}
    for view in ("front", "target_angle", "portrait"):
        row = stored[f"{view}_{suffix}"]
        underlying = pin(row["file"]["path"], row["sha256"])
        assert underlying == row["file"] and underlying["bytes"] == row["bytes"]
        official[view] = {key: row[key] for key in (
            "sha256", "bytes", "camera", "evaluated_geometry_sha256", "width", "height")}
        official[view]["actual_official_png"] = underlying
    opt = VISUAL / ("before" if stage == "before" else f"candidate_{stage}")
    render = read(opt / "RENDER.json")
    fresh = read(opt / "CLOSED.json")
    assert fresh["source_unchanged"] and fresh["exit_code"] == 0 and fresh["completed"]
    assert render["pid"] == fresh["pid"]
    for name in (*REQUIRED_VIEWS, "closeup"):
        row = render["images"][name]
        receipt = pin(row["path"], row["sha256"])
        assert receipt["bytes"] == row["bytes"]
        evidence = {key: row[key] for key in ("sha256", "bytes", "camera", "width", "height")}
        if name in official:
            assert all(official[name][key] == val for key, val in evidence.items()), (stage, name)
        else:
            official[name] = {**evidence, "evaluated_geometry_sha256": render["visible_geometry_sha256"]}
        official[name]["independent_rerendered_png"] = receipt
    return {"images":official,"independent_render":pin(opt / "RENDER.json"),
            "independent_exit":pin(opt / "CLOSED.json"),"render_source":dict(render["source"])}


def endpoint(stage):
    directory = cold_leaf(stage)
    native = read(directory / "NATIVE.json")
    exit_state = read(directory / "CLOSED.json")
    assert native["pid"] == exit_state["pid"]
    assert exit_state["completed"] and exit_state["exit_code"] == 0 and exit_state["source_unchanged"]
    assert pin(native["source"]["path"]) == native["source"]
    assert native["array_file"] == pin(directory / "NATIVE.npz")
    poses = {key:native[key] for key in geometry.POSE_KEYS}
    imagery = official_images(stage)
    reviewed = get_receipt(ORIGINAL / f"wind_open_{'subtle' if stage=='before' else stage}/ORDINARY_REVIEW.json")
    imagery_shape = imagery["images"]["target_angle"]["evaluated_geometry_sha256"]
    if stage == "before":
        reopened = geometry.old_reopen("before")
        shape_hash = geometry.product_wire_geometry(reopened)
        assert imagery_shape==shape_hash==reviewed["local_profile"]["binding"]["before_geometry_sha256"]
        key_coordinates = reopened.get("key_coordinates")
    else:
        closed_path = directory / "NATIVE_REOPEN.json"
        reopened = read(closed_path)
        delivered = read(PRIOR / "deliverables/DELIVERABLES.json")["samples"][stage]["blend"]
        assert pin(delivered["path"]) == delivered and same_bytes(reopened["input"], delivered)
        assert reopened["pid"] == native["pid"] and reopened["input"] == native["source"]
        exercise = reopened["key_exercise"]
        assert exercise["reopened_initial_value"] == exercise["restored_value"] == 1
        assert exercise["restored_geometry_exact"]
        key_coordinates = pin(directory / "SHAPE_KEYS.npz")
        assert key_coordinates == reopened["key_coordinates"]
        shape_hash = geometry.product_wire_geometry(reopened)
        assert imagery_shape==shape_hash==reviewed["evaluated_geometry_sha256"]
    return {"scene_pose":poses,"native_source":native["source"],"native_metadata":pin(directory / "NATIVE.json"),
            "native_arrays":native["array_file"], "reopened_evaluated_geometry_sha256":shape_hash,
            "native_key_coordinates":key_coordinates,
            "native_key_blocks":reopened.get("key_blocks"),"photos":imagery}


def compare_snapshots(first, current, case, anchor):
    registration = case["registration"]
    # Registration is tied to the original material point, not the active
    # draft's absolute location. Both sections use this shared source.
    visible = {}
    for axis in ("horizontal", "vertical"):
        for divisor in (4, 2):
            name = f"{axis}_radius_div_{divisor}"
            width = 2 * registration["max_radius_m"] * 1000 / divisor
            profiles = [geometry.profile(s,case,anchor,axis,1/divisor) for s in (first,current)]
            if all(isinstance(row,tuple) for row in profiles):
                records, span_sets = zip(*profiles,strict=True)
                drift = geometry._mat_drift(first["subject"],current["subject"],*span_sets)
                assert drift<=.002, (name,drift)
                before,after = (row["distance_centre_to_own_chord_mm"] for row in records)
                visible[name] = {"status":"measured","window_mm":width,
                    "from_sag_mm":before,"to_sag_mm":after,"positive_sag_reduction_mm":before-after,
                    "material_drift_mm":drift,
                    "native_section_coverage":[row["actual_foremost_affine_spans"] for row in records]}
            else:
                assert axis=="vertical"
                visible[name] = {"status":"unknown","window_mm":width,
                    "reason":"one or both registered endpoint sections unverified",
                    "independent_endpoint_evidence":[row[0] if isinstance(row,tuple) else row for row in profiles]}
    vertices = registration["source_vertices"]
    weights = np.asarray(registration["barycentric"], dtype=np.float64)
    points = [s["subject"]["world"][vertices] for s in (first,current)]
    delta = weights @ (points[1]-points[0]) * registration["units_m"] * 1000
    signed = float(np.asarray(case["outward"]) @ delta)
    return {"registered_center":{"source_triangle":registration["source_triangle"],
             "native_vertices":vertices,"signed_outward_mm":signed,"world_displacement_mm":delta.tolist(),
             "magnitude_mm":float(np.linalg.norm(delta))},"sections":visible,"health_target_depth_mm":None,
             "comparison_error_mm":GUARD_MM,"coordinate_axis":"registered outward +X, positive is outward"}


def protection(snapshots, case):
    original = snapshots["before"]["subject"]["world"]
    registration = case["registration"]
    oracle = read(PRIOR / "intake/ARCHIVE_ORACLE.json")["comparison_oracles_not_product_inputs"]
    result = {}
    for dose in STATES[1:]:
        current = snapshots[dose]["subject"]["world"]
        for k in geometry.NATIVE_KEYS:
            assert np.array_equal(snapshots[dose]["subject"][k], snapshots["before"]["subject"][k]), k
        assert snapshots[dose]["occluders"].keys() == snapshots["before"]["occluders"].keys()
        for owner, block in snapshots[dose]["occluders"].items():
            assert all(np.array_equal(array,snapshots["before"]["occluders"][owner][k]) for k,array in block.items())
        moved = np.flatnonzero(np.any(current!=original,axis=1)).tolist()
        protected = set().union(*map(set,registration["hard_regions"].values()))
        nine = oracle[dose]["fixed_native_vertices"]
        assert len(nine)==9 and len(moved)==57 and not (set(moved) & (protected | set(nine)))
        assert moved == oracle[dose]["preserved_original_displacements"]
        assert set(moved) <= set(registration["transition_vertices"])
        result[dose]={"total_evaluated_native_vertices":len(current),"moved_native_vertices":moved,
                      "frozen_native_vertices":nine,"hard_protection_and_outside_exact":True}
    assert result["subtle"]["frozen_native_vertices"]==result["light"]["frozen_native_vertices"]
    assert result["subtle"]["moved_native_vertices"]==result["light"]["moved_native_vertices"]
    return result


def freeze(destination):
    began=perf_counter_ns()
    blob=subprocess.check_output(["git","rev-parse",CONTRACT],cwd=REPO,text=True).strip()
    assert blob==BLOB
    case=geometry.configured()
    frames={stage:endpoint(stage) for stage in STATES}
    states={stage:numeric_snapshot(stage) for stage in STATES}
    pose=frames["before"]["scene_pose"]
    assert all(frame["scene_pose"]==pose for frame in frames.values())
    anchor = geometry.measure_registered_anchor(states["before"]["subject"],case["registration"])
    measures={f"{previous}_to_{current}":compare_snapshots(states[previous],states[current],case,anchor)
              for previous,current in PAIRS}
    sagittal="horizontal_radius_div_2"
    delta=lambda start,end:measures[f"{start}_to_{end}"]["sections"][sagittal]["positive_sag_reduction_mm"]
    assert abs(delta("subtle","light")-.2517426408016688)<1e-6
    assert abs(delta("before","light")-.4576775406718912)<1e-6
    assert delta("light","subtle")==-delta("subtle","light")
    assert all(delta(stage,stage)==0 for stage in STATES)
    Path(destination).parent.mkdir(parents=True,exist_ok=True)
    put(destination,{"status":"pass","pre_candidate_archive_only":True,"contract":CONTRACT,"contract_blob":blob,
                     "ordinary_A":A,"registered_skin_and_pose":pose,"geometry":frames,
                     "protection":protection(states,case),"comparisons":measures,
                     "comparison_uncertainty_mm":GUARD_MM,
                     "recipe":"Independent 037 continuous native contour and chord computation on exact 041 reopened vertices",
                     "extra_blender_runs":0,"model_sessions":0,"wall_ns":perf_counter_ns()-began})


def wire_calls(leaf):
    directory=leaf/"production"
    rows={value["id"]:value for raw in (directory/"RX.jsonl").read_bytes().splitlines()
          if (value:=json.loads(raw)).get("id") is not None}
    calls=[]
    for raw in (directory/"TX.jsonl").read_bytes().splitlines():
        row=json.loads(raw)
        if row.get("method")!="tools/call":
            continue
        rid=row["id"]
        raw_reply=rows[rid]["result"]
        body=json.loads(raw_reply["content"][0]["text"])
        clock=read(directory/f"{rid:03}_CLOCK.json")
        assert clock["start_ns"]<=clock["received_ns"] and clock["tx_bytes"]>0 and clock["rx_bytes"]>0
        calls.append({"id":rid,"tool":row["params"]["name"],"args":row["params"]["arguments"],
                      "result":raw_reply,"body":body,"clock":clock})
    return calls


def bind_wire_call(leaf, tag, calls, after=0):
    actual=read(leaf/(tag+".json"))
    matched=next(d for d in calls if d["id"]>after and actual["tool"]==d["tool"]
                 and actual["arguments"]==d["args"] and actual["body"]==d["body"])
    assert actual["is_error"]==bool(matched["result"].get("isError"))
    assert actual["full_reply_utf8_bytes"]==len(matched["result"]["content"][0]["text"].encode("utf-8"))
    return matched


def _expected_image(oracle, stage, view):
    return oracle["geometry"][stage]["photos"]["images"][view]


def verify_views(oracle, leaf, calls, tag, expected_ref, dose, after_id=0):
    matched=bind_wire_call(leaf,tag,calls,after=after_id)
    args,result,body=(matched[k] for k in ("args","result","body"))
    assert args["op"]=="view_preview" and args["preview_ref"]==body["preview_ref"]==expected_ref
    current_hash=oracle["geometry"][dose]["reopened_evaluated_geometry_sha256"]
    assert body["evaluated_geometry_sha256"]==current_hash and body["status"]=="preview_view"
    matches_by_hash={frame["reopened_evaluated_geometry_sha256"]:stage
                     for stage,frame in oracle["geometry"].items()}
    from_stage=matches_by_hash[body["base_geometry_sha256"]]
    media={}
    for image in body["images"]:
        # Only the authoritative raw stdio image block and byte-derived
        # digest may be used to assign a hero picture to one of the states.
        view,state,role=(image[key] for key in ("view","state","role"))
        assert role==view+"_"+state and role not in media and state in ("before","preview")
        stage=from_stage if state=="before" else dose
        expected=_expected_image(oracle,stage,view)
        block=result["content"][image["content_index"]]
        assert block["type"]=="image" and block["mimeType"]=="image/png"
        decoded=b64decode(block["data"],validate=True)
        actual=pin(leaf/(tag+"_PNG")/(role+".png"))
        assert len(decoded)==image["bytes"]==expected["bytes"]==actual["bytes"]
        assert sha256(decoded).hexdigest()==image["sha256"]==expected["sha256"]==actual["sha256"]
        assert image["camera"]==expected["camera"]
        assert image["evaluated_geometry_sha256"]==expected["evaluated_geometry_sha256"]
        assert image["preview_ref"]==expected_ref
        media[role]={"identified_endpoint":stage,"png":actual,
                     "geometry_sha256":image["evaluated_geometry_sha256"],"camera":image["camera"]}
    assert set(media)=={view+"_"+state for view in ("front",*REQUIRED_VIEWS) for state in ("before","preview")}
    for view in ("front",*REQUIRED_VIEWS):
        assert media[view+"_before"]["camera"]==media[view+"_preview"]["camera"]
    return {"request_id":matched["id"],"from_endpoint":from_stage,"to_endpoint":dose,"media":media,
            "work":body.get("work",{}),"signed_available":True,
            "render_appearance_sha256":body["render_appearance_sha256"],
            "labelled_comparison_basis":body.get("comparison_image_basis")}


def verify_profile(oracle, review, draft, expected_dose):
    geometry_stages={item["reopened_evaluated_geometry_sha256"]:name
                     for name,item in oracle["geometry"].items()}
    evidence=review["local_profile"]
    stub=evidence["binding"]
    source_hash=stub["before_geometry_sha256"]
    current_hash=oracle["geometry"][expected_dose]["reopened_evaluated_geometry_sha256"]
    assert stub["current_geometry_sha256"]==review["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"]==current_hash
    assert stub["preview_ref"]==review["preview_ref"]==draft["preview_ref"]
    assert evidence["reference_target_depth_mm"] is None and evidence["writes"]==0
    source_stage=geometry_stages[source_hash]
    old=oracle["comparisons"][f"{source_stage}_to_{expected_dose}"]["sections"]
    actual={}
    for name,row in evidence["sections"].items():
        assert row["status"]==old[name]["status"]
        if row["status"]=="measured":
            for key,value in (("from_sag_mm",row["before"]["center_sag_mm"]),
                              ("to_sag_mm",row["after"]["center_sag_mm"]),
                              ("positive_sag_reduction_mm",row["center_sag_decrease_mm"])):
                assert abs(value-old[name][key])<=GUARD_MM
            actual[name]={"status":"measured","sag_mm":[row["before"]["center_sag_mm"],row["after"]["center_sag_mm"]],
                          "positive_sag_reduction_mm":row["center_sag_decrease_mm"]}
        else:
            assert name.startswith("vertical")
            actual[name]={"status":"unknown"}
    return {"from_endpoint":source_stage,"to_endpoint":expected_dose,"comparison_sections":actual,
            "reference_target_depth_mm":None,"read_writes":0}


def native_probe(path):
    response=read(path)["response"]
    assert response["status"]=="success" and response["result"]["executed"]
    lines=response["result"]["result"].splitlines()
    data=next(line.removeprefix("QA021=") for line in lines if line.startswith("QA021="))
    return json.loads(data)


def device_match(oracle, leaf, dose, position, draft):
    item=oracle["geometry"][dose]
    marker="FIRST" if position=="first" else "SECOND"
    path=leaf/("NATIVE_"+marker+".npz")
    observed=pin(path)
    cold=item["native_arrays"]
    assert pin(cold["path"])==cold
    with np.load(cold["path"],allow_pickle=False) as stable,np.load(path,allow_pickle=False) as active:
        assert all(np.array_equal(stable[k],active[k]) for k in ("local","world","triangles","matrix"))
        current_coordinates=sha256(active["local"].tobytes()).hexdigest()
    frame=native_probe(leaf/(marker+"_NATIVE_PROBE.json"))
    prior_keys=[[k["name"],k["value"],k["coordinates_sha256"]] for k in item["native_key_blocks"]]
    assert frame["evaluated"]==current_coordinates and frame["keys"]==prior_keys
    assert frame["frame"]==item["scene_pose"]["frame"][0]
    evidence=draft["visible_support"]
    expected_protection=oracle["protection"][dose]
    assert sorted(evidence["fixed_vertices"])==expected_protection["frozen_native_vertices"]
    assert evidence["retained_moved_vertex_count"]==len(expected_protection["moved_native_vertices"])==57
    assert evidence["retained_face_count"]==132
    return {"native_arrays":observed,"coordinate_hash":current_coordinates,
            "as_reopened":cold,"native_probe":frame,"motion_and_protection":expected_protection}



def check_bound_comparison(oracle, body, calls, leaf, *, current, current_view=None, previous=None, previous_view=None):
    comparison = body["draft_comparison"]
    scope = body.get("scope_ref", body["local_profile"]["binding"]["scope_ref"])
    binding = comparison["binding"]
    current_dose = current["strength"]
    previous_dose = previous["strength"] if previous else "before"
    original = {"kind":"original","preview_ref":None,
                "evaluated_geometry_sha256":oracle["geometry"]["before"]["reopened_evaluated_geometry_sha256"]}

    def endpoint(kind, draft):
        return {"kind":kind,"preview_ref":draft["preview_ref"],
                "evaluated_geometry_sha256":draft["evaluated_geometry_sha256"]}

    active = endpoint("current_active",current)
    earlier = endpoint("previous_active",previous) if previous else original
    assert binding["original"] == original and binding["current"] == active and binding["previous"] == earlier
    registration = geometry.configured()["registration"]
    assert binding["scope_ref"] == scope == current["scope_ref"]
    assert binding["source_triangle"] == registration["source_triangle"]
    assert binding["frame"] == oracle["registered_skin_and_pose"]["frame"] and binding["object_name"] == registration["object_name"]
    assert binding["layer"] == geometry.MANAGED_LAYER
    assert body.get("session_id", binding["session_id"]) == binding["session_id"]
    assert {q["args"]["session_id"] for q in calls if q["args"].get("preview_ref") == current["preview_ref"]} == {binding["session_id"]}
    assert comparison["healthy_depth_mm"] is None and comparison["writes"] == 0
    assert comparison["section_sightline"] == "fixed_to_original_registration_for_both_drafts"
    assert comparison["section_comparison_uncertainty_mm"] == GUARD_MM
    assert set(comparison["sections"]) == set(SECTION_NAMES)
    vis = comparison["visibility"]
    assert vis["status"] == "clear"
    assert vis["scope"] == "actual_changed_faces_in_registered_finite_direction"
    assert vis["previous_changed_face_count"] in (0,132) and vis["current_changed_face_count"] == 132
    for label, stage in (("relative_to_previous",previous_dose),("relative_to_original","before")):
        expected = oracle["comparisons"][f"{stage}_to_{current_dose}"]
        center = comparison["center"][label]
        assert center["status"] == "measured"
        outward = expected["registered_center"]["signed_outward_mm"]
        assert abs(center["outward_mm"] - outward) <= GUARD_MM
        assert abs(center["distance_mm"] - expected["registered_center"]["magnitude_mm"]) <= GUARD_MM
        assert center["direction"] == ("outward" if outward > 0 else "inward" if outward < 0 else "unchanged")
        for name, row in comparison["sections"].items():
            expect = expected["sections"][name]
            seen = row[label]
            assert row["full_width_mm"] == expect["window_mm"]
            assert expect["status"] == seen["status"]
            if seen["status"] == "unknown":
                assert seen.get("reason") and "center_sag_decrease_mm" not in seen
            else:
                for k, expect_k in (("before_center_sag_mm","from_sag_mm"),
                                    ("after_center_sag_mm","to_sag_mm"),
                                    ("center_sag_decrease_mm","positive_sag_reduction_mm")):
                    assert abs(seen[k]-expect[expect_k]) <= GUARD_MM
                delta = expect["positive_sag_reduction_mm"]
                assert seen["shape_change"] == ("within_error" if abs(delta) <= GUARD_MM else
                                               "shallower_at_center" if delta > 0 else "deeper_at_center")
    photos = comparison["images"]
    assert photos["default_view_preview_basis"] == {"before":original,"preview":active}
    verified = photos["already_published_previous_to_current"]
    assert set(verified) == {"target_angle_preview","portrait_preview","closeup_preview"}
    for role, pair in verified.items():
        if previous_view and current_view and role in previous_view["media"] and role in current_view["media"]:
            assert pair["status"] == "paired", (role,pair)
            for label, part, native in (("previous",previous_view,earlier),("current",current_view,active)):
                image = pair[label]
                item = part["media"][role]
                expected = _expected_image(oracle,item["identified_endpoint"],role.removesuffix("_preview"))
                camera = sha256(json.dumps(item["camera"],sort_keys=True).encode("utf8")).hexdigest()
                assert image == {"preview_ref":native["preview_ref"],
                                 "evaluated_geometry_sha256":native["evaluated_geometry_sha256"],
                                 "sha256":item["png"]["sha256"],"bytes":item["png"]["bytes"],
                                 "width":expected["width"],"height":expected["height"],"camera_sha256":camera,
                                 "appearance_sha256":part["render_appearance_sha256"]}, (label,role)
            assert pair["previous"]["camera_sha256"] == pair["current"]["camera_sha256"]
            assert pair["previous"]["appearance_sha256"] == pair["current"]["appearance_sha256"]
        else:
            assert pair["status"] == "unknown" and pair.get("reason")
            assert "previous" not in pair and "current" not in pair
    return comparison


def audit_lane(oracle, leaf):
    leaf=Path(leaf)
    case=read(leaf/"CASE.json")
    calls=wire_calls(leaf)
    stats={"case":pin(leaf/"CASE.json"),"outcome":case["status"],"arm":case["arm"],
           "ordinary_calls":len(calls),"wall_ns":case["wall_ns"],"model_sessions":0,"published_blend_count":0,
           "separate_production_stdio_closed":read(leaf/"production/CLOSED.json"),
           "separate_owned_blender_closed":pin(leaf/"OWNER_EXIT.json")}
    assert stats["separate_production_stdio_closed"]["exit_code"]==0
    assert stats["separate_production_stdio_closed"]["reader_closed"]
    assert read(leaf/"OWNER_EXIT.json")["status"]=="pass"
    assert not list((leaf/"delivery").glob("*.blend"))
    stats["calls"]=[{"id":q["id"],"operation":q["args"].get("op",q["tool"]),"engine_outcome":q["body"].get("status"),
                    "wall_ns":q["clock"]["received_ns"]-q["clock"]["start_ns"],
                    "tx_bytes":q["clock"]["tx_bytes"],"rx_bytes":q["clock"]["rx_bytes"]} for q in calls]
    if "first" not in case:
        assert case["status"]=="occlusion_refused"
        stopped=bind_wire_call(leaf,"FOREGROUND_PLAN",calls)
        assert not stopped["body"].get("plan_ref")
        assert native_probe(leaf/"FOREGROUND_UNCHANGED.json")==native_probe(leaf/"NATIVE_BEFORE.json")
        return stats
    first=case["first"]
    first_proof=device_match(oracle,leaf,first["strength"],"first",first)
    first_view=verify_views(oracle,leaf,calls,"FIRST_COMPLETE_VIEW",first["preview_ref"],first["strength"])
    first_profile=verify_profile(oracle,case["first_review"],first,first["strength"])
    assert first_profile["from_endpoint"]==first_view["from_endpoint"]=="before"
    assert first["visible_support"]["basis_preview_ref"] is None
    stats.update(first_native=first_proof,first_view=first_view,first_profile=first_profile)
    if case["arm"] == "B":
        preview = bind_wire_call(leaf,"FIRST_VISIBLE_PREVIEW",calls)["body"]
        review = bind_wire_call(leaf,"FIRST_ORDINARY_REVIEW",calls)["body"]
        first_comparison = check_bound_comparison(oracle,review,calls,leaf,current=first)
        assert first_comparison == check_bound_comparison(oracle,preview,calls,leaf,current=first)
        assert first_view["labelled_comparison_basis"] == first_comparison["images"]["default_view_preview_basis"]
        stats["first_ordinary_comparison"] = first_comparison
    if case["status"]!="two_actual_drafts":
        retained=native_probe(leaf/"EXTERNAL_REFUSE_PRESERVES_SELECTED.json") if case["status"]=="external_refused" else None
        if retained is not None:
            assert retained==first_proof["native_probe"]
        stats["first_exact_after_refusal"]=retained is not None
        return stats
    second=case["second"]
    assert first["scope_ref"]==second["scope_ref"] and first["preview_ref"]!=second["preview_ref"]
    assert second["visible_support"]["basis_preview_ref"]==first["preview_ref"]
    assert second["visible_support"]["before_geometry_sha256"]==first["evaluated_geometry_sha256"]
    second_proof=device_match(oracle,leaf,second["strength"],"second",second)
    second_view=verify_views(oracle,leaf,calls,"SECOND_COMPLETE_VIEW",second["preview_ref"],second["strength"],
                            after_id=first_view["request_id"])
    repeat_view=verify_views(oracle,leaf,calls,"SECOND_REPEATED_VIEW",second["preview_ref"],second["strength"],
                            after_id=second_view["request_id"])
    restored_view=verify_views(oracle,leaf,calls,"RESTORED_FIRST_COMPLETE_VIEW",first["preview_ref"],first["strength"],
                              after_id=repeat_view["request_id"])
    assert repeat_view["work"].get("preview_renders_this_request")==0
    assert restored_view["work"].get("preview_renders_this_request")==0
    actual_profile=verify_profile(oracle,case["second_review"],second,second["strength"])
    assert actual_profile==verify_profile(oracle,case["repeated_review"],second,second["strength"])
    assert first_profile==verify_profile(oracle,case["restored_review"],first,first["strength"])
    assert native_probe(leaf/"FIRST_EXACT_AFTER_REVERT.json")==first_proof["native_probe"]
    revert=case["revert"]
    assert revert["selected_draft_restored_exactly"] and revert["restored_selected_preview_ref"]==first["preview_ref"]
    assert revert["evaluated_geometry_sha256"]==first["evaluated_geometry_sha256"]
    assert revert["shape_key_coordinate_sha256"]==first["shape_key_coordinate_sha256"]
    assert bind_wire_call(leaf,"FIRST_REF_IS_NOT_CURRENT",calls)["result"]["isError"]
    assert bind_wire_call(leaf,"REVERTED_SECOND_REF_EXPIRED",calls)["result"]["isError"]
    if case["arm"] == "B":
        staged = bind_wire_call(leaf,"SECOND_VISIBLE_PREVIEW",calls)["body"]
        second_preview = check_bound_comparison(oracle,staged,calls,leaf,current=second,previous=first)
        reviewed = bind_wire_call(leaf,"SECOND_ORDINARY_REVIEW",calls)["body"]
        second_comparison = check_bound_comparison(oracle,reviewed,calls,leaf,current=second,
            current_view=second_view,previous=first,previous_view=first_view)
        repeated = bind_wire_call(leaf,"SECOND_REPEATED_REVIEW",calls)["body"]
        assert second_comparison == check_bound_comparison(oracle,repeated,calls,leaf,current=second,
            current_view=second_view,previous=first,previous_view=first_view)
        restored = bind_wire_call(leaf,"RESTORED_FIRST_ORDINARY_REVIEW",calls)["body"]
        assert first_comparison == check_bound_comparison(oracle,restored,calls,leaf,current=first)
        assert {k:v for k,v in second_preview.items() if k != "images"} == {
            k:v for k,v in second_comparison.items() if k != "images"}
        for evidence_view in (second_view,repeat_view):
            assert evidence_view["labelled_comparison_basis"] == second_comparison["images"]["default_view_preview_basis"]
        assert restored_view["labelled_comparison_basis"] == first_comparison["images"]["default_view_preview_basis"]
        stats.update(second_preview_comparison_when_images_unknown=second_preview,
                     second_ordinary_comparison_after_actual_image_publication=second_comparison,
                     first_comparison_restored_without_stale_metrics=True)
    stats.update(second_native=second_proof,second_view=second_view,restored_view=restored_view,repeat_view=repeat_view,
                 second_ordinary_profile=actual_profile,restored_first_coordinates_and_key_weight_exact=True,
                 protection_fixed_in_both_drafts=True,required_source_pairs_established=True)
    return stats


def audit():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    target=sub.add_parser("freeze")
    target.add_argument("destination",type=Path)
    target=sub.add_parser("audit")
    target.add_argument("destination",type=Path)
    target.add_argument("generation",type=Path)
    target.add_argument("--oracle",type=Path,default=ROOT/"independent/FROZEN_ORACLE.json")
    args=parser.parse_args()
    if args.mode=="freeze":
        freeze(args.destination)
        return
    frozen=read(args.oracle)
    began=perf_counter_ns()
    result={leaf.name:audit_lane(frozen,leaf) for leaf in sorted(args.generation.iterdir())
            if leaf.is_dir() and (leaf/"CASE.json").is_file()}
    args.destination.parent.mkdir(parents=True,exist_ok=True)
    put(args.destination,{"status":"pass","oracle":pin(args.oracle),"lanes":result,
                          "extra_blender_runs":0,"model_sessions":0,"wall_ns":perf_counter_ns()-began})


if __name__=="__main__":
    audit()