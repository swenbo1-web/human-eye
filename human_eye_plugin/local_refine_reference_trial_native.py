"""Prepare one explicitly selected reversible trial in the resident Blender host."""
from contextlib import contextmanager
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from . import local_refine_guided_reference_native as guided
from . import local_refine_native as native
from .local_refine_guided_reference import COMPARE, IMAGE_LIMIT, checked_bytes


CACHE = "reference_preparation"
STEP_NAMES = ("point_compare", "locate", "source_region", "bind", "bound_compare", "assess")
SELECTION_FIELDS = ("session_id", "target", "reference", "feature", "preserve", "strength")


@contextmanager
def _phase(spec, stages, name):
    start = perf_counter_ns()
    row = stages[name] = {"status":"failed"}
    try:
        native.guard_deadline(spec)
        yield
        native.guard_deadline(spec)
        row["status"] = "passed"
    finally:
        row["wall_ns"] = perf_counter_ns()-start


def _source_region(spec, host, proof):
    capture = host.capture_scene()
    native.guard_deadline(spec)
    identity = capture["host_identity"]
    state = capture.get("capture_state")
    native.require(capture["source"]=="blender" and capture["unit"]=="m"
                   and capture["coordinate_frame"]=="world" and identity["capture_scope"]=="complete_scene_meshes"
                   and state is not None and host._current_local_refine_source(
                       {"armed_input":spec["armed_input"],"registration":proof}),
                   "guided_reference_prepare_current_region_unverified")
    selected = [row for row in capture["meshes"] if row["name"]==proof["object_name"]]
    native.require(len(selected)==1,"guided_reference_prepare_source_object_ambiguous")
    obj_id = selected[0]["object_id"]
    instances = identity["object_instances"]
    ordered = native.fingerprint([{"host_id":row["object_id"],"instance_id":instances[row["object_id"]],
        "vertices":row["vertices"],"faces":row["faces"]} for row in capture["meshes"]])
    region = {"schema":native.REF_SCHEMA,"document_epoch":identity["document_epoch"],"host_id":obj_id,
              "instance_id":instances[obj_id],"capture_generation":{k:state[k] for k in ("instance_id","epoch","revision")},
              "ordered_geometry_sha256":ordered,"source_triangle_indices":[proof["source_triangle"]]}
    return {**region,"region_id":"source-region:"+native.fingerprint(region)}, (capture,ordered)


def _receipts(compared):
    fields = ("source","image_ref","pixel","view_role","status","reason","triangle","polygon",
              "barycentric","world","skin_material_slot","pose_frame","source_sha256")
    return {role:{key:compared[role][key] for key in fields if key in compared[role]}
            for role in ("target","reference")}


def _same_material(compared, archive, factor, repeat):
    left,right = (compared[role] for role in ("target","reference"))
    row = left["triangle"]
    return (row==right["triangle"] and left["polygon"]==right["polygon"]
            and left["skin_material_slot"]==right["skin_material_slot"]
            and np.linalg.norm(np.asarray(left["barycentric"]) @ archive[2][archive[1][row]]-right["world"])
                * factor <= repeat)


def _selection_sources(spec, sources, authority):
    target, history = sources["current"], sources["historical"]
    native.require(history["source"]["sha256"]==authority["historical_blend_sha256"]
                   and history["frame"]==target["frame"] and history["units_m"]==target["units_m"]
                   and target["object_name"]==history["object_name"]
                   and history["skin_material_slots"] is not None,"guided_reference_prepare_same_pose_lineage_unverified")
    views = []
    for role, source in zip(("target","reference"),(target,history),strict=True):
        ref = spec[role]["image_ref"]
        selected = [value for value in source["views"].values() if value["image_ref"]==ref and value["crop"] is None]
        native.require(len(selected)==1,"guided_reference_prepare_requires_current_and_selected_historical_originals")
        views.extend(selected)
    return views


def _cached(spec, state, key, sources, config, started):
    cached = state.get(CACHE)
    if cached is None:
        return None
    scope = cached["scope"]
    native.require(scope["session"]==spec["session_id"] and state["scope"] is cached["prior"],
                   "guided_reference_preparation_scope_in_use")
    if scope["dirty"]:
        # The stale certificate will also be rejected by activate. Re-read from
        # the original views on this explicit request.
        return None
    native.require(cached["key"]==key,"guided_reference_preparation_different_selection_in_use")
    receipt = cached["receipt"]
    proof = receipt["_prepared_delivery"]
    draft_spec = {**spec,"registration":proof["registration"],"guided_relation":proof["relation"]}
    _, obj = native.bound_scope({"scope":scope},draft_spec)
    live = native.verify_unchanged_context(scope,obj,draft_spec)
    guided.require_bound_relation(draft_spec,scope,live)
    for view in _selection_sources(spec,sources,config["same_side_history"]):
        checked_bytes(view["file"],IMAGE_LIMIT)
    history = sources["historical"]["source"]
    native.require(native.file_hash(Path(history["path"]))==history["sha256"],"guided_reference_historical_blend_changed")
    for item in config["references"]:
        native.guard_deadline(spec)
        checked_bytes({k:item[k] for k in ("path","bytes","sha256")},32*1024**2)
    native.guard_deadline(spec)
    return {**receipt,"preparation_reused":True,"revalidation_wall_ns":perf_counter_ns()-started}


