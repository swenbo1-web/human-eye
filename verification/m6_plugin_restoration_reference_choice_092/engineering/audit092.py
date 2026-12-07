"""Check whether same-source A and B altered any geometry or media."""
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from stage092 import A, INDEX, PRODUCT, ROOT, ensure, exact, pin, put, read


B = "5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
BASELINE = "a_native"
CANDIDATE = "b_native"


def leaf(generation,lane="same_side"):
    return ROOT/"engineering"/generation/lane


def result(generation,lane="same_side",expected=B):
    directory=leaf(generation,lane)
    output=read(directory/"RESULT.json")
    ensure(output["closed"]["process_reaped"] and not output["closed"]["released_port"]["any_listener"]
           and output["source_unchanged"],"Unexpected process, port or source state")
    ensure(read(exact(output["product"]))["product"]["commit"]==expected,"Unexpected product identity")
    return output, directory


def business(directory,tag):
    path=directory/(tag+".json")
    receipt=read(path)
    return receipt["value"],{"receipt":pin(path),"wall_ns":receipt["wall_ns"],
                              "text_utf8_bytes":receipt["text_utf8_bytes"],"image_count":receipt["image_count"]}


def private_pair(a,b):
    states={}
    for tag in ("ACTUAL_NATIVE_BEFORE","ACTUAL_NATIVE_PREVIEW","native_evaluation/NATIVE"):
        with np.load(a/f"{tag}.npz",allow_pickle=False) as one,np.load(b/f"{tag}.npz",allow_pickle=False) as two:
            keys=(("world","off_world","faces","normals","material")
                  if tag=="native_evaluation/NATIVE" else ("world_mm","faces"))
            ensure(set(keys) <= set(one.files)&set(two.files),(tag,keys))
            states[tag]={key:bool(np.array_equal(one[key],two[key])) for key in keys}
    return states


def geometry(generation,expected):
    row,directory=result(generation,expected=expected)
    ensure(row["status"]=="trial_saved" and row["physical_checks_passed"],row)
    prepare,prep=business(directory,"GENUINE_MEDIUM_PREPARATION")
    preview,apply=business(directory,"ORDINARY_MEDIUM_PREVIEW")
    angle=preview["surface_estimate"]["continuous_stroke"]
    _,pictures=business(directory,"SAME_DRAFT_NEUTRAL_ORIGINALS")
    _,selected=business(directory,"ACTUAL_RETAIN_AND_VERIFY")
    return directory,{"result":pin(directory/"RESULT.json"),"product":row["product"],
        "preparation":prep,"preview":apply,"pictures":pictures,"save_and_cold":selected,
        "live_case_key":row["registration_case_key"],"draft_images":row["images"],"saved_blender":row["delivery"],
        "native_shape_key_and_cold":row["independent_native_process"],
        "source":row["input"],"scope_remaining_before_preview":prepare["trial_attempts_remaining"],
        "physical_acceptance":row["physical_checks_passed"],"scale":angle["selected_scale"],
        "actual_total_mm":preview["surface_estimate"]["actual_total_displacement_mm"],
        "planned_peak_mm":angle["planned_peak_mm"],"actual_fold_evidence":angle["actual_native_folds"],
        "wire_response":pin(directory/"stdio/RX.jsonl"),"wall_ns":row["wall_ns"]}


def compare():
    begin=perf_counter_ns()
    a,old=geometry(BASELINE,A)
    b,new=geometry(CANDIDATE,B)
    equal=private_pair(a,b)
    same=all(all(group.values()) for group in equal.values())
    images={key:old["draft_images"][key]["sha256"]==val["sha256"] for key,val in new["draft_images"].items()}
    ensure(old["source"]==new["source"] and old["live_case_key"]=="artec" and new["live_case_key"]=="registered",
           "Comparison did not freeze the ordinary source and replace only enrolment")
    guard,g=result("b_guards")
    revoked,q=result("b_revert")
    ensure(guard["status"]=="real_guards_held" and revoked["status"]=="trial_reverted" and
           revoked["exact_original_restored"],(guard["status"],revoked["status"]))
    negatives={}
    for lane,tag in (("opposite","ACTUAL_OPPOSITE_DESCRIPTOR"),("light","ACTUAL_EXACT_REGISTERED_POINTS")):
        slots={}
        for generation,product in ((BASELINE,A),(CANDIDATE,B)):
            row,n=result(generation,lane,expected=product)
            response, stamp=business(n,tag)
            ensure(row["status"]=="readonly_assessed" and not response.get("geometry_edit_authorized",False)
                   and response["writes"]==0 and not list((n/"delivery").glob("*.blend")),response)
            slots[generation]={"actual_query":stamp,"result":pin(n/"RESULT.json"),"trial_refusal":row["refusal"]}
        negatives[lane]=slots
    neutral=leaf("a_neutral")
    stderr=neutral/"stdio/STDERR.txt"
    ensure("guided_reference_private_manifest_required" in stderr.read_text(encoding="utf8"),"No actual old admission gap")
    facts={"status":"same_physics_new_generic_registration" if same else "real_physics_differs",
        "source_lock":pin(INDEX),"A_original_neutral_scope_refusal":{"result":pin(neutral/"RESULT.json"),
            "ordinary_stderr":pin(stderr)},"A":old,"B":new,"geometry_exact":equal,"photo_bytes_equal":images,
        "dose_equal":old["actual_total_mm"]==new["actual_total_mm"],
        "guards":{"result":pin(g/"RESULT.json"),"actual_foreground":guard["actual_foreground"],"actual_external":guard["stale"]},
        "revert":{"result":pin(q/"RESULT.json"),"exact_original_restored":revoked["exact_original_restored"]},
        "negative":negatives,"independent_gate":"Separate scoring output gives quality on withheld surfaces and sections.",
        "wall_ns":perf_counter_ns()-begin}
    output=ROOT/"ENGINEERING_LEE_092.json"
    put(output,facts)
    print(pin(output),flush=True)


if __name__=="__main__":
    compare()
