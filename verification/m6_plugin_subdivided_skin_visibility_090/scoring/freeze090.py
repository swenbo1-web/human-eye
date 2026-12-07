"""Pin the 090 transfer point and area before candidate outcomes exist."""
import json
from hashlib import sha256
from pathlib import Path
import subprocess

import numpy as np

from rays090 import MATE_MM, ROOT, RaySet, assert_that, checked, pin, read, save
from development089 import DevelopmentOracle
from freeze_holdout089 import ROOT as PREVIOUS
from score_holdout089 import MaterialOracle, raw_engineering_calls
from trial_score089 import artec_data, integrated_fields


CASEBOOK = "d570fb59dd21dae03f702e411065c672804d5de4:verification/m6_subdivided_skin_visibility_090/CASEBOOK.json"
LEGACY = PREVIOUS/"engineering/r02/B_retessellated"
POINT_FILE_SHA = "d2e1542aa4f5a52b27c292cc86f213e91154a7ad3b76b44880a015bc5dfd0fa2"
TRANSFER_PAIR_SHA = "43dbaa2e5fca3dbaedbd3ee8c7532e4d013b8bbe1793d7daa083a565f66a2ca1"
TRANSFER_TRUTH_SHA = "d40291c82e10bff39f4e79c3ce8f9348aef411c3927b91fe7a4b8d160e6e99b4"
FACE = 73260
VIEWS = ("front", "oblique")


def immutable_legacy():
    preparation = LEGACY/"AUTHENTIC_REGISTERED_POINT_PREPARATION.json"
    assert_that(pin(preparation)["sha256"]==POINT_FILE_SHA, "089 exact accepted point changed")
    actual = {row["tag"]:row for row in raw_engineering_calls(LEGACY)}
    record = actual["AUTHENTIC_REGISTERED_POINT_PREPARATION"]
    reply = record["body"]
    selection = reply["selection"]
    assert_that(reply["status"]=="prepared" and reply["writes"]==reply["moved_vertex_count"]==0 and
                selection["target"]["triangle"]==FACE and selection["strength"]=="moderate" and
                selection["preserve"]==["lower_lid","contralateral_eye","other_skin"] and
                record["request"]["feature"]=="horizontal_relief" and
                record["detailed_receipt"]==pin(preparation), "The proposed material point is not the exact 089 ordinary lift point")
    return record


def endpoint(oracle, role, world, parents):
    source = oracle.gallery[role]
    rays = RaySet(oracle.world[role], oracle.faces[role], oracle.material[role], source["units_m"], oracle.polygons[role])
    own = np.flatnonzero(parents==FACE)
    views = {}
    for view in VIEWS:
        screen = oracle.screen[role][view]
        optics = source["views"][view]
        pixel = screen.camera.project(world)
        hit,error = screen.front_face(pixel)
        if error:
            raise ValueError(f"{role}/{view} cannot reproduce the frozen old material point: {error}")
        face,bary,location = hit
        proof = rays.verify(world,own,source["skin_material_slots"],optics)
        reconstruction = float(np.linalg.norm(world-location)*rays.unit_mm)
        assert_that(parents[face]==FACE and proof["status"]=="verified_first_linked_surface" and reconstruction<=MATE_MM,
                    f"{role}/{view} claimed endpoint is outside the frozen same-native material point")
        views[view] = {"pixel":pixel.tolist(),"original_verified_png":pin(checked(optics["file"])),
                       "image_ref":optics["image_ref"],"actual_native_triangle":int(face),
                       "actual_native_polygon":int(oracle.polygons[role][face]),"barycentric":bary.tolist(),
                       "reconstruction_error_mm":reconstruction,"per_ray":proof}
    return {"source":source["source"],"native":source["native"],"frame":source["frame"],"world_m":world.tolist(),
            "original_parent_native_triangle":FACE,"linked_native_triangles":own.tolist(),"views":views}


