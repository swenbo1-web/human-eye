"""Prove geometry controls and figure custody from the actual isolated files."""
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

from fixture073 import HERE, ROOT, owned,need,read,put,pin


def img(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"),dtype=np.int16)


def image_differences(a,b):
    d=np.max(abs(a-b),axis=2)
    return {"max_dn":int(d.max()),"nonzero":int((d>0).sum()),"over_2dn":int((d>2).sum()),
            "original_resolution":[a.shape[1],a.shape[0]]}


if __name__=="__main__":
    started=perf_counter_ns()
    fixture=ROOT/"fixture_001"
    frozen=read(fixture/"RESULT.json")
    approval=fixture/"public/CURRENT.json"
    state,life=owned(ROOT/"current_repeat_001",read(approval)["asset"]["path"],HERE/"readback073.py",
                    {"approved":pin(approval),"check_photos":True})
    with np.load(ROOT/"healthy_native_001/NATIVE.npz",allow_pickle=False) as healthy,np.load(
            ROOT/"light_native_001/NATIVE.npz",allow_pickle=False) as light:
        geometry_exact={k:bool(np.array_equal(healthy[k],light[k])) for k in healthy.files}
        need(all(geometry_exact.values()),"Lighting-only control changed native rows")
    with np.load(ROOT/"current_native_001/NATIVE.npz",allow_pickle=False) as before,np.load(
            ROOT/"current_repeat_001/NATIVE.npz",allow_pickle=False) as repeat:
        repeated_geometry={k:bool(np.array_equal(before[k],repeat[k])) for k in before.files}
        need(all(repeated_geometry.values()),"Held expression changed during independent re-open")
    rerender=read(state["path"])["controls"]["current_photos"]
    pix={}
    truth=read(ROOT/"footprint_001/RESULT.json")["pixel_maps"]
    for role,name in (("front","front"),("target_angle","oblique")):
        paths={"author_healthy":frozen["private_healthy_render"][role]["png"],"current":frozen["current_render"][role]["png"],
               "same_current_cold":rerender[role]["png"],"same_healthy_only_light":frozen["light_render"][role]["png"]}
        images={k:img(v["path"]) for k,v in paths.items()}
        repeated=image_differences(images["current"],images["same_current_cold"])
        need(repeated["nonzero"]==0,"Actual cold fixed-camera current image does not exactly repeat")
        control=truth[name]
        a,b,c,d=control["bounds"]
        with np.load(control["map"]["path"],allow_pickle=False) as mask:
            effective=mask["source_rows"]>=0
        degree=np.max(abs(images["current"][b:d,a:c]-images["author_healthy"][b:d,a:c]),axis=2)
        pix[name]={"same_damaged_state":repeated,"healthy_vs_light":image_differences(
                   images["author_healthy"],images["same_healthy_only_light"]),
                   "truth_pixels":int(effective.sum()),"true_geometry_over_2dn":int(((degree>2)&effective).sum()),
                   "true_geometry_max_dn":int(degree[effective].max()),"original_png_spans":paths}
    print(put(ROOT/"CONTROL_AND_REPEAT_AUDIT.json",{"same_healthy_and_light_native":geometry_exact,
             "current_original_and_cold_native":repeated_geometry,"pictures":pix,"cold_same":state,
             "cold_lifecycle":life,"total_wall_ns":perf_counter_ns()-started}))
