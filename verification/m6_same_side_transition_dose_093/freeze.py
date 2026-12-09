"""Recheck recorded sources and the 092 control before opening 093 outcomes."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
INV = "239f204cc9b952d5a07f375db0c1d4fe9f0904bd1eb172ef6fa810c9cbe349f7"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def J(p):
    return json.loads(p.read_bytes())


def checked(ref):
    p = Path(ref["path"])
    assert p.stat().st_size == ref["bytes"] and digest(p) == ref["sha256"], p
    return p


def run():
    inv = RUN / "RAW_INVENTORY.json"
    assert digest(inv) == INV
    entries = {a["relative"].replace(chr(92), "/"): a for a in J(inv)["files"]}
    wanted = ("engineering_inputs/LEE_READY.json", "scoring/INDEPENDENT_DOMAIN.json",
              "scoring/LEE_ACTUAL_ARMS_092.json", "scoring/ARTEC_EQUAL_DOSE_AB_092.json")
    config, domain, arms, artec = [J(checked(entries[n])) for n in wanted]
    d, a, b = domain["lee"], arms["A"], arms["B"]
    role = {k: d[k] for k in ("source", "known_history", "relit")}
    for row in role.values():
        for name in ("scene", "arrays", "registration"):
            checked(row[name])
    for arm in (a,b):
        checked(arm["media"]["actual_file"])
        for photo in arm["media"]["actual_four_originals"].values():
            checked(photo)
    with np.load(checked(b["numeric"]["arrays"]), allow_pickle=False) as n:
        f, off, on, mat = n["faces"], n["off_world"], n["world"], n["matrix"]
    with np.load(checked(a["numeric"]["arrays"]), allow_pickle=False) as n:
        for k,v in [("off_world",off),("world",on),("faces",f)]:
            assert np.array_equal(n[k],v)
    with np.load(checked(role["source"]["arrays"]), allow_pickle=False) as n:
        assert np.array_equal(off,n["current_mesh_xyz"]) and np.array_equal(f,n["current_faces"])
    with np.load(checked(role["known_history"]["arrays"]), allow_pickle=False) as n:
        hist=n["current_mesh_xyz"]; assert np.array_equal(f,n["current_faces"])
    region=config["public_permit"]
    lic=np.asarray(region["licensed"]); dz=(on[:,2]-off[:,2])*1000
    assert np.array_equal(mat,np.eye(4)) and np.array_equal(on[:,:2],off[:,:2]) and min(dz)>=0
    indices=np.flatnonzero(dz)
    assert len(lic)==30 and len(indices)==6 and set(indices)<=set(lic)
    assert region["direction"]==[0,0,1] and len(region["references"])==1
    assert len(d["native_domain_face_ids"])==68 and d["center"]["triangle"]==6873
    assert np.array_equal(hist[:,:2],off[:,:2])
    # Identity matrix and Blender float32 local positions. One ULP per endpoint
    # conservatively covers rounding of the total for each native A/B comparison.
    z=off[lic,2]; maxabs=np.maximum(abs(z),abs(z+region["peak_mm"]/1000))
    ulps=np.spacing(maxabs.astype(np.float32)).astype(float)*1000
    prior=ROOT/"verification/m6_phase11_planning_review_20261209/LEE_BOUND.json"
    assert abs(J(prior)["actual_total_scene_mm"]-dz.sum())<1e-12
    old=artec["prior_geometry_and_score_facts"]
    return {"cycle":"M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093","scope":"pre-intervention checks, no new trial or model",
            "prior_inventory_sha256":INV,"verified_092_inputs":{s:entries[s]["sha256"] for s in wanted},
            "lee_scene_sha256":{k:v["scene"]["sha256"] for k,v in role.items()},
            "lee_cold_baseline":{"vertices":len(on),"triangles":len(f),"licensed":len(lic),"moved":len(indices),
            "total_scene_mm":float(dz.sum()),"peak_scene_mm":float(dz.max()),"existing_tool_peak_scene_mm":region["peak_mm"],
            "same_total_roundoff_mm":float(ulps.sum()),"same_peak_roundoff_mm":float(ulps.max()),
            "saved_file_sha256":b["media"]["actual_file"]["sha256"],"native_arrays_sha256":b["numeric"]["arrays"]["sha256"]},
            "evaluation":{"unmarked_faces":len(d["native_domain_face_ids"])-1,"area_gain_strict_U":d["strict_gain_U"],
            "parallel_line_stations":d["lines"]["line_p"]["stations"],"parallel_slope_gain_strict":.056,
            "shifts":d["nominal_registration_perturbations_U"],"fold_increase_limit_deg":b["numeric"]["independent_folds"]["limit_deg"],
            "lee_scene_mm_per_U":d["scene_mm_per_U"],"previous_planning_bound_sha256":digest(prior)},
            "artec_control":{"face":73242,"unmarked_faces":old["all"]["fixed_faces"],"gain_mm":old["all"]["axial_rms_gain_mm"],
            "total_mm":old["total_motion_mm"],"peak_mm":old["peak_motion_mm"],"moved":old["moved_vertices"]}}


if __name__=="__main__":
    result=run()
    if sys.argv[1:]==["--check"]:
        assert result==J(HERE/"BASELINE.json")
        print("093 frozen baseline and actual 092 original hashes matched")
    else:
        print(json.dumps(result,ensure_ascii=False,indent=2))
