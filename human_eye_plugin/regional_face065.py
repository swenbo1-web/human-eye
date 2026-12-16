"""Read-only facial surface candidates in a coarse registered orthographic view."""
from __future__ import annotations

from collections import Counter
from math import ceil, cos, pi, sin
from time import perf_counter_ns

import numpy as np


RADII_MM = (3.0, 6.0, 10.0, 15.0)
PITCH_MM = .9
SEED_SPACING_MM = 2.7
MIN_SIGNAL_MM = .11
MIN_ORIENTATION = .42
MIN_SECTOR_COVERAGE = .60
MAX_CANDIDATES = 8


def guard(spec):
    if perf_counter_ns() >= spec["deadline_ns"]:
        raise ValueError("regional_face_native_deadline")


def validate(options):
    allowed={"camera_matrix","orthographic_scale","resolution","crop","midline_x","skin_materials","protected_rects","view_source"}
    if set(options) != allowed:
        raise ValueError("regional_face_coarse_registration_missing")
    matrix=np.asarray(options["camera_matrix"],dtype=np.float64)
    size=np.asarray(options["resolution"],dtype=np.int32)
    crop=np.asarray(options["crop"],dtype=np.int32)
    if (matrix.shape!=(4,4) or not np.isfinite(matrix).all() or not np.array_equal(matrix[3],[0,0,0,1]) or
            not np.allclose(matrix[:3,:3].T@matrix[:3,:3],np.eye(3),atol=1e-6,rtol=0) or size.shape!=(2,) or
            crop.shape!=(4,) or np.any(size<=0) or np.any(size>1600) or np.any(crop[:2]<0) or np.any(crop[2:]>size) or
            np.any(crop[2:]<=crop[:2]) or not crop[0]<options["midline_x"]<crop[2] or
            not 0.015<=options["orthographic_scale"]<=2.):
        raise ValueError("regional_face_coarse_registration_invalid")
    for item in options["protected_rects"]:
        if (set(item)!={"anatomy","rect"} or not item["anatomy"] or len(item["rect"])!=4 or
                any(type(x) not in (float,int) for x in item["rect"]) or
                item["rect"][0]>=item["rect"][2] or item["rect"][1]>=item["rect"][3]):
            raise ValueError("regional_face_public_protection_invalid")
    return matrix,size,crop


def skin_components(mesh, allowed_indices):
    """Keep native vertex-connected material islands separate during every fit."""
    parent={index:list(range(len(mesh.vertices))) for index in allowed_indices}

    def root(i,material):
        group=parent[material]
        while group[i]!=i:
            group[i]=group[group[i]]
            i=group[i]
        return i

    support={}
    for poly in mesh.polygons:
        if poly.material_index not in allowed_indices:
            continue
        vertices=list(poly.vertices)
        material=poly.material_index
        anchor=root(vertices[0],material)
        for vertex in vertices[1:]:
            parent[material][root(vertex,material)]=anchor
        support[poly.index]=(vertices[0],material)
    return {index:root(vertex,material)+material*len(mesh.vertices) for index,(vertex,material) in support.items()}


