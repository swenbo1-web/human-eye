"""Sample two caller-selected original images without altering a repair scope."""
from collections import Counter
from itertools import groupby
from time import perf_counter_ns

import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_guided_reference_native as prepared
from . import local_refine_native as native
from .local_refine_guided_reference import COMPARE, GALLERY, checked_bytes


STATIONS = 9
WITNESS_LIMIT = 3
VOICES = {
    "?": "selected surface not verified",
    "u": "visible selected surface, cross-version material location unknown",
    "=": "paired, movement no greater than repeatability bound",
    "-": "paired, current surface moved inward along the registered frontal axis",
    "+": "paired, current surface moved outward along the registered frontal axis",
    "~": "paired, measurable movement but outward component within repeatability bound",
}


def _grid(position):
    if "pixel" in position:
        x, y = position["pixel"]
        return [x], [y]
    box = position["box"]
    return (np.linspace(box["x1"], box["x2"], STATIONS).tolist(),
            np.linspace(box["y1"], box["y2"], STATIONS).tolist())


def _correspondence(sources, authority, mesh, material, archive):
    old = sources["historical"]
    current = sources["current"]
    _, faces, world, polygons, slots, loops = archive
    if (world.shape != mesh.points.shape or not np.array_equal(faces,mesh.faces)
            or not np.array_equal(polygons,mesh.polygons) or not np.array_equal(loops,mesh.loops)):
        return "ordered_native_surface_differs_no_material_map"
    if (authority is None or authority["historical_blend_sha256"]!=old["source"]["sha256"]
            or old["frame"]!=current["frame"] or old["units_m"]!=current["units_m"]
            or old["object_name"]!=current["object_name"]):
        return "same_pose_material_lineage_not_registered"
    if (old["skin_material_slots"] is None or not np.array_equal(material,slots)):
        return "same_skin_material_assignment_not_verified"
    return None


def _sample(alias, role, xy, reader, opposite, world, archive, correspondence, repeat, front, factor):
    hit, reason = reader(alias,role,xy)
    if hit is None:
        return {"code":"?","reason":reason}
    row, _, bary, _, _ = hit
    selected = {"hit":hit,"code":"u","reason":correspondence}
    if correspondence is not None:
        return selected

    face = archive[1][row]
    current, old = (np.asarray(bary) @ positions[face] for positions in (world,archive[2]))
    mate = old if alias=="current" else current
    mate_view, mate_camera = opposite
    mate_pixel = mate_camera.pixels(mate).tolist()
    mate_hit, mate_reason = reader("historical" if alias=="current" else "current",role,mate_pixel)
    if mate_hit is None:
        return {**selected,"reason":"mate_"+mate_reason}
    if mate_hit[0]!=row or np.linalg.norm(mate_hit[3]-mate)*factor>coarse.RAY_EPSILON_MM:
        return {**selected,"reason":"mate_first_hit_not_same_native_triangle_and_point"}
    delta = (current-old)*factor
    length, signed = float(np.linalg.norm(delta)), float(delta @ front.back)
    code = "=" if length<=repeat else "+" if signed>repeat else "-" if signed< -repeat else "~"
    return {"hit":hit,"code":code,"reason":None,"distance_mm":length,"signed_outward_mm":signed,
            "mate_pixel":mate_pixel,"mate_image_ref":mate_view["image_ref"]}


def _pick(rows, center):
    observed = [row for row in rows if "hit" in row]
    if not observed:
        return []
    nearest = min(observed, key=lambda row: np.linalg.norm(np.asarray(row["pixel"])-center))
    changes = sorted((row for row in observed if row["code"] in ("+", "-", "~")),
                     key=lambda row: -row["distance_mm"])
    chosen = [changes[0]] if changes else []
    if changes:
        opposite = next((row for row in changes if row["code"] in ("+", "-")
                         and row["code"]!=changes[0]["code"]),None)
        if opposite is not None:
            chosen.append(opposite)
    if all(nearest is not row for row in chosen):
        chosen.append(nearest)
    return chosen[:WITNESS_LIMIT]


