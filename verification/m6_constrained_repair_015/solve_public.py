"""Run one solver cell with only its condition's published packet and PNGs."""

import argparse
import hashlib
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from correspondence import raster
from fast_png import read_png_rgb
from fit import solve_fit
from fixture import PRIVATE, artifact, fresh, load_npz, require, store_npz
from common import read
import numpy as np

LOCALIZER = dict(difference_floor_max_channel_DN=3, minimum_visible_incident_pixels=8,
    face_domain="front visible triangles with all three IDs in the released same-side context",
    aggregation="per-view excess max-channel sum over incident visible triangles divided by their total visible area",
    selection="largest max-over-two-views score within editable same-side context; smallest source ID breaks exact ties",
    normal_rule="exact decoded RGB equality in both views uses shared zero branch")


def guard(case, output):
    owned=(case.resolve(),output.resolve())
    attempts=[]

    def on_open(event,args):
        if event!="open" or not isinstance(args[0],(str,bytes,Path)):
            return
        p=Path(args[0].decode() if isinstance(args[0],bytes) else args[0]).resolve()
        if p.is_relative_to(PRIVATE) and not any(p.is_relative_to(root) for root in owned):
            attempts.append(p.as_posix())
            raise PermissionError("015_worker_outside_case_inputs")

    sys.addaudithook(on_open)
    return attempts


def pixels(row):
    x=read_png_rgb(require(row["image"]).read_bytes())
    if (x.shape!=(640,640,3) or x.size!=row["samples"]
            or hashlib.sha256(x.tobytes()).hexdigest()!=row["RGB_sha256"]):
        raise ValueError("public_bound_pixels_changed")
    return x


def locate(data,current,reference):
    v,f=data["vertices_world"],data["faces"]
    chosen=np.intersect1d(data["context_source_ids"],data["I_ids"])
    selected_faces=np.isin(f,data["context_source_ids"]).all(axis=1)
    signal=np.zeros(len(v),dtype=np.float64)
    exact_zero=True
    details=[]
    for a,b in zip(current,reference,strict=True):
        if a["role"]!=b["role"] or a["camera"]!=b["camera"]:
            raise ValueError("unmatched_shared_fitting_camera")
        p=pixels(a).astype(np.int16)
        q=pixels(b).astype(np.int16)
        raw=np.abs(p-q)
        exact_zero=exact_zero and not raw.any()
        excess=np.maximum(raw.max(axis=2)-LOCALIZER["difference_floor_max_channel_DN"],0)
        front=raster(v,f,a["camera"],p.shape[1],p.shape[0])
        owned=front>=0
        kept=owned & selected_faces[np.maximum(front,0)]
        hits=front[kept]
        area=np.bincount(hits,minlength=len(f)).astype(float)
        energy=np.bincount(hits,weights=excess[kept],minlength=len(f))
        point_area,point_energy=np.zeros(len(v)),np.zeros(len(v))
        for corner in range(3):
            np.add.at(point_area,f[:,corner],area)
            np.add.at(point_energy,f[:,corner],energy)
        score=np.divide(point_energy,point_area,out=np.zeros(len(v)),
                        where=point_area>=LOCALIZER["minimum_visible_incident_pixels"])
        signal=np.maximum(score,signal)
        details.append(dict(role=a["role"],absolute_RGB_sum=int(raw.sum(dtype=np.int64)),
            visible_same_side_pixels=int(kept.sum()),same_side_excess_DN=int(excess[kept].sum(dtype=np.int64)),
            positive_source_scores=int((score[chosen]>0).sum())))
    center=int(chosen[np.argmax(signal[chosen])])
    found=bool(signal[center]>0)
    return center,exact_zero,found,signal,details


