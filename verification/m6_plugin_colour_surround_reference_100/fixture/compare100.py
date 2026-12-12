"""Run the actual fixed B arithmetic on original, reverse and wrong-light images, outside the service."""
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
import sys
import time
import types

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE))
from freeze100 import exact, read, rgb, save, pin, ROOT
from score100 import masks, region

FIXTURE = ROOT / "fixture"
FROZEN = FIXTURE / "qualification_001"
SCORE = FIXTURE / "NATIVE_COMPARATOR_SCORE_001.json"
B = "15fb45b980d88bc853bebd3eae253c23d33def9d"
MODULE = "human_eye_plugin/local_refine_colour_surround.py"


def candidate(revision):
    link=revision+":"+MODULE
    content=check_output(["git","show",link],cwd=REPO)
    blob=check_output(["git","rev-parse",link],cwd=REPO).decode().strip()
    package=types.ModuleType("surround_product_B")
    exec(compile(content,link,"exec"),package.__dict__)
    return package,{"product_commit":revision,"source_path":MODULE,"source_blob":blob,
                    "loaded_unmodified_sha256":sha256(content).hexdigest()}


def exact_stats(expected,actual):
    renamed={("pixels" if k=="region_pixels" else k):v for k,v in expected.items()}
    if actual!=renamed:
        raise ValueError({"independent":renamed,"product":actual})
    return actual


def score(revision,output):
    st=time.perf_counter()
    code,revision_pin=candidate(revision)
    assert pin(SCORE)["sha256"]=="4f9cdcb3ec9b556f31e138e5d97f8886da56d30b3ed13d6cf3f78a06d0b5cdb2"
    assert pin(FROZEN/"PRIVATE_SCORE_PLAN.json")["sha256"]=="6d91f455139f19baf2487ec55a91b57223ba1718f40776206569e408088e07bc"
    plan=read(FROZEN/"PRIVATE_SCORE_PLAN.json")
    assert pin(exact(plan["frozen_inputs"]))["sha256"]=="14032daf4107c7c2cd068235bf34a56dd7aacce93a362c2b6ec7132f55d60ba5"
    prior=read(SCORE)
    actual={}
    n_regions=0
    for label,experiment in prior["tabs"].items():
        box=experiment["ordinary_099_projection_evidence"]["registered_selected_front_box"]
        schedule={}
        for role,archive in experiment["views"].items():
            materials={k:rgb(exact(row)) for k,row in archive["time_rendered_native"].items()}
            wrong=rgb(exact(plan["true_wrong_light_actual_photographs_for_null_comparison"][role]))
            before=materials["before"]
            target=materials["registered_same_studio_reference"]
            approved=materials["eligible_prediction"]
            assert np.array_equal(before,materials["before_repeat"]) and not np.array_equal(wrong,target)
            matched={}
            for area,mask in masks(before.shape[:2],box,role).items():
                reference_checks=archive["region_scores"][area]
                report={}
                for test,proposed,reference in (
                    ("actual_eligible_with_valid_reference",approved,target),
                    ("adverse_with_valid_reference",materials["adverse"],target),
                    ("actual_eligible_with_misaligned_wrong_light_reference",approved,wrong),
                ):
                    expected=reference_checks[test]["numbers"]
                    at=time.perf_counter()
                    actual_result=code.compare_arrays(before,proposed,reference,None if area=="whole" else mask)
                    report[test]={"actual_B":exact_stats(expected,actual_result),"cost_s":time.perf_counter()-at,
                                  "eligible_for_scene_conclusion":test=="actual_eligible_with_valid_reference",
                                  "original_examples":reference_checks[test]["examples"]}
                    n_regions+=1
                matched[area]=report
            schedule[role]=matched
        actual[label]=schedule
        print(label,{k:tuple(rec["actual_B"][f] for f in ("changed_pixels","closer_only","farther_only","mixed_channels"))
                       for k,rec in schedule["front"]["outside_box"].items()},flush=True)
    controls=[]
    for row in prior["channel_fixture"]:
        arrays=[np.asarray(row[k],np.uint8)[None,None] for k in ("before","proposal","reference")]
        controls.append({"case":row["case"],"actual_B":exact_stats(row["independent_signed_result"],
                                                                        code.compare_arrays(*arrays))})
    assert n_regions==36 and len(controls)==6
    test={"product":revision_pin,"independent_results_before_product":pin(SCORE),
          "independent_plan":pin(FROZEN/"PRIVATE_SCORE_PLAN.json"),
          "scope":"Unchanged B classifier on six pairs of native camera and signed RGB controls. Wrong light is diagnostic only. No service, scene action or model inferred by this script.",
          "regions_matched":n_regions,"cases":actual,"single_rgb_controls":controls,"wall_s":time.perf_counter()-st}
    save(output,test)
    print(pin(output),test["wall_s"])


if __name__=="__main__":
    score(sys.argv[1] if len(sys.argv)>1 else B,FIXTURE/(sys.argv[2] if len(sys.argv)>2 else "B_ARITHMETIC_REPLAY_001.json"))
