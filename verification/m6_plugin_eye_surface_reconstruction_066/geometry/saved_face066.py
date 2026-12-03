"""Cross-check two actually reopened Face files and their original same-draft images."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

from public_scope066 import ROOT, RUNS, pin, read
from review_geometry066 import continuity, measure_errors, normal_and_area


def rasters(folder):
    pictures = {}
    for role in ("front","target_angle","portrait","closeup"):
        a,b = (folder/f"{role}_{stage}.png" for stage in ("before","preview"))
        with Image.open(a) as first, Image.open(b) as second:
            if first.size != second.size:
                raise ValueError("Render dimensions changed between same-pose reads")
            delta = np.max(np.abs(np.asarray(first.convert("RGB"),np.int16)-
                                  np.asarray(second.convert("RGB"),np.int16)),axis=-1)
            strong = np.argwhere(delta>=4)
            pictures[role] = {"before":pin(a),"preview":pin(b),"original_size":list(first.size),
                              "any_changed_rgb_pixels":int(np.count_nonzero(delta)),
                              "changed_by_four_levels_pixels":len(strong),"largest_channel_change":int(delta.max()),
                              "changed_4plus_bbox_xyxy":None if not len(strong) else
                                [*strong.min(axis=0)[::-1].tolist(),*strong.max(axis=0)[::-1].tolist()]}
    return pictures


def geometry(folder, scope, healthy, expected):
    native = folder/"native_evaluation/NATIVE.npz"
    with np.load(native,allow_pickle=False) as readback:
        faces, base, state = (readback[key] for key in ("faces","off_world","world"))
        if not np.array_equal(faces,expected["faces"]) or base.shape != healthy.shape:
            raise ValueError("Independent source control rows unavailable")
        if np.max(np.abs(base-expected["world"])) > 2e-8:
            raise ValueError("Independent reopened shape-key-off differs from original frozen file")
        protect = set(sum(scope["hard_regions"].values(), []))
        inside = np.isin(np.arange(len(base)),scope["transition_vertices"])
        native_hard = np.isin(np.arange(len(base)),list(protect))
        changed = np.any(readback["points"] != readback["off_points"],axis=1)
        _, mass = normal_and_area(healthy,faces)
        amount_mm = np.linalg.norm(state-base,axis=1)*1000.
        known_damaged = expected["native_damage_mask"]
        before_error = np.abs(base[:,2]-healthy[:,2])*1000.
        after_error = np.abs(state[:,2]-healthy[:,2])*1000.
        local = {"authorized_patch":inside,"damaged_points":known_damaged,
                 "originally_healthy_points_in_authorized_patch":inside & ~known_damaged}
        errors = {name:{stage:measure_errors(healthy,world,mass,k,np.array([0.,0.,1.]))
                       for stage,world in (("off",base),("on",state))}
                  for name,k in local.items()}
        return {"native":pin(native),"moved":int(changed.sum()),"normal_vertices_moved":int((changed & ~known_damaged).sum()),
                "normal_vertices_moved_0p15mm":int((~known_damaged & (amount_mm>.15)).sum()),
                "damaged_vertices_improved_by_0p003mm":int((known_damaged & ((before_error-after_error)>.003)).sum()),
                "damaged_vertices_worsened_by_0p003mm":int((known_damaged & ((after_error-before_error)>.003)).sum()),
                "protection_moved":int((changed & native_hard).sum()),"outside_moved":int((changed & ~inside).sum()),
                "dose_mm":float(amount_mm.sum()),"peak_mm":float(amount_mm.max()),
                "scope_seam":continuity(base,state,faces,inside),"motion_seam":continuity(base,state,faces,changed),
                "vertex_lumped_area_secondary_threshold_mm":.105,"secondary_errors":errors}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", choices=("ACTUAL_FACE_SCORE_001.json","ACTUAL_FACE_SCORE_002.json"))
    arguments = parser.parse_args()
    now = perf_counter_ns()
    run = ROOT.parent
    directory = run/"ordinary/physical_002"
    public = run/"fixtures/frozen_002/inputs/PUBLIC.json"
    fixtures = read(public)["lanes"]
    private_folder = RUNS/"M6-PLUGIN-DENT-REPAIR-022/fixture_face/private_scoring"
    expected_blender = private_folder/"before_damaged/GEOMETRY.npz"
    damage_targets = private_folder/"PRIVATE_NATIVE_TARGETS.npz"
    tight_design = run/"fixtures/frozen_002/tight_private_builder/PRIVATE_DAMAGE_MASK.npz"
    with np.load(expected_blender,allow_pickle=False) as base, np.load(damage_targets,allow_pickle=False) as target:
        raw = base["points"] @ base["matrix"][:3,:3].T + base["matrix"][:3,3]
        ideal = raw+target["ideal_world_displacement"]
        expected_wide = {"world":raw,"faces":base["faces"],"native_damage_mask":target["native_damage_mask"]}
    with np.load(tight_design,allow_pickle=False) as tight:
        if np.max(np.abs(ideal-tight["original_native_world"])) > 1e-7:
            raise ValueError("Two withheld references were derived from different healthy source bytes")
        # Float32 local landing is separately re-read by Blender. Predict a tolerance
        # on the construction expression rather than claim bit-identical arithmetic.
        predicted_before = tight["original_native_world"].copy()
        predicted_before[:,2] -= tight["displacement_mm"]/1000.
        expected_tight = {"world":predicted_before,"faces":tight["source_faces"],
                          "native_damage_mask":np.isin(np.arange(len(predicted_before)),tight["targets"])}
    results = {}
    for case, expected in (("face_tight",expected_tight),("face_wide",expected_wide)):
        folder = directory/case/"geometry"
        produced = read(folder/"RESULT.json")
        if produced["status"] != "saved_verified":
            raise ValueError("Claimed geometry file did not come from a qualified ordinary save")
        results[case] = {"result":pin(folder/"RESULT.json"),
                          "geometry":geometry(folder,read(Path(fixtures[case]["registration"]["path"])),ideal,expected),
                          "raster":rasters(folder)}
    with (ROOT/"private_scoring"/arguments.output).open("x",encoding="utf-8") as out:
        json.dump({"pins":[pin(x) for x in (public,expected_blender,damage_targets,tight_design)],
                   "raster_bound":"whole-image pixel change counts; never a diagnosis or full visibility proof",
                   "results":results,"wall_ns":perf_counter_ns()-now},out,indent=2,allow_nan=False)
