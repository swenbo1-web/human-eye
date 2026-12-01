"""Check the action adapter with actual 027 bindings without starting a host."""
from __future__ import annotations

import argparse
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from human_eye_plugin.local_refine import LocalRefinement, RefineArgumentsError, TOOL_NAME

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027")
FORMAL = ROOT/"runtime/formal_audit_001/AUDIT.json"


def read(path):
    return json.loads(Path(path).read_bytes())


def archived_class():
    p = ROOT/"candidate_recovery/src/human_eye_plugin/local_refine.py"
    spec = spec_from_file_location("human_eye_plugin.frozen_027_local_refine", p)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.LocalRefinement


def captured(leaf):
    for line in (leaf/"ordinary/RX.jsonl").read_bytes().splitlines():
        result = json.loads(line).get("result", {})
        if result.get("content"):
            body = json.loads(result["content"][0]["text"])
            if body.get("result_kind") == "source_region" and body.get("status") == "complete":
                return body
    raise AssertionError("No actual 027 registered observation")


def materialize(cls, leaf, enabled):
    refine = cls.__new__(cls)
    settings = read(leaf/"LIVE_026.json")["local_refine"]
    refine.session_id = settings["session_id"]
    refine.spec = {"session_id":refine.session_id,"registration":settings["registration"]}
    refine.review_file = None
    refine.reopen = settings["reopen"]
    refine.visual = settings["visual"]
    refine.sparse_targets = settings["sparse_targets"]
    refine.guided_actions = enabled
    refine._guided_preview = None
    refine._observed_bind_region = None
    if enabled:
        refine.spec["guided_sparse_actions"] = True
    return refine


def attempted(handler, req):
    try:
        handler._request(req, req["session_id"])
        return {"accepted_by_request_validator":True}
    except ValueError as e:
        result = {"accepted_by_request_validator":False,"error":str(e)}
        if callable(describe := getattr(e,"to_error_fields",None)):
            result.update(describe())
        return result


def replay(slot, leaves, legacy_cls):
    lane, role = {"s01":("holdout","positive"),"s02":("no_target","no_target"),
                  "s03":("new_config","positive")}[slot["id"]]
    leaf = leaves/lane
    active = materialize(LocalRefinement, leaf, True)
    old = materialize(legacy_cls, leaf, False)
    disabled = materialize(LocalRefinement, leaf, False)
    assert old.tool_schema() == disabled.tool_schema()
    seen = captured(leaf)
    guidance = active.observation_guidance(seen,active.session_id)
    assert guidance is not None
    active.remember_observation(guidance)
    binding = guidance["next_actions"]["bind"]
    assert binding["tool"] == TOOL_NAME
    active._request(binding["arguments"],active.session_id)
    valid_ref = binding["arguments"]["region_ref"]
    result = []
    for call in (c for c in slot["detail"]["calls"] if c["op"]=="bind"):
        changed = deepcopy(call["args"])
        changed["session_id"] = active.session_id
        old_ref = changed.get("region_ref")
        exact_face = isinstance(old_ref,dict) and old_ref.get("schema")==valid_ref["schema"] and (
            old_ref.get("source_triangle_indices")==valid_ref["source_triangle_indices"])
        if exact_face:
            changed["region_ref"]=deepcopy(valid_ref)
            if changed.get("evidence_ref")==old_ref["region_id"]:
                changed["evidence_ref"]=valid_ref["region_id"]
        frozen, candidate = attempted(old,changed), attempted(active,changed)
        assert attempted(disabled,changed) == frozen
        assert candidate["accepted_by_request_validator"] == frozen["accepted_by_request_validator"]
        if "next_actions" in candidate:
            action = candidate["next_actions"]["bind"]
            assert action["tool"]==TOOL_NAME and action["arguments"]["region_ref"] == changed["region_ref"]
            assert action["arguments"]["goal"] == changed["goal"]
            assert action["arguments"]["session_id"] == changed["session_id"]
            active._request(action["arguments"],active.session_id)
        refinements={"accepted_by_legacy":frozen["accepted_by_request_validator"],
                     "accepted_by_candidate":candidate["accepted_by_request_validator"],
                     "actual_027_rejection":call["body"].get("error"),
                     "verified_same_current_face_substitution":exact_face,
                     "fields":sorted(set(changed)-{"region_ref"}),"candidate_feedback":candidate}
        result.append(refinements)
    if role=="positive":
        assert result[0]["candidate_feedback"]["unexpected_fields"] == ["target_id"]
        assert not result[0]["candidate_feedback"]["missing_fields"]
        correction = result[0]["candidate_feedback"]["next_actions"]["bind"]["arguments"]
        assert correction==binding["arguments"]
    return result