def _witness(alias, ref, row):
    result = prepared._witness(alias,ref,row["pixel"],row["hit"],None)
    return {**result,"comparison_code":row["code"],
            **{field:row[field] for field in ("mate_pixel","mate_image_ref","distance_mm","signed_outward_mm")
               if field in row}}


def _section(alias, role, witnesses, sources, read, feature, scale):
    if not witnesses:
        return {"status":"unknown","reason":"no_two_view_selected_surface"}
    anchor = witnesses[0]
    front, angle = prepared._cameras(sources[alias])
    result = prepared._section(anchor["hit"],front,angle,read,feature,scale)
    return {**result,"anchor_pixel":anchor["pixel"],"anchor_triangle":anchor["hit"][0],
            "selected_view_role":role,"scope":"one local section, not the whole selection",
            "skin_material_registered":sources[alias]["skin_material_slots"] is not None}


def _region(spec, selection, role, alias, view, read, sources, world, archive, correspondence, repeat, front, factor):
    xs, ys = _grid(selection)
    mate_alias = "historical" if alias=="current" else "current"
    mate_view = sources[mate_alias]["views"][role]
    opposite = mate_view, coarse.Camera(mate_view)
    rows = []
    for y in ys:
        for x in xs:
            native.guard_deadline(spec)
            xy = [x,y]
            measured = _sample(alias,role,xy,read,opposite,world,archive,correspondence,repeat,front,factor)
            rows.append({"pixel":xy,**measured})
    counts = Counter(row["code"] for row in rows)
    paired = [row for row in rows if row["code"] not in ("?", "u")]
    maximum = max(paired,key=lambda row:row["distance_mm"],default=None)
    selected = len(rows)-counts["?"]
    center = np.asarray([(xs[0]+xs[-1])/2,(ys[0]+ys[-1])/2])
    witnesses = _pick(rows,center)
    detail = spec.get("measurement_detail","summary")
    section = _section(alias,role,witnesses,sources,read.section(alias),spec["feature"],factor)
    source = sources[alias]
    result = {
        "selection":selection, "source":alias, "view_role":role, "image_size":view["full_resolution"],
        "original_link":view["file"]["path"],"source_sha256":source["source"]["sha256"],
        "geometry_sha256":source["geometry_sha256"],"pose_frame":source["frame"],"units_m":source["units_m"],
        "coverage":{"attempted":len(rows),"selected_first_surface_in_two_views":selected,
                    "selected_registered_skin":selected if source["skin_material_slots"] is not None else 0,
                    "paired_same_material_location":len(paired),"cross_version_unknown":len(rows)-len(paired),
                    "unverified_reasons":dict(Counter(row["reason"] for row in rows if row["reason"]))},
        "same_location_history":{
            "status":"measured_at_paired_samples" if paired else "unknown",
            "correspondence_missing_reason":correspondence,"repeatability_mm":repeat,
            "axis":"current minus historical along the registered frontal outward direction",
            "outward":counts["+"],"inward":counts["-"],"within_repeatability":counts["="],
            "mostly_tangential_or_small_axial_component":counts["~"],
            "maximum_displacement_mm":maximum["distance_mm"] if maximum is not None else None,
            "signed_outward_mm_range":[min(row["signed_outward_mm"] for row in paired),
                                       max(row["signed_outward_mm"] for row in paired)] if paired else None,
            "scope":"at paired sample locations; gaps and unsampled area are unknown",
        },
        "sample_grid":{"x_px":xs,"y_px":ys,"rows_top_to_bottom":[
            "".join(row["code"] for row in rows[start:start+len(xs)]) for start in range(0,len(rows),len(xs))
        ]},
        "witnesses":[_witness(alias,view["image_ref"],row) for row in witnesses],
        "section":section,
    }
    if detail=="points":
        result["paired_points_columns"] = ["row_major_grid_index","current_minus_historical_outward_mm","distance_mm"]
        result["paired_points"] = [[i,row["signed_outward_mm"],row["distance_mm"]]
                                   for i,row in enumerate(rows) if "distance_mm" in row]
    return result, witnesses


