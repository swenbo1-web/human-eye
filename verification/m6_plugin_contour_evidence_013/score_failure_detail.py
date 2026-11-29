"""Expose the already rejected formal native tessellation and scope differences."""

from __future__ import annotations

import numpy as np

from fixture_freeze import ROOT, pin, read, save
from fixture_score import checked
from score_packets import LOCK

SCORE = ROOT/"scoring/recovered_001"


def written_tessellation():
    index=read(SCORE/"RESULT.json")
    source=next(row for row in index["slots"] if row["id"]=="s08")
    assert not source["quality_pass"] and source["decision_pass"]
    result=source["native_quality_assessment"]
    truth=read(checked(read(LOCK)["physical_truth"]["holdout"]))
    role=truth["slots"][source["fixture"]]
    delivery=read(checked(result["delivered"]))
    actual=checked(delivery["readback"]["geometry"])
    with np.load(checked(role["fixture_native"])) as model, np.load(actual) as after:
        changed=np.flatnonzero(np.any(model["local"].view(np.uint32)!=after["local"].view(np.uint32),axis=1))
        indices=np.flatnonzero(np.any(model["triangles"]!=after["triangles"],axis=1))
        allowed=np.load(checked(truth["domain"]))["permitted"]
        stable={key:bool(np.array_equal(model[key],after[key])) for key in ("edges","loops","polys","polygon_ids")}
        detail=dict(native_vertices_changed=changed.tolist(), protected_changes=changed[~allowed[changed]].tolist(),
              coordinates_finite=bool(np.isfinite(after["world"]).all() and np.isfinite(after["local"]).all()),
              topology_base_arrays_identical=stable, changed_tessellation_rows=[dict(triangle=int(i),
                        source_polygon=int(model["polygon_ids"][i]),before=model["triangles"][i].tolist(),
                        reopened=after["triangles"][i].tolist()) for i in indices])
    assert len(changed)==8 and len(indices)==2 and all(stable.values())
    assert not detail["protected_changes"] and detail["coordinates_finite"]
    return save(SCORE/"S08_NATIVE_DELTA.json",dict(status="verified", source_score=pin(SCORE/"RESULT.json"),
           source_redelivery=result["delivered"], source_arrays=role["fixture_native"],reopened=pin(actual),
           reason="Retessellation changed two triangle rows of one existing quad although the native polygons/loops and coordinates stay finite.",
           **detail))


if __name__=="__main__":
    print(written_tessellation())