def sample_blender(spec,obj,settings,matrix,size,crop,units):
    import bpy
    from mathutils import Vector

    scene=bpy.context.scene
    dep=bpy.context.evaluated_depsgraph_get()
    mesh=obj.evaluated_get(dep).data
    slots={i for i,slot in enumerate(obj.material_slots) if slot.name in settings["skin_materials"]}
    if not slots or len(slots)!=len(settings["skin_materials"]):
        raise ValueError("regional_face_current_skin_layer_unverified")
    support=skin_components(mesh,slots)
    scene_width=settings["orthographic_scale"]
    pixel_size=scene_width/max(size)
    stride=max(1,int(ceil(PITCH_MM/(pixel_size*units*1000.))))
    x=np.arange(crop[0]+.5,crop[2],stride)
    y=np.arange(crop[1]+.5,crop[3],stride)
    if not 1<=len(x)*len(y)<=28_000:
        raise ValueError("regional_face_scope_sample_limit")
    grid_x,grid_y=np.meshgrid(x,y)
    mask=np.full(grid_x.shape,"",dtype="<U80")
    for item in settings["protected_rects"]:
        a,b,c,d=item["rect"]
        mask[(grid_x>=a)&(grid_x<c)&(grid_y>=b)&(grid_y<d)]=item["anatomy"]
    points=np.full((*grid_x.shape,3),np.nan)
    depth=np.full(grid_x.shape,np.nan)
    polys=np.full(grid_x.shape,-1,dtype=np.int32)
    components=np.full(grid_x.shape,-1,dtype=np.int32)
    normals=np.zeros((*grid_x.shape,3),dtype=np.float64)
    view=Vector(matrix[:3,2])
    right=Vector(matrix[:3,0])
    up=Vector(matrix[:3,1])
    location=Vector(matrix[:3,3])
    cover=Counter()
    for row, py in enumerate(y):
        guard(spec)
        top=location+up*float((size[1]/2-py)*pixel_size)
        for column, px in enumerate(x):
            origin=top+right*float((px-size[0]/2)*pixel_size)
            hit,pos,normal,polygon,seen,_=scene.ray_cast(dep,origin,-view,distance=20.)
            if not hit:
                cover["no_first_hit"]+=1
            elif seen.original!=obj:
                cover["foreign_first_hit"]+=1
            elif polygon not in support:
                cover["first_surface_not_registered_skin"]+=1
            elif normal.dot(view)<MIN_ORIENTATION:
                cover["first_surface_too_oblique"]+=1
            else:
                points[row,column]=pos
                depth[row,column]=float((pos-location).dot(view))*units*1000.
                polys[row,column]=polygon
                components[row,column]=support[polygon]
                normals[row,column]=normal
                cover["protected_first_skin" if mask[row,column] else "unprotected_first_skin"]+=1
    return {"x":x,"y":y,"grid_x":grid_x,"grid_y":grid_y,"mask":mask,"points":points,"depth":depth,
            "polys":polys,"components":components,"normals":normals,"counts":dict(cover),
            "pitch_mm":stride*pixel_size*units*1000.,"mesh":mesh,"dep":dep}


def rings(pitch):
    all_rings=[]
    for radius in RADII_MM:
        width=int(ceil(radius*1.25/pitch))
        v=np.arange(-width,width+1,dtype=np.int32)
        dx,dy=np.meshgrid(v,v)
        rho=np.hypot(dx*pitch,dy*pitch)
        keep=(rho>=.69*radius)&(rho<=1.23*radius)
        ox,oy=dx[keep],dy[keep]
        angle=np.arctan2(oy,ox)
        sectors=np.minimum(7,np.floor((angle+pi)*4/pi).astype(np.int32))
        ux,uy=ox*pitch/radius,oy*pitch/radius
        design=np.column_stack((np.ones(len(ox)),ux,uy,ux*ux,ux*uy,uy*uy))
        all_rings.append((radius,ox,oy,sectors,design))
    return all_rings


def fit(depth, components, protected, row, col, ring):
    radius, ox, oy, sectors, design=ring
    yy,xx=row+oy,col+ox
    safe=(yy>=0)&(yy<depth.shape[0])&(xx>=0)&(xx<depth.shape[1])
    yy,xx=yy[safe],xx[safe]
    same=np.isfinite(depth[yy,xx])&(components[yy,xx]==components[row,col])& ~protected[yy,xx]
    seen=np.count_nonzero(same)
    covered=int(np.unique(sectors[safe][same]).size)
    if seen<max(15,ceil(len(ox)*MIN_SECTOR_COVERAGE)) or covered<7:
        return {"radius_mm":radius,"status":"unknown","coverage":float(seen/len(ox)),"sectors":covered,
                "reason":"insufficient_distributed_same_skin_support"}
    matrix=design[safe][same]
    values=depth[yy[same],xx[same]]-depth[row,col]
    coefficients,_,rank,_=np.linalg.lstsq(matrix,values,rcond=None)
    if rank!=matrix.shape[1]:
        return {"radius_mm":radius,"status":"unknown","reason":"annulus_fit_not_identifiable"}
    residual=values-matrix@coefficients
    error=max(.015,1.4826*float(np.median(np.abs(residual-np.median(residual)))))
    width=2.75*error
    weights=np.sqrt(np.minimum(1.,width/np.maximum(np.abs(residual),width)))
    coefficients,_,_,_=np.linalg.lstsq(matrix*weights[:,None],values*weights,rcond=None)
    residual=values-matrix@coefficients
    error=max(.015,1.4826*float(np.median(np.abs(residual-np.median(residual)))))
    return {"radius_mm":radius,"status":"estimated_from_current_only","support_samples":int(seen),
            "coverage":float(seen/len(ox)),"sectors":covered,"center_inward_mm":float(coefficients[0]),
            "residual_mad_mm":error}


