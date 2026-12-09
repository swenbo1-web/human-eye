"""Find the actual native support and use one pinned same-side reference."""
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import json
from types import SimpleNamespace
import bpy
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_expression_native as shape
from . import local_refine_native as native
from .local_refine_continuous import continuous_stroke
from .local_refine_expression_fit import _allocate
from .local_refine_same_side import rebase


def plan(spec, obj, disk_hash):
    config = spec["expression_repair"]
    obs = config["observation"]
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    front, oblique = shape._cameras(config)
    light_mesh = native.mesh_read(obj)
    lid, contra = shape._hard(front, config, light_mesh)
    licensed = native.mask(config["licensed"], len(light_mesh.points), "same_side_native_license_outside_surface")
    licensed &= ~(lid | contra)
    if not lid.any() or not contra.any():
        return {"status": "keep_original", "writes": 0, "reason": "same_side_independent_protection_unverified"}
    # Only the measured lid margin is needed as an explicit witness. The
    # entire exclusion still applies to the editable mask and fixed exterior.
    projected_y = front.pixels(light_mesh.world)[:, 1]
    width = coarse.eye_band(obs["eyes"][config["side"]], front.size)[1]
    lid &= projected_y >= config["upper_lid_y"] - .22 * width
    if not lid.any():
        return {"status": "keep_original", "writes": 0, "reason": "same_side_lid_margin_not_established"}
    z = np.asarray(config["box"], dtype=float)
    relation = spec.get("guided_relation")
    if relation is not None:
        from .local_refine_guided_reference_native import binding

        if (relation["current_mesh_geometry"] != light_mesh.geometry()
                or relation["scene_binding"] != binding(scene)):
            return {"status":"keep_original","writes":0,"reason":"chosen_reference_has_no_verified_trial"}
        center = np.asarray(relation["target_front_px"],dtype=float)
        offsets = [(0,0)]
    else:
        center = (z[:2]+z[2:])*.5
        offsets = sorted(((x, y) for x in (0, -2, 2, -4, 4) for y in (0, -2, 2, -4, 4)),
                         key=lambda q: q[0]**2+q[1]**2)
    mesh = {"world": light_mesh.world, "triangles": light_mesh.faces}
    polygons = light_mesh.polygons
    material = native.coordinates(obj.evaluated_get(graph).data.polygons, "material_index", 1, np.int32)
    eps = coarse.RAY_EPSILON_MM/(obs["units_m"]*1000.)
    for offset in offsets:
        native.guard_deadline(spec)
        p = center + np.asarray(offset)
        hit, at, norm, polygon, parent, _ = front.ray(scene, graph, p)
        if (not hit or parent.original != obj or material[polygon] not in obs["skin_material_slots"]
                or np.asarray(norm) @ front.back <= .25):
            continue
        indices = np.flatnonzero((polygons == polygon) & licensed[light_mesh.faces].all(axis=1))
        triangle = coarse._triangle(np.asarray(at), indices, mesh, eps)
        if triangle is None or min(triangle[1]) <= 1e-6:
            continue
        paired, _, other_pixel = coarse._other_view(obj, scene, graph, oblique, np.asarray(at), int(polygon), eps)
        if not paired:
            continue
        row, barycentric = triangle
        if relation is not None and row != relation["target_triangle"]:
            continue
        proof = {"object_name": obj.name, "frame": obs["frame"], "units_m": obs["units_m"],
            "source_triangle": row, "source_polygon": int(polygon), "source_vertices": light_mesh.faces[row].tolist(),
            "source_corner_loops": light_mesh.loops[row].tolist(), "barycentric": list(barycentric),
            "point_world": list(at), "view_direction_outward": config["direction"],
            "visibility_ray": {"origin_world": front.origin(p).tolist(), "direction_world": list(front.direction),
                               "max_distance_world": coarse.FAR},
            "hard_regions": {"lower_lid": np.flatnonzero(lid).tolist(), "contralateral_eye": np.flatnonzero(contra).tolist()},
            "transition_vertices": np.flatnonzero(licensed).tolist(), "max_radius_m": config["radius_mm"]/1000.}
        native.registered_surface(light_mesh, obj, proof)
        result = {"status": "source_identified", "writes": 0, "source_triangle": row, "source_pixel": p.tolist(),
            "source_polygon": int(polygon), "oblique_pixel": other_pixel,
            "registered_licensed_points": int(licensed.sum()), "next_read": coarse._read_action(spec, obj.name, row),
            "source_scope": "two_actual_rays_on_registered_current_skin",
            "_expression_registration": proof, "_expression_visual": shape._visual(config, front, oblique, proof),
            "armed_source_file_sha256": disk_hash}
        if relation is not None:
            result["guided_reference_relation_ref"] = relation["relation_ref"]
        if spec.get("pictures") == "overview":
            stamp = native.fingerprint([disk_hash, light_mesh.geometry(), proof, native.frame_identity(scene)])
            result["observation_ref"] = "coarse-eye:" + stamp
            result["_coarse_eye_images"], result["image_work"] = coarse._frames(spec, obj, obs, None, stamp)
        return result
    return {"status": "keep_original", "writes": 0, "reason": "same_side_current_first_layer_not_verified"}