def _brief_region(result):
    section = {k:v for k,v in result["section"].items() if k not in ("samples","scope","selected_view_role")}
    samples = result["section"].get("samples")
    if samples is not None:
        section["trace_mm"] = [[p["offset_mm"],None if p["outward_mm"] is None else round(p["outward_mm"],6)]
                               for p in samples]
        missing = Counter(p["reason"] for p in samples if p["reason"])
        if missing:
            section["missing_station_reasons"] = dict(missing)
    history = {k:v for k,v in result["same_location_history"].items() if k not in ("scope","axis")}
    if history["status"]=="unknown":
        history = {k:history[k] for k in ("status","correspondence_missing_reason","repeatability_mm",
                                          "signed_outward_mm_range")}
    return {k:result[k] for k in ("selection","source","view_role","pose_frame","coverage")} | {
        "same_location_history":history,"section":section}


def _sample_extreme(run, height):
    offsets = [offset for offset, value in run if value == height]
    return {"first_offset_mm": offsets[0], "outward_mm": height, "ties": len(offsets)}


def _sample_runs(trace):
    runs = []
    for measured, stations in groupby(trace, key=lambda station: station[1] is not None):
        run = list(stations)
        first, last = run[0], run[-1]
        record = {"measured": measured, "stations": len(run),
                  "first_offset_mm": first[0], "last_offset_mm": last[0]}
        if measured:
            heights = [height for _, height in run]
            record.update(lowest_sample=_sample_extreme(run, min(heights)),
                          highest_sample=_sample_extreme(run, max(heights)))
            if len(run) > 1:
                change = last[1] - first[1]
                record.update(outward_change_between_sampled_ends_mm=round(change, 6),
                              secant_mm_per_mm=round(change / (last[0] - first[0]), 6))
        runs.append(record)
    return runs


def _shape_intent(sections, sources, cross, comparison):
    separate = {}
    for role, row in sections.items():
        section = row["section"]
        trace = section.get("trace_mm", [])
        separate[role] = {
            "source": row["source"], "image_ref": row["image_ref"],
            "anchor_pixel": section.get("anchor_pixel"), "anchor_triangle": section.get("anchor_triangle"),
            "axis": section.get("axis"),
            "skin_material_registered": sources[row["source"]]["skin_material_slots"] is not None,
            "covered_stations": sum(height is not None for _, height in trace),
            "requested_stations": section.get("stations"),
            "missing_station_reasons": section.get("missing_station_reasons", {}),
            "section_status": section["status"], "anchor_failure": section.get("reason"), "runs": _sample_runs(trace),
        }
    current_role = next((role for role, row in sections.items() if row["source"] == "current"), None)
    current = sections[current_role]["section"] if current_role else {}
    start = []
    for offset, height in current.get("trace_mm", []):
        if offset < 0:
            continue
        if height is None or (not start and offset != 0):
            break
        start.append([offset, height])
    return {
        "separate_sections": separate,
        "measurement_basis": (
            "Each section uses its own anchor and original view. Values are relative outward heights in mm. "
            "Runs follow sampled stations; extrema refer to samples, and secant is the average between sampled endpoints."
        ),
        "restoration": {
            "status": cross["status"],
            "material_pair_coverage": cross["coverage"],
            "restoration_direction": None, "target_surface": None, "displacement_mm": None,
            "needed_evidence": cross.get("needed_reference", "An individually verified point pair and bound assessment."),
            "limit": "The regional feature difference compares separate shapes."
                     if comparison["status"] == "local_sections_only" else "The full-section feature difference is unknown.",
        },
        "preference_comparison": {
            "applies_when": "The user names a design preference.",
            "current_selection_role": current_role,
            "current_axis": current.get("axis"),
            "contiguous_from_current_anchor_mm": start,
            "use": (
                "Use the same view, anchor and measured stations to compare the initial rise or fall. "
                "Use the sampled extrema and following measured stations to describe the turn, such as a rise after a sampled low. "
                "Missing runs remain unknown. The user's preferred shape is a design choice."
            ),
            "geometry_edit_authorized": False,
        },
    }


