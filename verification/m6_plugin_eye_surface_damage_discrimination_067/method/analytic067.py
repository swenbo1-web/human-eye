"""Numerical guard controls for the frozen 067 rule, prior to private truth."""

import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from human_eye_plugin.local_refine_eye_damage import detect_basin


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/method")


def pin(path):
    with path.open("rb") as stream:
        return {"path":str(path), "sha256":hashlib.file_digest(stream,"sha256").hexdigest()}


def put(path,data):
    with path.open("x",encoding="utf8") as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    ROOT.mkdir(parents=True,exist_ok=True)
    rule = HERE/"FROZEN_METHOD.md"
    module = Path(sys.modules[detect_basin.__module__].__file__)
    put(ROOT/"METHOD_SOURCE_FIRST.json",{"source":pin(module),"rule":pin(rule)})
    extent = np.arange(-9.,9.01,.5)
    mesh = np.meshgrid(extent,extent)
    points = np.column_stack([position.ravel() for position in mesh])
    radius = np.linalg.norm(points,axis=1)
    x, y = points.T
    skin = -.020*x**2-.03*(y+1.)**2+.3*x + .08*y
    opposite = -.024*x**2-.031*(y+1.2)**2-.55*x + .1*y + .26
    signal = -.70*np.exp(-.5*(radius/1.00)**2)
    broad_signal = -.70*np.exp(-.5*(radius/3.4)**2)
    natural_trough = -.60*np.exp(-.5*((y+.50)/.90)**2)
    points_in_scope = points[radius<3.]
    scenarios = {
        "curved_healthy_asymmetric":skin,
        "natural_elongated_trough":skin+natural_trough,
        "compact_two_axis_disruption":skin+signal,
        "broad_weakly_constrained_deformation":skin+broad_signal,
        "compact_center_hidden":np.where(radius<1.3,np.nan,skin+signal),
    }
    score = {}
    for role, data in scenarios.items():
        begin = perf_counter_ns()
        found, details = detect_basin(points,data,opposite,points_in_scope)
        score[role] = {"accepted":found is not None and bool(np.any(found > .005)),
                       "peak_mm":float(np.max(found)) if found is not None else 0.,
                       "detail":details,"wall_ns":perf_counter_ns()-begin}
    put(ROOT/"ANALYTIC_001.json",score)
