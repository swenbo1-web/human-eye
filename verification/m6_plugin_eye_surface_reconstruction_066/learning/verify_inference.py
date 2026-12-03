"""Verify exact model grid interpolation, limited input, and frozen holdout scores."""

from time import perf_counter_ns

import numpy as np

from fit_score import FIT, ROOT, grid, learned_depth, load_dataset, read
from collect import dump, pin


def mutations():
    model = read(FIT/"MODEL.json")
    xy = grid()
    data, _, _ = load_dataset(ROOT/"holdout_001")
    withheld=(xy[:,0]/.80)**2+(xy[:,1]/.78)**2<=1.
    observed = ~withheld & ((xy[:,1] >= .66) | (xy[:,0] >= .72))
    begin = perf_counter_ns()
    rows=[]
    for goal in data:
        altered = np.where(observed,goal,9.87654321)
        first = learned_depth(model,xy[observed],goal[observed],xy)
        second = learned_depth(model,xy[observed],altered[observed],xy)
        if not np.array_equal(first,second):
            raise ValueError("Changing a hidden point altered the fitted target")
        offset = .031 + xy @ [0.014, -0.028]
        plane_check=learned_depth(model,xy[observed],(goal+offset)[observed],xy)
        error=float(np.max(np.abs(plane_check-first-offset)))
        if error > 5e-12:
            raise ValueError("Conditioning fails to preserve an affine depth change")
        rows.append({"hidden_poisoning_exact":True, "withheld_count":int((~observed).sum()),
                     "affine_equivariance_max_relative_depth_error":error})
    try:
        learned_depth(model, xy[observed],data[0][observed],[[1.01,0.]])
    except ValueError:
        rejected=True
    else:
        raise ValueError("Model extrapolates outside its frozen chart")
    dump(ROOT/"INFERENCE_CHECK_001.json",{"model":pin(FIT/"MODEL.json"), "rows":rows,
         "wall_ns":perf_counter_ns()-begin, "out_of_grid_rejected":rejected})


if __name__=="__main__":
    mutations()
