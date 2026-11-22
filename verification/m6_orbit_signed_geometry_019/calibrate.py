"""Calibrate with current-only visual landmarks and withhold ambiguous orbit points."""
from collections import Counter
import math
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from case_io import PRIVATE, ROLES, arr, artifact, check, fresh, np, read

SKIN=(0,4)
RADIAL_OFFSETS=np.asarray([[0.,0.],[1.,0.],[-1.,0.],[0.,1.],[0.,-1.],
                           [.5,.5],[.5,-.5],[-.5,.5],[-.5,-.5]])
DEPTH_TIE=2e-6
FACE_ANGLE_COS=math.cos(math.radians(80))


def unit(value):
    return value/np.linalg.norm(value)


def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


class Raycaster:
    def __init__(self, vertices, faces, affine, offset, forward, valid=None):
        self.vertices=vertices
        self.faces=faces
        self.affine=np.asarray(affine)
        self.offset=np.asarray(offset)
        self.axis=unit(np.asarray(forward))
        self.indices=np.arange(len(faces)) if valid is None else np.flatnonzero(valid)
        xy=self.project(vertices)[faces[self.indices]]
        self.a=xy[:,0]
        self.e=xy[:,1]-self.a
        self.f=xy[:,2]-self.a
        self.det=cross2(self.e,self.f)
        self.nonzero=np.abs(self.det)>1e-12

    def project(self, points):
        return points@self.affine.T+self.offset

    def hits(self, pixel):
        q=np.asarray(pixel)-self.a
        b=np.divide(cross2(q,self.f),self.det,out=np.full_like(self.det,-1),where=self.nonzero)
        c=np.divide(cross2(self.e,q),self.det,out=np.full_like(self.det,-1),where=self.nonzero)
        selected=np.flatnonzero((b>=-1e-9)&(c>=-1e-9)&(b+c<=1+1e-9))
        if not len(selected):
            return []
        bc=np.column_stack((1-b[selected]-c[selected],b[selected],c[selected]))
        ids=self.indices[selected]
        world=(self.vertices[self.faces[ids]]*bc[:,:,None]).sum(axis=1)
        depth=world@self.axis
        order=np.argsort(-depth,kind="stable")
        return [dict(face=int(ids[i]),barycentric=bc[i].tolist(),world=world[i].tolist(),
                     depth=float(depth[i])) for i in order]


def camera_rays(packet, before):
    return {row["role"]:Raycaster(packet["vertices_world"],packet["faces"],
        row["camera"]["world_to_image_affine_2_by_3"],row["camera"]["world_to_image_offset"],
        np.asarray(row["camera"]["camera_matrix_world"])[:3,2]) for row in before}


def views_check(point, rays, marks):
    result={}
    for role in ROLES:
        ray=rays[role]
        px=ray.project(point)
        hits=ray.hits(px)
        visible=bool(hits and hits[0]["depth"]-point@ray.axis<=DEPTH_TIE)
        distance=float(np.linalg.norm(px-np.asarray(marks[role][:2])))
        result[role]=dict(projection=px.tolist(),pixel_error=distance,pixel_radius=marks[role][2],
                          geometrically_frontmost=visible,front_source_face=hits[0]["face"] if hits else None)
    return result


def acceptable(projections):
    return all(row["geometrically_frontmost"] and row["pixel_error"]<=row["pixel_radius"]+1e-6
               for row in projections.values())


def observe(marks, rays, material, source):
    samples=[]
    for index,delta in enumerate(RADIAL_OFFSETS):
        uv=np.asarray(marks["front"][:2])+marks["front"][2]*delta
        hits=rays["front"].hits(uv)
        row=dict(index=index,front_ray_pixel=uv.tolist(),hit=None,accepted_as_visible_skin=False)
        if hits:
            hit=hits[0]
            hit["material_slot"]=int(material[hit["face"]])
            hit["face_source_vertices"]=source[hit["face"]].tolist()
            row["hit"]=hit
            row["views"]=views_check(np.asarray(hit["world"]),rays,marks)
            row["accepted_as_visible_skin"]=bool(hit["material_slot"] in SKIN and acceptable(row["views"]))
        samples.append(row)
    valid=[row for row in samples if row["accepted_as_visible_skin"]]
    winner=min(valid,key=lambda row:sum((v["pixel_error"]/v["pixel_radius"])**2 for v in row["views"].values())) if valid else None
    return dict(marks=marks,checked=samples,selected=winner,valid_samples=len(valid))


def bind_annotations(reg, rays, materials, faces):
    groups={}
    for name in ("control","holdout","core"):
        groups[name]=[dict(spec=row, left=observe(row["left"],rays,materials,faces),
                           right=observe(row["right"],rays,materials,faces)) for row in reg[name]]
    groups["midline"]=[dict(spec=row,point=observe(row["mark"],rays,materials,faces)) for row in reg["midline"]]
    return groups


