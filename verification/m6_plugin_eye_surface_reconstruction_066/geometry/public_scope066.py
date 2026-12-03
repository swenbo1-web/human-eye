"""Freeze broad under-eye frames using enrolled read-side views, before target fitting."""

import hashlib
import json
from pathlib import Path
import time

import numpy as np


RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/geometry"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(path.resolve()), "sha256": digest, "bytes": path.stat().st_size}


def protected_frame(center, outer, down, size, canthal_width, top_mm):
    return dict(center_world=list(center), outer_axis=list(outer), down_axis=list(down),
                width_mm=size[0], height_mm=size[1], canthal_width_mm=canthal_width, support_top_mm=top_mm)


def freeze():
    intake = RUNS/"M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/face/intake/FROZEN_CASES_001.json"
    eye = RUNS/"M6-PLUGIN-REFINE-OPPOSITE-EYE-048"
    wind_input = eye/"INPUTS.json"
    comparison_ray = eye/"registration/RAY_REQUESTS.json"
    face_input = RUNS/"M6-PLUGIN-DENT-REPAIR-022/fixture_face/damaged/REGISTRATION.json"
    face_image = Path(read(intake)["controlled_face_current"]["anatomical_context_image"]["path"])
    wind, face = read(wind_input)["registration"], read(face_input)
    reference = next(item["world"] for item in read(comparison_ray)["stages"]["base"] if
                     item["side"]=="reference" and item["kind"]=="landmark" and item["role"]=="center")
    settings = read(intake)["controlled_face_current"]["case"]["settings"]
    camera = np.asarray(settings["camera_matrix"])
    size = np.asarray(settings["resolution"])
    pixel_size = settings["orthographic_scale"]/max(size)
    # Only approximate canthus locations and the lower-rim registration are used;
    # no lesion label or healthy output enters the 022 transfer geometry.
    ref_nose, ref_temple, target_nose, target_temple = (
        np.array(row) for row in ((301.,263.), (176.,260.), (407.,258.), (528.,245.)))
    observed = size/2 + (np.asarray(face["point_world"])-camera[:3,3]) @ camera[:3,:2] * [1.,-1.]/pixel_size
    fraction = (observed[0]-target_nose[0])/(target_temple[0]-target_nose[0])
    vertical_offset = observed[1] - (target_nose + fraction*(target_temple-target_nose))[1]
    ref_pixel = ref_nose + fraction*(ref_temple-ref_nose) + [0.,vertical_offset]
    ref_xy_world = camera[:3,3] + camera[:3,:2] @ ((ref_pixel-size/2)*pixel_size*[1.,-1.])
    ref_xy_world[2] = face["point_world"][2]
    return {
        "wind": {"material":"Material 05",
                 "target": protected_frame(wind["point_world"], (0,1,0),(0,0,-1), (14.,7.8),21.3,-3.2),
                 "reference":protected_frame(reference,(0,-1,0),(0,0,-1),(14.,7.8),21.5,-2.5)},
        "face": {"material":"Material 01",
                 "target":protected_frame(face["point_world"], (1,0,0),(0,-1,0),(15.,10.),
                                          float(np.linalg.norm(target_temple-target_nose)*pixel_size*1000),1.2),
                 "reference":protected_frame(ref_xy_world, (-1,0,0),(0,-1,0),(15.,10.),
                                             float(np.linalg.norm(ref_temple-ref_nose)*pixel_size*1000),.3)},
        "public_evidence": [pin(path) for path in (intake, wind_input, comparison_ray, face_input, face_image)],
        "face_landmark_pixels": {"reference_nasal":ref_nose.tolist(), "reference_temporal":ref_temple.tolist(),
                                 "target_nasal":target_nose.tolist(),"target_temporal":target_temple.tolist(),
                                 "target_approximate_center":observed.tolist(),"mapped_reference":ref_pixel.tolist()},
        "shared_authority": "Original enrolled apertures are read-side registration and existing private brush authorization; support eyes and rings read only. No prior adjustment or healthy Face source supplies a target.",
        "created_ns": time.time_ns(),
    }


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT/"SETTINGS.json").open("x", encoding="utf-8") as stream:
        json.dump(freeze(),stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
