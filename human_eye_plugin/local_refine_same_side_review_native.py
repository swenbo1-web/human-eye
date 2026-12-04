"""Read same-side historical and actual Blender sections without granting an edit."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter_ns

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native


def _historical(config):
    source=config["history"]
    arrays=Path(source["arrays_path"])
    archive=Path(source["archive_path"])
    lineage=config["current_lineage"]
    lineage_path=Path(lineage["path"])
    native.require(native.file_hash(arrays)==source["arrays_sha256"] and
                   native.file_hash(archive)==source["archive_sha256"] and
                   native.file_hash(lineage_path)==lineage["sha256"], "same_side_history_source_changed")
    with np.load(arrays,allow_pickle=False) as raw:
        world,triangles,polygons=(raw[name] for name in ("world","triangles","polygons"))
    native.require(0<len(world)<=160_000 and 0<len(triangles)<=360_000 and world.shape[1:]==(3,) and
                   triangles.shape[1:]==(3,) and polygons.shape==(len(triangles),) and np.isfinite(world).all() and
                   triangles.min()>=0 and triangles.max()<len(world), "same_side_history_native_geometry_invalid")
    mapping=json.loads(lineage_path.read_bytes())
    old_to_live={value:index for index,value in enumerate(mapping["kept_original_faces"])}
    return world,triangles,polygons,old_to_live


def _historical_hit(tree, origin, back, polygons):
    point, _normal, row, _distance=tree.ray_cast(Vector(origin),Vector(-back),coarse.FAR)
    return (None,None,None) if point is None else (np.asarray(point,dtype=float), int(row), int(polygons[row]))


def _current_hit(obj,scene,graph,front,oblique,positions,by_polygon,slots,point,eps):
    pixel=front.pixels(point)
    if not np.all((pixel>=0) & (pixel<front.size)):
        return {"status":"unknown","reason":"outside_current_registered_frame"}
    hit,p,_normal,poly,owner,_matrix=front.ray(scene,graph,pixel)
    if not hit:
        return {"status":"unknown","reason":"current_front_empty"}
    if owner.original!=obj:
        return {"status":"unknown","reason":"current_front_other_object"}
    choices=by_polygon.get(poly,())
    if not choices:
        return {"status":"unknown","reason":"current_front_native_face_unavailable"}
    mat=int(positions["slots"][choices[0]])
    if mat not in slots:
        return {"status":"unknown","reason":"current_foremost_material_is_not_registered_target_skin","material_slot":mat,
                "native_polygon":int(poly)}
    point=np.asarray(p,dtype=float)
    triangle=coarse._triangle(point,choices,positions,eps)
    if triangle is None:
        return {"status":"unknown","reason":"current_front_native_point_unverified","native_polygon":int(poly)}
    px=oblique.pixels(point)
    if not np.all((px>=0)&(px<oblique.size)):
        return {"status":"unknown","reason":"outside_current_oblique_frame","native_polygon":int(poly)}
    found,q,_normal2,poly2,owner2,_matrix2=oblique.ray(scene,graph,px)
    if not found or owner2.original!=obj or poly2!=poly or np.linalg.norm(np.asarray(q)-point)>eps:
        return {"status":"unknown","reason":"current_oblique_different_first_native_point","native_polygon":int(poly)}
    return {"status":"measured","native_polygon":int(poly),"native_triangle":triangle[0],"barycentric":triangle[1],
            "material_slot":mat,"position":point.tolist()}


def _scan(spec, config, obj, scene, graph, current, ordered, archive, front, oblique, centre, direction, origin):
    tree, triangles, polygons, lineage=archive
    scale=origin["units_m"]*1000.
    epsilon=.008/scale
    terms=np.linspace(-config["line_length_mm"]/2,config["line_length_mm"]/2,57)
    rows=[]
    for tick,t in enumerate(terms):
        if tick%8==0:
            native.guard_deadline(spec)
        query=centre+direction*(t/scale)
        p,old_row,old_poly=_historical_hit(tree,front.origin(front.pixels(query)),front.back,polygons)
        new=_current_hit(obj,scene,graph,front,oblique,current,ordered,origin["skin_material_slots"],query,epsilon)
        old={"status":"unknown","reason":"historical_front_empty"}
        if p is not None:
            q,_,poly2=_historical_hit(tree,oblique.origin(oblique.pixels(p)),oblique.back,polygons)
            if q is None or poly2!=old_poly or np.linalg.norm(q-p)>epsilon:
                old={"status":"unknown","reason":"historical_oblique_different_first_native_point","native_polygon":old_poly}
            else:
                new_poly=lineage.get(old_poly)
                current_match=(new.get("status")=="measured" and new_poly==new["native_polygon"] and
                        set(triangles[old_row]).issubset(set(current["triangles"][ordered[new_poly]].ravel())))
                old={"status":"measured","native_polygon":old_poly,"native_triangle":old_row,
                     "position":p.tolist(),"retained_directed_source":new_poly is not None,
                     "same_current_native_lineage":bool(current_match)}
        rows.append({"offset_mm":float(t),"historical":old,"current":new})
    def reduce(key):
        data=[row[key] for row in rows]
        widths=np.array([(np.asarray(d["position"])-centre)@front.back*scale if d["status"]=="measured" else np.nan for d in data])
        mid=len(widths)//2
        chord=bool(np.isfinite(widths[[0,mid,-1]]).all())
        return {"two_view_rows":int(np.isfinite(widths).sum()),"station_count":len(data),
                "center_inward_from_own_chord_mm":float((widths[0]+widths[-1])*.5-widths[mid]) if chord else None,
                "distinct_native_polygons":len({d["native_polygon"] for d in data if d["status"]=="measured"}),
                "measured_center_native_polygon":data[mid].get("native_polygon"),
                "unknown_reasons":dict(Counter(d["reason"] for d in data if "reason" in d))},widths[mid]
    history,old_center=reduce("historical")
    actual,actual_center=reduce("current")
    return {"history":history,"current":actual,"sample_step_mm":float(terms[1]-terms[0]),
            "old_minus_current_projected_center_mm":float(old_center-actual_center) if np.isfinite([old_center,actual_center]).all() else None,
            "same_live_directed_source_rows":sum(row["historical"].get("same_current_native_lineage",False) for row in rows),
            "center_is_same_native_lineage":rows[len(rows)//2]["historical"].get("same_current_native_lineage",False)},rows


def dispatch(spec,host=None):
    started=perf_counter_ns()
    native.guard_deadline(spec)
    original,_=native.isolated_file(spec)
    source_sha=native.file_hash(original)
    native.require(source_sha==spec["expected_input_sha256"],"same_side_current_source_changed")
    config=spec["same_side_review"]
    origin=config["observation"]
    scene=bpy.context.scene
    unit=float(scene.unit_settings.scale_length)
    obj=scene.objects.get(origin["object_name"])
    native.require(obj is not None and obj.type=="MESH" and obj.visible_get() and unit==origin["units_m"] and
                   [scene.frame_current,scene.frame_subframe]==origin["frame"],"same_side_registered_scene_unverified")
    graph=bpy.context.evaluated_depsgraph_get()
    current=coarse._subject(obj)
    ordered=defaultdict(list)
    for k,v in enumerate(current["polygons"]):
        ordered[int(v)].append(k)
    old_world,old_tri,old_poly,lineage=_historical(config)
    centre=np.asarray(config["centre_world"],dtype=float)
    history=(BVHTree.FromPolygons(old_world.tolist(),old_tri.tolist(),all_triangles=True),old_tri,old_poly,lineage)
    front,oblique=(coarse.Camera(origin["cameras"][role]) for role in ("front","oblique"))
    reports={}
    for name,key in (("horizontal","horizontal_world"),("vertical","cheekward_world")):
        direction=np.asarray(config[key],dtype=float)
        report,rows=_scan(spec, config, obj, scene, graph, current, ordered, history, front, oblique, centre, direction, origin)
        if spec.get("detail")==name:
            report["stations"]=rows
        reports[name]=report
    state=coarse._appearance(scene,obj,current["geometry"])
    signature=native.fingerprint([source_sha,current["geometry"],config,native.frame_identity(scene),
                                  native.scene_manifest(scene),state,{key:{k:v for k,v in row.items() if k!="stations"} for key,row in reports.items()}])
    ref="same-side-review:"+signature
    native.require(spec.get("assessment_ref",ref)==ref,"same_side_review_observation_expired")
    next_args={"op":"measure_same_side_surface","session_id":spec["session_id"],"assessment_ref":ref}
    result={"status":"assessed","assessment_ref":ref,"observation_ref":ref,"armed_source_file_sha256":source_sha,
            "source_object":obj.name,"source_geometry_sha256":current["geometry"],"frame":origin["frame"],
            "read_only":True,"writes":0,"geometry_edit_authorized":False,"target_geometry_authorized":False,
            "decision":"retain_current_shape","transfer_status":"unknown", "reference":{"role":"historical_same_side_design_evidence",**{
                key:config["history"][key] for key in ("origin_key","archive_sha256","archive_has_face_material_ids")}},
            "semantics":"Horizontal and cheekward lines use each shape's own endpoints. A projected depth delta is not a material correspondence or a proposed edit.",
            "missing_for_transfer":["corresponding same-layer historical target skin through replaced eye topology",
                 "same-side lower-eyelid to cheek transition with a supported current axial extent and direction"],
            "sections":reports,"next_requests":{"horizontal":{**next_args,"detail":"horizontal"},
                 "vertical":{**next_args,"detail":"vertical"},"original_views":{**next_args,"pictures":"overview"}}}
    if spec.get("pictures")=="overview":
        witness={"hit_world_mm":(centre*unit*1000.).tolist(),"eye_width_mm":config["line_length_mm"]*5.}
        images,cost=coarse._frames(spec,obj,origin,witness,signature)
        result.update(_coarse_eye_images=images,image_work=cost)
    native.guard_deadline(spec)
    native.require(native.file_hash(original)==source_sha,"same_side_current_source_changed")
    result["wall_ns"]=perf_counter_ns()-started
    return result
