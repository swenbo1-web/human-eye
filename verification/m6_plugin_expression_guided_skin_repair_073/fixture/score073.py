"""Compare frozen proposals and separately reopened drafts to withheld Smile truth."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

from fixture073 import ROOT,HERE,need,put,read,pin,owned


def area(points,triangles):
    p=points[triangles]
    return np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)/2.


def normals(points,triangles):
    p=points[triangles]
    normal=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    scale=np.linalg.norm(normal,axis=1)
    return normal/np.maximum(scale[:,None],1e-18)


def angles(u,v):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(u,v),axis=1),np.einsum("ij,ij->i",u,v)))


def clipped_area_above(vertices, values, level):
    """Area over a signed scalar threshold in a native straight triangle."""
    inside=values>=level
    if inside.all():
        return area(vertices,np.array([[0,1,2]]))[0]
    if not inside.any():
        return 0.
    polygon=[]
    for loc in range(3):
        nxt=(loc+1)%3
        if inside[loc]:
            polygon.append(vertices[loc])
        if inside[loc]!=inside[nxt]:
            t=(level-values[loc])/(values[nxt]-values[loc])
            polygon.append(vertices[loc]+t*(vertices[nxt]-vertices[loc]))
    arr=np.stack(polygon)-polygon[0]
    return np.linalg.norm(np.cross(arr[1:-1],arr[2:]),axis=1).sum()/2.


def pair_edges(faces,subset):
    pairs={}
    for idx,face in enumerate(faces):
        for v,other in zip(face,np.roll(face,-1),strict=True):
            pair=tuple(sorted((int(v),int(other))))
            if subset[pair[0]] or subset[pair[1]]:
                pairs.setdefault(pair,[]).append(idx)
    return [(pair,*indices) for pair,indices in pairs.items() if len(indices)==2]


def score(approved,truth,starting,opened, *, proof=None):
    permit=read(read(approved)["scope"]["path"])
    frozen=read(ROOT/"DESIGN_fixture_001.json")["frozen_acceptance"]
    tol=frozen["paired_nominal_area_threshold_mm"]
    eps=frozen["repeat_mm"]
    with np.load(truth,allow_pickle=False) as gold,np.load(starting,allow_pickle=False) as current:
        reference=gold["healthy_world"]*1000.
        before=current["world_mm"]
        faces=gold["faces"]
        protected,licensed,unmarked = (gold[k] for k in ("hard_protected","permitted","unmarked"))
        axis=gold["axis"][:,2]
        true=gold["nominal_inward_mm"]>0
        loc=gold["center_world_m"]*1000.
    with np.load(opened,allow_pickle=False) as stage:
        actual=stage["world_mm"]
        need(np.array_equal(stage["faces"],faces),"Candidate authored a different native topology")
    delta=actual-before
    change=np.linalg.norm(delta,axis=1)
    signed_initial=(before-reference)@axis
    signed=(actual-reference)@axis
    edited=licensed[faces].any(axis=1)
    true_area=true[faces].any(axis=1)
    selected=true_area&unmarked[faces].all(axis=1)
    if not selected.any():
        raise ValueError("No actual unmarked damage denominator")
    triangles=faces[selected]
    weights=area(reference,triangles)
    angle_norm=normals(reference,faces)
    pre_norm=normals(before,faces)
    post_norm=normals(actual,faces)
    clean=licensed&~true
    rim=licensed&(np.linalg.norm(((before-np.array(permit["anchor_mm"]))@np.array(permit["frame"]))[:,:2],axis=1)>.75*permit["aperture_mm"])
    pairs=pair_edges(faces,licensed)
    edge= np.array([values[1:] for values in pairs],dtype=np.int32)
    normal_target=angles(angle_norm[edge[:,0]],angle_norm[edge[:,1]])
    normal_initial=angles(pre_norm[edge[:,0]],pre_norm[edge[:,1]])
    normal_actual=angles(post_norm[edge[:,0]],post_norm[edge[:,1]])
    new_steps=(normal_actual-normal_initial>frozen["new_edge_fold_alert_deg"])&(normal_actual-normal_target>frozen["new_edge_fold_alert_deg"])
    central=np.argsort(np.linalg.norm(reference-loc,axis=1),kind="stable")[:4]

    def region_depth(values):
        within=values[triangles]
        integral=((within.sum(axis=1)**2)+(within**2).sum(axis=1))/12.
        excess=sum(clipped_area_above(reference[row],-values[row],tol)+
                   clipped_area_above(reference[row],values[row],tol) for row in triangles)
        return {"rms_mm":float(np.sqrt(np.average(integral,weights=weights))),"outside_.15_mm2":float(excess)}

    damage_center={"nearby_native_vertices":central.tolist(),
                    "prior_mean_signed_mm":float(signed_initial[central].mean()),
                    "after_mean_signed_mm":float(signed[central].mean())}
    inward_response=region_depth(signed_initial)
    outward_response=region_depth(signed)
    non_outward=np.linalg.norm(delta-(delta@axis)[:,None]*axis,axis=1)
    exact_protected=int(np.count_nonzero(change[protected|~licensed]))
    if proof:
        with np.load(read(proof)["controls"]["reversibility"]["path"],allow_pickle=False) as restored:
            undo=np.array_equal(restored["disabled"],before) and np.array_equal(restored["restored"],actual)
    else:
        undo=None
    peak_idx=int(np.argmax(signed))
    score = {"closed_shape_key_exact_off_on":undo,"native_topology_exact":True,
            "center":damage_center,"true_native_vertices":int(true.sum()),"true_native_faces":int(true_area.sum()),
            "truth_whole_area_mm2":float(area(reference,faces[true_area]).sum()),
            "unmarked_true_faces":int(selected.sum()),"unmarked_true_area_mm2":float(weights.sum()),
            "before_unmarked_depth":inward_response,"after_unmarked_depth":outward_response,
            "paired_rms_gain_mm":inward_response["rms_mm"]-outward_response["rms_mm"],
            "normal_unmarked_mean_deg_before":float(np.average(angles(angle_norm[selected],pre_norm[selected]),weights=weights)),
            "normal_unmarked_mean_deg_after":float(np.average(angles(angle_norm[selected],post_norm[selected]),weights=weights)),
            "healthy_licensed_points":int(clean.sum()),"healthy_licensed_shifted_over_003":int((change[clean]>eps).sum()),
            "healthy_licensed_peak_mm":float(change[clean].max(initial=0.)),
            "protected_and_outside_nonzero":exact_protected,"wrong_direction_points":int((delta@axis<-eps).sum()),
            "off_axis_max_mm":float(non_outward.max(initial=0.)),
            "rim_peak_move_mm":float(change[rim].max(initial=0.)),"edge_pairs_tested":len(pairs),
            "new_edge_over_both_gates":int(new_steps.sum()),"new_edge_pairs":[list(pairs[idx][0]) for idx in np.flatnonzero(new_steps)],
            "edge_fold_deviation_p90_before_deg":float(np.quantile(abs(normal_target-normal_initial),.90)),
            "edge_fold_deviation_p90_after_deg":float(np.quantile(abs(normal_target-normal_actual),.90)),
            "surface_inverted_triangles":int((np.einsum("ij,ij->i",pre_norm[edited],post_norm[edited])<=0).sum()),
            "actual_moved_points_over_003":int((change>eps).sum()),"actual_peak_move_mm":float(change.max()),
            "actual_total_move_mm":float(change.sum()),"overshoot_max_mm":float(max(0,signed[peak_idx])),
            "overshoot_max_vertex":peak_idx,"overshoot_points_over_gate":int(((signed>frozen["outward_overrun_limit_mm"])&
                                                        (signed_initial<=frozen["outward_overrun_limit_mm"])).sum()),
            "source_provenance":{"reading":pin(opened),"truth":pin(truth),"before":pin(starting),"approved":pin(approved)}}
    tests = {"unmarked_signed_rms_gain":score["paired_rms_gain_mm"]>=frozen["unmarked_depth_min_gain_mm"],
             "unmarked_over_tolerance_area_improves":outward_response["outside_.15_mm2"]<inward_response["outside_.15_mm2"],
             "healthy_licensed_maximum":score["healthy_licensed_peak_mm"]<=frozen["in_scope_healthy_peak_mm"],
             "protected_and_outside_bitwise":score["protected_and_outside_nonzero"]==0,
             "original_authorization_direction":not score["wrong_direction_points"] and score["off_axis_max_mm"]<=eps,
             "no_new_overrun":score["overshoot_points_over_gate"]==0,
             "no_new_fold_or_inverted_face":not (score["new_edge_over_both_gates"] or score["surface_inverted_triangles"]),
             "dose_within_frozen_bounds":score["actual_total_move_mm"]<=permit["amount_mm"]+frozen["dosage_match_tolerance_mm"] and
                                        score["actual_peak_move_mm"]<=permit["peak_mm"]+eps}
    return {**score,"frozen_coordinate_gates":tests,"geometry_score_can_keep":all(tests.values())}


def compare_images(before,changed,healthy,out, crop=None):
    photos={}
    for role in ("front","target_angle"):
        raw={name:Image.open(path[role]["png"]["path"]).convert("RGB") for name,path in
             (("before",before),("after",changed),("healthy",healthy))}
        qty={name:np.asarray(img if crop is None else img.crop(crop),dtype=np.int16) for name,img in raw.items()}
        step=np.max(abs(qty["after"]-qty["before"]),axis=2)
        e0=np.max(abs(qty["before"]-qty["healthy"]),axis=2)
        e1=np.max(abs(qty["after"]-qty["healthy"]),axis=2)
        board=Image.new("RGB",(2*step.shape[1]+6,step.shape[0]))
        board.paste(Image.fromarray(qty["before"].astype(np.uint8)),(0,0))
        board.paste(Image.fromarray(qty["after"].astype(np.uint8)),(step.shape[1]+6,0))
        path=out/(role+"_before_trial.png"); board.save(path)
        photos[role]={"bounds":crop,"compared_pixels":int(step.size),"changed_over_2dn":int((step>2).sum()),
                      "closer_to_healthy_over_2dn":int((e0-e1>2).sum()),"worse_over_2dn":int((e1-e0>2).sum()),
                      "comparison_image":pin(path),"raw_after":changed[role]["png"],"raw_before":before[role]["png"]}
    return photos


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("candidate",type=Path)
    cli.add_argument("--layer")
    cli.add_argument("--arrays",action="store_true",help="Score immutable numeric proposal without opening Blender")
    cli.add_argument("--scalar-field",help="In array mode, the authorized-direction field to integrate from the true baseline")
    args=cli.parse_args()
    start=perf_counter_ns()
    fixture=ROOT/"fixture_001"
    base=ROOT/"current_native_001/NATIVE.npz"
    current=fixture/"public/CURRENT.json"
    truth=fixture/"private_score/SCORE_ONLY.npz"
    frozen_proposal=pin(args.candidate)
    out=ROOT/"scoring"/args.name
    out.mkdir(parents=True,exist_ok=False)
    put(out/"FROZEN_BEFORE_SCORE.json",{"proposal":frozen_proposal,"scope":read(current)["scope"],"layer":args.layer})
    if args.arrays:
        receipt=None
        candidate=args.candidate
        if args.scalar_field:
            with np.load(candidate,allow_pickle=False) as field,np.load(base,allow_pickle=False) as current_state:
                permit=read(read(current)["scope"]["path"])
                direction=np.asarray(permit["authorization"]["direction_world"])
                offsets=np.asarray(field[args.scalar_field],dtype=float)
                if (not np.array_equal(current_state["faces"],field["native_faces"])
                        or offsets.shape!=(len(current_state["world_mm"]),) or not np.isfinite(offsets).all()):
                    raise ValueError("The frozen local vector is not bound to the independent current mesh")
                candidate=out/"INTEGRATED_FIELD.npz"
                np.savez_compressed(candidate,world_mm=current_state["world_mm"]+offsets[:,None]*direction,
                                    faces=current_state["faces"])
    else:
        receipt,lifecycle=owned(out/"cold",args.candidate,HERE/"readback073.py",
                               {"approved":pin(current),"verify_layer":args.layer,"check_photos":True})
        candidate=Path(read(receipt["path"])["native"]["path"])
    measurements=score(current,truth,base,candidate,proof=receipt["path"] if receipt and args.layer else None)
    if receipt:
        fixture_report=read(fixture/"RESULT.json")
        results=read(receipt["path"])
        measurements["photos"]=compare_images(fixture_report["current_render"],results["controls"]["current_photos"],
                        fixture_report["private_healthy_render"],out)
        measurements["cold_read"]=receipt
        measurements["cold_read_lifecycle"]=lifecycle
    measurements["score_total_wall_ns"]=perf_counter_ns()-start
    print(put(out/"SCORED.json",measurements))