def xyz(selected):
    return np.asarray(selected["hit"]["world"])


def plane_for(control, centers, original_axis):
    L,R=np.asarray([pair[0] for pair in control]),np.asarray([pair[1] for pair in control])
    mid=np.concatenate(((L+R)*.5,np.asarray(centers)),axis=0)
    origin=mid.mean(axis=0)
    dif=R-L
    shifted=mid-origin
    obj=4*shifted.T@shifted-dif.T@dif
    values,vectors=np.linalg.eigh(obj)
    n=vectors[:,0]
    if n@original_axis<0: n=-n
    front=unit(np.cross(n,[0,0,1.]))
    return dict(origin=origin.tolist(),normal=n.tolist(),front=front.tolist(),
                eigenvalues=values.tolist())


def mirror(points, plane):
    normal=np.asarray(plane["normal"])
    origin=np.asarray(plane["origin"])
    return points-2*np.expand_dims((points-origin)@normal,axis=-1)*normal


def matched(pair):
    return pair["left"]["selected"] is not None and pair["right"]["selected"] is not None


def comparisons(holdout, plane, rays):
    rows=[]
    for item in holdout:
        name=item["spec"]["name"]
        result=dict(name=name, near_eye=item["spec"]["near_eye"],resolved=matched(item))
        if matched(item):
            l,r=(xyz(item[side]["selected"]) for side in ("left","right"))
            projected=mirror(l,plane)
            result.update(world_error=float(np.linalg.norm(projected-r)),pixel_errors={
                role:float(np.linalg.norm(rays[role].project(projected)-item["spec"]["right"][role][:2]))
                for role in ROLES})
        rows.append(result)
    valid=[row for row in rows if row["resolved"]]
    return dict(rows=rows, registered_pairs=len(rows), common_resolved_pairs=len(valid),
        near_eye_resolved_pairs=sum(row["near_eye"] for row in valid),
        world_rms=float(np.sqrt(np.mean([row["world_error"]**2 for row in valid]))) if valid else None,
        pixels_rms={role:float(np.sqrt(np.mean([row["pixel_errors"][role]**2 for row in valid])))
            if valid else None for role in ROLES})


def estimate_variations(groups, prior):
    pairs=groups["control"]
    mid=groups["midline"]
    valid=[row for row in mid if row["point"]["selected"]]
    if not all(matched(row) for row in pairs) or not valid or len(pairs)<2:
        return None,[]
    ordered=[item for pair in pairs for item in (pair["left"],pair["right"])]+[row["point"] for row in valid]
    baseline=[xyz(item["selected"]) for item in ordered]

    def fit(points):
        paired=list(zip(points[:len(pairs)*2:2],points[1:len(pairs)*2:2],strict=True))
        return plane_for(paired,points[len(pairs)*2:],np.asarray(prior["normal"]))

    perturbations=[]
    for i,item in enumerate(ordered):
        for row in item["checked"]:
            if row["accepted_as_visible_skin"] and row is not item["selected"]:
                points=baseline.copy()
                points[i]=xyz(row)
                perturbations.append(dict(perturbed_mark=i,sample=row["index"],plane=fit(points)))
    return fit(baseline),perturbations


