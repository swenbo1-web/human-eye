"""Paired analytical support-ring control on the untouched held-out native surfaces."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))

from human_eye_plugin.local_refine_eye_surface import fit_eye_surface
from public_scope066 import ROOT, pin, read


RULE = {"masked_internal_radius":.88,
        "analytical_depression": {"base_axial_peak_mm":.8,"radial_sigma_normalized":.72},
        "healthy_ring_condition":"same original measured outside, no synthetic change",
        "co_damaged_ring_condition":"same outside spots observe analytic smooth negative axial displacement",
        "score":"masked interior against untouched held-out native sample",
        "write_status":"no native vertices or artifacts are edited by this analytical profile control"}


def put(path, data):
    with path.open("x",encoding="utf8") as out:
        json.dump(data,out,indent=2,allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    kind = ROOT/"private_scoring"/"heldout_outer_ring_001"
    kind.mkdir(parents=True,exist_ok=False)
    put(kind/"DESIGN.json",RULE)
    base = ROOT.parent/"learning"
    native, source, payload = (base/"holdout_001/NATIVE.json",base/"holdout_001/SURFACES.npz",base/"fit_001/MODEL.json")
    durations = {}
    start = perf_counter_ns()
    width = [row["width_mm"] for row in read(native)["conditions"]]
    learned = read(payload)
    with np.load(source,allow_pickle=False) as archive:
        depths = archive["depth"].reshape(2,-1)
        valid = archive["valid"].reshape(2,-1)
        if depths.shape != (2,325) or not valid.all():
            raise ValueError("Intended independently observed source completeness changed")
    durations["source_prepare_ns"] = perf_counter_ns()-start
    axes = np.meshgrid(np.linspace(-1,1,25),np.linspace(-1,1,13))
    xy = np.column_stack([row.ravel() for row in axes])
    radius = np.linalg.norm(xy,axis=1)
    hidden = radius < RULE["masked_internal_radius"]
    depression = -.8*np.exp(-radius**2/(2.*.72**2))
    findings = []
    for side in (0,1):
        healthy = depths[side]*width[side]
        other = depths[1-side]*width[side]
        for condition in ("healthy_ring","co_damaged_ring"):
            visible = healthy.copy()
            if condition == "co_damaged_ring":
                visible += depression
            visible[hidden] = np.nan
            y = healthy[hidden]
            for arm,p in (("geometry",None),("geometry_plus_small_prior",learned)):
                ready = perf_counter_ns()
                estimate, detail = fit_eye_surface(xy,visible,other,xy[hidden],width[side],learned=p)
                error = None if estimate is None else estimate-y
                findings.append({"eye":side,"condition":condition,"arm":arm,"native_visible_context":int((~hidden).sum()),
                                 "hidden_truth_points":int(hidden.sum()),"inference_ns":perf_counter_ns()-ready,
                                 "rmse_mm":None if error is None else float(np.sqrt(np.mean(error**2))),
                                 "max_error_mm":None if error is None else float(np.max(np.abs(error))),
                                 "estimate":detail})
    put(kind/"RESULTS.json",{"pins":[pin(path) for path in (native,source,payload,kind/"DESIGN.json")],
                            "cost":durations,"outcomes":findings,"total_wall_ns":perf_counter_ns()-start})
