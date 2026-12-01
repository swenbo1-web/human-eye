"""Estimate the limits of the existing measured brush using archived, authorized 023 observations."""
from pathlib import Path
import argparse
import json
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from review import checked, hash_file, read

OLD = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023")
HASH = "807a716dd472d8b5c5425c6275cae97605ee0b40069bc7e1769077a0800100a3"


def relax(start, edges, cost):
    """Repeated edge relaxation; independent of the product's heap implementation."""
    d=start.copy()
    for _ in range(len(d)):
        previous=d.copy()
        np.minimum.at(d,edges[:,0],previous[edges[:,1]]+cost)
        np.minimum.at(d,edges[:,1],previous[edges[:,0]]+cost)
        if np.array_equal(previous,d):
            return d
    raise ValueError("edge distances failed to settle")


def one_case(family, state, paths):
    def archived(name):
        return checked(paths[name])
    root=f"measurement_assets_002/{family}"
    registration=read(archived(f"{root}/{state}/REGISTRATION.json"))
    observation=read(archived(f"runtime/measure_003/{family}_{state}_samepose/MEASURE.json"))
    surface=read(archived(f"{root}/APPROVED_SURFACE.json"))
    assert observation["reference"]["reference_sha256"]==paths[f"{root}/APPROVED_SURFACE.json"]["sha256"]
    with np.load(archived(f"{root}/{state}/reopen/NATIVE.npz"),allow_pickle=False) as a:
        world=a["world"]
        faces=a["triangles"]
        original_local=a["local"]
        matrix=a["matrix"]
    ref=np.asarray(surface["positions_world"])
    scale=registration["units_m"]*1000
    outward=np.asarray(registration["view_direction_outward"],dtype=float)
    outward/=np.linalg.norm(outward)
    axial=(ref-world) @ outward * scale
    corners=faces[registration["source_triangle"]]
    bary=np.asarray(registration["barycentric"])
    assert abs(axial[corners]@bary-observation["target_depth_mm"])<1e-8
    current_anchor=bary @ world[corners]
    eligible=np.zeros(len(world),bool)
    eligible[registration["transition_vertices"]]=True
    fixed=np.zeros(len(world),bool)
    for ids in registration["hard_regions"].values():
        fixed[ids]=True
    assert not np.any(eligible & fixed)
    edges=np.unique(np.sort(faces[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    length=np.linalg.norm(world[edges[:,0]]-world[edges[:,1]],axis=1)*scale
    boundary=np.unique(edges[eligible[edges[:,0]]!=eligible[edges[:,1]]])
    local=eligible[edges].all(axis=1)
    distance=np.full(len(world),np.inf)
    distance[corners]=np.linalg.norm(world[corners]-current_anchor,axis=1)*scale
    distance=relax(distance,edges[local],length[local])
    radius=registration["max_radius_m"]*1000
    support=eligible & (distance<radius)
    support[boundary]=False
    known=np.zeros(len(world),bool)
    requested=np.zeros(len(world),bool)
    read_region=np.zeros(len(world),bool)
    for row in observation["points"]:
        i=row["vertex"]
        read_region[i]=True
        requested[i]=row["zone"]=="permitted_write_region"
        known[i]=row["classification"]!="unmatched"
        if known[i]:
            assert abs(axial[i]-row["signed_target_mm"])<1e-8
    tol=observation["classification_threshold_mm"]
    assert abs(tol-.105)<1e-10
    graded=requested & known
    area=np.zeros(len(world))
    sampled_faces=faces[read_region[faces].all(axis=1)]
    tri=ref[sampled_faces]*scale
    face_area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)*.5
    np.add.at(area,sampled_faces.ravel(),np.repeat(face_area/3,3))
    actionable=(axial>tol) & support & graded
    targets_before=graded & (axial>tol)
    # Local endpoints are included even for edges connecting to zero-displacement exterior vertices.
    within=actionable[edges].any(axis=1)
    edge_list=edges[within]
    edge_bounds=.55*length[within]
    metric={}
    for name,cap_mm in (("light",.08*radius),("moderate",.12*radius),("no_peak_ceiling_diagnostic",np.inf)):
        # Any legal one-sided field respecting these ceilings and edge limits is <= this envelope.
        # This best-case calculation permits the exact referenced depth with no float rounding reserve.
        ceiling=np.zeros(len(world))
        ceiling[actionable]=np.minimum(axial[actionable],cap_mm)
        envelope=relax(ceiling,edge_list,edge_bounds)
        assert np.all(envelope<=ceiling) and float(np.max(np.abs(envelope[edges[:,0]]-envelope[edges[:,1]])-.55*length))<1e-9
        remain=axial-envelope
        metric[name]={"peak_limit_mm":float(cap_mm) if np.isfinite(cap_mm) else None,
                      "optimistic_best_anchor_residual_mm":float(bary@remain[corners]),
                      "optimistic_best_known_nominal_rms_mm":float(np.sqrt(np.mean(remain[graded]**2))),
                      "necessarily_still_over_even_with_3um_slack":int(np.sum(graded & (remain>tol+.003))),
                      "necessarily_still_over_inside_actual_support":int(np.sum(graded & support & (remain>tol+.003)))}
    # This separate counterfactual asks whether an explicit, source-registered region could
    # reach skin the single footprint misses. Keep the original transition boundary pinned.
    regional=graded & eligible & ~fixed
    regional[boundary]=False
    connected=np.full(len(world),np.inf)
    connected[corners[regional[corners]]]=0
    permitted_edges=edges[regional[edges].all(axis=1)]
    regional &= np.isfinite(relax(connected,permitted_edges,np.ones(len(permitted_edges))))
    extra=regional & ~support & targets_before
    compare={}
    for name,cap_mm in (("light",.08*radius),("moderate",.12*radius)):
        fields=[]
        for writable in (support & graded,regional):
            ceiling=np.zeros(len(world))
            can_lift=writable & (axial>tol)
            ceiling[can_lift]=np.minimum(axial[can_lift]-.005,cap_mm-.002)
            used=can_lift[edges].any(axis=1)
            fields.append(relax(ceiling,edges[used],np.maximum(0,.55*length[used]-.004)))
        old,new=fields
        # Pin every vertex within the old positive footprint to its accepted displacement.
        # Old extended by zero is feasible on the larger domain. Using old as a ceiling
        # there leaves it both a lower and an upper bound at those vertices.
        extra_ceiling=np.where(regional & (axial>tol),np.minimum(axial-.005,cap_mm-.002),0.)
        extra_ceiling[support]=old[support]
        incident=(extra_ceiling>0)[edges].any(axis=1)
        extension=relax(extra_ceiling,edges[incident],np.maximum(0,.55*length[incident]-.004))
        assert np.array_equal(extension[support],old[support]) and np.all(extension>=old-1e-12)
        # A broad brush with the same peak limit can have a larger total. Also compute one
        # explicit same-total allocation. This is a numerical control, not an optimized bound.
        matched=new*min(1.,old.sum()/new.sum()) if new.sum()>0 else new
        def metrics(field):
            remaining=axial-field
            return {"total_mm":float(field.sum()),"peak_mm":float(field.max()),
                    "rms_mm":float(np.sqrt(np.mean(remaining[graded]**2))),
                    "above_tolerance":int(np.sum(graded & (remaining>tol))),
                    "core_remaining_mm":float(bary @ remaining[corners]),
                    "moved_extra_geodesic_points":int(np.sum(extra & (field>.003)))}
        compare[name]={"single_native_footprint":metrics(old),"regional_max_field":metrics(new),
                       "regional_uniformly_scaled_to_old_dose":metrics(matched),
                       "regional_with_original_footprint_pinned":metrics(extension),
                       "uncertainty_robust_newly_within":int(np.sum(graded & (axial-old>tol+.003) & (axial-extension<=tol-.003))),
                       "newly_within_area_mm2":float(area[graded & (axial-old>tol+.003) & (axial-extension<=tol-.003)].sum())}
        if family=="face" and state=="s61":
            history=Path("D:/HumanEye/runs")
            primary=(history/"M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/measured_face_engineering_002/face_measured/independent_native_scoring/NATIVE.npz"
                     if name=="light" else history/"M6-PLUGIN-REFINE-VISIBLE-CHANGE-025/face_engineering_001/independent_native_scoring/NATIVE.npz")
            with np.load(primary,allow_pickle=False) as saved:
                delta=np.linalg.solve(matrix[:3,:3], (old[:,None]*outward/scale).T).T
                predicted=(original_local.astype(float)+delta).astype(np.float32)
                np.testing.assert_array_equal(predicted,saved["local"])
            compare[name]["ordinary_saved_old_profile"]={"native_file":str(primary),"sha256":hash_file(primary),
                                                        "all_coordinates_match":True}
    return {"native_anchor_mm":float(bary @ axial[corners]),"read_known":int(known.sum()),
            "nominal_permitted_known":int(graded.sum()),"nominal_permitted_unknown":int(np.sum(requested & ~known)),
            "nominal_permitted_above_tolerance":int(targets_before.sum()),"actual_support_vertices":int(support.sum()),
            "above_tolerance_in_nominal_region_but_outside_brush":int(np.sum(targets_before & ~support)),
            "outside_brush_also_clear_of_original_boundary_and_hard_protection":int(extra.sum()),
            "hypothetical_explicit_regional_footprint":compare,
            "outside_anchor_scope":"The read-only registered neighborhood can also contain permanently protected and unconfirmed surfaces.",
            "bounds":metric}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    index=OLD/"RAW_INVENTORY.json"
    assert hash_file(index)==HASH
    files={Path(item["path"]).relative_to(OLD).as_posix():item for item in read(index)["files"]}
    result={"archive":HASH,"hypothesis":"One scalar outward displacement on the fixed current surface graph. Ordinary published row identity, support, eligibility and protections fixed. Optimistic pointwise limits relax native rounding, other motion budgets, appearance and contacts. No Blender preview or new scientific model run.",
            "sources":{f"{fam}_{state}":one_case(fam,state,files) for fam,state in
                       (("face","s61"),("richie","s21"),("richie","s37"),("richie","s40"))}}
    text=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n"
    if args.out:
        args.out.write_bytes(text.encode("utf8"))
    else:
        print(text,end="")
