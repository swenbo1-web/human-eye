"""Freeze independent landmark choices and run the first-stage geometry audit once."""
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from case_io import BASE,CONTRACT,CYCLE,HERE,PRIVATE,artifact,bind,fresh,read
from calibrate import calibrate

PRIMARY=PRIVATE/"PRIMARY_MARKS.json"
SECOND=PRIVATE/"VISUAL_WITNESS_REGISTRATION_independent_01.json"


def run():
    begin=time.perf_counter()
    parent=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE).decode().strip()
    if parent!=BASE:
        raise ValueError("wrong_019_implementation_baseline")
    reg=PRIVATE/"REGISTRATION.json"
    fresh(reg,dict(cycle_id=CYCLE,planning_commit=CONTRACT,registered_before_depth=True,
        primary=artifact(PRIMARY),independent=artifact(SECOND),implementation=read(PRIMARY),
        independently_confirmed_core=[],independent_observation_note=
            "Visual observer found no independently identifiable current-only reference pair in either core zone.",
        first_use_measured_wall_s=time.perf_counter()-begin,
        rules=dict(real_triangles_and_barycentrics=True,both_views_use_registered_pixel_radii=True,
            at_most_one_new_plane=True,control_pairs=["nose_wing_to_cheek","lip_commissure"],
            fitting_midline="Lower nose bridge and philtrum. A point contributes only if visibly registered.",
            original_plane_preferred=True,min_holdout_pairs=2,min_near_eye_holdout_pairs=1,
            eligible_core_count=2,perturbation="Deterministic radial pixel marks and one-control alternatives",
            old_candidate_coordinates_allowed=False,stable_new_plane_requires_lower_same_denominator_error=True),
        program=[artifact(HERE/name) for name in ("case_io.py","calibrate.py","run_stage1.py")]))
    bound=bind()
    result=calibrate(Path(bound["path"]),reg)
    fresh(PRIVATE/"CALIBRATION.json",result)
    print(json.dumps(dict(status=result["status"],reliable_core=result["accepted_core_witnesses"],
        required=result["required_core_witnesses"],frames={
            name:dict(resolved_holdout=value["reserved_landmarks"]["common_resolved_pairs"],
                      near_eye=value["reserved_landmarks"]["near_eye_resolved_pairs"])
            for name,value in result["frames"].items()})))


if __name__=="__main__":
    run()