def controlled(leaves):
    leaf = leaves/"holdout"
    r = materialize(LocalRefinement,leaf,True)
    value = captured(leaf)
    g = r.observation_guidance(value,r.session_id)
    bind = g["next_actions"]["bind"]["arguments"]
    assert r.guided_result({"status":"bound","goal":"repair_sparse","scope_ref":"scope"},bind)["next_actions"][
        "measure"]["arguments"]["target_id"] == "guide"
    r.remember_observation(g)
    for wrong in ("foreign","expired","multiple","image","different_session"):
        a = {**bind,"target_id":"guide"}
        if wrong == "foreign":
            a["region_ref"] = {**a["region_ref"],"host_id":"another_object"}
        elif wrong=="expired":
            a["region_ref"] = {**a["region_ref"],"capture_generation":{"instance_id":"obsolete","epoch":1,"revision":1}}
        elif wrong=="multiple":
            a["region_ref"] = {**a["region_ref"],"source_triangle_indices":[37742,37743]}
        elif wrong=="image":
            a["region_ref"] = "active-host-image:only-a-picture"
        else:
            a["session_id"] = "different"
        try:
            r._request(a,r.session_id)
        except ValueError as e:
            fields = getattr(e,"to_error_fields",lambda:{})()
            assert "next_actions" not in fields, wrong
        else:
            raise AssertionError(wrong)
    r.remember_observation(None)
    assert "next_actions" not in attempted(r,{**bind,"target_id":"guide"})
    sample = {"op":"measure_sparse","session_id":r.session_id,"scope_ref":"scope",
              "target_id":"guide","allowed_strengths":["light"]}
    r._request(sample,r.session_id)
    feasibility = {"options":[{"strength":"light","status":"budget_insufficient"}],"trial_attempts_remaining":2}
    observed = {"status":"measured","scope_ref":"scope","preview_ref":None,"target_evidence":{"status":"qualified"},
                "strength_feasibility":feasibility}
    assert r.guided_result(observed,sample)["next_actions"] == {}
    try:
        r._request({**sample,"op":"preview","edit":"repair_sparse","strength":"moderate"},r.session_id)
    except ValueError as error:
        assert str(error) == "local_refine_strength_exceeds_requested_allowance"
    else:
        raise AssertionError("moderate escaped an explicit light restriction")
    observed["strength_feasibility"]["options"] = [{"strength":"moderate","status":"calculable"}]
    public = {k:v for k,v in sample.items() if k!="allowed_strengths"}
    proposal = r.guided_result(observed,public)["next_actions"]["preview_moderate"]["arguments"]
    assert (proposal["op"],proposal["strength"],proposal["target_id"]) == ("preview","moderate","guide")
    native = {"status":"previewed","scope_ref":"scope","preview_ref":"preview"}
    preview = r.guided_result(native,proposal)
    view = preview["next_actions"]["view_complete"]["arguments"]
    assert view["view_set"]=="complete" and view["preview_ref"]=="preview"
    review = preview["next_actions"]["review"]["arguments"]
    checked = {"status":"reviewed","preview_ref":"preview","review_ref":"review","checks":{"status":"pass"}}
    assert "save_if_selected" not in r.guided_result(checked,review)["next_actions"]
    decoded = {"status":"preview_view","preview_ref":"preview","images":[{"role":f"{kind}_{state}"}
               for kind in ("target_angle","portrait") for state in ("before","preview")]}
    r.guided_result(decoded,view)
    commit = r.guided_result(checked,review)["next_actions"]["save_if_selected"]["arguments"]
    r._request(commit,r.session_id)
    assert commit["preview_ref"]=="preview" and commit["review_ref"]=="review"
    return {"safe_no_suggestion":5,"light_only_excludes_moderate":True,"review_requires_same_draft_images_for_save_hint":True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    old=archived_class()
    leaves=ROOT/"engineering/live_002"
    rows={slot["id"]:replay(slot,leaves,old) for slot in read(FORMAL)["slots"]}
    assert sum(map(len,rows.values()))==18
    value={"scope":"offline request validation from actual archived 027 material, no host",
           "archive_bind_request_count":18,"slots":rows,"controls":controlled(leaves)}
    if args.out:
        with args.out.open("x",encoding="utf8") as dst:
            json.dump(value,dst,ensure_ascii=False,indent=2,allow_nan=False)
            dst.write("\n")
    print({"archive_bind_denominator":18,"test":"passed","controls":value["controls"]})
