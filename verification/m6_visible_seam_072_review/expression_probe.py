"""Withhold the neutral face and estimate a known geometric dent from nine other expressions."""
from hashlib import file_digest
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np


OUT = Path(__file__).resolve().parent
SOURCE = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face/SOURCE.json")
CASE = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001")
TOL = .15  # Original Face area scoring threshold, in mm.


def expressions(faces,scope):
    archive = json.loads(SOURCE.read_bytes())["archive"]
    with Path(archive["path"]).open("rb") as stream:
        assert file_digest(stream,"sha256").hexdigest() == archive["sha256"]
    with ZipFile(archive["path"]) as z:
        # Only numbered expression members can enter the fit.
        names = sorted(n for n in z.namelist() if n.startswith("face-poses/face-0") and n.endswith(".obj"))
        assert len(names) == 9
        poses,identity = [],[]
        region=scope[faces].any(axis=1)
        for name in names:
            with z.open(name) as f:
                points,triangles = [],[]
                for line in f:
                    if line.startswith(b"v "):
                        points.append([float(x) for x in line.split()[1:4]])
                    elif line.startswith(b"f "):
                        triangles.append([int(x.split(b"/")[0])-1 for x in line.split()[1:]])
            triangles=np.asarray(triangles)
            assert triangles.shape == faces.shape and len(points)==29299
            assert np.array_equal(scope[triangles].any(axis=1),region)
            assert np.array_equal(triangles[region],faces[region])
            identity.append(int(np.all(triangles==faces,axis=1).sum()))
            poses.append(np.asarray(points)*10.)  # Archived source cm, working unit mm.
    return names,np.array(poses),identity,int(region.sum())


def align_to_ring(pose,current,ring):
    p,q=pose[ring].mean(axis=0),current[ring].mean(axis=0)
    u,_,vh=np.linalg.svd((pose[ring]-p).T@(current[ring]-q))
    rotation=u@np.diag([1.,1.,np.sign(np.linalg.det(u@vh))])@vh
    return (pose-p)@rotation+q


def fit(poses,current,scope,ring,axis):
    z=np.stack([align_to_ring(pose,current,ring)@axis for pose in poses])
    center=z.mean(axis=0)
    # Each mode is measured in standard deviations of this subject's other expressions.
    _,s,vt=np.linalg.svd((z[:,scope]-center[scope])/np.sqrt(len(z)-1),full_matrices=False)
    basis=vt[:2].T*s[:2]
    used=ring[scope]
    design=basis[used]
    residual=current[ring]@axis-center[ring]
    coeff=np.linalg.solve(design.T@design+len(residual)*TOL**2*np.eye(2),design.T@residual)
    coeff=np.clip(coeff,-2.,2.)
    predicted=center[scope]+basis@coeff
    return z[:,scope],predicted,coeff


def estimate(data):
    current=data["world"]*1000.
    axis=data["frame_axis"][:,2]
    ring,ap=data["ring"],data["aperture"]
    assert not (ring&ap).any()
    scope=ring|ap
    names,poses,identical,local_faces=expressions(data["faces"],scope)
    z0=current[scope]@axis
    sectors=(data["xy"][:,0]>=0).astype(int)+2*(data["xy"][:,1]>=0)
    cv=np.full((len(names)+1,ring.sum()),np.nan)
    for sector in range(4):
        held=ring&(sectors==sector)
        z,pred,_=fit(poses,current,scope,ring&~held,axis)
        cv[:,sectors[ring]==sector]=np.vstack((z,pred))[...,held[scope]]-(current[held]@axis)
    errors=np.quantile(np.abs(cv),.9,axis=1)
    best=int(np.argmin(errors[:-1]))
    z,pred,coeff=fit(poses,current,scope,ring,axis)
    # Conservative illustrative proposal allows only outward changes. The whole retained
    # pose range and the ring prediction error must clear the present depth to act.
    low=z.min(axis=0)-errors[best]
    moves={"unchanged":np.zeros_like(pred),"single_closest_ring":z[best]-z0,
           "two_expression_modes":pred-z0,"conservative_half_outward":.5*np.maximum(low-z0,0)}
    displacements={}
    for name,move in moves.items():
        result=np.zeros(len(current))
        result[ap]=move[ap[scope]]
        displacements[name]=result
    anchor=data["faces"][int(data["nominated_triangle"])]
    subset=np.flatnonzero(scope)
    rows=np.searchsorted(subset,anchor)
    assert np.array_equal(subset[rows],anchor)
    center_shifts=(z[:,rows]-z0[rows])@data["nominated_weights"]
    metadata={"donors":[Path(n).stem for n in names],"local_incident_face_rows_and_corners_identical_in_every_pose":local_faces,
              "mesh_face_count":len(data["faces"]),"identical_whole_mesh_face_rows_by_pose":identical,
              "first_check":"Whole-mesh equality failed before any fit. A separate check confirmed all incident faces have the same corners in the same order throughout the actual local domain.",
              "ring_points":int(ring.sum()),"aperture_points":int(ap.sum()),"ring_sector_counts":np.bincount(sectors[ring],minlength=4).tolist(),
              "ring_cv_p90_mm_per_expression":errors[:-1].tolist(),"two_mode_ring_cv_p90_mm":float(errors[-1]),
              "best_single_by_ring":Path(names[best]).stem,"local_mode_coefficients":coeff.tolist(),
              "single_source_center_predictions_mm":center_shifts.tolist(),
              "source_center_range_mm":[float(center_shifts.min()),float(center_shifts.max())]}
    return displacements,metadata