def prepare(spec, host):
    from .local_refine_eye_dose import assess
    from .local_refine_expression_native import plan

    started = perf_counter_ns()
    stages, evidence = {}, {}
    cheekward = {}
    material_vertex_visibility = None
    state = native.state_for()
    prior = state["scope"]
    limits = spec["trial_limits"]
    own = prior if prior is not None and prior["session"]==spec["session_id"] else None
    active = own["active"] if own else None
    attempts = own.get("bounded_trial_attempts",0) if own else 0
    remaining = max(0,limits["attempts"]-attempts)
    base = {"writes":0,"moved_vertex_count":0,"trial_attempts_remaining":remaining,
            "active_preview_ref":active,"geometry_moved_this_request":False}
    stage = "current_state"
    try:
        native.guard_deadline(spec)
        native.require(prior is None or own is not None,"guided_reference_preparation_other_session_scope_in_use")
        native.require(active is None,"guided_reference_preparation_review_existing_preview")
        native.require(remaining>0,"local_refine_trial_attempt_limit_reached")
        native.require(host is not None and spec["strength"] in limits["strengths"],
                       "guided_reference_preparation_strength_or_host_unavailable")
        cfg = spec["guided_reference"]
        sources = json.loads(checked_bytes(cfg["manifest"],128*1024))["cases"][cfg["case"]]["sources"]
        native.require("historical" in sources, "guided_reference_prepare_registered_same_side_source_required")
        observed = spec.get("observation_trial_binding")
        native.require(observed is None or observed["binding"] == guided.binding(native.bpy.context.scene),
                       "guided_reference_observation_scene_changed_repeat_current_observation")
        current = guided._source(spec,sources)
        config, _, live, materials, _, _ = current
        authority = config["same_side_history"]
        key = native.fingerprint({name:spec[name] for name in SELECTION_FIELDS})
        replay = _cached(spec,state,key,sources,config,started)
        if replay is not None:
            return replay
        stage = "point_compare"
        with _phase(spec,stages,stage):
            _selection_sources(spec,sources,authority)
            archive = guided.history_for(spec,sources,config)
            compared = guided._comparison(spec,sources,*current,scope=None,archive=archive)
            evidence = _receipts(compared)
            if "cheekward_center" in compared:
                cheekward["before_binding"] = compared["cheekward_center"]
            native.require(compared["transfer"]=="supported",compared.get("reason","guided_reference_selected_pair_unknown"))
            mapped = compared.get("material_correspondence")
            native.require((mapped is not None and mapped["status"]=="matched" and mapped["selected_reference_is_match"])
                           or (np.array_equal(live.loops,archive[5]) and np.array_equal(live.polygons,archive[3])
                               and np.array_equal(materials,archive[4])
                               and _same_material(compared,archive,config["observation"]["units_m"]*1000.,
                                                  authority["repeat_mm"])),
                           "guided_reference_prepare_same_native_material_point_unverified")
            first = compared["_relation"]
            native.require(observed is None or
                           (first["target_triangle"] == observed["target_triangle"]
                            and np.array_equal(first["target_world"], observed["target_world"])),
                           "guided_reference_observation_point_changed_repeat_current_observation")
            if own is not None:
                _, obj = native.bound_scope(state,spec)
                native.verify_unchanged_context(own,obj,spec)
                native.require(own["bound_source_triangle"]==first["target_triangle"]
                               and np.linalg.norm(own["anchor"]-first["target_world"])*own["metres"]*1000.
                                   <= guided.coarse.RAY_EPSILON_MM,
                               "guided_reference_preparation_different_bound_point")
        stage = "locate"
        with _phase(spec,stages,stage):
            located = plan({**spec,"op":"plan_expression_geometry","pictures":"none","guided_relation":first})
            native.require(located["status"]=="source_identified",located.get("reason","guided_reference_locate_unknown"))
            proof, visual = located["_expression_registration"], located["_expression_visual"]
            if spec["visual"].get("neutral_studio"):
                visual["neutral_studio"] = True
            bound_spec = {**spec,"registration":proof,"visual":visual}
        stage = "source_region"
        with _phase(spec,stages,stage):
            region, snapshot = _source_region(bound_spec,host,proof)
        stage = "bind"
        with _phase(spec,stages,stage):
            staged = {"scope":own}
            if own is None:
                capture, _ = snapshot
                native.start_scope({**bound_spec,"layer":"shape_key","goal":"reconstruct_eye","region_ref":region,
                                    "capture_revision":capture["revision"]},host,staged,snapshot=snapshot)
            scope = staged["scope"]
            del snapshot
        stage = "bound_compare"
        with _phase(spec,stages,stage):
            measured = guided._comparison(bound_spec,sources,*current,scope=scope,archive=archive)
            if "cheekward_center" in measured:
                cheekward["after_binding"] = measured["cheekward_center"]
            relation = measured.get("_relation")
            native.require(relation is not None and relation["bound_scope_ref"]==scope["ref"]
                           and relation["relation_ref"]!=first["relation_ref"],
                           measured.get("reason","guided_reference_prepare_bound_pair_unverified"))
            relation = {**relation,"prepared_strength":spec["strength"]}
        stage = "assess"
        with _phase(spec,stages,stage):
            measured = assess({**bound_spec,"op":"assess_eye_damage","scope_ref":scope["ref"],
                               "guided_relation":relation},state=staged)
            ready = measured["trial_readiness"]
            summary = measured["surface_estimate"]
            material_vertex_visibility = summary.get("same_side_history",{}).get("material_vertex_visibility")
            native.require(ready["can_start_reversible_preview"],ready["reason"])
            native.require(ready["reference_basis"]=="selected_comparison"
                           and summary["same_side_history"]["guided_reference_relation_ref"]==relation["relation_ref"]
                           and ready["trial_attempts_remaining"]==remaining and measured["writes"]==0,
                           "guided_reference_prepare_selected_assessment_unverified")
        stage = "publication"
        result = {**base,"status":"prepared","preparation_reused":False,"scope_ref":scope["ref"],
            "selection":{**evidence,"strength":spec["strength"],"preserve":spec["preserve"]},
            "source_region":{"region_ref":region,"source_vertices":proof["source_vertices"],"unit":"mm"},
            "native_geometry_sha256":measured["evaluated_geometry_sha256"],
            "protection":{"hard_vertex_counts":{k:int(mask.sum()) for k,mask in scope["hard"].items()},
                          "outside_writable_vertices":int((~scope["eligible"]).sum()),
                          "writable_vertices":int(scope["eligible"].sum())},
            "assessment":{"reference_basis":ready["reference_basis"],"quality":summary["status"],
                          "estimated_peak_displacement_mm":summary["planned_peak_mm"],
                          "estimated_total_displacement_mm":summary["planned_total_mm"]},
            "preparation":{"stages":stages,"native_wall_ns":perf_counter_ns()-started,
                           "prebind_relation_ref":first["relation_ref"],"bound_relation_ref":relation["relation_ref"],
                           "prior_scope_ref":own["ref"] if own else None,"reused_bound_scope":own is not None,
                           "scope_publication":"on_the_explicit_preview"},
            "next_actions":{"preview":measured["next_actions"]["preview"]},
            "_prepared_delivery":{"registration":proof,"visual":visual,"relation":relation,
                                  "point_request":{**{k:spec[k] for k in SELECTION_FIELDS if k!="strength"},"op":COMPARE}},
        }
        if cheekward:
            result["cheekward_center"] = cheekward
            result["assessment"]["selected_relative_gap_limit_mm"] = summary["same_side_history"]["selected_relative_gap_limit_mm"]
        if material_vertex_visibility is not None:
            result["assessment"]["material_vertex_visibility"] = material_vertex_visibility
        json.dumps(result,allow_nan=False)
        native.guard_deadline(spec)
        state[CACHE] = {"key":key,"scope":scope,"prior":prior,"receipt":result}
        return result
    except (ValueError,RuntimeError,OSError) as error:
        actions = ({"view_current_draft":guided.action(spec,"view_preview",preview_ref=active,view_set="decision")}
                   if active is not None else {})
        response = {**base,"status":"rejected","failed_stage":stage,"reason":str(error)[:320],"selection":evidence,
                    "preparation":{"stages":stages,"native_wall_ns":perf_counter_ns()-started},"next_actions":actions}
        if cheekward:
            response["cheekward_center"] = cheekward
        if material_vertex_visibility is not None:
            response["material_vertex_visibility"] = material_vertex_visibility
        return response


def activate(spec, state):
    """Adopt an intact prepared scope only for its separate preview request."""
    pending = state.get(CACHE)
    native.require(pending is not None and state["scope"] is pending["prior"],
                   "guided_reference_preparation_expired")
    scope = pending["scope"]
    relation = spec["guided_relation"]
    expected = pending["receipt"]["next_actions"]["preview"]["arguments"]
    native.require(all(spec[key]==expected[key] for key in ("session_id","scope_ref","edit","strength"))
                   and relation["relation_ref"]==expected["relation_ref"] and scope["active"] is None,
                   "guided_reference_prepared_preview_selection_mismatch")
    _, obj = native.bound_scope({"scope":scope},spec)
    live = native.verify_unchanged_context(scope,obj,spec)
    guided.require_bound_relation(spec,scope,live)
    native.guard_deadline(spec)
    state["scope"] = scope
    del state[CACHE]