def depth_diagnostic(packet, material, rays, core, label, plane, variations):
    """Current skin ray test for uncertain neighborhoods. It cannot make a visual match valid."""
    V,F=packet["vertices_world"],packet["faces"]
    normal=np.asarray(plane["normal"])
    front=np.asarray(plane["front"])
    up=np.cross(front,normal)
    center=np.asarray(plane["origin"])
    vfaces=V[F]
    cross=np.cross(vfaces[:,1]-vfaces[:,0],vfaces[:,2]-vfaces[:,0])
    norm=np.linalg.norm(cross,axis=1)
    skin=np.isin(material,SKIN)&np.isin(F,packet["skin_source_ids"]).all(axis=1)
    signed_faces=((V-center)@normal)[F]
    healthy=skin&(signed_faces<-.003).all(axis=1)&(np.abs(cross@front)>=FACE_ANGLE_COS*norm)&(norm>0)
    ray=Raycaster(V,F,[normal,up],[0.,0.],front,valid=healthy)
    depths=[]
    reasons=Counter()
    for rec in core["right"]["checked"]:
        if not rec["accepted_as_visible_skin"]:
            reasons["target_view_or_surface_unresolved"]+=1
            continue
        target=xyz(rec)
        reflected=mirror(target,plane)
        hits=ray.hits(ray.project(reflected))
        status="no_healthy_intersection"
        if hits:
            hit=hits[0]
            ref=np.asarray(hit["world"])
            projected=views_check(ref,rays,core["spec"]["left"])
            supported=acceptable(projected)
            depths.append(dict(sample=rec["index"],target=rec["hit"],healthy_face=hit["face"],
                healthy_face_source_vertices=packet["source_ids"][F[hit["face"]]].tolist(),
                healthy_barycentric=hit["barycentric"],healthy_layers=len(hits),
                healthy_depth_spread=float(hit["depth"]-hits[-1]["depth"]),
                secondary_projection=projected,healthy_within_both_mark_disks=supported,
                ray_reference_on_requested_skin_layer=supported and hit["depth"]-hits[-1]["depth"]<=DEPTH_TIE,
                offset=float((mirror(ref,plane)-target)@front),
                editable_barycentric_support=float(np.dot(rec["hit"]["barycentric"],
                    np.isin(F[rec["hit"]["face"]],packet["I_ids"])))))
            status="within_two_view_neighborhood" if supported else "reference_behind_surface_or_outside_mark"
        reasons[status]+=1
    all_values=[row["offset"] for row in depths]
    supported=[row["offset"] for row in depths if row["ray_reference_on_requested_skin_layer"]
               and row["editable_barycentric_support"]>0]
    return dict(name=core["spec"]["name"],plane=label,camera_and_layer_reasons=dict(reasons),steps=depths,
        signed_descriptive_range=[min(all_values),max(all_values)] if all_values else None,
        unambiguous_geometric_samples=len(supported),supported_signed_range=[min(supported),max(supported)] if supported else None,
        visual_observation_identity=core["spec"]["identity"],
        witness_class="ambiguous",accepted_independent_core_witness=False)


def calibrate(binding, registration):
    begin, cpu=time.perf_counter(),time.process_time()
    contained=read(binding)
    packet=arr(check(contained["packet"]))
    img=contained["before"]
    for row in img: check(row["image"])
    reg=read(registration)
    mats=packet["polygon_materials"][packet["triangle_polygon_ids"]]
    rays=camera_rays(packet,img)
    groups=bind_annotations(reg["implementation"],rays,mats,packet["source_ids"][packet["faces"]])
    prior=dict(origin=packet["mirror_plane_origin"].tolist(),normal=packet["mirror_plane_normal"].tolist(),
               front=packet["front_direction"].tolist())
    alternate,variations=estimate_variations(groups,prior)
    phases=[("registered_018",prior)]
    if alternate is not None: phases.append(("stable_landmarks",alternate))
    frames={}
    for label,plane in phases:
        held=comparisons(groups["holdout"],plane,rays)
        diag=[depth_diagnostic(packet,mats,rays,row,label,plane,[]) for row in groups["core"]]
        frames[label]=dict(plane=plane,reserved_landmarks=held,core_diagnostic=diag)
    for diag in frames.get("stable_landmarks",{}).get("core_diagnostic",[]):
        row=next(row for row in groups["core"] if row["spec"]["name"]==diag["name"])
        tested=[depth_diagnostic(packet,mats,rays,row,"stable_control_perturbation",item["plane"],[])
                for item in variations]
        known=[bound for d in tested if (bound:=d["supported_signed_range"]) is not None]
        diag["plane_stress_test"]=dict(variants=len(tested),variants_with_unambiguous_geometric_depth=len(known),
            signed_envelope_over_valid_variants=[min(z[0] for z in known),max(z[1] for z in known)] if known else None,
            scope="Finite pre-registered one-control-at-a-time variations. No continuous guarantee.")
    core_count=0
    for item in groups["core"]:
        if item["spec"]["identity"]!="certain":
            continue
        if item["spec"]["name"] not in reg["independently_confirmed_core"]:
            continue
        core_count+=1
    if core_count>=2:
        raise ValueError("evaluate_geometric_sign_and_core_uncertainty_before_accepting_witnesses")
    outcome=dict(cycle_id=contained["cycle_id"],status="stopped_at_correspondence_gate",
        candidate_generated=False,real_signed_solver_runs=0,same_side_halo_trials=0,Blender_launches=0,
        accepted_core_witnesses=core_count,required_core_witnesses=2,frame_selected=None,
        frames=frames,registered_control_variants=variations,annotation_resolutions=groups,
        failure_reasons=["two_independently_identifiable_core_same_layer_pairs_not_established"],
        photo_scope="Opaque geometric frontmost check. The texture alpha/shadow stack is not a correspondence label.",
        binding=artifact(binding),frozen_registration=artifact(registration),
        wall_s=time.perf_counter()-begin,cpu_s=time.process_time()-cpu)
    return outcome