class ReadSurfaces:
    def __init__(self, spec, sources, obj, mesh, materials, world, archive, scene, graph, factor):
        self.spec = spec
        self.sources = sources
        self.world = world
        self.current = scene, graph, obj, mesh, materials, sources["current"]["skin_material_slots"]
        self.archive = archive, sources["historical"]["skin_material_slots"]
        self.eps = coarse.RAY_EPSILON_MM/factor
        self.cameras = {alias:{role:coarse.Camera(view) for role,view in source["views"].items()}
                        for alias,source in sources.items()}

    def section(self, alias):
        def observe(camera, second, pixel):
            native.guard_deadline(self.spec)
            if alias=="current":
                return prepared._current(*self.current,camera,second,pixel,self.eps,world=self.world)
            return prepared._historic(*self.archive,camera,second,pixel,self.eps)
        return observe

    def __call__(self, alias, role, pixel):
        cameras = self.cameras[alias]
        camera = cameras[role]
        alternate = "oblique" if np.allclose(camera.back,cameras["front"].back,rtol=0,atol=1e-5) else "front"
        return self.section(alias)(camera,cameras[alternate],pixel)


def _point_action(spec, selection, alias, witnesses):
    witness = next((row for row in witnesses if row["code"] in ("-", "+", "~")),None)
    if witness is None:
        return None
    picked = {"image_ref":selection["image_ref"],"pixel":witness["pixel"]}
    matched = {"image_ref":witness["mate_image_ref"],"pixel":witness["mate_pixel"]}
    current, historical = (picked,matched) if alias=="current" else (matched,picked)
    return {
        "open_exact_originals":prepared.action(spec,GALLERY,image_refs=[current["image_ref"],historical["image_ref"]]),
        "compare_these_points_if_selected":prepared.action(spec,COMPARE,target=current,reference=historical,
            feature=spec["feature"],preserve=spec["preserve"]),
        "effect":"read only; this observed change does not authorize an edit",
    }


def _trial_observations(spec, sources, config, obj, mesh, materials, scene, graph, archive, actions):
    points = []
    for origin, follow in actions.items():
        args = follow["compare_these_points_if_selected"]["arguments"]
        selection = {key: args[key] for key in ("target", "reference", "feature", "preserve")}
        if any(point["selection"] == selection for point in points):
            continue
        measured = prepared._comparison({**spec, **args, "measurement_detail": "summary"},
                                        sources, config, obj, mesh, materials, scene, graph, archive=archive)
        evidence = prepared.observation_evidence(measured, archive, mesh, materials, config, sources)
        points.append({"origin": origin, "selection": selection, **evidence})
    return points