def followup_proposals(data,modes):
    """One retrospective test after the unrestricted prediction moved healthy sites."""
    current=data["world"]*1000.
    with np.load(CASE/"operator_geometry/FROZEN_PROPOSALS.npz") as p:
        smooth=(p["local_smoothing"]*1000.-current)@data["frame_axis"][:,2]
    common=(smooth>.003)&(modes>0)&data["aperture"]&~data["keepout"]
    partial=np.where(common,modes,0.)
    # Preserve exactly this allocation across marked vertices at two total budgets.
    scale=min(1.,abs(smooth).sum()/max(abs(partial).sum(),1e-12))
    # Reciprocal comparison: distribute the higher total in proportion to the
    # original geometric signal, respecting the same maximum and eligible vertices.
    geom=np.where(common,smooth,0.)
    budget,cap=partial.sum(),partial.max()
    lo,hi=0.,cap/max(geom[common].min(),1e-12)
    for _ in range(58):
        mid=(lo+hi)/2
        if np.minimum(geom*mid,cap).sum()<budget:
            lo=mid
        else:
            hi=mid
    geometric_shape=np.minimum(geom*hi,cap)
    assert np.isclose(geometric_shape.sum(),budget,atol=1e-8) and geometric_shape.max()<=cap
    return {"local_geometry_support":partial,"same_support_total_capped_at_smoothing":partial*scale,
            "geometric_weights_same_high_total_and_peak_cap":geometric_shape}


def score(data,moves):
    # Hidden neutral coordinates are opened only after all proposals have been made.
    with np.load(CASE/"private_operator_score/native_healthy/NATIVE.npz") as truth:
        xyz=truth["world"]*1000.
    current=data["world"]*1000.
    faces=data["faces"]
    axis=data["frame_axis"][:,2]
    initial=(current-xyz)@axis
    damage=np.any(xyz!=current,axis=1)
    assert np.count_nonzero(damage)==67
    anchor=faces[int(data["nominated_triangle"])]
    damaged_faces=damage[faces].any(axis=1)&~np.isin(faces,anchor).any(axis=1)
    tri=faces[damaged_faces]
    area=.5*np.linalg.norm(np.cross(xyz[tri[:,1]]-xyz[tri[:,0]],xyz[tri[:,2]]-xyz[tri[:,0]]),axis=1)
    old_proposals=np.load(CASE/"operator_geometry/FROZEN_PROPOSALS.npz")
    moves=dict(moves,**{"071_local_smoothing":(old_proposals["local_smoothing"]*1000.-current)@axis})
    scores={}
    for key,delta in moves.items():
        err=initial+delta
        e=err[tri]
        integral=(e.sum(axis=1)**2+(e**2).sum(axis=1))/12.
        normal_moved=np.abs(delta[~damage])
        scores[key]={"unmarked_area_mm2":float(area.sum()),"unmarked_faces":len(tri),
                     "unmarked_area_depth_rms_mm":float(np.sqrt(np.average(integral,weights=area))),
                     "anchor_residual_mm":float(err[anchor]@data["nominated_weights"]),
                     "sum_abs_delta_mm":float(abs(delta).sum()),"peak_abs_delta_mm":float(abs(delta).max()),
                     "moved_beyond_003_mm":int((abs(delta)>.003).sum()),"previously_healthy_moved_beyond_003_mm":int((normal_moved>.003).sum()),
                     "max_previously_healthy_move_mm":float(normal_moved.max()),"max_new_outward_error_mm":float(max(0,err.max())),
                     "previously_healthy_over_015_mm":int((normal_moved>TOL).sum()),
                     "outside_or_protected_over_003_mm":int((abs(delta[~data["aperture"]|data["keepout"]])>.003).sum())}
    if "unchanged" in scores:
        assert np.isclose(scores["unchanged"]["unmarked_area_depth_rms_mm"],.3125505367354219)
    return scores


if __name__=="__main__":
    with np.load(CASE/"operator_geometry/native/CURRENT_ONLY.npz") as data:
        moves,meta=estimate(data)
        final={"scope":"retrospective known location and nine expressions of one subject; numerical predictions only",
               "fit":meta,"independent_score_after_freezing":score(data,moves)}
        posthoc=followup_proposals(data,moves["two_expression_modes"])
        final["posthoc_agreement_test_on_same_case"]=score(data,posthoc)
    (OUT/"EXPRESSION_PROBE.json").write_text(json.dumps(final,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(final))
