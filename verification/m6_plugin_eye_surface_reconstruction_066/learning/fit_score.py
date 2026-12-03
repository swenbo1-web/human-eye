"""Fit frozen healthy eye grids and score an untouched role independently."""

import argparse
from pathlib import Path
import sys
import tracemalloc
from time import perf_counter_ns

import numpy as np

from collect import ROOT, dump, pin, read

WORKTREE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKTREE))
from human_eye_plugin.local_refine_eye_prior import GRID, MAX_MODE, NOISE, SCHEMA, grid, learned_depth


TRAIN_IDS = ("richie", "yunhex", "yanyite")
TRAIN = ROOT / "train_007"
FIT = ROOT / "fit_001"
BLEND = .25


def load_dataset(root):
    native = read(root / "NATIVE.json")
    proc = read(root / "PROCESS.json")
    if proc["exit"] != 0 or not proc["original_unchanged"] or not proc["copy_unchanged"]:
        raise ValueError("Source process not qualified")
    archive = root / "SURFACES.npz"
    with np.load(archive,allow_pickle=False) as snap:
        data = snap["depth"]
        if data.shape != (2,*GRID) or not np.all(snap["valid"]) or not np.all(np.isfinite(data)):
            raise ValueError(f"Missing certified depth in the frozen patch: {root}")
    return data.reshape(2,-1), native, [pin(root/name) for name in ("NATIVE.json","JOB.json","PROCESS.json","SURFACES.npz")]


def fit():
    start = perf_counter_ns()
    tracemalloc.start()
    FIT.mkdir(parents=True,exist_ok=False)
    assets, eyes, accepted = [], [], []
    for name in TRAIN_IDS:
        data, native, tokens = load_dataset(TRAIN/name)
        assets.append(data)
        eyes.extend(native["conditions"])
        accepted.append({"character":name,"native_vertices":native["vertex_count"], "frame":native["frame"], "pins":tokens})
    coordinates = grid()
    a = np.column_stack((np.ones(len(coordinates)),coordinates))
    stack = np.vstack(assets)
    coefficients = np.linalg.lstsq(a,stack.T,rcond=None)[0]
    residual = stack - (a @ coefficients).T
    mean = residual.mean(axis=0)
    _, sv, vt = np.linalg.svd(residual - mean, full_matrices=False)
    # Six eyes are two views of each of three roles. Cap modes at three.
    modes = vt[:MAX_MODE] * (sv[:MAX_MODE] / np.sqrt(len(stack)-1))[:,None]
    model = {"schema":SCHEMA,"shape":list(GRID),"mean":mean.tolist(),"modes":modes.tolist()}
    dump(FIT/"MODEL.json",model)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    weights32 = int(mean.size + modes.size)*4
    dump(FIT/"FIT.json", {"model":pin(FIT/"MODEL.json"), "sources":accepted, "eyes":eyes,
                        "whole_characters":len(assets),"poses_per_character":1,"eyes_per_character":2,
                        "production_families":1,"same_base_versions_not_doubled":True,"sv":sv.tolist(),
                        "components":len(modes),"calibration_noise_over_canthus_width":NOISE,
                        "coefficient_count_fitted_at_query":6,"parameters_float32_bytes":weights32,
                        "wall_ns":perf_counter_ns()-start,"tracked_python_numpy_peak_bytes":peak,
                        "holdout_excluded_from_training":["chipow","fengchi","Face (every variation)"],
                        "frozen_comparator":"quadratic A, B 75% quadratic + 25% PCA conditioned on the same samples",
                        "frozen_error_floor_mm":.025})


def score_stats(predicted, true, where, width_mm):
    delta = (predicted-true)*width_mm
    change = delta[where]
    return {"n":len(change), "rms_mm":float(np.sqrt(np.mean(change**2))), "max_abs_mm":float(np.max(np.abs(change))),
            "outside_0p05mm":int(np.sum(np.abs(change)>.05)), "positive_0p05mm":int(np.sum(change>.05))}


def boundary_error(candidate, ideal, hidden, width):
    p,t,mask = (array.reshape(GRID) for array in (candidate,ideal,hidden))
    seam = []
    for axis,cells,scale in ((0,GRID[0],.17),(1,GRID[1],.40)):
        cross = np.abs(np.diff(mask.astype(np.int8),axis=axis)) != 0
        # Tangents expressed in local mm/mm. Width cancels on both axes.
        slopes = (np.diff(p,axis=axis)-np.diff(t,axis=axis)) * ((cells-1)/scale)
        seam.extend(slopes[cross])
    return {"edge_gradient_rms":float(np.sqrt(np.mean(np.square(seam)))),
            "edge_gradient_max_abs":float(np.max(np.abs(seam))),
            "protected_patch_exterior_max_mm":float(np.max(np.abs((candidate-ideal)[~hidden]))*width)}


def score():
    model = read(FIT/"MODEL.json")
    data,native,tokens = load_dataset(ROOT/"holdout_001")
    if native["id"] in TRAIN_IDS or native["id"] != "chipow":
        raise ValueError("Holdout source not independent of fit")
    xy = grid()
    x,y = xy.T
    area=(x/.80)**2+(y/.78)**2<=1
    a=np.column_stack((np.ones(len(x)),x,y,x*x,x*y,y*y))
    rows=[]
    for target,eye in zip(data,native["conditions"],strict=True):
        width = eye["width_mm"]
        for scenario in ("intact_perimeter","compromised_perimeter"):
            if scenario=="intact_perimeter":
                visible_ref = ~area
            else:
                visible_ref = ~area & ((y >= .66) | (x >= .72))
            hidden = area
            begin=perf_counter_ns()
            base=a@np.linalg.lstsq(a[visible_ref],target[visible_ref],rcond=None)[0]
            geometry_ns=perf_counter_ns()-begin
            begin=perf_counter_ns()
            learned=learned_depth(model,xy[visible_ref],target[visible_ref],xy)
            inference_ns=perf_counter_ns()-begin
            prior_blend = (1-BLEND)*base + BLEND*learned
            repair_a = np.where(hidden,base,target)
            repair_b = np.where(hidden,prior_blend,target)
            rows.append({"eye":eye["eye"],"test":scenario,"known_to_solver":int(visible_ref.sum()),
                         "withheld_score_samples":int(hidden.sum()),"scope_unknown_outside_score":int((~hidden & ~visible_ref).sum()),
                         "geometry":score_stats(base,target,hidden,width),"learned_only_diagnostic":score_stats(learned,target,hidden,width),
                         "geometry_plus_learned":score_stats(prior_blend,target,hidden,width),
                         "geometry_ns":geometry_ns,"added_learned_ns":inference_ns,
                         "geometry_seam":boundary_error(repair_a,target,hidden,width),
                         "geometry_plus_learned_seam":boundary_error(repair_b,target,hidden,width)})
    dump(ROOT/"HOLDOUT_SCORE_001.json", {"sources":tokens,"actual_model":pin(FIT/"MODEL.json"),"rows":rows,
         "scope":"new character from same production; held whole role across both eyes and fit; target-prediction only",
         "perimeter_control":"only accepted contour samples enter both solvers; no full healthy answer supplied inside scored patch",
         "geometry_write_performed":False})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["fit","score"])
    opts=parser.parse_args()
    if opts.phase=="fit":
        fit()
    else:
        score()
