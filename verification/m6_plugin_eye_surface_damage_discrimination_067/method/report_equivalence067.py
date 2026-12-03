"""Recover the exact frozen bytes and check the report-only revision."""

import hashlib
import json
from pathlib import Path
from types import ModuleType

import numpy as np

from analytic067 import ROOT, detect_basin, pin, put


if __name__ == "__main__":
    source = Path(detect_basin.__code__.co_filename)
    revised = source.read_bytes()
    line_sep = b"\r\n" if b"\r\n" in revised else b"\n"
    marker = b"    def certainty(index):"
    lo = revised.index(marker)
    hi = revised.index(b"    diagnostic.update(authorized_test_sites",lo)
    sortcode = revised.index(b"    witnessed = sorted(",lo)
    before = revised[:lo]+revised[hi:]
    old_pos = before.index(b"    group = max(groups,key=",lo)
    before = before[:old_pos]+revised[lo:sortcode]+before[old_pos:]
    expected = json.loads((ROOT/"METHOD_SOURCE_FIRST.json").read_bytes())["source"]["sha256"]
    if hashlib.sha256(before).hexdigest() != expected:
        raise ValueError(f"Frozen source byte digest does not match {line_sep!r} source")
    old = ModuleType("orig")
    exec(compile(before,str(source),"exec"),old.__dict__)
    xy = np.column_stack([axis.ravel() for axis in np.meshgrid(*([np.linspace(-9.,9.,37)]*2))])
    radius = np.linalg.norm(xy,axis=1)
    first = -.025*np.sum(xy**2,axis=1)+.20*xy[:,0]+.08*xy[:,1]
    contexts = {
        "smooth": first,
        "accepted_compact":first-.70*np.exp(-.5*radius**2),
        "missing_bilateral":np.where(radius<.8,np.nan,first-.7*np.exp(-.5*radius**2)),
        "unknown_around_boundary":np.where(xy[:,1]<-.6,np.nan,first-.70*np.exp(-.5*radius**2)),
    }
    rows = []
    for name,target in contexts.items():
        args = xy,target,first,xy[radius<3.0]
        old_delta, expected_out = old.detect_basin(*args)
        actual_delta, result = detect_basin(*args)
        reports = result.pop("calibrated_sites_read_only",[])
        omitted = result.pop("omitted_calibrated_read_sites",0)
        if result != expected_out or (old_delta is None) != (actual_delta is None) or (
                old_delta is not None and not np.array_equal(old_delta,actual_delta)):
            raise ValueError(f"Report revision changed the decision or coordinates at {name}")
        rows.append({"case":name,"decision_equivalent":True,"delta_equivalent":True,
                     "new_report_rows":len(reports),"omitted":omitted})
    frozen_source = ROOT/"FROZEN_DETECTOR_FIRST.py"
    with frozen_source.open("xb") as out:
        out.write(before)
    put(ROOT/"REPORT_ONLY_EQUIVALENCE_001.json",{
        "frozen":pin(frozen_source),"revised":pin(source),"verified_same_algorithm_outputs":rows})
