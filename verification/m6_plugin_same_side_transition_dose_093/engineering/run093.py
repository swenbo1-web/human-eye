"""Run actual production Lee trials using the frozen 092 public registration."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from time import perf_counter_ns

from stage093 import A, INDEX, PRODUCT, ROOT, ensure, exact, export, pin, put, read, stage
import run092 as old


OP = "human_eye_local_refine"
BASELINE_DRIVE = old.drive
SOURCE_FOR_LANE = {"same_side": "a", "healthy": "b", "relit": "c", "opposite": "a"}


def configure(leaf, owner, support, record, package, lane, tag, key):
    actual = old.case_sources(lane, record)["current"]["source"]
    target = leaf / "delivery"
    target.mkdir()
    session = f"m6-reference-{tag}"
    permit = deepcopy(record["public_permit"])
    if ARM != "A":
        permit["same_side_history"]["transition_dose"] = record["dose_choices"][ARM]
    active = {"workspace":str(ROOT),"input_blend":str(owner.workspace/"input.blend"),
              "input_sha256":actual["sha256"],"output_root":str(target),"registration":{},"session_id":session,
              "expression_repair":permit,"visual":old.visual_spec(record["public_registration"]),
              "trial_limits":{"strengths":["moderate"],"attempts":1},
              "reopen":{"blender_path":support["blender"]["path"],"blender_sha256":support["blender"]["sha256"]},
              "guided_reference":{"manifest":record["galleries"][lane],"case":key,"allow_selection":True,
                                  "observation_to_trial":True,"reviewed_draft_decision":True}}
    settings = {"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":package["path"],
                "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,
                "max_sessions":4,"request_budget_s":110.,"expected_identity":{
                    "source_sha256":package["product"]["identity"]["source_sha256"]},
                "blender":{"host":owner.host,"port":owner.port,"timeout_s":105.},"local_refine":active}
    path = leaf / "ARMED_EFFECTIVE.json"
    put(path, settings)
    return path, session


def lookup_points(lane, record, session):
    sources = old.case_sources(lane, record)
    current = record["points"][SOURCE_FOR_LANE[lane]]["pixel"]
    current_ref = sources["current"]["views"]["front"]["image_ref"]
    if lane == "opposite":
        # Pick the visible other eye without pulling an unavailable donor.
        x, y = current
        reference = {"image_ref": current_ref, "pixel": [1440 - x, y]}
    else:
        reference = {"image_ref": sources["historical"]["views"]["front"]["image_ref"],
                     "pixel": record["points"]["b"]["pixel"]}
    return {"op": "prepare_reference_trial", "session_id": session, "feature": "horizontal_relief",
            "preserve": old.PRESERVE, "target": {"image_ref": current_ref, "pixel": current},
            "reference": reference, "strength": "moderate"}


def ensure_unchanged(leaf, owner, subject, prior, tag):
    ensure(old.host.base.probe(owner,leaf,tag,subject) == prior
           and not list((leaf / "delivery").glob("*.blend")),
           "Readonly or refused operation changed the working scene")


def refusal(rpc, leaf, tag, args):
    v = old.invoke(rpc, leaf, tag, args, expect_error=None)
    old.verify_no_write(v)
    ensure(v.get("status") not in {"prepared","previewed","saved","verified"}, v)
    return pin(leaf / (tag + ".json"))


def controls(rpc, owner, leaf, session, record, lane, before, mode, result):
    listing = rpc.rpc("tools/list", {})["tools"]
    result["catalogue"] = put(leaf / "TOOLS.json", listing)
    tool = next(item for item in listing if item["name"] == OP)
    ops = tool["inputSchema"]["properties"]["op"]["enum"]
    ensure({"prepare_reference_trial","preview","decide_preview"} <= set(ops),
           "A refusal must be tested through the ordinary editable catalogue")
    subject = record["public_registration"]["observation"]["object_name"]
    source = old.case_sources(lane, record)
    refs = [source["current"]["views"][name]["image_ref"] for name in ("front","oblique")]
    if lane != "opposite":
        refs += [source["historical"]["views"]["front"]["image_ref"]]
    gallery = old.invoke(rpc, leaf, "ACTUAL_SOURCE_GALLERY", {"op":"reference_gallery",
                         "session_id":session,"image_refs":list(dict.fromkeys(refs))})
    old.verify_no_write(gallery)
    result["gallery_response"] = pin(leaf/"ACTUAL_SOURCE_GALLERY.json")
    request = lookup_points(lane, record, session)
    if lane == "opposite":
        # The exact opposite source pick is tested directly with the
        # ordinary preparation entry so the absent historical file cannot be loaded.
        result["refusal"] = refusal(rpc,leaf,"NO_OPPOSITE_REPAIR_AUTHORITY",request)
    elif lane in ("healthy","relit"):
        read_request = {k:v for k,v in request.items() if k != "strength"}
        measured = old.invoke(rpc,leaf,"ACTUAL_EXACT_REGISTERED_POINTS",{**read_request,"op":"compare_reference"},
                              expect_error=None)
        old.verify_no_write(measured)
        ensure(measured.get("transfer") != "supported", measured)
        result["ordinary_query"] = pin(leaf/"ACTUAL_EXACT_REGISTERED_POINTS.json")
        result["refusal"] = refusal(rpc,leaf,"NO_RESOLVABLE_HEALTHY_OR_LIGHT_DEPTH",request)
    else:
        result["wrong_session"] = refusal(rpc,leaf,"WRONG_SESSION_HAS_NO_AUTHORITY",
                                           {**request,"session_id":"not-this-registered-scope"})
        other = deepcopy(request)
        other["reference"]["pixel"][0] += 10.0
        result["wrong_pair"] = refusal(rpc,leaf,"WRONG_HISTORICAL_MATERIAL_POINT",other)
        result["foreground"] = old.real_foreground(rpc, leaf, owner, subject, request, record["points"]["a"]["world"])
    ensure_unchanged(leaf, owner, subject, before, "AFTER_ALL_REFUSALS_EXACT")
    result.update(status="ordinary_editable_guards_pass",writes=0,explicit_preview_calls=0,
                  native_equal_after_refusals=True)


def capture(rpc,owner,leaf,session,record,lane,before,mode,result):
    if lane != "same_side" or mode == "guards":
        return controls(rpc,owner,leaf,session,record,lane,before,mode,result)
    if mode == "stale_after_review":
        return stale_after_review(rpc,owner,leaf,session,record,result)
    BASELINE_DRIVE(rpc,owner,leaf,session,record,lane,before,mode,result)
    if result["status"] == "ordinary_trial_refused":
        # The unaltered ordinary host proves final native state; separate preview rollback from no invocation.
        ensure_unchanged(leaf,owner,record["public_registration"]["observation"]["object_name"],before,
                         "NATIVE_EXACT_AFTER_TRIAL_REFUSAL")
        result["exact_original_restored_after_refusal"] = True
        refusal_record = result.get("preview", result["preparation"])
        values = read(exact(refusal_record))["value"]
        result["refusal_metadata"] = {k:values[k] for k in
            ("transiently_written","wrote_shape_key","trial_attempts_remaining","deformation_visibility",
             "reason","error","surface_estimate") if k in values}


def stale_after_review(rpc, owner, leaf, session, record, result):
    # Genuine same-source trial on a new clone, then an actual unrelated
    # private object transform after the decision images are read.
    source = old.case_sources("same_side", record)
    subject = source["current"]["object_name"]
    listing = rpc.rpc("tools/list", {})["tools"]
    result["catalogue"] = put(leaf / "TOOLS.json", listing)
    request = lookup_points("same_side",record,session)
    gallery = old.invoke(rpc,leaf,"ACTUAL_SOURCE_GALLERY",{"op":"reference_gallery","session_id":session,
                         "image_refs":[request[role]["image_ref"] for role in ("target","reference")]})
    old.verify_no_write(gallery)
    prepared = old.invoke(rpc,leaf,"GENUINE_MEDIUM_PREPARATION",request,expect_error=None)
    result["preparation"] = pin(leaf/"GENUINE_MEDIUM_PREPARATION.json")
    old.verify_no_write(prepared)
    if prepared.get("status") != "prepared":
        result.update(status="stale_review_test_not_reached",reason=prepared.get("reason",prepared.get("error")))
        return
    old.native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_BEFORE")
    preview = old.follow(rpc,leaf,"ORDINARY_MEDIUM_PREVIEW",prepared["next_actions"]["preview"],expect_error=None)
    result["preview"] = pin(leaf/"ORDINARY_MEDIUM_PREVIEW.json")
    if preview.get("status") != "previewed":
        result.update(status="stale_review_test_not_reached",reason=preview.get("reason",preview.get("error")))
        return
    active = old.host.base.probe(owner,leaf,"ACTUAL_ACTIVE_MEDIUM",subject)
    photo = old.invoke(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",{"op":"view_preview","session_id":session,
                       "preview_ref":preview["preview_ref"],"view_set":"decision"})
    result["images"] = old.verify_review_images(leaf,photo,preview["preview_ref"])
    review = old.invoke(rpc,leaf,"ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION",{"op":"review","session_id":session,
                         "preview_ref":preview["preview_ref"]})
    ensure(review["checks"]["status"] == "pass", review)
    from candidate086 import actual_external_transform
    choice = photo["reviewed_draft"]["choices"]["retain_and_verify"]
    denied = actual_external_transform(rpc,leaf,owner,subject,choice,active)
    ensure(not list((leaf/"delivery").glob("*.blend")), "External edit refusal still wrote a file")
    # The session has observed the external change, so the previously
    # reviewed ticket stays invalid even after restoring the test transform.
    # The separate independent unmodified trial exercises the normal revert.
    result.update(status="actual_stale_review_rejected",stale_decision=denied,live_native=active)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--arm",choices=("A","B_peak","B_total"),required=True)
    cli.add_argument("--lane",choices=tuple(SOURCE_FOR_LANE),action="append",required=True)
    cli.add_argument("--mode",choices=("save","revert","guards","stale_after_review"),default="save")
    cli.add_argument("--product",type=Path,default=PRODUCT)
    args = cli.parse_args()
    ARM = args.arm
    stage()
    if args.arm == "A":
        export(A,args.product)
    started = perf_counter_ns()
    old.ROOT, old.INDEX = ROOT, INDEX
    old.stage_config, old.drive = configure, capture
    old.case_sources = lambda lane,record: read(exact(record["galleries"][lane]))["cases"]["registered"]["sources"]
    for label in args.lane:
        old.run(args.generation,label,args.product,args.mode,"registered")
    print(f"Owned generation closed in {(perf_counter_ns()-started)/1e9:.3f}s", flush=True)
