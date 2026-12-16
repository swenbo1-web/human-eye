"""Bind selected gallery pixels to live and archived native skin."""
from io import BytesIO
import json
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native
from .local_refine_cheekward import OFFSETS_MM, SPAN_MM, center_displacement
from .local_refine_guided_reference import GALLERY, PREPARE, checked_bytes, is_regional


_CURRENT_SCOPE = object()


def _source(spec, sources):
    config = spec.get("expression_repair") or spec["same_side_review"]
    obs = config["observation"]
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    obj = scene.objects.get(obs["object_name"])
    disk, _ = native.isolated_file(spec)
    native.require(obj is not None and obj.type == "MESH" and obj.visible_get()
                   and [scene.frame_current,scene.frame_subframe] == obs["frame"]
                   and scene.unit_settings.scale_length == obs["units_m"]
                   and native.file_hash(disk) == spec["expected_input_sha256"],
                   "guided_reference_current_source_changed")
    mesh = native.mesh_read(obj)
    native.require(mesh.geometry() == sources["current"]["geometry_sha256"],
                   "guided_reference_original_image_expired_after_geometry_change")
    materials = native.coordinates(obj.evaluated_get(graph).data.polygons,"material_index",1,np.int32)
    return config, obj, mesh, materials[mesh.polygons], scene, graph


def _cameras(source):
    return [coarse.Camera(source["views"][role]) for role in ("front","oblique")]


def _inside(camera, xy):
    return bool(np.all((np.asarray(xy)>=0) & (np.asarray(xy)<camera.size)))


def _current(scene, graph, obj, mesh, material, slots, camera, second, pixel, eps, *, world=None):
    if not _inside(camera,pixel):
        return None, "pixel_outside_original_view"
    hit, point, normal, polygon, owner, _ = camera.ray(scene,graph,pixel)
    if not hit:
        return None, "background_in_actual_view"
    if owner.original != obj:
        return None, "other_object_is_first_in_view"
    point = np.asarray(point,dtype=float)
    indices = np.flatnonzero((mesh.polygons==polygon) & np.isin(material,slots))
    tri = coarse._triangle(point,indices,{"world":mesh.world if world is None else world,"triangles":mesh.faces},eps)
    if tri is None or np.asarray(normal) @ camera.back <= .15:
        return None, "first_hit_not_registered_skin"
    paired, reason, _ = coarse._other_view(obj,scene,graph,second,point,int(polygon),eps)
    if not paired:
        return None, reason
    return (tri[0], int(polygon), tri[1], point, int(material[tri[0]])), None


def _history(source, *, pinned=None):
    native.require(native.file_hash(Path(source["source"]["path"]))==source["source"]["sha256"],
                   "guided_reference_historical_blend_changed")
    data = checked_bytes(source["native"],32*1024**2) if pinned is None else pinned
    with np.load(BytesIO(data),allow_pickle=False) as a:
        world, faces, polygons, slots = (a[key] for key in ("world","triangles","polygons","material_slots"))
        loops = a["triangle_loops"] if "triangle_loops" in a else None
    native.require(0<len(world)<=160_000 and 0<len(faces)<=360_000 and world.shape[1:]==(3,)
        and faces.shape[1:]==(3,) and polygons.shape==slots.shape==(len(faces),)
        and faces.dtype.kind in "iu" and np.isfinite(world).all() and faces.min()>=0 and faces.max()<len(world),
        "guided_reference_invalid_historical_native_rows")
    return BVHTree.FromPolygons(world.tolist(), faces.tolist(), all_triangles=True), faces, world, polygons, slots, loops


def history_for(spec, sources, config):
    from . import local_refine_material_native as material

    source = sources["historical"]
    return material.history(spec,source) if material.authorized(config,sources) else _history(source)