def _old_visibility(points, faces, region, front, angle, guard, *, repeat):
    # This archive represents a single registered skin mesh. Verify actual
    # first-face coverage of each addressed native point in both views.
    selected = np.zeros(len(points), dtype=bool)
    tree = BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
    guard()
    for row in np.flatnonzero(region[faces].any(axis=1)):
        guard()
        triangle = faces[row]
        centroid = points[triangle].mean(axis=0)
        for i in triangle[region[triangle] & ~selected[triangle]]:
            p = Vector(.985*points[i] + .015*centroid)
            good = True
            for camera in (front, angle):
                normal = Vector(camera.back)
                at, out, face, _ = tree.ray_cast(p + normal * 2500., -normal)
                if (at is None or face != row or out.dot(normal) <= .20 or (p-at).length > repeat):
                    good = False
                    break
            selected[i] = good
    return selected


def _ordered_visibility(spec, obj, live, history, region, mm):
    from . import local_refine_guided_reference_native as guided
    from .local_refine_guided_reference import checked_bytes
    from .local_refine_vertex_visibility_native import complete_archive, trial_visibility
    from .local_refine_visual import verify_archive_coverage

    config = spec["guided_reference"]
    sources = json.loads(checked_bytes(config["manifest"], 128 * 1024))["cases"][config["case"]]["sources"]
    _, _, _, slots, scene, graph = guided._source(spec, sources)
    archive = guided.history_for(spec, sources, spec["expression_repair"])
    _, faces, points, polygons, materials, loops = archive
    if (not np.array_equal(faces, live.faces) or not np.array_equal(polygons, live.polygons)
            or not np.array_equal(loops, live.loops) or not np.array_equal(materials, slots)
            or not np.array_equal(points * mm, history["points_mm"])):
        return None, {"complete_sources": False, "reason": "native_transition_same_material_archive_changed"}
    ordered = SimpleNamespace(factor=mm, corners=np.arange(len(points)), material=slots,
                              patch=lambda row: (points[faces[row]], {row}))
    historical = sources["historical"]
    worker = None
    if (historical.get("rendered_meshes") == [historical["object_name"]]
            and historical.get("same_native_coordinates_and_faces") is True
            and historical.get("render_native_digest_unchanged") is True
            and not complete_archive(spec, historical)):
        worker = verify_archive_coverage(spec, historical)
    return trial_visibility(spec, historical, scene, graph, obj, live, archive, ordered, region,
                            guided._cameras(sources["current"]), guided._cameras(historical),
                            sources["current"]["skin_material_slots"], archive_worker=worker)