def mirrored(data,row,col,options,fits,guard_state):
    x=data["x"]
    target=2.*options["midline_x"]-x[col]
    mate=int(np.argmin(np.abs(x-target)))
    depth=data["depth"]
    blocked=data["mask"]!=""
    if target<x[0] or target>x[-1] or blocked[row,mate] or not np.isfinite(depth[row,mate]):
        return {"status":"unknown","reason":"opposite_sample_not_verified_skin"}
    guide=(v for v in fits if v["status"]=="estimated_from_current_only")
    comparisons=[]
    for original in guide:
        ring=guard_state[original["radius_mm"]]
        sensitivity=[]
        for dy,dx in ((0,0),(0,-1),(0,1),(-1,0),(1,0)):
            r,c=row+dy,mate+dx
            if not (0<=r<depth.shape[0] and 0<=c<depth.shape[1]) or blocked[r,c] or not np.isfinite(depth[r,c]):
                continue
            measured=fit(depth,data["components"],blocked,r,c,ring)
            if measured["status"]=="estimated_from_current_only":
                sensitivity.append(measured["center_inward_mm"])
        if len(sensitivity)>=3:
            lo,hi=min(sensitivity),max(sensitivity)
            comparisons.append({"radius_mm":original["radius_mm"],"offset_trials":len(sensitivity),
                 "opposite_inward_mm_range":[lo,hi],
                 "target_minus_opposite_inward_mm_range":[original["center_inward_mm"]-hi,original["center_inward_mm"]-lo]})
    return {"status":"sensitivity_only" if comparisons else "unknown","front_mirror_xy":[float(x[mate]),float(data["y"][row])],
            "comparisons":comparisons,"same_face_health_target_established":False}


def native_locator(data,obj,row,col):
    """Resolve the actual projected center to a native evaluated triangle."""
    from mathutils import Vector

    actual=data["points"][row,col]
    polygon=int(data["polys"][row,col])
    mesh=data["mesh"]
    position=Vector(actual)
    candidates=[]
    for tri in mesh.loop_triangles:
        if tri.polygon_index!=polygon:
            continue
        coords=np.asarray([obj.matrix_world@mesh.vertices[i].co for i in tri.vertices],dtype=np.float64)
        matrix=(coords[1:]-coords[0]).T
        solution,_,rank,_=np.linalg.lstsq(matrix,np.asarray(position)-coords[0],rcond=None)
        weights=np.array([1.-sum(solution),*solution])
        if rank==2 and float(weights.min())>=-1e-4:
            candidates.append((tri.index,weights.tolist()))
    if len(candidates)!=1:
        return {"status":"unknown","polygon":polygon,"competing_native_triangles":[v[0] for v in candidates]}
    return {"status":"verified","polygon":polygon,"native_triangle":candidates[0][0],"barycentric":candidates[0][1]}


def confirm_views(data,obj,row,col,matrix):
    import bpy
    from mathutils import Vector

    point=Vector(data["points"][row,col])
    back,right=Vector(matrix[:3,2]),Vector(matrix[:3,0])
    observed={}
    for name,polarity in (("angle_minus",-1),("angle_plus",1)):
        angle=polarity*15.*pi/180.
        axis=(cos(angle)*back+sin(angle)*right).normalized()
        h,pos,n,poly,first,_=bpy.context.scene.ray_cast(data["dep"],point+axis*2.,-axis,distance=4.)
        same=bool(h and first.original==obj and poly==int(data["polys"][row,col]) and (pos-point).length<=.000002)
        observed[name]={"same_first_material_point":same,"first_polygon":int(poly) if h else None,
                        "first_object":first.original.name if h else None}
    return observed