def _historic(data, allowed, camera, second, pixel, eps):
    if not _inside(camera,pixel):
        return None, "pixel_outside_original_view"
    tree, faces, world, polygons, slots, _ = data
    point, normal, row, _ = tree.ray_cast(Vector(camera.origin(pixel)),camera.direction,coarse.FAR)
    if row is None:
        return None, "background_in_historical_view"
    if allowed is not None and slots[row] not in allowed:
        return None, "historical_first_hit_not_registered_skin"
    if normal.dot(Vector(camera.back))<=.15:
        return None, "historical_first_hit_grazing"
    p = np.asarray(point,dtype=float)
    q = second.pixels(p)
    if not _inside(second,q):
        return None, "outside_historical_second_view"
    check, other_normal, other_row, _ = tree.ray_cast(Vector(second.origin(q)),second.direction,coarse.FAR)
    if (check is None or polygons[other_row]!=polygons[row] or (check-point).length>eps
            or other_normal.dot(Vector(second.back))<=.15):
        return None, "historical_view_first_native_face_differs"
    tri = coarse._triangle(p,[row],{"world":world,"triangles":faces},eps)
    if tri is None:
        return None, "historical_native_barycentric_unverified"
    return (int(row),int(polygons[row]),tri[1],p,int(slots[row]) if allowed else None),None


def _witness(alias, ref, pixel, hit, reason):
    base = {"source":alias,"image_ref":ref,"pixel":pixel}
    if hit is None:
        return {**base,"status":"unknown","reason":reason}
    tri, polygon, barycentric, world, slot = hit
    return {**base,"status":"observed","triangle":tri,"polygon":polygon,"barycentric":list(barycentric),
            "world":world.tolist(),"skin_material_slot":slot}