def proposed(spec, scope, obj, live, history, qualified, fit_ring, original_seed, cap, total):
    config = spec["expression_repair"]
    authority = config["same_side_history"]
    front, angle = shape._cameras(config)
    mm = scope["metres"]*1000.
    old = history["points_mm"]
    receipt = {"reference_name": history["name"], "source_blend_sha256": authority["historical_blend_sha256"],
               "same_side": True, "independent_eye_protection": True}
    relation = spec.get("guided_relation")
    transition = authority.get("transition_dose")
    if transition is not None and (relation is None or not spec.get("guided_reference")):
        return None, {**receipt, "status": "unknown", "reason": "native_transition_requires_selected_same_side_pair"}
    mapped = relation is not None and relation.get("material_continuity") == authority.get("material_continuity") \
             and authority.get("material_continuity") is not None
    if not mapped and (old.shape != live.points.shape or not np.array_equal(history["triangles"], live.faces)):
        return None, {**receipt, "status": "unknown", "reason": "same_side_native_correspondence_changed"}
    held = native.mask(authority["held"], len(live.points), "same_side_held_support_outside_source")
    seen_now = shape._two_view_vertices(spec,obj,live,held)
    fit = fit_ring & ~qualified
    points = live.world*mm
    frame = np.column_stack((front.right, front.up, front.back))
    radial = np.linalg.norm(((live.world - scope["anchor"]) @ frame)[:, :2], axis=1)*mm/config["aperture_mm"]
    edit = qualified & (radial < 1.)
    repeat = authority["repeat_mm"]
    guard = lambda: native.guard_deadline(spec)
    outer = edit | fit | (held & seen_now)
    if transition is not None:
        archived, vertex_proof = _ordered_visibility(spec, obj, live, history, outer, mm)
        receipt["material_vertex_visibility"] = vertex_proof
        if not vertex_proof["complete_sources"]:
            return None, {**receipt, "status": "unknown", "reason": "native_transition_complete_surface_unverified"}
    elif mapped:
        from . import local_refine_material_native as material

        old, archived, receipt["material_index_work"], vertex_proof = material.trial_support(
            spec,config,obj,live,history,outer,front,angle,mm)
        receipt["material_vertex_visibility"] = vertex_proof
        if not vertex_proof["complete_sources"]:
            return None, {**receipt, "status": "unknown",
                          "reason": next(iter(vertex_proof["unknown_by_reason"]))}
    else:
        archived = _old_visibility(old,live.faces,outer,front,angle,guard,repeat=repeat)
    mapped, note = rebase(points, old, frame, fit & archived, held & seen_now & archived, edit & archived, repeat)
    receipt.update(note)
    if mapped is None or not mapped["supported"]:
        return None, {**receipt, "reason": note.get("reason", "same_side_shape_of_current_boundary_conflicts")}
    held_area = int((edit & archived).sum())
    conservative_gap = np.maximum(0., mapped["gap"] - mapped["half_interval"] - repeat)
    ceiling = np.minimum(cap if transition is not None else .98*cap, conservative_gap)
    if relation is not None:
        if (relation["status"] != "supported" or relation["current_mesh_geometry"] != live.geometry()
                or relation["target_triangle"] != spec["registration"]["source_triangle"]):
            return None, {**receipt,"status":"unknown","reason":"chosen_reference_no_longer_binds_current_trial"}
        ceiling = np.minimum(ceiling, max(0.,relation["signed_gap_mm"]-repeat))
        receipt["guided_reference_relation_ref"] = relation["relation_ref"]
        receipt["guided_reference_source"] = relation["reference"]
        receipt["selected_relative_gap_limit_mm"] = relation["signed_gap_mm"]
    possible = edit & archived & (ceiling > repeat)
    receipt.update(paired_visible_edit_sites=held_area, proven_outward_sites=int(possible.sum()),
                   matched_original_total_mm=float(original_seed.sum()) if original_seed is not None else None)
    if possible.sum() < 4:
        return None, {**receipt, "status": "unknown", "reason": "same_side_no_visible_confirmed_outward_basin"}
    wanted = float(original_seed.sum()) if original_seed is not None and original_seed.any() else .98*total
    ceiling = np.where(possible, ceiling, 0.)
    mesh = obj.data
    edges = native.coordinates(mesh.edges, "vertices", 2, np.int32)
    border = (native.coordinates(mesh.edges, "use_edge_sharp", 1, np.bool_)
              | native.coordinates(mesh.edges, "use_seam", 1, np.bool_))
    fixed = np.zeros(len(points), dtype=bool)
    fixed[edges[border].ravel()] = True
    if transition is not None:
        from .local_refine_transition_dose import transition_stroke

        dose = {"total_mm": min(total, transition["total_mm"]), "peak_mm": min(cap, transition["peak_mm"])}
        field, details = transition_stroke(points, live.faces, scope["direction"], radial, possible, fixed,
                                           conservative_gap, ceiling, dose, native.MAX_SLOPE, guard)
    else:
        seed = _allocate(ceiling * scope["weights"], ceiling, wanted)
        seed[fixed] = 0.
        field, details = continuous_stroke(points, live.faces, scope["direction"], radial, possible, seed, fixed,
            match="total", total_limit=.98*total, peak_limit=.98*cap, slope_limit=native.MAX_SLOPE,
            guard=guard, point_ceilings=ceiling)
    receipt.update(continuous_stroke=details)
    if field is None:
        return None, {**receipt, "status": "unknown", "reason": details["reason"]}
    return field, {**receipt, "status": "proposed", "reason": "same_side_visible_shape_within_reviewed_bounds"}
