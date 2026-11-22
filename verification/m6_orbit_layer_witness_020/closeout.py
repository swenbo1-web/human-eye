"""Tie the actual layered pictures to the frozen native ray witnesses and build review sheets."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_context import BASE, CONTRACT, CYCLE, HERE, PRIVATE, ROLES, artifact, fresh, read, verify
from witness_rays import np
from presentation import build_presentation

RENDER = PRIVATE / "render/RENDER_LAYERS.json"
FREEZE = PRIVATE / "FROZEN_MARKERS.json"
AUDIT = PRIVATE / "WITNESS_AUDIT.json"
CROPS = {"front": [146, 306, 637, 438], "angled": [146, 306, 637, 438]}
DISPLAY_TO_RAY = {"full": "full", "main": "main", "thin": "thin"}


def display_views(bound, rows):
    expected = {item["role"]: item for item in bound["before"]}
    panels = dict(full=bound["before"], main=[], thin=[])
    for row in rows:
        slot = "main" if row["layer"] == "main" else "thin" if row["layer"] == "thin_union" else None
        if slot is None or row["role"] not in ROLES or row["camera"] != expected[row["role"]]["camera"]:
            raise ValueError("layer_frames_must_use_identical_registered_cameras")
        verify(row["image"])
        panels[slot].append(dict(role=row["role"], image=row["image"]))
    for slot, views in panels.items():
        if sorted(row["role"] for row in views) != sorted(ROLES):
            raise ValueError("both_original_views_required_in_each_panel")
        for row in views:
            verify(row["image"])
    return panels


def projected_markers(audit, native_bindings):
    markers = {role: {panel: [] for panel in DISPLAY_TO_RAY} for role in ROLES}
    rows = []
    for current in audit["markers"]:
        chosen = current["marker"]
        site, side = chosen["name"], chosen["side"]
        mark_state = "candidate" if chosen["semantic_status"] == "suggested" else "ambiguous"
        row = dict(site=site, side=side, state=chosen["semantic_status"], visible={}, marker_drawn={}, source_points={})
        for panel, layer in DISPLAY_TO_RAY.items():
            # The full and main columns point to one frozen main-skin surface. The thin panel
            # shows the foreground intersection on that same frontal sight line if it exists.
            selected = "main" if panel in ("full", "main") else "thin"
            evidence = current["front"]["layers"][selected]
            rep = evidence["frontmost_representative"]
            visibility = evidence["frontmost_visibility_all_cameras"]
            row["source_points"][panel] = rep
            row["visible"][panel] = {}
            row["marker_drawn"][panel] = {}
            if panel != "full" and rep is not None:
                t = rep["triangle_row_zero_based"]
                group = rep["component_min_source_id"]
                if t not in native_bindings[panel] or (panel=="main" and group!=4598) or (
                        panel=="thin" and group not in (5221,27638)):
                    raise ValueError("projected_marker_not_on_native_display_faces")
            for role in ROLES:
                supported = bool(rep and visibility[role]["in_image"]
                                 and visibility[role]["layers"][layer]["geometric_frontmost"])
                xy = rep["reprojection"][role] if rep else None
                row["visible"][panel][role] = supported
                drawing = supported and (panel != "thin" or visibility[role]["layers"]["full"]["geometric_frontmost"])
                row["marker_drawn"][panel][role] = drawing
                markers[role][panel].append(dict(site=site, screen_side="L" if side=="left" else "R",
                    xy=xy, state=mark_state, visible=drawing))
        row["main_crossview_pixel_error"] = current["cross_view_center_diagnostics"].get("main")
        row["main_geometry_first_layer"] = current["front"]["layers"]["full"]["frontmost_components"]
        rows.append(row)
    return rows, markers


def deliver(rendered, audit, bindings, profile):
    started = time.perf_counter()
    bound = read(PRIVATE / "BOUND.json")
    frozen = read(FREEZE)
    for ref in (bound["source"], bound["loaded_safe_v22_identity"], bound["current_numeric_packet"],
                bound["prior_neighborhood_identity"], frozen["observation"], frozen["visual_notes"]):
        verify(ref)
    if not frozen["locked_before_current_ray_depth"] or audit["conclusions"]["semantic_correspondences_accepted"]:
        raise ValueError("point_freeze_or_epistemic_scope_changed")
    independent = frozen["independent"]
    if artifact(independent["path"])["sha256"] != independent["sha256"]:
        raise ValueError("independent_visual_observation_identity_changed")
    panels = display_views(bound, rendered)
    rows, markers = projected_markers(audit, bindings)
    verification_wall = time.perf_counter() - started
    draw_start = time.perf_counter()
    descriptor = dict(cycle_id=CYCLE, roles=list(ROLES), panels=panels, crops=CROPS, markers=markers,
        guides={"front":"正面，屏幕左＝健康参考，屏幕右＝待修。眼睑开口保留。",
                "angled":"原斜侧回投同一三维点。薄层栏只标几何前片，未求值材质透明度。"},
        output_dir=str(PRIVATE/"review"), scale=1)
    descriptor_ref = fresh(PRIVATE / "PRESENTATION_INPUT.json", descriptor)
    picture = build_presentation(descriptor)
    picture_ref = fresh(PRIVATE / "PRESENTATION.json", picture)
    layout_wall = time.perf_counter() - draw_start
    outputs = [artifact(PRIVATE / "review" / name) for name in ("01.png", "02.png", "03.png")]
    index_inputs = [artifact(path) for path in sorted(PRIVATE.rglob("*")) if path.is_file()]
    inventory = fresh(PRIVATE / "INVENTORY.json", dict(cycle_id=CYCLE, members=index_inputs,
                                                     count=len(index_inputs)))
    first = PRIVATE / "review_attempt01/SEALED.json"
    earlier_layout = read(first)["costs"]["crop_and_layout_wall_s"] if first.exists() else 0.
    costs = dict(input_binding_wall_s=bound["binding_wall_s"], prior_layout_attempt_wall_s=earlier_layout,
        render=profile, independent_geometry_verify_wall_s=verification_wall,
        manual_marking_window_wall_s=frozen["active_marking_window_wall_s"], crop_and_layout_wall_s=layout_wall,
        independent_visual_review_wall_s_approx=read(independent["path"])["wall_s_approx"],
        visual_reviews_may_overlap=True,
        nested_accounting="Render substages and raw process costs are nested. Manual timing is a review window.")
    seal = fresh(PRIVATE / "SEALED.json", dict(cycle_id=CYCLE,base=BASE,contract=CONTRACT,
        state="viewable_suggestions_without_accepted_correspondence",accepted_pairs=0,
        render=artifact(RENDER),frozen_marker_pixels=artifact(FREEZE),native_rays=artifact(AUDIT),
        markers_checked=rows,review_descriptor=descriptor_ref,review=picture_ref,inventory=inventory,costs=costs,
        source_unchanged=True,geometry_writes=0,Blender_written_files=0,paid_calls=0,
        new_model_sessions=0,training=0,deployment=0,mirror_plane_refit=0,signed_solver_runs=0))
    index = dict(cycle_id=CYCLE,base=BASE,planning_commit=CONTRACT,original_sha256=bound["source"]["sha256"],
        status="ready_for_human_correspondence_review",accepted_correspondences=0,
        original_views=list(ROLES),new_native_render_frames=len(rendered),geometry_writes=0,
        model_sessions=0,paid_calls=0,training=0,deployment=0,
        sealed_sha256=seal["sha256"],inventory_sha256=inventory["sha256"],
        local_outputs=[dict(ref,path="private/review/"+Path(ref["path"]).name) for ref in outputs])
    fresh(HERE / "INDEX.json", index)
    return rows

def bindings_from_render(render, results, bound):
    official = {int(row["component_min_source_id"]): set(row["native_triangle_rows"])
                for row in results["components"]}
    actual = {}
    packet_path = verify(bound["current_numeric_packet"])
    with np.load(packet_path, allow_pickle=False) as native:
        source_triangles = native["source_ids"][native["faces"]]
        polygons = native["triangle_polygon_ids"]
        world = native["vertices_world"]
        locations = native["vertices_local"]
    for row in render["mappings"]:
        layers = (4598,) if row["layer"] == "main" else (5221,27638)
        key = "main" if row["layer"] == "main" else "thin"
        if not row["native_vertex_coordinates_exact"] or not row["native_source_triangle_correspondence_exact"]:
            raise ValueError("actual_display_render_has_no_independent_mapping")
        with np.load(verify(row["mapping"]), allow_pickle=False) as derived:
            original = derived["display_triangle_original_rows"]
            if (len(original) != len(set(original.tolist()))
                    or set(original.tolist()) != set().union(*(official[k] for k in layers))
                    or not np.array_equal(derived["display_triangle_source_vertex_ids"], source_triangles[original])
                    or not np.array_equal(derived["display_triangle_native_polygon_ids"], polygons[original])
                    or not np.array_equal(derived["display_vertices_local"],
                            locations[derived["display_vertex_native_rows"]])):
                raise ValueError("display_native_triangle_or_source_ID_set_changed")
            actual[key] = set(original.tolist())
    for hit in results["markers"]:
        for label in ("front", "oblique"):
            for mode in DISPLAY_TO_RAY.values():
                rep = hit[label]["layers"][mode]["frontmost_representative"]
                if rep is None:
                    continue
                original = rep["triangle_row_zero_based"]
                if (source_triangles[original].tolist() != rep["source_vertex_ids"]
                        or polygons[original] != rep["native_polygon_row_zero_based"]
                        or np.linalg.norm(np.asarray(rep["barycentric"]) @ world[
                            rep["vertex_rows_zero_based"]] - np.asarray(rep["world"]))>1e-9):
                    raise ValueError("witness_does_not_reconstruct_on_original_source_face")
    return actual


def main():
    t = time.perf_counter()
    bound = read(PRIVATE / "BOUND.json")
    rendered = read(RENDER)
    audited = read(AUDIT)
    process = read(PRIVATE / "RAY_EXECUTION.json")
    if (audited["input_identity"]["initial"]["sha256"] != bound["current_numeric_packet"]["sha256"]
            or audited["input_identity"]["markers"]["sha256"] != artifact(FREEZE)["sha256"]
            or audited["input_identity"]["cameras"]["sha256"] != artifact(PRIVATE/"CAMERAS.json")["sha256"]
            or process["returncode"] != 0 or process["output"] != artifact(AUDIT)
            or rendered["geometry_saves"] != 0 or not rendered["scene_changes_only_in_RAM"]):
        raise ValueError("invalid actual layered or witness receipt")
    verify(rendered["worker"])
    worker=read(verify(rendered["worker_receipt"]))
    if not (worker["original_mesh_arrays_unchanged"] and worker["original_mesh_UV_material_metadata_unchanged"]
            and worker["no_blend_save_performed"] and worker["all_scene_display_changes_RAM_only"]):
        raise ValueError("native Blender preservation not demonstrated")
    bindings=bindings_from_render(rendered,audited,bound)
    profile=dict(renderer_recovery_and_publication_wall_s=rendered["wall_s"],
        all_Blender_wall_s=rendered["all_Blender_wall_s"],
        initial_render_process_wall_s=rendered["first_process"]["full_process_wall_s"],
        recovery_process_wall_s=rendered["process"]["full_process_wall_s"], recovery_record=rendered["recovery"],
        per_frame_wall_s=[dict(layer=row["layer"], role=row["role"],wall_s=row["render_wall_s"])
                          for row in rendered["images"]],
        independent_launches=rendered["new_Blender_processes"],four_layer_frames=rendered["rendered_frames"],
        independent_ray_wall_s=process["wall_s"], cross_binding_and_projection_verify_wall_s=time.perf_counter()-t)
    rows=deliver(rendered["images"],audited,bindings,profile)
    for row in rows:
        print(row["site"],row["side"],row["visible"]["full"],row["visible"]["main"],
              row["visible"]["thin"],(row["main_crossview_pixel_error"] or {}).get("distance_to_oblique_mark_px"),
              row["main_geometry_first_layer"])


if __name__ == "__main__":
    main()

