"""Read a registered flexing knee with unchanged native skinning and face identity."""

from math import acos, cos, degrees, log, radians, sin
from time import perf_counter_ns

import numpy as np


_MAX_STAGE_FRAMES = 12
_MIN_EDGE_MM = 0.75
_LENGTH_CHANGE = log(1.35)
_CREASE_CHANGE = 25.0
_MAX_RAYS_EDGES = 120
_POSITION_TOL_M = 0.00005
_WEIGHT_CHECK_M = 0.00001


def _guard(spec):
    if perf_counter_ns() >= spec["deadline_ns"]:
        raise ValueError("regional_fold_original_deadline")


def _points(vertices):
    a = np.empty(3 * len(vertices), dtype=np.float32)
    vertices.foreach_get("co", a)
    return a.reshape(-1, 3).astype(np.float64)


def _world(points, matrix, scale):
    return (points @ matrix[:3, :3].T + matrix[:3, 3]) * scale


def _topology(mesh):
    mesh.calc_loop_triangles()
    n = len(mesh.loop_triangles)
    indices = np.empty(n * 3, dtype=np.int32)
    polygons = np.empty(n, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", indices)
    mesh.loop_triangles.foreach_get("polygon_index", polygons)
    return indices.reshape(-1, 3), polygons


def _unit(vector):
    length = np.linalg.norm(vector)
    if length <= 1e-12:
        raise ValueError("regional_fold_anatomical_axis_unknown")
    return vector / length


def _rig(scene, obj, settings):
    rig = scene.objects.get(settings["rig_name"])
    modifiers = [row for row in obj.modifiers if row.show_viewport]
    if (rig is None or rig.type != "ARMATURE" or len(modifiers) != 1 or modifiers[0].type != "ARMATURE"
            or modifiers[0].object != rig or rig.data.pose_position != "POSE"
            or rig.animation_data is None or rig.animation_data.action is None
            or rig.animation_data.action.name != settings["action"] or obj.data.shape_keys is not None):
        raise ValueError("regional_fold_same_rig_and_action_not_verified")
    modifier = modifiers[0]
    lbs_supported = (modifier.use_vertex_groups and not modifier.use_bone_envelopes
                     and not modifier.use_deform_preserve_volume and not modifier.vertex_group
                     and not modifier.use_multi_modifier)
    return rig, bool(lbs_supported)


def _rig_points(rig, names, scale, *, rest):
    bones = rig.data.bones if rest else rig.pose.bones
    return np.asarray([list(rig.matrix_world @ (bones[name].head_local if rest else bones[name].head))
                       for name in names], dtype=float) * scale


def _angle(points):
    proximal = _unit(points[0] - points[1])
    distal = _unit(points[2] - points[1])
    return 180 - degrees(acos(float(np.clip(proximal @ distal, -1, 1))))


def _surface_at(obj, depsgraph, triangles, polygons, scale):
    subject = obj.evaluated_get(depsgraph)
    evaluated = subject.to_mesh()
    try:
        with_triangles, with_polygons = _topology(evaluated)
        if (not np.array_equal(with_triangles, triangles) or not np.array_equal(with_polygons, polygons)
                or len(evaluated.vertices) != len(obj.data.vertices)):
            raise ValueError("regional_fold_native_source_topology_changed")
        return _world(_points(evaluated.vertices), np.asarray(subject.matrix_world, dtype=float), scale)
    finally:
        subject.to_mesh_clear()


def _edge_sets(points, triangles, polygons, material, bearings, posterior):
    ordered = np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    rows = np.tile(np.arange(len(triangles), dtype=np.int32), 3)
    canonical = np.sort(ordered, axis=1)
    order = np.lexsort((canonical[:, 1], canonical[:, 0]))
    canonical = canonical[order]
    rows = rows[order]
    begins = np.r_[0, np.flatnonzero(np.any(canonical[:-1] != canonical[1:], axis=1)) + 1]
    degree = np.diff(np.r_[begins, len(canonical)])
    edges = canonical[begins]
    length = np.linalg.norm(points[edges[:, 1]] - points[edges[:, 0]], axis=1)
    result = {}
    for side, axes in bearings.items():
        radius = 0.25 * min(np.linalg.norm(axes[0] - axes[1]), np.linalg.norm(axes[1] - axes[2]))
        offset = points - axes[1]
        region = (np.linalg.norm(offset, axis=1) <= radius) & (offset @ posterior >= 0)
        eligible = region[edges].all(axis=1)
        indexed = begins[eligible & (degree == 2) & (length * 1000 >= _MIN_EDGE_MM)]
        pair = np.stack([rows[indexed], rows[indexed+1]], axis=1)
        same = (polygons[pair[:, 0]] != polygons[pair[:, 1]]) & (material[pair[:, 0]] == material[pair[:, 1]])
        result[side] = {"edges":canonical[indexed[same]],"faces":pair[same],"radius_m":float(radius),
                        "knee_rest_world_m":axes[1].tolist(),"coarse_source_vertices":int(sum(region)),
                        "coarse_original_edges":int(sum(eligible)),"boundary_or_nonmanifold":int(sum(eligible & (degree != 2))),
                        "too_short":int(sum(eligible & (degree == 2) & (length * 1000 < _MIN_EDGE_MM))),
                        "different_or_same_polygon_pair_excluded":int(sum(~same))}
    return result


def _weights(obj, rig, vertex_ids):
    bones = tuple(bone for bone in rig.data.bones if bone.use_deform)
    columns = {bone.name: i for i, bone in enumerate(bones)}
    mapping = {group.index: columns[group.name] for group in obj.vertex_groups if group.name in columns}
    out = np.zeros((len(vertex_ids), len(bones)))
    for position, vertex in enumerate(vertex_ids):
        for influence in obj.data.vertices[int(vertex)].groups:
            if influence.group in mapping:
                out[position, mapping[influence.group]] = influence.weight
    totals = out.sum(axis=1)
    active = totals > 0
    out[active] /= totals[active, None]
    if np.any(~active):
        out = np.column_stack((out, ~active))
    return bones, out


def _skin(obj, rig, state, verts, rest_matrix, scale, vertex_ids, bones, weights):
    # Blender's armature deformation acts in rig space. Current world pose and
    # inverse rest transform transport each native vertex without reweighting.
    rig_world = np.asarray(rig.matrix_world, dtype=float)
    transforms = np.array([rig_world @ np.asarray(rig.pose.bones[bone.name].matrix, dtype=float)
                           @ np.linalg.inv(np.asarray(bone.matrix_local, dtype=float)) @ np.linalg.inv(rig_world)
                           for bone in bones])
    if weights.shape[1] > len(transforms):
        transforms = np.concatenate([transforms, np.eye(4)[None]])
    transforms[:, :3, 3] *= scale
    source = _world(verts[vertex_ids], rest_matrix, scale)
    actual = state[vertex_ids]
    lin = transforms[:, :3, :3]
    shift = transforms[:, :3, 3]
    predicted = np.einsum("vb,bij,vj->vi", weights, lin, source) + weights @ shift
    error = np.linalg.norm(actual - predicted, axis=1)
    return {"source":source,"linear":lin,"translate":shift,"max_error_m":float(np.max(error, initial=0)),
            "count":len(error),"within_readback_tolerance":int(np.count_nonzero(error <= _WEIGHT_CHECK_M))}


def _dihedral(points, triangles, face_pair):
    faces = points[triangles[face_pair]]
    normal = np.cross(faces[:, :, 1] - faces[:, :, 0], faces[:, :, 2] - faces[:, :, 0])
    length = np.linalg.norm(normal, axis=2)
    valid = np.min(length, axis=1) > 1e-12
    normal[valid] /= length[valid, :, None]
    angle = np.rad2deg(np.arccos(np.clip(np.sum(normal[:, 0] * normal[:, 1], axis=1), -1, 1)))
    return angle, valid


def _metrics(rest, ready, flex, triangles, region):
    edge = region["edges"]
    faces = region["faces"]
    lengths = [np.linalg.norm(points[edge[:, 1]] - points[edge[:, 0]], axis=1) for points in (rest, ready, flex)]
    rest_length, ready_length, flex_length = lengths
    turns = [_dihedral(points, triangles, faces) for points in (rest, ready, flex)]
    rest_angle, ready_angle, flex_angle = [turn[0] for turn in turns]
    valid = np.logical_and.reduce([turn[1] for turn in turns]) & (np.minimum(ready_length, flex_length) > 1e-7)
    change = np.abs(np.log(np.divide(flex_length, ready_length, out=np.ones_like(ready_length), where=valid)))
    rise = np.maximum(0, flex_angle - ready_angle)
    score = np.maximum(change / _LENGTH_CHANGE, rise / _CREASE_CHANGE)
    flags = np.flatnonzero(valid & (score >= 1))
    order = np.lexsort((edge[flags, 1], edge[flags, 0], -score[flags]))
    return {"score":score,"ranked":flags[order],"invalid":int(sum(~valid)),"angles":(rest_angle, ready_angle, flex_angle),
            "lengths":lengths}


def _visible(spec, scene, depsgraph, obj, world, triangles, polygons, face_ids, bearings, scale):
    from mathutils import Vector

    results = {}
    for face_id in sorted(face_ids):
        _guard(spec)
        point = world[triangles[face_id]].mean(axis=0)
        witnesses = []
        for label, back in bearings:
            origin = Vector((point + back) / scale)
            cast = scene.ray_cast(depsgraph, origin, Vector(-back), distance=(1.0 + _POSITION_TOL_M)/scale)
            matched = (cast[0] and cast[4] == obj and cast[3] == int(polygons[face_id])
                       and np.linalg.norm(np.asarray(cast[1]) * scale - point) <= _POSITION_TOL_M)
            if matched:
                witnesses.append(label)
        results[face_id] = witnesses
    return results


def _evidence(edge, subset, skin, weights, positions, bones, length_mm):
    if skin is None or skin["max_error_m"] > _WEIGHT_CHECK_M:
        return {"status":"unverified_native_deformation_model"}
    i, j = [positions[int(index)] for index in edge]
    w0, w1 = weights[[i, j]]
    x0, x1 = skin["source"][[i, j]]
    drift = (skin["linear"] @ ((x0 + x1) / 2) + skin["translate"]).T @ (w1-w0)
    transport = (skin["linear"] @ (x1-x0)).T @ ((w1+w0)/2)
    confidence = float(np.linalg.norm(transport + drift - (subset[edge[1]] - subset[edge[0]])) * 1000)
    fraction = float(np.linalg.norm(drift) * 1000 / length_mm)
    names = [bone.name for bone in bones]
    if len(w0) > len(names):
        names.append("unweighted_native_identity")
    order = sorted(range(len(names)), key=lambda k:(-abs(w1[k]-w0[k]),names[k]))
    moments = [{"bone":names[idx],"first":float(w0[idx]),"second":float(w1[idx])} for idx in order[:4] if w0[idx]!=w1[idx]]
    return {"status":"native_linear_blend_verified","common_weight_transport_mm":float(np.linalg.norm(transport)*1000),
            "differential_weight_term_mm":float(np.linalg.norm(drift)*1000),"relative_to_rest_edge":fraction,
            "observed_edge_decomposition_error_mm":confidence,"largest_original_weight_differences":moments}


def _components(indices, edges):
    grouped = []
    groups = []
    for index in indices:
        ends = set(edges[index].tolist())
        linked = [group for group, vertices in enumerate(groups) if ends & vertices]
        cluster = [index]
        for group in reversed(linked):
            cluster.extend(grouped.pop(group))
            ends.update(groups.pop(group))
        groups.append(ends)
        grouped.append(cluster)
    return grouped


def _summary(points, polygons, triangles, region, earlier, later, visible_earlier, visible_later, skin, weights, positions, bones):
    stats = region["metrics"]
    edges, faces = region["edges"], region["faces"]
    successful = []
    examined = stats["ranked"][:_MAX_RAYS_EDGES]
    for index in examined:
        a, b = (int(n) for n in faces[index])
        if set(visible_earlier[a]) & set(visible_earlier[b]) and set(visible_later[a]) & set(visible_later[b]):
            successful.append(index)
    clusters = _components(successful, edges)
    ordered = sorted((min(group,key=lambda i:(-stats["score"][i],i)), group) for group in clusters)
    ordered.sort(key=lambda item:(-stats["score"][item[0]], edges[item[0]].tolist()))
    candidates = []
    rank = {index:i for i,index in enumerate(stats["ranked"],1)}
    for index,component in ordered[:6]:
        edge = edges[index]
        edge_faces = faces[index]
        a,b = (int(n) for n in edge_faces)
        length = [float(values[index]*1000) for values in stats["lengths"]]
        angle = [float(values[index]) for values in stats["angles"]]
        contribution = _evidence(edge,later,skin,weights,positions,bones,length[0])
        causes = ["pose_dependent_shape_change"]
        if contribution.get("relative_to_rest_edge",0)>=.25:
            causes.append("differential_bone_weights_contribute_to_final_edge")
        if angle[0]>=40 and angle[1]>=40:
            causes.append("sharp_native_fold_also_present_before_deep_flex")
        center = [before[edge].mean(axis=0).tolist() for before in (points,earlier,later)]
        candidates.append({"rank_in_original_posterior_screen":rank[index],"connected_flagged_original_edges":len(component),
                           "priority_score":float(stats["score"][index]),"source_edge":edge.tolist(),"native_triangle_rows":edge_faces.tolist(),
                           "native_polygons":polygons[edge_faces].tolist(),"source_triangle_vertices":triangles[edge_faces].tolist(),
                           "rest_ready_flex_centers_world_m":center,"rest_ready_flex_lengths_mm":length,
                           "rest_ready_flex_between_faces_deg":angle,"ready_first_hit_views":sorted(set(visible_earlier[a])&set(visible_earlier[b])),
                           "flex_first_hit_views":sorted(set(visible_later[a])&set(visible_later[b])),
                           "same_native_surface":True,"attribution":causes,"weight_decomposition_at_flex":contribution})
    coverage = {key:value for key,value in region.items() if key not in {"edges","faces","metrics"}}
    coverage.update(regular_same_material_edges=len(edges),invalid_geom_pair=stats["invalid"],flagged=len(stats["ranked"]),
                    scene_visibility_checked=len(examined),visible_in_both_poses=len(successful),
                    same_face_visibility_unknown=len(examined)-len(successful),untested_after_cap=len(stats["ranked"])-len(examined),
                    visible_clusters=len(clusters),returned_clusters=len(candidates))
    return {"status":"native_pose_dependent_folds" if candidates else "insufficient_visible_folds", "coverage":coverage,
            "candidates":candidates,"fixed_detection_not_appearance_judgment":True}


def diagnose(spec):
    """Measure source/ready/flex without altering the original action or scene on exit."""
    import bpy

    start = perf_counter_ns()
    _guard(spec)
    scene = bpy.context.scene
    case = spec["case"]
    settings = case["settings"]
    obj = scene.objects.get(case["object_name"])
    if obj is None or obj.type != "MESH" or not obj.visible_get() or obj.mode != "OBJECT":
        raise ValueError("regional_fold_registered_native_surface_not_available")
    rig, can_skin = _rig(scene,obj,settings)
    frames = settings["declared_frames"]
    if (not 2 <= len(frames) <= _MAX_STAGE_FRAMES or sorted(set(frames)) != frames
            or any(type(value) is not int for value in frames) or settings["ready_frame"] not in frames
            or set(settings["bones"]) != {"left","right"} or any(len(names) != 3 for names in settings["bones"].values())):
        raise ValueError("regional_fold_declared_poses_unverified")
    reference = scene.objects.get(settings["front_camera"])
    if reference is None or reference.type!="CAMERA":
        raise ValueError("regional_fold_anatomical_camera_missing")
    scale = float(scene.unit_settings.scale_length)
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("regional_fold_world_units_unknown")
    posterior = -np.asarray(reference.matrix_world, dtype=float)[:3, 2]
    posterior[2]=0
    posterior = _unit(posterior)
    side_axis = _unit(np.cross(posterior,np.array([0.,0.,1.])))
    angle = radians(35)
    sightlines = [("rear",posterior),("rear_oblique_positive",cos(angle)*posterior+sin(angle)*side_axis),
                  ("rear_oblique_negative",cos(angle)*posterior-sin(angle)*side_axis)]
    state = scene.frame_current, scene.frame_subframe
    rest_matrix = np.asarray(obj.matrix_world,dtype=float)
    verts = _points(obj.data.vertices)
    rest = _world(verts,rest_matrix,scale)
    triangles,polygons = _topology(obj.data)
    materials = np.empty(len(obj.data.polygons),dtype=np.int32)
    obj.data.polygons.foreach_get("material_index",materials)
    joints = {side:_rig_points(rig,names,scale,rest=True) for side,names in settings["bones"].items()}
    regions = _edge_sets(rest,triangles,polygons,materials[polygons],joints,posterior)
    vertex_ids = np.unique(np.concatenate([item["edges"].ravel() for item in regions.values()]))
    positions = {int(vertex): row for row,vertex in enumerate(vertex_ids)}
    bones,weights=_weights(obj,rig,vertex_ids) if can_skin else ((),None)
    pose_angles = {}
    posed_world = {}
    skin = {}
    seen = {}
    try:
        for frame in frames:
            _guard(spec)
            scene.frame_set(frame)
            pose_angles[frame] = {side:_angle(_rig_points(rig,names,scale,rest=False)) for side,names in settings["bones"].items()}
        ready = settings["ready_frame"]
        chosen = {side:max(frames,key=lambda frame:pose_angles[frame][side]) for side in regions}
        tested = sorted(set(chosen.values()) | {ready})
        for frame in tested:
            _guard(spec)
            scene.frame_set(frame)
            if not np.allclose(np.asarray(obj.matrix_world,dtype=float),rest_matrix,atol=1e-7,rtol=0):
                raise ValueError("regional_fold_animated_object_transform_not_supported")
            graph = bpy.context.evaluated_depsgraph_get()
            posed_world[frame] = _surface_at(obj,graph,triangles,polygons,scale)
            if can_skin:
                skin[frame] = _skin(obj,rig,posed_world[frame],verts,rest_matrix,scale,vertex_ids,bones,weights)
        for side,region in regions.items():
            metrics = region["metrics"] = _metrics(rest,posed_world[ready],posed_world[chosen[side]],triangles,region)
            pair = region["faces"][metrics["ranked"][:_MAX_RAYS_EDGES]]
            seen[side] = pair.ravel().tolist()
        visibility = {}
        for frame in tested:
            _guard(spec)
            scene.frame_set(frame)
            planned_faces = {int(face) for side,used in seen.items() if frame in (ready,chosen[side]) for face in used}
            graph = bpy.context.evaluated_depsgraph_get()
            visibility[frame] = _visible(spec,scene,graph,obj,posed_world[frame],triangles,polygons,planned_faces,sightlines,scale)
        response = {}
        for side, region in regions.items():
            far = chosen[side]
            result = _summary(rest,polygons,triangles,region,posed_world[ready],posed_world[far],visibility[ready],visibility[far],
                              skin.get(far),weights,positions,bones)
            result.update(ready_frame=ready,flex_frame=far,observed_pose_change_deg=pose_angles[far][side]-pose_angles[ready][side])
            response[side] = result
    finally:
        scene.frame_set(state[0],subframe=state[1])
    _guard(spec)
    return {"status":"sampled" if any(entry["candidates"] for entry in response.values()) else "insufficient_evidence",
            "object":obj.name,"rig":rig.name,"original_action":settings["action"],"triangles":len(triangles),
            "native_mesh_vertices":len(rest),"source_material_domain":"original_native_same_material_geometry",
            "skin_versus_clothing_semantics":"unknown_if_preview_material_merges_layers",
            "units":"millimeters_for_local_measurement_world_coordinates_in_metres","original_pose_returned":list(state),
            "frames_mesh_evaluated":tested,"declared_joint_angles_deg":pose_angles,"both_knees":response,
            "weight_math":{str(frame):{key:entry[key] for key in ("count","within_readback_tolerance","max_error_m")}
                            for frame,entry in skin.items()},"read_only":True,"writes":0,
            "recommendation":"Inspect pose and existing deform weights at the verified native edges; no change authorized by these geometric observations.",
            "limits":["One stored original asset and named action; no anatomical ideal or independent healthy target.",
                      "Same source triangles and native first layer at sampled face interiors; no proof of continuous full-surface visibility or clearance.",
                      "Weight term isolates endpoint gradient contribution in the stored pose, not a verdict that the weights are incorrect."],
            "elapsed_ns":perf_counter_ns()-start}