def case(oracle, original, faces, weights, allowed, damaged, hard, patch, axis, repeat):
    assert_that(np.array_equal(faces,oracle.faces["current"]), "Holdout current no longer shares the author's actual original parent mesh")
    world = oracle.world["current"]*1000
    assert_that(np.array_equal(np.any(world!=original,axis=1),damaged) and
                patch.sum()==524 and np.all(allowed[faces[FACE]]) and np.all(damaged[faces[FACE]]) and
                not any(mask[faces[FACE]].any() for mask in hard.values()),
                "Transfer material identity, tested support or original legal score changed")
    declared_before, _ = integrated_fields(world,world,original,faces,patch,axis,repeat)
    current = weights @ oracle.world["current"][faces[FACE]]
    old = weights @ (original[faces[FACE]]/1000)
    delta = (current-old)*1000
    signed = float(delta@axis)
    tangential = delta-signed*axis
    assert_that(signed < -repeat, "The frozen transfer point does not independently show the same outward-repair-eligible recess")
    return {"gallery":pin(oracle.gallery_path),"current":endpoint(oracle,"current",current,np.arange(len(faces))),
            "historical":endpoint(oracle,"historical",old,oracle.parent),
            "signed_current_minus_historical_mm":signed,"tangential_world_mm":tangential.tolist(),
            "tangential_mm":float(np.linalg.norm(tangential)),"distance_mm":float(np.linalg.norm(delta)),
            "baseline_area_weighted_on_fixed_524":declared_before,"healthy_to_damaged_vertices":int(damaged.sum()),
            "permitted_vertices":int(allowed.sum()),"normal_permitted_vertices":int((allowed&~damaged).sum()),
            "protected_vertices":{name:int(mask.sum()) for name,mask in hard.items()}}


def main():
    raw_casebook = subprocess.check_output(["git","show",CASEBOOK],cwd=Path(__file__).parent)
    casebook = json.loads(raw_casebook)
    legacy = immutable_legacy()
    weights = np.asarray(legacy["body"]["selection"]["target"]["barycentric"])
    assert_that(weights.min()>0 and abs(weights.sum()-1.)<1e-6, "Original experiment lost its strict interior material pick")
    _, setup, _, original, faces, allowed, damaged, hard, patch = artec_data()
    axis = np.asarray(setup["direction"])
    config_pin = pin(LEGACY/"ARMED_EFFECTIVE.json")
    repeat = .021
    pair = pin(PREVIOUS/"holdout_public/h01/HOLDOUT_PAIR.json")
    old_private = pin(PREVIOUS/"scoring/holdout_private/h01/FROZEN_PRIVATE.json")
    assert_that(pair["sha256"]==TRANSFER_PAIR_SHA and old_private["sha256"]==TRANSFER_TRUTH_SHA,
                "The earlier sealed holdout or its independent material provenance changed")
    transfer = MaterialOracle()
    development = DevelopmentOracle(PREVIOUS/"gallery/dev_002/PAIR_INDEX.json","retessellated")
    assert_that(all(development.gallery[role]["source"]==casebook["sources"][role]["blend"] for role in ("current","historical")),
                "Development stimulus no longer agrees with the 090 fixed contract")
    report = {"scope":"private evaluation only, inaccessible to candidate/ordinary App/model",
              "contract_casebook":{"git_object":CASEBOOK,"sha256":sha256(raw_casebook).hexdigest()},
              "previous_actual_wire_73260":legacy["wire"],"previous_actual_preparation":legacy["detailed_receipt"],
              "previous_experiment_legal_settings":config_pin,"transfer_public_pair":pair,"transfer_private_origin":old_private,
              "current_native_parent":FACE,"fixed_actual_legacy_barycentric":weights.tolist(),
              "fixed_permissions":{"trial_strength":"moderate","user_chosen_shape":"horizontal_relief",
                                   "outward_axis":axis.tolist(),"protected":legacy["body"]["selection"]["preserve"]},
              "positive_gate":{"axial_RMS_gain_must_be_strictly_greater_than_mm":repeat,"axis_only":True,"fold_increase_max_deg":8,
                               "maximum_material_endpoint_error_mm":MATE_MM,"authored_native_faces":np.flatnonzero(patch).tolist()},
              "development":case(development,original,faces,weights,allowed,damaged,hard,patch,axis,repeat),
              "transfer":case(transfer,original,faces,weights,allowed,damaged,hard,patch,axis,repeat)}
    leaf = ROOT/"scoring"/"PRIVATE_FROZEN_TRANSFER_090.json"
    leaf.parent.mkdir(parents=True, exist_ok=True)
    save(leaf,report)
    print(json.dumps({"frozen_report":pin(leaf),
        "development_baseline":report["development"]["baseline_area_weighted_on_fixed_524"],
        "transfer_baseline":report["transfer"]["baseline_area_weighted_on_fixed_524"],
        "one_approved_trial_location_has_real_damage_per_scene":[report[k]["signed_current_minus_historical_mm"] < -repeat for k in ("development","transfer")]},indent=2))


if __name__=="__main__":
    main()
