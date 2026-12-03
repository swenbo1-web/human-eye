"""Freeze independent source roles and coarse visible inputs before any 071 score."""
from hashlib import file_digest
from math import cos, sin, radians
from pathlib import Path
import json
import sys

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/rank")
OLD = ROOT.parents[1]
CONTRACT = "5e85315f0fc2e8dd3e106b892c6e843cd355f9c8"
ARCHIVE_018 = OLD / "M6-PLUGIN-EYE-CAUSE-018/fixtures"
ARCHIVE_066 = OLD / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066"
ARCHIVE_067 = OLD / "M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067"
ARCHIVE_069 = OLD / "M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069"


def read(p):
    return json.loads(Path(p).read_bytes())


def pin(p):
    with (source := Path(p).resolve(strict=True)).open("rb") as stream:
        digest = file_digest(stream,"sha256").hexdigest()
    return {"path":str(source), "sha256":digest, "bytes":source.stat().st_size}


def verify(ref):
    if pin(ref["path"]) != ref:
        raise ValueError("Source is different from its frozen bytes")
    return ref


def put(path, data):
    def scalar(value):
        if isinstance(value,np.generic):
            return value.item()
        raise TypeError(type(value).__name__)

    with path.open("x",encoding="utf8",newline="\n") as stream:
        stream.write(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2,default=scalar) + "\n")
    return pin(path)


def camera(row):
    return {"world_camera":row["matrix_world"],"scale":row["ortho_scale"],"full_resolution":row["resolution"]}


def angled_camera(front):
    """Freeze a second calibrated projection by an explicit rotation around the camera's aim."""
    old = np.asarray(front["world_camera"],dtype=float)
    target = old[:3,3] - .5*old[:3,2]
    angle = radians(15.)
    rotation = np.asarray([[cos(angle),-sin(angle),0.],[sin(angle),cos(angle),0.],[0.,0.,1.]])
    turned = old.copy()
    turned[:3,:3] = rotation @ old[:3,:3]
    turned[:3,3] = target + rotation @ (old[:3,3]-target)
    return {**front,"world_camera":turned.tolist()}


def eye_corners(source):
    return {row["id"]:[row["inner_canthus"],row["outer_canthus"]] for row in source["eyes"]}


def _lane(source, owner, views, eyes, *, frame=1, slot=0):
    return {"asset":verify(source),"object_name":owner,"skin_material_slots":[slot],"frame":[frame,0.],
            "units_m":1.,"eyes":eyes,"cameras":views}


def _add(public, scoring, case_id, group, role, reference, lane, *, paired_geometry=None):
    public[case_id] = lane
    scoring[case_id] = {"production_group":group,"role":role,"neutral_case":reference,
                        **({"geometry_comparator":paired_geometry} if paired_geometry is not None else {})}


def known(freeze_dir):
    freeze_dir.mkdir(parents=True,exist_ok=False)
    public, marks = {}, {}
    protocol = put(freeze_dir/"DESIGN.json",{
        "planning_commit":CONTRACT,"ranking_parameters": {
            "maximum_different_regions":3,"region_total_front_projected_skin_area_fraction":.25,
            "same_columns":6,"fitting":"fixed ridge two layers, 14 coefficients with shared development frames only",
            "weight_regularization":.08,"override_or_hint_from_score":False,
            "false_positive":"Inspect requests and supported layer observations are both counted. Neither arm certifies a defect from a static mesh."},
        "development":{"roles":["Yanyite 018 actual geometry, normal, mixed, normal and light", "Yunhex 035 actual normals, normal, illumination and real foreground"],"production_groups":1},
        "holdouts":{
            "face":"SUMNER_FACE, independent 018 source. No Face or derived shape enters any fit; new blinded location plus same asset control factors.",
            "chipow":"Single untrained football character; shared football production source, not used to support cross-production evidence."},
        "truth": {
            "geometry_motion_mm_threshold":.008,"normal_angle_deg_threshold":.05,
            "full_denominator":"Area of all target source triangles with verified changed position or directions",
            "visible_denominator":"Projected visible quadrature points and unique 3-D areas of front-visible native triangle rows; both are reported",
            "locked_placement": "Footage/canthi define the search. No marked point, true damage scope, mock source role or healthy field enters candidate preparation.",
            "maximum_tests_after_release":1,
        },
    })
    data_y = ARCHIVE_018/"yanyite"
    study = read(data_y/"public/PUBLIC.json")["slots"]
    roles = read(data_y/"private/TRUTH.json")["role_identities"]
    cam_y = {key:camera(study[0]["views"][key]) for key in ("front","oblique")}
    eyes_y = eye_corners(read(ARCHIVE_066/"learning/train_007/yanyite/JOB.json"))
    for n,role in enumerate(("normal","geometry","normals","mixed","light"),1):
        case = next(x for x in study if x["id"] == roles[role])
        identifier = f"d{n:02}"
        lane = _lane(case["current"],case["subject_name"],cam_y,eyes_y)
        _add(public,marks,identifier,"football_character_yanyite",role,"d01",lane,
             paired_geometry="d02" if role == "mixed" else None)

    data_u = ARCHIVE_069/"yunhex/fixture_002"
    source_u = read(data_u/"FROZEN_INPUTS.json")["sources"]
    pos_u = read(data_u/"public/REGISTRATION.json")
    eye_job = read(ARCHIVE_066/"learning/train_007/yunhex/JOB.json")
    front_u = camera(eye_job["camera"])
    views_u = {"front": front_u, "oblique": angled_camera(front_u)}
    for n,role in enumerate(("normal","normal_only","lighting_only","occluded"),6):
        lane = _lane(source_u[role],"Subject",views_u,eye_corners(eye_job),frame=pos_u["frame"][0])
        _add(public, marks, f"d{n:02}", "football_character_yunhex", role, "d06", lane)

    chip = read(ARCHIVE_066 / "learning/holdout_001/JOB.json")
    chip_data = read(ARCHIVE_067/"fixtures/intake_002/public/PUBLIC.json")["lanes"]["chipow"]
    front_k = camera(chip["camera"])
    views_k = {"front":front_k,"oblique":angled_camera(front_k)}
    for key,role,asset in (("t01","normal",chip["source"]),("t02","geometry",chip_data["asset"])):
        _add(public, marks, key, "football_character_chipow_untrained_same_production",role,"t01",
             _lane(asset,chip["subject"],views_k,eye_corners(chip),frame=chip["frame"]))
    training = put(freeze_dir/"KNOWN_PRIVATE.json",{"design":protocol,"scoring_only":marks})
    return put(freeze_dir/"KNOWN_PUBLIC.json",{"design":protocol,"case_current":public,
                   "development":["d01","d02","d03","d04","d05","d06","d07","d08","d09"],
                   "separate_same_production_migration":["t01","t02"],
                   "private_adapter_pin":training})


if __name__ == "__main__":
    print(known(ROOT / sys.argv[1]))
