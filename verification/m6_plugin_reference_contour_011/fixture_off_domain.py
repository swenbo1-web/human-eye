"""Attribute the already sealed protected-domain failures from native readbacks."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

from fixture_prepare import read, save
from fixture_score import checked


def explain(scoring, result):
    scoring = read(Path(scoring))
    frozen = checked(scoring["truth"])
    truth = read(frozen)
    design = read(checked(truth["design"]))["deformation"]
    original = dict(np.load(frozen.with_name("original.npz")))
    rows = []
    for version in scoring["versions"].values():
        for item in version["cases"]:
            receipt = read(checked(item["receipt"]))
            lost = receipt.get("geometry",{}).get("off_domain_vertices",[])
            if not lost:
                continue
            failed_case = read(checked(receipt["case"]))
            before = dict(np.load(checked(failed_case["before"]["geometry"])))
            after = dict(np.load(checked(failed_case["after"]["geometry"])))
            xyz = original["world"][lost]
            offset = xyz[:,2]-design["z"]
            x = design["side"]*xyz[:,1]
            transverse = (x-design["y"]-design["slope"]*offset)/design["half_y"]
            vertical = offset/design["half_z"]
            far_h = np.abs(transverse)>1.3
            far_v = np.abs(vertical)>1.13
            assert (far_h|far_v).all()
            displacement = after["world"][lost]-before["world"][lost]
            lengths = np.linalg.norm(displacement,axis=1)
            rows.append(dict(assessed=receipt["case"],runtime=receipt["runtime_version"],
                        measured_protected_changes=len(lost), max_m=float(lengths.max()), min_m=float(lengths.min()),
                        changed_beyond_transverse_freeze_only=int((far_h&~far_v).sum()),
                        changed_beyond_vertical_freeze_only=int((far_v&~far_h).sum()),
                        changed_beyond_both=int((far_h&far_v).sum()),
                        rows=[dict(id=i, before_world=before["world"][i].tolist(), after_world=after["world"][i].tolist(),
                             world_displacement=displacement[j].tolist(),dz_dimensionless=float(vertical[j]),
                             dtransverse_dimensionless=float(transverse[j])) for j,i in enumerate(lost)]))
    return save(Path(result),dict(status="recomputed_from_sealed_candidates", cases=rows))


if __name__ == "__main__":
    print(explain(*sys.argv[1:]))
