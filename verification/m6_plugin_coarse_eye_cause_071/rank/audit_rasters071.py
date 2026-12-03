"""Read the six private score-only raster states without altering images or rank results."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from fixtures071 import ROOT,put,read,verify


def scene(key):
    case = ROOT/("face_rasters_001" if key in ("f01","f02") else "blind_rasters_001")/key
    receipt=read(case/"RENDER.json")
    return receipt, {view:read_png(record) for view,record in receipt["views"].items()}


def read_png(record):
    path=Path(verify(record["png"])["path"])
    with Image.open(path) as image:
        if list(image.size)!=record["full_resolution"] or image.mode != "RGBA" or image.format != "PNG":
            raise RuntimeError("private raster does not match frozen source camera dimensions")
        return np.asarray(image).copy()


def compare(reference, candidate):
    a, images_a = scene(reference)
    b, images_b = scene(candidate)
    result={}
    for role in ("front","oblique"):
        for key in ("camera_world","full_resolution","ortho_scale"):
            if a["views"][role][key] != b["views"][role][key]:
                raise RuntimeError("fixed actual camera not shared across holdout variants")
        left,right=images_a[role],images_b[role]
        deltas=np.abs(left[:,:,:3].astype(np.int16)-right[:,:,:3].astype(np.int16)).max(axis=2)
        result[role]={"actual_sizes":list(left.shape),"alpha_pixels_differing":int((left[:,:,3]!=right[:,:,3]).sum()),
                      "RGB_pixels_delta_at_least_4_over_255":int((deltas>=4).sum()),
                      "mean_max_component_delta":float(deltas.mean()),
                      "reference_png":a["views"][role]["png"],"current_png":b["views"][role]["png"]}
    return result


if __name__=="__main__":
    output = ROOT/sys.argv[1]/"RASTER_AUDIT.json"
    pairs={"f01_f02":("f01","f02"),"f01_f03":("f01","f03"),"f02_f04":("f02","f04"),
           "f01_f05":("f01","f05"),"f02_f06":("f02","f06")}
    print(put(output,{"provenance":"same actual native camera and resolution; no candidate can read these private images",
          "native_and_raster_are_separate":True,"pair_changes":{name:compare(*pair) for name,pair in pairs.items()}}))
