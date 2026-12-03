"""Look through actual v7 near-knee contours and retain what the original surface proves."""

import argparse
import json
from time import perf_counter_ns

import numpy as np

from sock_freeze065 import ROOT, pin


def mask_inside(sample, loop):
    a=loop
    b=np.roll(a,-1,axis=0)
    x,y=sample
    crossings=(a[:,1]>y)!=(b[:,1]>y)
    left,right=a[crossings],b[crossings]
    x_cross=left[:,0]+(y-left[:,1])*(right[:,0]-left[:,0])/(right[:,1]-left[:,1])
    return bool(np.count_nonzero(x_cross>x)%2)


def intersections(points, triangles, target):
    x,z=target
    plane=points[triangles][:,:,[0,2]]
    candidates=np.flatnonzero(np.all(np.min(plane,axis=1)<=(x,z),axis=1)
                              &np.all(np.max(plane,axis=1)>=(x,z),axis=1))
    xyz=points[triangles[candidates]]
    u=(xyz[:,1]-xyz[:,0])[:,[0,2]]
    v=(xyz[:,2]-xyz[:,0])[:,[0,2]]
    q=(x,z)-xyz[:,0,[0,2]]
    determinant=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    safe=np.abs(determinant)>1e-17
    safe_index=np.flatnonzero(safe)
    u,v,q,d=u[safe],v[safe],q[safe],determinant[safe]
    a=(q[:,0]*v[:,1]-q[:,1]*v[:,0])/d
    b=(u[:,0]*q[:,1]-u[:,1]*q[:,0])/d
    keep=(a>=0.)&(b>=0.)&(a+b<=1.)
    y=xyz[safe_index[keep],0,1]*(1.-a[keep]-b[keep])+xyz[safe_index[keep],1,1]*a[keep]+xyz[safe_index[keep],2,1]*b[keep]
    order=np.lexsort((candidates[safe_index[keep]],y))
    return [(int(row),float(depth)) for row,depth in zip(candidates[safe_index[keep]][order],y[order],strict=True)]


def measure_outline(points, triangles, order, incident):
    boundary=points[order]
    screen=boundary[:,[0,2]]
    low,high=screen.min(axis=0),screen.max(axis=0)
    basis=np.column_stack((screen,np.ones(len(screen))))
    coefficients,*_=np.linalg.lstsq(basis,boundary[:,1],rcond=None)
    plane_error=np.max(np.abs(basis@coefficients-boundary[:,1]))
    samples=np.linspace(.10,.90,5)
    hits=[]
    for i in samples:
        for j in samples:
            location=low+(high-low)*(i,j)
            if not mask_inside(location,screen):
                continue
            actual=intersections(points,triangles,location)
            estimate=float(np.append(location,1.) @ coefficients)
            extreme=actual[0] if actual else (None,None)
            hits.append({"x_and_z_m":location.tolist(),"first_source_triangle":extreme[0],
                         "first_y_m":extreme[1],"first_is_incident_skin_face":extreme[0] in incident,
                         "loop_plane_y_m":estimate,"first_behind_approximate_contour_plane_mm":
                             None if extreme[1] is None else (extreme[1]-estimate)*1000,
                         "ordered_native_hit_count":len(actual)})
    return {"front_projected_mm":[(low*1000).tolist(),(high*1000).tolist()],"tested_points_inside_projection":len(hits),
            "contour_plane_max_y_fit_error_mm":float(plane_error*1000),"samples":hits}