def run(case,output,method,diagnostic=False):
    start,cpu=time.perf_counter(),time.process_time()
    case,output=case.resolve(),output.resolve()
    if case.parent!=PRIVATE/"public" or case.name not in ("normal","damage") or output.parent!=PRIVATE/"runs":
        raise ValueError("one_prepared_public_packet_and_owned_cell_required")
    output.mkdir(parents=True,exist_ok=True)
    attempts=guard(case,output)
    other=PRIVATE/"public"/("damage" if case.name=="normal" else "normal")/"geometry.npz"
    try:
        with other.open("rb"):
            raise RuntimeError("cross_condition_reads_must_never_open")
    except PermissionError:
        pass
    source=read(case/"INPUT.json")
    arrays=load_npz(source["public_packet"])
    spec=read(require(source["spec"]))
    localization_start=time.perf_counter()
    support=None
    if diagnostic:
        with np.load(output/"oracle_mask.npz",allow_pickle=False) as raw:
            support=raw["support_ids"]
        candidates=arrays["vertices_world"][support]
        center=int(support[np.argmin(np.linalg.norm(candidates-candidates.mean(axis=0),axis=1))])
        zero,found,signals,detail=False,True,None, []
        method="B"
    else:
        center,zero,found,signals,detail=locate(arrays,source["current"],source["reference"])
    local_s=time.perf_counter()-localization_start
    requested_weight=0. if method=="A" else 1.
    fit_start=time.perf_counter()
    if not found and not zero:
        solved=dict(status="failed",failure_reasons=["no_visible_nonzero_center_score"],
            I_ids=arrays["I_ids"].tolist(),displacements_world=np.zeros((len(arrays["I_ids"]),3)).tolist())
    else:
        solved=solve_fit(arrays["vertices_world"],arrays["faces"],arrays["source_ids"],
            editable_source_ids=arrays["I_ids"],context_source_ids=arrays["context_source_ids"],
            center_source_id=center,marked_edge_source_ids=source["marker"]["edge"],
            local_scale=spec["ell"],zero_image_signal=zero,angular_weight=requested_weight,
            diagnostic_support_ids=support)
    solver_s=time.perf_counter()-fit_start
    state=solved["status"]
    field=np.asarray(solved.get("displacements_world"),dtype=np.float64)
    if state not in ("solved","zero_signal"):
        field=np.zeros((len(arrays["I_ids"]),3))
    if field.shape!=(len(arrays["I_ids"]),3) or not np.isfinite(field).all():
        raise ValueError("solver_output_requires_finite_displacements_for_full_I")
    if state in ("solved","zero_signal") and not np.array_equal(np.asarray(solved["I_ids"]),arrays["I_ids"]):
        raise ValueError("solver_returned_different_source_order")
    if float(np.linalg.norm(field,axis=1).max())> min(spec["max_operation_displacement_m"],spec["max_cumulative_displacement_m"]):
        raise ValueError("candidate_exceeded_shared_edit_budget")
    if diagnostic and np.any(field[~np.isin(arrays["I_ids"],support)]):
        raise ValueError("diagnostic_output_changed_outside_true_support")
    coords=store_npz(output/"payload.npz",source_ids=arrays["I_ids"],displacements_world=field)
    if set(attempts)!={other.as_posix()}:
        raise ValueError("unexpected_unsanctioned_read_attempt_in_solver")
    fresh(output/"SOLVE.json",dict(status=state,condition=case.name,method=method,diagnostic=diagnostic,
        planned_weight=requested_weight,public_input=artifact(case/"INPUT.json"),payload=coords,
        localization=dict(center_source_id=center,center_found=found,exact_two_view_zero=zero,
            visible_current_pixel_evidence=detail,point_scores=signals.tolist() if signals is not None else None,
            wall_s=local_s,diagnostic_center_rule="nearest supported current point to true-support centroid" if diagnostic else None),
        fit=solved,fit_wall_s=solver_s,wall_s=time.perf_counter()-start,CPU_s=time.process_time()-cpu,
        committed_zero_fallback_due_to_failure=state not in ("solved","zero_signal"),
        guard=dict(other_condition_denied=True,denied_paths=attempts,scope="Python file-access control on all 015 private paths in this separate solver process")))
    print(dict(status=state,method=method,condition=case.name,center=center,wall_s=solver_s))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--method",choices=("A","B"),required=True)
    p.add_argument("--diagnostic",action="store_true")
    args=p.parse_args()
    run(args.case,args.output,args.method,args.diagnostic)
