"""Freeze 024 impact review inputs, then build and independently reopen one held-out cheek control."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
PREVIOUS = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023")
ROOT = PREVIOUS.parent/"M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024"
sys.path.insert(0, str(HERE.parent/"m6_plugin_dent_measure_and_view_023"))
import measure_fixture as native


def freeze(output):
    output.mkdir(exist_ok=False,parents=True)
    old = PREVIOUS/"measurement_assets_002"
    qualified = native.read(old/"QUALIFIED_INPUTS.json")
    prior = native.read(old/"FROZEN_DESIGN.json")
    studio = native.pin(PREVIOUS/"intake/RICHIE_VISUAL.json")
    inputs = qualified["richie"]
    before = inputs["s40"]
    design = {"contract": "300e5a22b832fec89b457a278f476848b5e89264:docs/M6_PLUGIN_MEASURED_REFINE_AND_REVIEW_024_TASK.md",
              "qualification_023": native.pin(old/"QUALIFIED_INPUTS.json"),
              "view": studio, "before": before["source"], "from_original": before["reader"],
              "holdout": {"classification": "far_control", "pixel": [226,389], "radii_px": [25,22],
                          "move_world": [.0,-.003,.004], "case_key":"heldout"},
              "expected_visible_location": "lower cheek on screen left, separate from the old central chin control",
              "target_scope": prior["richie"]["region"], "reference_authority": "no target shape authorized for visual adjudication",
              "safety": "keep original registered eye protection and exact contact checks; held-out trial is read only"}
    pin_design = native.write(output/"FROZEN_IMPACT_DESIGN.json",design)
    stage = output/"heldout"
    stage.mkdir()
    current = stage/"Scene.blend"
    writer = native.run(stage/"prepare", before["source"], native.RICHIE_ID,
                        region={**design["target_scope"],"deformation":design["holdout"]},
                        deform=True, repository=str(HERE.parents[1]), output=str(current))
    saved = native.pin(current)
    details = native.details(writer)
    assert details["saved_sha256"] == saved["sha256"]
    reopened = native.run(stage/"reopen",saved,native.RICHIE_ID,region=design["target_scope"])
    after = native.details(reopened)
    assert details["pid"] != after["pid"] and details["contact_checks"]["status"]=="pass"
    registration = native.write(stage/"REGISTRATION.json",after["registration"])
    with np.load(before["reader"]["arrays"]["path"],allow_pickle=False) as a, np.load(reopened["arrays"]["path"],allow_pickle=False) as b:
        assert all(np.array_equal(a[key],b[key]) for key in ("triangles","loops","polygons","matrix"))
        motion = (b["world"]-a["world"])*(1000*after["units_m"])
        changed = np.flatnonzero(np.any(motion != 0,axis=1))
        assert changed.size>0
        reg=after["registration"]
        prohibited={i for ids in reg["hard_regions"].values() for i in ids}
        assert not set(changed).intersection(prohibited) and not set(changed).intersection(reg["transition_vertices"])
        triangles=np.flatnonzero(np.any(np.isin(a["triangles"],changed),axis=1))
        touched=np.unique(a["triangles"][triangles])
        projection={}
        view=native.read(studio["path"])
        for name,p in view["views"].items():
            back=np.asarray(p["back"],float)
            back/=np.linalg.norm(back)
            right=np.cross(p["up"],back)
            right/=np.linalg.norm(right)
            up=np.cross(back,right)
            points=np.vstack([a["world"][touched],b["world"][touched]])-p["target"]
            xy=(np.c_[points@right,-points@up]/p["scale"]+.5)*view["size"]
            low,high=xy.min(axis=0),xy.max(axis=0)
            projection[name]=[low.tolist(),high.tolist()]
            if p["crop"]:
                x0,y0,x1,y1=p["crop"]
                assert high[0]<x0 or low[0]>=x1 or high[1]<y0 or low[1]>=y1, (name,low,high)
        heldout_proof=native.write(stage/"INDEPENDENT_SOURCE_SCORE.json",{
            "source_spec":pin_design, "writer":writer, "reopen":reopened,
            "before_reader":before["reader"],"physically_changed_vertices":changed.tolist(),
            "incident_triangles":triangles.tolist(),"peak_displacement_mm":float(np.linalg.norm(motion,axis=1).max()),
            "outside_local_proven":True,"outside_registered_zone":True,"hard_protected_changed":False,
            "projection_bounds":projection,"stored_state_commit_eligible":False})
    def row(a,b, independent):
        return {"before": inputs[a]["source"], "asset": inputs[b]["source"], "registration":inputs[b]["registration"],
                "visual":studio,"independent":independent}
    far = row("s40","s52",native.pin(old/"FAR_CONTROL_PROOF.json"))
    zero = row("s40","s40",inputs["s40"]["strict_score"])
    unknown = row("s14","s37",inputs["s37"]["strict_score"])
    heldout = {"before":before["source"],"asset":saved,"registration":registration,"visual":studio,
               "independent":heldout_proof}
    result = native.write(output/"VISUAL_INPUTS.json", {"regression":far,"heldout":heldout,"zero":zero,"no_reference":unknown})
    print(result)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    a=cli.parse_args()
    if not a.generation.replace("_","").isalnum():
        raise ValueError("Invalid generation label")
    freeze(ROOT/a.generation)