def main():
    start=perf_counter_ns()
    package=ROOT/"DIAGNOSIS_NATIVE_001.json"
    planned=ROOT/"FROZEN_PUBLIC_001.json"
    archived=json.loads(package.read_bytes())
    scope=json.loads(planned.read_bytes())
    native=ROOT/"native_002/NATIVE.npz"
    assert pin(native)==archived["native_arrays"]
    captures=np.load(native,allow_pickle=False)
    triangles=captures["triangles"]
    _,map_exact,reverse=np.unique(captures["local"],axis=0,return_index=True,return_inverse=True)
    legs={leg["character_side"]:leg for leg in scope["bounds"]}
    evidence=[]
    for rank,group in enumerate(archived["diagnosis"]["geometric_boundary_candidates"],1):
        leg=legs[group["character_side"]]
        knee=np.asarray(leg["knee_joint_rest_world"])
        ankle=np.asarray(leg["ankle_joint_rest_world"])
        axis=knee-ankle
        y=(np.asarray(group["centroid_world"])-ankle)@axis/(axis@axis)
        if abs(y-1.)>.25:
            continue
        order=map_exact[group["exact_position_cluster_rows"]]
        incidents=set(group["native_incident_triangles"])
        row={"original_candidate_rank":rank,"side":group["character_side"],"closed":group["closed"],
             "native_incident_triangles":sorted(incidents),"native_materials":group["incident_material_slots"],
             "centroid_world_rest":group["centroid_world"],"rest_relative_ankle_knee_height":float(y),
             "first_pose_native_bbox_m":[captures["posed_world"][order].min(axis=0).tolist(),captures["posed_world"][order].max(axis=0).tolist()]}
        if group["closed"]:
            row.update(by_pose={str(frame):measure_outline(captures[key],triangles,order,incidents)
                                for frame,key in zip(scope["pose_frames"],("posed_world","flex_posed_world"),strict=True)})
        else:
            row["gap_plane_status"]="nonunique_branch_no_closed_projected_support"
        boundary=np.asarray(group["exact_position_cluster_rows"])
        clusters=[]
        for v in boundary:
            uv=[]
            for face in incidents:
                for q,corner in zip(triangles[face],captures["triangle_loops"][face],strict=True):
                    if reverse[q]==v:
                        uv.append(tuple(map(float,captures["uv_0"][corner])))
            clusters.append(len(set(uv)))
        row["distinct_uv_samples_per_incident_boundary_position"]=clusters
        evidence.append(row)
    with (ROOT/"ACTUAL_KNEE_CONTOUR_RAYS_001.json").open("x",encoding="utf8") as stream:
        json.dump({"status":"actual_v7_geometry_only_first_surface_rays","native_arrays":pin(native),"frozen_public":pin(planned),
                   "geometry_only_order":pin(package),"near_knee_threshold_from_native_skeleton":.25,
                   "estimated_contour_plane_not_repair_target":True,"no_healthy_reference_or_later_state_read":True,
                   "actual_rays":evidence,"wall_ns":perf_counter_ns()-start},stream,indent=2,allow_nan=False)


def visible_samples():
    """Use manually noted v7 picture pixels only for follow-up, never as discovery input."""
    capture=ROOT/"pictures_001/ACTUAL_PICTURES.json"
    image_data=json.loads(capture.read_bytes())
    view={row["name"]:row for row in image_data["images"]}
    native=ROOT/"native_002/NATIVE.npz"
    followup={1:((278.,316.),(278.,301.),(278.,334.)),50:((278.,291.),(278.,274.),(278.,310.))}
    records=[]
    with np.load(native,allow_pickle=False) as raw:
        for frame in (1,50):
            particles=raw["posed_world" if frame==1 else "flex_posed_world"]
            camera=view[f"frame_{frame}_front"]["camera"]
            scale=camera["scale"]/900.
            cam_x,_,cam_z=camera["position"]
            for role,pixel in zip(("visually_dark_notch","above","below"),followup[frame],strict=True):
                position=(cam_x+(pixel[0]-450.)*scale,cam_z-(pixel[1]-450.)*scale)
                hits=intersections(particles,raw["triangles"],position)
                records.append({"frame":frame,"pixel_role":role,"pixel_xy":pixel,"world_xz":position,
                                "native_front_ray_hit_count":len(hits),"native_front_three":hits[:3]})
    with (ROOT/"MANUALLY_LOCATED_PIXEL_RAYS_001.json").open("x",encoding="utf8") as stream:
        json.dump({"status":"manual_followup_on_original_render_not_discovery_input",
                   "actual_original_render_receipts":pin(capture),"native":pin(native),
                   "source_fully_unmodified":True,"samples":records},stream,indent=2,allow_nan=False)


if __name__=="__main__":
    command=argparse.ArgumentParser(description=__doc__)
    command.add_argument("--visible-followup",action="store_true")
    options=command.parse_args()
    visible_samples() if options.visible_followup else main()