def _section(hit, front, angle, observe, feature, scale, *, native_samples=None):
    # The end stations and all intervening sampled stations are read in both
    # registered views. No conclusions are drawn for gaps or between stations.
    offsets = np.linspace(-3.5,3.5,15) if feature=="horizontal_relief" else OFFSETS_MM
    tangent = front.right if feature=="horizontal_relief" else -front.up
    points = []
    for offset in offsets:
        pixel = front.pixels(hit[3] + tangent*(offset/scale))
        sample, reason = observe(front,angle,pixel)
        if native_samples is not None:
            native_samples.append(sample)
        points.append({"offset_mm":float(offset),"source_triangle":None if sample is None else sample[0],
                       "reason":reason,"outward_mm":None if sample is None else float((sample[3]-hit[3])@front.back*scale)})
    result = {"feature":feature,"axis":"screen_right" if feature=="horizontal_relief" else "toward_cheek",
              "covered":sum(p["source_triangle"] is not None for p in points),"stations":len(points),"samples":points}
    if result["covered"]!=len(points):
        return {**result,"status":"unknown","value":None}
    a,b = points[0]["outward_mm"],points[-1]["outward_mm"]
    if feature=="horizontal_relief":
        return {**result,"status":"measured","value":.5*(a+b)-points[len(points)//2]["outward_mm"],
                "definition":"outward height of endpoint chord minus center","unit":"mm"}
    return {**result,"status":"measured","value":(b-a)/SPAN_MM,
            "definition":"signed outward change per mm from center toward cheek","unit":"mm/mm"}


def _matched_cheekward_station(current, old, world, mesh, archive, factor, repeat, outward, offset):
    if current is None or old is None:
        return {"offset_mm": offset, "status": "unknown", "reason": "registered_skin_missing_in_one_or_both_views"}
    row = current[0]
    if current[:2] != old[:2] or current[4] != old[4]:
        return {"offset_mm": offset, "status": "unknown", "reason": "different_native_triangle_polygon_or_material_slot"}
    corners = mesh.faces[row]
    current_bary, old_bary = np.asarray(current[2]), np.asarray(old[2])
    old_native_world = archive[2][corners]
    current_native_world = world[corners]
    material_error = max(np.linalg.norm(current_bary @ old_native_world - old[3]),
                         np.linalg.norm(old_bary @ current_native_world - current[3])) * factor
    if material_error > repeat:
        return {"offset_mm": offset, "status": "unknown", "reason": "same_native_material_point_outside_repeatability",
                "material_reprojection_error_mm": float(material_error)}
    return {"offset_mm": offset, "status": "paired", "triangle": row, "polygon": current[1],
            "ordered_vertices": corners.tolist(), "material_slot": current[4],
            "current_barycentric": list(current[2]), "historical_barycentric": list(old[2]),
            "current_world": current[3].tolist(), "historical_world": old[3].tolist(),
            "historical_minus_current_outward_mm": float((old[3]-current[3]) @ outward * factor),
            "material_reprojection_error_mm": float(material_error)}


def _cheekward_center(sources, config, mesh, materials, archive, front,
                      hits, sections, samples, factor, repeat, detailed):
    old = sources["historical"]
    current = sources["current"]
    authority = config.get("same_side_history")
    unknown = {"status": "unknown", "supports_outward_center_trial_assessment": False}
    if (not authority or authority["historical_blend_sha256"] != old["source"]["sha256"]
            or old["object_name"] != current["object_name"] or old["frame"] != current["frame"]
            or old["units_m"] != current["units_m"] or old["skin_material_slots"] is None):
        return {**unknown, "reason": "cheekward_same_source_pose_and_outward_axis_unverified"}
    old_front = coarse.Camera(old["views"]["front"])
    if not all(np.allclose(getattr(front, key), getattr(old_front, key), atol=1e-5, rtol=0)
               for key in ("back", "up", "right")):
        return {**unknown, "reason": "cheekward_same_source_pose_and_outward_axis_unverified"}
    if not (np.array_equal(mesh.faces, archive[1]) and np.array_equal(mesh.loops, archive[5])
            and np.array_equal(mesh.polygons, archive[3]) and np.array_equal(materials, archive[4])):
        return {**unknown, "reason": "cheekward_native_face_corner_and_material_correspondence_unverified"}
    world = mesh.world
    # Use the caller's original material point for station zero. The other
    # stations are taken in both registered views of each live/archived surface.
    pairs = [_matched_cheekward_station(hits[0], hits[1], world, mesh, archive, factor, repeat, front.back, 0.)]
    for offset, now, before in zip(OFFSETS_MM[1:], samples[0][1:], samples[1][1:], strict=True):
        pairs.append(_matched_cheekward_station(now, before, world, mesh, archive, factor, repeat, front.back, offset))
    center, far = pairs[0], pairs[-1]
    coverage = {"center": center, "far": far, "paired_stations": sum(row["status"] == "paired" for row in pairs),
                "stations": len(OFFSETS_MM)}
    if detailed:
        coverage["station_pairs"] = pairs
    if center["status"] != "paired" or far["status"] != "paired":
        return {**unknown, **coverage, "reason": "cheekward_center_or_far_material_point_unproven"}
    if any(section["value"] is None for section in sections):
        return {**unknown, **coverage, "reason": "cheekward_one_or_both_registered_sections_incomplete"}
    evidence = center_displacement(center["historical_minus_current_outward_mm"],
                                   far["historical_minus_current_outward_mm"],
                                   sections[0]["value"], sections[1]["value"], repeat,
                                   [row.get("historical_minus_current_outward_mm") for row in pairs])
    return {**evidence, **coverage}


def binding(scene):
    return native.fingerprint([native.frame_identity(scene),native.scene_manifest(scene)])


def require_bound_relation(spec, scope, live):
    relation = spec.get("guided_relation")
    if relation is None:
        return
    native.require(relation["bound_scope_ref"]==scope["ref"] and scope["session"]==spec["session_id"],
                   "guided_reference_repeat_selected_point_comparison_after_binding")
    native.require(relation["scene_binding"]==binding(bpy.context.scene)
                   and relation["current_mesh_geometry"]==live.geometry(),
                   "guided_reference_relation_current_scene_changed_recompare")
    native.require(relation["target_triangle"]==scope["bound_source_triangle"]
                   and relation["target_triangle"]==spec["registration"]["source_triangle"]
                   and np.linalg.norm(scope["anchor"]-relation["target_world"])*scope["metres"]*1000.<=coarse.RAY_EPSILON_MM,
                   "guided_reference_target_requires_returned_locate_and_new_bound_scope")


def action(spec, op, **arguments):
    return {"tool":"human_eye_local_refine","arguments":{"op":op,"session_id":spec["session_id"],**arguments}}


def _session_scope(spec):
    scope = bpy.app.driver_namespace.get(native.STORE,{}).get("scope")
    return scope if scope is not None and scope["session"]==spec["session_id"] else None


def _matching_scope(spec, scope, triangle, world):
    return (scope is not None and not scope["dirty"] and scope["bound_source_triangle"]==triangle
            and np.linalg.norm(scope["anchor"]-world)*scope["metres"]*1000.<=coarse.RAY_EPSILON_MM
            and spec["registration"].get("source_triangle")==triangle)


def _route(spec, relationship):
    scope = _session_scope(spec)
    active = scope["active"] if scope else None
    limits = spec.get("trial_limits")
    used = scope.get("bounded_trial_attempts",0) if scope else 0
    remaining = max(0,limits["attempts"]-used) if limits is not None else None
    context = {"geometry_moved_this_request":False,"trial_attempts_remaining":remaining,
               "active_preview_ref":active,"bound_scope_ref":scope["ref"] if scope else None,
               "registered_source_triangle":spec["registration"].get("source_triangle"),
               "bound_source_triangle":scope["bound_source_triangle"] if scope else None}
    if active:
        return {**context,"next_stage":"review_active_preview"}, {"view_current_draft":action(
            spec,"view_preview",preview_ref=active,view_set="decision")}
    if relationship is None or not spec.get("expression_repair"):
        return {**context,"next_stage":"read_only"}, {"gallery":action(spec,GALLERY)}
    if remaining==0:
        return {**context,"next_stage":"trial_attempt_limit_reached"}, {"gallery":action(spec,GALLERY)}
    common = {"relation_ref":relationship["relation_ref"]}
    if scope is not None and relationship["bound_scope_ref"]==scope["ref"]:
        strengths = limits["strengths"] if limits else list(native.STRENGTH_FRACTIONS)
        name = "moderate" if "moderate" in strengths else strengths[0]
        return {**context,"next_stage":"assess_selected_reference_in_current_scope"}, {
            "assess":action(spec,"assess_eye_damage",scope_ref=scope["ref"],strength=name,**common)}
    return {**context,"next_stage":"locate_and_bind_selected_point_with_original_permission"}, {
        "locate":action(spec,"diagnose_coarse_eye",**common)}


def _comparison(spec, sources, config, obj, mesh, materials, scene, graph, *, scope=_CURRENT_SCOPE,
                archive=None):
    cfg = spec["guided_reference"]
    native.guard_deadline(spec)
    refs = {v["image_ref"]:(alias,v) for alias,source in sources.items() for v in source["views"].values()}
    proposals = [spec["target"],spec["reference"]]
    native.require(all(p["image_ref"] in refs for p in proposals),"guided_reference_unknown_or_expired_image")
    target, donor = [refs[p["image_ref"]] for p in proposals]
    native.require(target[0]=="current","guided_reference_target_must_be_current")
    obs = config["observation"]
    factor = obs["units_m"]*1000.
    eps = coarse.RAY_EPSILON_MM/factor
    feature = spec["feature"]
    front, angle = _cameras(sources["current"])

    def read_current(camera, second, pixel):
        return _current(scene,graph,obj,mesh,materials,obs["skin_material_slots"],camera,second,pixel,eps)

    outputs, hits, samples = [], [], []
    for p,(alias,view) in zip(proposals,(target,donor),strict=True):
        native.guard_deadline(spec)
        checked_bytes(view["file"],5*1024**2)
        native.require(view["crop"] is None,"guided_reference_full_view_required")
        camera = coarse.Camera(view)
        sf, so = _cameras(sources[alias])
        second = so if np.allclose(camera.back,sf.back,rtol=0,atol=1e-5) else sf
        if alias=="historical":
            if archive is None:
                archive = history_for(spec,sources,config)
            allowed = sources[alias]["skin_material_slots"]
            def observe(c,s,xy):
                return _historic(archive,allowed,c,s,xy,eps)
        else:
            observe = read_current
        hit, reason = observe(camera,second,p["pixel"])
        witness = _witness(alias,p["image_ref"],p["pixel"],hit,reason)
        sampled = []
        if hit is not None:
            witness.update(section=_section(hit,sf,so,observe,feature,factor,
                                           native_samples=sampled if feature=="cheekward_slope" else None),
                           pose_frame=sources[alias]["frame"],source_sha256=sources[alias]["source"]["sha256"])
            if spec.get("measurement_detail","summary")!="points":
                witness["section"].pop("samples")
        witness["view_role"] = next(role for role,row in sources[alias]["views"].items()
                                   if row["image_ref"]==p["image_ref"])
        outputs.append(witness)
        hits.append(hit)
        samples.append(sampled)
    result = {"status":"reference_compared","transfer":"unknown","writes":0,"target":outputs[0],
              "reference":outputs[1],"preserve":spec["preserve"],"feature":feature,
              "geometry_edit_authorized":False,"decision":"retain_current_shape"}
    from . import local_refine_material_native as material

    mapped = (donor[0]=="historical" and material.authorized(config,sources)
              and not np.array_equal(mesh.faces,archive[1]))
    if mapped and hits[0] is not None:
        from .local_refine_guided_region_native import ReadSurfaces

        index, cost = material.match_index(spec,sources,mesh,materials,archive)
        read = ReadSurfaces(spec,sources,obj,mesh,materials,mesh.world,archive,scene,graph,factor)
        pair = material.resolve(spec,index,sources,"current",outputs[0]["view_role"],
                                outputs[0]["pixel"],hits[0],read,front.back)
        mate = pair.get("historical")
        selected = bool(mate is not None and hits[1] is not None and hits[1][0]==mate["triangle"]
                        and np.linalg.norm(hits[1][3]-np.asarray(mate["world"]))*factor <= coarse.RAY_EPSILON_MM)
        result["material_correspondence"] = {**pair,"selected_reference_is_match": selected}
        result["material_index_work"] = cost
        if not selected:
            if mate is not None:
                result["next_actions"] = {"inspect_same_material_point": action(
                    spec,"compare_reference",target=spec["target"],feature=feature,preserve=spec["preserve"],
                    reference={"image_ref":mate["image_ref"],"pixel":mate["pixel"]})}
            return {**result,"reason":pair.get("reason","chosen_history_point_is_not_the_verified_mate")}
        if feature != "horizontal_relief":
            return {**result,"reason":"mapped_point_only_supports_original_outward_assessment"}
    elif mapped:
        result["material_correspondence"] = {"status":"unknown","reason":outputs[0]["reason"],
                                             "selected_reference_is_match":False}
    if not all(h is not None for h in hits):
        return {**result,"reason":"selected_surface_not_proven_in_both_views"}
    repeat = config.get("same_side_history",{}).get("repeat_mm", .021)
    cheekward = feature == "cheekward_slope" and donor[0] == "historical"
    if cheekward:
        center = _cheekward_center(sources, config, mesh, materials, archive, front,
                                   hits, [row["section"] for row in outputs], samples, factor, repeat,
                                   spec.get("measurement_detail", "summary") == "points")
        result["cheekward_center"] = center
    if not mapped and any(row["section"]["value"] is None for row in outputs):
        return {**result,"reason":"chosen_section_incompletely_visible"}
    tx, dx = hits
    source_delta = np.linalg.norm(((tx[3]-dx[3]) @ np.column_stack((front.right,front.up)))*factor)
    a,b = [row["section"]["value"] for row in outputs]
    relative = a-b if a is not None and b is not None else None
    delta = (-pair["signed_outward_mm"] if mapped else
             center.get("outward_center_gap_for_assessment_mm") if cheekward else
             a-b if feature=="horizontal_relief" else (a-b)*SPAN_MM)
    result.update(relative_target_minus_reference=relative,
                  proposed_outward_gap_mm=None if feature=="cheekward_slope" and donor[0]=="current" else delta,
                  tangent_separation_mm=float(source_delta))
    if donor[0]=="current":
        if tx[0]==dx[0] and source_delta <= repeat and abs(delta)<=repeat:
            return {**result,"transfer":"unchanged","reason":"same_current_material_point_no_resolvable_difference"}
        return {**result,"reason":"other_current_patch_pose_and_tissue_equivalence_unproven"}
    authority = config.get("same_side_history")
    current, history = sources["current"], sources["historical"]
    # The gallery key indexes the manifest. Only the registered source and
    # the existing same-side permit are evidence for an editable comparison.
    if (not spec.get("expression_repair") or not authority or history["skin_material_slots"] is None
            or authority["historical_blend_sha256"] != history["source"]["sha256"]
            or history["frame"] != current["frame"] or history["units_m"] != current["units_m"]
            or history["object_name"] != current["object_name"]):
        return {**result,"reason":"historical_tissue_and_current_eye_transition_unproven"}
    from .local_refine_expression_native import _hard, _within
    lid, contra = _hard(front,config,mesh)
    face = mesh.faces[tx[0]]
    pixel = front.pixels(tx[3])
    if ((lid|contra)[face].any() or not np.isin(face,config["licensed"]).all()
            or not _within(pixel,config["box"])):
        return {**result,"reason":"selected_target_is_protected_or_outside_original_license"}
    if (not mapped and (not np.array_equal(archive[1],mesh.faces) or source_delta>1.25
            or sources["historical"]["frame"]!=sources["current"]["frame"])):
        return {**result,"reason":"selected_reference_native_topology_or_pose_mismatch"}
    if cheekward and delta is None:
        return {**result,"reason":center["reason"]}
    if delta <= repeat:
        return {**result,"reason":"no_resolvable_outward_relation_within_original_direction"}
    if scope is _CURRENT_SCOPE:
        scope = _session_scope(spec)
    bound = scope["ref"] if _matching_scope(spec,scope,tx[0],tx[3]) else None
    identity = "guided-reference:"+native.fingerprint(
        [native.token("selection"),spec["session_id"],bound,mesh.geometry(),outputs,feature])
    supported = {**result,"transfer":"supported","reason":"same_pose_visible_sections_support_bounded_outward_trial",
            "decision":"may_check_original_trial_limits","relation_ref":identity,
            "relation_phase":"bound_assessment" if bound is not None else "locate_only",
            "_relation":{"status":"supported","target_front_px":pixel.tolist(),"target_triangle":tx[0],
                         "target_world":tx[3].tolist(),"current_mesh_geometry":mesh.geometry(),
                         "scene_binding":binding(scene),"relation_ref":identity,"signed_gap_mm":delta,"bound_scope_ref":bound,
                         "reference":{"image_ref":outputs[1]["image_ref"],"pixel":outputs[1]["pixel"],
                                      "source_sha256":outputs[1]["source_sha256"],"triangle":outputs[1]["triangle"],
                                      "feature":feature}}}
    if mapped:
        supported["_relation"]["material_continuity"] = material.CONTINUITY
        supported["reason"] = "verified_homologous_material_point_supports_bounded_outward_trial"
    if cfg.get("reviewed_draft_decision"):
        point = observation_evidence(supported, archive, mesh, materials, config, sources)
        if point["transfer"] == "supported":
            supported["_relation"]["reviewed_history_center"] = {
                "triangle": tx[0], "original_point": tx[3].tolist(), "reference_point": dx[3].tolist(),
                "barycentric": list(tx[2]), "axis_outward": front.back.tolist(),
                "source_sha256": outputs[1]["source_sha256"], "image_ref": outputs[1]["image_ref"]}
    return supported


def observation_evidence(measured, archive, mesh, materials, config, sources):
    relation = measured.get("_relation")
    transfer, reason = measured["transfer"], measured["reason"]
    center_gap = None
    if relation:
        authority = config.get("same_side_history")
        now, old = measured["target"], measured["reference"]
        target, history = sources["current"], sources["historical"]
        mapped = measured.get("material_correspondence")
        if mapped and mapped["status"] == "matched" and mapped["selected_reference_is_match"]:
            center_gap = -mapped["signed_outward_mm"]
        elif (not authority or target["object_name"] != history["object_name"]
                or target["frame"] != history["frame"] or target["units_m"] != history["units_m"]
                or authority["historical_blend_sha256"] != history["source"]["sha256"]
                or not np.array_equal(mesh.loops, archive[5])
                or not np.array_equal(mesh.polygons, archive[3]) or not np.array_equal(materials, archive[4])):
            transfer, reason = "unknown", "guided_reference_observation_material_lineage_unverified"
        else:
            def hit(row):
                return (row["triangle"], row["polygon"], row["barycentric"], np.asarray(row["world"]),
                        row["skin_material_slot"])

            center = _matched_cheekward_station(hit(now), hit(old), mesh.world, mesh, archive,
                                                target["units_m"] * 1000., authority["repeat_mm"],
                                                coarse.Camera(target["views"]["front"]).back, 0.)
            if center["status"] != "paired":
                transfer, reason = "unknown", center["reason"]
            else:
                center_gap = center["historical_minus_current_outward_mm"]
                if center_gap <= authority["repeat_mm"]:
                    transfer, reason = "unknown", "guided_reference_observation_center_outward_need_unproven"
    return {"transfer": transfer, "reason": reason,
            "target_triangle": measured["target"].get("triangle"),
            "reference_triangle": measured["reference"].get("triangle"),
            "target_unverified": measured["target"].get("reason"),
            "reference_unverified": measured["reference"].get("reason"),
            "gap_mm": relation["signed_gap_mm"] if transfer == "supported" else None,
            "same_center_to_history_outward_mm": center_gap,
            "binding": relation["scene_binding"] if transfer == "supported" else None,
            "target_world": relation["target_world"] if transfer == "supported" else None}


def dispatch(spec, host=None):
    if spec["op"]==PREPARE:
        from .local_refine_reference_trial_native import prepare

        return prepare(spec,host)
    cfg = spec["guided_reference"]
    sources = json.loads(checked_bytes(cfg["manifest"],128*1024))["cases"][cfg["case"]]["sources"]
    current = _source(spec,sources)
    if spec["op"]==GALLERY:
        return {"status":"gallery_ready","writes":0,"session_id":spec["session_id"],
                "active_original_source_sha256":spec["expected_input_sha256"],
                "current_native_geometry_sha256":current[2].geometry(),"frame":current[0]["observation"]["frame"]}
    if is_regional(spec):
        from .local_refine_guided_region_native import regional_comparison

        result = regional_comparison(spec,sources,*current)
        context, actions = _route(spec,None)
        if spec.get("measurement_detail","summary")!="points":
            if cfg.get("observation_to_trial"):
                result["selection_context"] = context
            return {**result,"next_actions":{k:v for k,v in actions.items() if k!="gallery"}|result["next_actions"]}
        return {**result,"selection_context":context,"next_actions":{**actions,**result["next_actions"]}}
    observe = cfg.get("observation_to_trial")
    archive = None
    if observe and any(view["image_ref"] == spec["reference"]["image_ref"]
                       for view in sources["historical"]["views"].values()):
        archive = history_for(spec,sources,current[0])
    result = _comparison(spec,sources,*current,archive=archive)
    context, actions = _route(spec,result.get("_relation"))
    if observe:
        selection = {key: spec[key] for key in ("target", "reference", "feature", "preserve")}
        result["_observation_points"] = [{"origin": "explicit_point_pair", "selection": selection,
                                         **observation_evidence(result, archive, current[2], current[3],
                                                                current[0], sources)}]
    return {**result,"selection_context":context,"next_actions":{**actions,**result.get("next_actions",{})}}