def rank(spec,obj,settings,data,matrix):
    mesh=data["mesh"]
    mesh.calc_loop_triangles()
    step=max(1,int(round(SEED_SPACING_MM/data["pitch_mm"])))
    band=rings(data["pitch_mm"])
    ringmap={item[0]:item for item in band}
    candidates=[]
    cover=Counter()
    depth=data["depth"]
    components=data["components"]
    protected=data["mask"]!=""
    for row in range(0,depth.shape[0],step):
        guard(spec)
        for col in range(0,depth.shape[1],step):
            if protected[row,col]:
                cover["semantically_protected"]+=1
                continue
            if not np.isfinite(depth[row,col]):
                cover["unverified_center"]+=1
                continue
            values=[fit(depth,components,protected,row,col,ring) for ring in band]
            usable=[x for x in values if x["status"]=="estimated_from_current_only"]
            stable=[x for x in usable if x["center_inward_mm"]>=max(MIN_SIGNAL_MM,2*x["residual_mad_mm"])]
            if len(usable)<2:
                cover["unverified_multiscale_support"]+=1
                continue
            cover["multiprobe_measurable"]+=1
            if len(stable)>=2:
                score=min(5.,float(np.median([v["center_inward_mm"] for v in stable])))
                candidates.append((score,row,col,values))
    selected=[]
    excluded=[]
    positions=[]
    for score,row,col,fits in sorted(candidates,key=lambda c:(-c[0],c[1],c[2])):
        guard(spec)
        if any(np.hypot(rr-row,cc-col)*data["pitch_mm"]<7. for rr,cc in positions):
            continue
        locate=native_locator(data,obj,row,col)
        rechecked=confirm_views(data,obj,row,col,matrix)
        if locate["status"]!="verified" or not all(x["same_first_material_point"] for x in rechecked.values()):
            excluded.append({"at":[float(data["x"][col]),float(data["y"][row])],"native":locate,"angles":rechecked})
            continue
        positions.append((row,col))
        stable=[x for x in fits if x["status"]=="estimated_from_current_only"]
        estimates=[x["center_inward_mm"] for x in stable]
        minimum,maximum=min(estimates),max(estimates)
        consistent=maximum-minimum <= max(.25,.55*max(maximum,.1))
        selected.append({"rank":len(selected)+1,"front_full_xy":[float(data["x"][col]),float(data["y"][row])],
            "world_xyz":data["points"][row,col].tolist(),"source":locate,"oblique_same_surface":rechecked,"score_mm":score,
            "evidence":"same_skin_multiscale_concavity","current_surface_inward_estimate_range_mm":[minimum,maximum],
            "outer_ring_sensitive":not consistent,"ring_measurements":fits,"opposite":mirrored(data,row,col,settings,fits,ringmap),
            "authorized_ideal_target_established":False,"recommended_edit_authorized":False})
        if len(selected)>=MAX_CANDIDATES:
            break
    return selected,{**cover,"plausible_seed_count":len(candidates),"ranked_output_count":len(selected),
                     "excluded_on_source_or_angle":len(excluded)},excluded[:8]


def diagnose(spec):
    import bpy

    began=perf_counter_ns()
    case=spec["case"]
    settings=case["settings"]
    matrix,size,crop=validate(settings)
    scene=bpy.context.scene
    subject=scene.objects.get(case["object_name"])
    units=float(scene.unit_settings.scale_length)
    if subject is None or subject.type!="MESH" or not subject.visible_get() or subject.hide_render or units<=0.:
        raise ValueError("regional_face_registered_face_unavailable")
    data=sample_blender(spec,subject,settings,matrix,size,crop,units)
    sample_ns=perf_counter_ns()-began
    candidates,coverage,excluded=rank(spec,subject,settings,data,matrix)
    return {"status":"measured_current_face_candidates" if candidates else "no_supported_current_face_candidate",
            "read_only":True,"writes":0,"object":subject.name,"pose":[scene.frame_current,scene.frame_subframe],
            "calibration":{"source":settings["view_source"],"full_pixel_resolution":settings["resolution"],
                           "crop_xyxy":settings["crop"],"nominal_sampling_pitch_mm":data["pitch_mm"],"radii_mm":RADII_MM},
            "primary_family":"current_surface_geometry","subject_skin_only":True,"absolute_healthy_shape":"unknown_no_authorized_reference",
            "what_lighting_can_establish":"appearance_only_not_a_geometry_target","scope_policy":"protected_permanent_and_unverified_samples_never_recommended",
            "protected_anatomical_labels":[p["anatomy"] for p in settings["protected_rects"]],
            "current_sample_coverage":data["counts"],"ranking_coverage":coverage,"candidates":candidates,"angle_exclusion_examples":excluded,
            "cost":{"first_layer_sampling_ns":sample_ns,"ranking_with_oblique_recheck_ns":perf_counter_ns()-began-sample_ns,
                    "wall_ns":perf_counter_ns()-began,"write_calls":0,"renders_inside_tool":0}}