def regional_comparison(spec, sources, config, obj, mesh, materials, scene, graph):
    began = perf_counter_ns()
    native.guard_deadline(spec)
    catalogue = {view["image_ref"]:(alias,role,view) for alias,source in sources.items()
                 for role,view in source["views"].items()}
    selections = {role:spec[role] for role in ("target","reference")}
    for ref in {selected["image_ref"] for selected in selections.values()}:
        native.require(ref in catalogue,"guided_reference_unknown_or_expired_image")
        _, _, view = catalogue[ref]
        native.require(view["crop"] is None,"guided_reference_full_view_required")
        checked_bytes(view["file"],5*1024**2)
    archive = prepared._history(sources["historical"])
    authority = config.get("same_side_history")
    correspondence = _correspondence(sources,authority,mesh,materials,archive)
    repeat = authority["repeat_mm"] if authority is not None and correspondence is None else None
    factor = config["observation"]["units_m"]*1000.
    front, _ = prepared._cameras(sources["current"])
    world = mesh.world
    read = ReadSurfaces(spec,sources,obj,mesh,materials,world,archive,scene,graph,factor)
    detailed = spec.get("measurement_detail","summary")=="points"
    results, actions = {}, {}
    for key, selection in selections.items():
        alias, role, view = catalogue[selection["image_ref"]]
        results[key], witnesses = _region(spec,selection,role,alias,view,read,sources,world,archive,
                                          correspondence,repeat,front,factor)
        follow = _point_action(spec,selection,alias,witnesses)
        if follow is not None:
            actions["inspect_changed_"+key+"_material_point"] = follow if detailed else {
                "compare_these_points_if_selected":follow["compare_these_points_if_selected"]}
    a,b = [results[role]["section"] for role in selections]
    comparable = a["status"]==b["status"]=="measured"
    native.guard_deadline(spec)
    result = {
        "status":"regional_reference_compared","writes":0,"geometry_edit_authorized":False,"transfer":"unknown",
        **(results if detailed else {key:_brief_region(row) for key,row in results.items()}),
        "feature":spec["feature"],
        "repair_direction":{"status":"unknown","reason":
            "No proven cross-version tissue correspondence. Separate curves cannot establish a restoration direction."
            if correspondence else "Regional samples describe observed change; an explicit point comparison and bound assessment are needed for any trial."},
        "sample_scope":"Paired samples. Sign is current minus historical along the frontal outward axis.",
        "section_scope":"At the stated anchor, trace pairs are [offset, relative outward height] in mm.",
        "feature_comparison":{"status":"local_sections_only" if comparable else "unknown",
            "target_minus_reference":a["value"]-b["value"] if comparable else None,
            "unit":a["unit"] if comparable else None},
        "next_actions":actions,
        "regional_work":{"wall_ns":perf_counter_ns()-began,"historical_tree_builds":1,
                         "geometry_solver_calls":0,"preview_attempts_used":0},
    }
    if detailed:
        result.update(decision="areas are evidence only; explicitly choose an exact point for a new comparison",
                      preserve=spec["preserve"],sample_codes=VOICES)
        result["feature_comparison"]["scope"] = (
            "individual measured chord sections; tissue equivalence, shading and desired shape are separate")
    if spec["guided_reference"].get("observation_to_trial"):
        if not correspondence:
            result["repair_direction"]["reason"] = (
                "Regional samples describe observed change. Check observation_to_trial for individually verified "
                "point pairs; any trial still needs explicit selection and a bound assessment.")
            if detailed:
                result["decision"] = "areas are evidence only; choose a verified point pair or keep the current surface"
        if correspondence is None:
            result["_observation_points"] = _trial_observations(spec, sources, config, obj, mesh, materials,
                                                                scene, graph, archive, actions)
        else:
            result["_observation_points"] = []
        result["_observation_correspondence"] = correspondence
        result["regional_work"]["wall_ns"] = perf_counter_ns() - began
    if spec["guided_reference"].get("reviewed_draft_decision"):
        sections = {role: {"source": row["source"], "source_sha256": row["source_sha256"],
                          "original_link": row["original_link"], "image_ref": row["selection"]["image_ref"],
                          "section": _brief_region(row)["section"]} for role, row in results.items()}
        counts = {key: {name: row["coverage"][name] for name in ("paired_same_material_location", "attempted")}
                  for key, row in results.items()}
        paired = any(row["paired_same_material_location"] for row in counts.values())
        cross = {"coverage": counts, "status": "paired_samples_only" if paired else "unknown",
                 "repair_direction": None}
        if not paired:
            cross.update(reason=correspondence or "no_two_view_same_material_samples",
                         needed_reference="A corresponding current-pose view with visible matching native material points.")
        else:
            cross["point_evidence"] = "See separately verified point pairs. Region-wide restoration direction remains unknown."
        shape = {"shape_intent": _shape_intent(sections, sources, cross, result["feature_comparison"]),
                 "sections_in_source_order": list(sections.values()), "cross_draft_same_material": cross,
                 "decision": "Report the two local shapes separately. Leave direction unknown where no cross-draft evidence exists."}
        result = {"shape_evidence": shape, **result}
        result["regional_work"]["wall_ns"] = perf_counter_ns() - began
        native.guard_deadline(spec)
    return result
