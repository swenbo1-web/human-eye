"""Analytic synthetic checks only. This phase opens no Yanyite source."""
from __future__ import annotations

import argparse
from math import isclose, sqrt
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from overlay060 import FourCornerSplit, NativeSurface, require
from score060 import FixedDomain, change_result, repeat_precision, score_scope, state_metrics
from score046 import pin, put

PRIVATE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060-PRIVATE-SCORE")


def surface(other_diagonal=False, uv=None, world=None, reversed_face=False):
    corners=np.arange(4,dtype=np.int32)
    triangles= np.asarray(((0,1,3),(1,2,3)) if other_diagonal else ((0,1,2),(0,2,3)),dtype=np.int32)
    if reversed_face:
        triangles[0,[1,2]]=triangles[0,[2,1]]
    positions=np.asarray(((0,0,0),(1,0,0),(1,1,1),(0,1,0)),dtype=np.float64)
    return NativeSurface({"world":positions if world is None else np.asarray(world,dtype=np.float64),
                          "triangles":triangles,"triangle_loops":triangles.copy(),"polygons":np.zeros(2,dtype=np.int32),
                          "loop_vertices":corners,"loop_uvs":positions[:,:2].copy() if uv is None else np.asarray(uv,dtype=np.float64),
                          "polygon_loop_start":np.array([0],dtype=np.int32),
                          "polygon_loop_count":np.array([4],dtype=np.int32),
                          "polygon_material":np.array([0],dtype=np.int32),
                          "matrix":np.eye(4,dtype=np.float64)})


def origin_control():
    damaged, healthy = surface(), surface(other_diagonal=True)
    checked = FourCornerSplit(damaged, healthy, 0,1.)
    geometry=checked.receipt()
    require(geometry["uv_intersection_exact"]==["1/2","1/2"] and len(geometry["common_perimeter_tiles"])==4,
            "An analytic quadrilateral did not split into its four exact tiles")
    a,b=checked.originals["healthy"],checked.originals["damaged"]
    require(isclose(a["native_area_mm2"],(1+sqrt(3.))/2) and
            isclose(b["native_area_mm2"],sqrt(2.)),"Native 3D quadrilateral area analytic control failed")
    fixed=FixedDomain(damaged,healthy,{"retained_rows":[0,1]},1.,0)
    truth,zero=state_metrics(fixed,healthy,[0,0,1],0.)
    paired,errors=state_metrics(fixed,damaged,[0,0,1],0.)
    require(np.count_nonzero(zero)==0 and (np.linalg.norm(errors,axis=2)==.5).sum()==4,
            "Common interpolation did not produce zero same-state or the known nonzero retessellation field")
    expected=.5/sqrt(6.)
    area=a["native_area_mm2"]*(1.-2*.105)**2
    bounds=paired["surface"]["observed_excess_area_bounds_mm2"]
    require(isclose(paired["surface"]["rms_mm"],expected) and bounds[0]<=area<=bounds[1],
            "Expected continuous RMS and strict area were not enclosed")
    require(repeat_precision([[damaged,damaged],[healthy,healthy]],1.)["read_difference_maxima_mm"]==[0.,0.],
            "Same-state reread control is not exact")
    dose={"peak_mm":1.,"total_mm":2.}
    benefit=change_result(paired,truth,dose,dose,0.)
    same=change_result(paired,paired,dose,dose,0.)
    require(benefit["both_area_metrics_pass"] and benefit["comparable_dose"] and not same["both_area_metrics_pass"],
            "A zero pair or simultaneous area improvement was misclassified")
    return {"split":geometry,"known_same_state_rms_mm":truth["surface"]["rms_mm"],
            "analytic_retriangulated_rms_mm":expected,"observed_rms_mm":paired["surface"]["rms_mm"],
            "analytic_excess_mm2":area,"observed_excess_bounds_mm2":bounds,"valid_state_movement":0,
            "exact_same_no_benefit":same,"synthetic_advantage_scored":benefit["both_area_metrics_pass"]}


def controls():
    proof={"convex_nonplanar_four_tiles":origin_control()}
    # Independent UV mirror should analyze identical local native surfaces.
    mirror=((-3,1),(-4,1),(-4,2),(-3,2))
    reflected=FourCornerSplit(surface(uv=mirror),surface(True,uv=mirror),0,1.)
    require(reflected.orientation==-1 and reflected.receipt()["uv_intersection_exact"]==["-7/2","3/2"],
            "Mirrored UV orientation was not validated correctly")
    proof["mirrored_uv"]=reflected.receipt()
    bad=(("mismatched_uv",surface(True,uv=((0,0),(2,0),(1,1),(0,1)))),
         ("reversed_triangle",surface(True,reversed_face=True)),
         ("concave_uv",surface(True,uv=((0,0),(1,0),(.2,.2),(0,1)))))
    for name,case in bad:
        try:
            subject=surface(uv=((0,0),(1,0),(.2,.2),(0,1))) if name=="concave_uv" else surface()
            FourCornerSplit(subject,case,0,1.)
        except ValueError as error:
            proof[name]={"refused":True,"reason":str(error)}
        else:
            raise ValueError("Invalid source passed: "+name)
    mask=FixedDomain(surface(),surface(True),{"retained_rows":[0]},1.,0,invisible_rows=[0])
    unknown,_=state_metrics(mask,surface(),[0,0,1],0.)
    require(unknown["surface"]["rms_mm"] is None and
            unknown["surface"]["unknown_area_mm2"]==unknown["surface"]["area_mm2"]>0.,
            "Unknown source area vanished from the fixed denominator")
    proof["partial_native_quad_visibility"]=mask.receipt()
    drift=surface(uv=((0,0),(1,0),(1,2),(0,1)))
    closed=FixedDomain(surface(),surface(True),{"retained_rows":[0,1]},1.,0)
    unresolved,_=state_metrics(closed,drift,[0,0,1],0.)
    require(unresolved["surface"]["unknown_area_mm2"]==closed.receipt()["independent_area_mm2"] and
            unresolved["surface"]["rms_mm"] is None, "A reopened UV change was silently matched")
    proof["reopened_uv_mismatch"]=unresolved["unknown_area_by_reason_mm2"]
    fake=SimpleNamespace(world=np.zeros((16,3)), triangles=np.asarray(
        ((0,1,2),(2,3,4),(5,6,7),(6,5,8),(8,9,10),(13,14,15))))
    ded=score_scope(fake,[0,1,2,3,4,5],[0],[(5,6)])
    require(ded["guide_both_incident_rows"]==[2,3] and ded["excluded_score_rows"]==[0,1,2,3,4]
            and ded["retained_rows"]==[5], "Public source faces or incident corners leaked into scoring")
    proof["both_guide_sides_and_mark_corners"]=ded
    return {"status":"pass","controls":proof,"native_fixture_or_truth_files_read":0,
            "code":[pin(HERE) for HERE in (Path(__file__),Path(__file__).with_name("overlay060.py"),
                                          Path(__file__).with_name("score060.py"))]}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=PRIVATE/"method/SYNTHETIC_001.json")
    options=p.parse_args()
    result=controls()
    options.out.parent.mkdir(parents=True,exist_ok=True)
    put(options.out,result)
