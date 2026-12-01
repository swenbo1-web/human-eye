"""Freeze 024 inputs and assemble only same-source engineering passes into the release."""
from __future__ import annotations

import argparse
from pathlib import Path

import run024 as run


def cell(key, record, **extras):
    return {"id":key, "case":key, "arm":"024", "session":"refine-024-"+key.replace("_","-"),
            **record, **extras}


def freeze(output):
    root, old = run.ROOT, run.PREVIOUS
    visual_ref=root/"impact_fixtures_001/VISUAL_INPUTS.json"
    visual=run.read(visual_ref)
    measure_ref=old/"measurement_assets_002/QUALIFIED_INPUTS.json"
    measure=run.read(measure_ref)
    prior_case={r["id"]:r for r in run.read(old/"intake/FROZEN_VISUAL_PLAN.json")["rows"]}
    prior_trace=old/"runtime/formal_audit_002/AUDIT.json"
    history={}
    for row in run.read(prior_trace)["rows"]:
        if row["id"] in {"q02","q03","q06"}:
            request,=[call["arguments"] for call in row["audit"]["actual_calls"] if call["arguments"].get("op")=="measure"]
            assert request["preview_ref"]=="current" and request["measurement_detail"]=="summary"
            history[row["id"]]=request
    assert len(history)==3
    saved_keys=("asset","before","registration","visual","independent")
    archived=lambda key: {k:prior_case[key][k] for k in saved_keys}
    face=measure["face"]["s61"]
    face_visual=run.read(old/"intake/ARCHIVED_INPUTS.json")["underfill"]["visual"]
    wind_ref=root/"wind_assets_001/PLAN.json"
    wind=run.read(wind_ref)
    formal=[
        cell("face",{"asset":face["source"],"registration":face["registration"],"visual":face_visual,
                     "measurement":measure["measurement"]["face"]},
             goal="repair_measured",limits={"strengths":["light"],"attempts":1}),
        cell("overfill",archived("q03"),measurement=measure["measurement"]["richie"]),
        cell("heldout",visual["heldout"]),
        cell("zero",visual["zero"]),
        cell("wind",{k:wind[k] for k in ("asset","registration","visual","previous_geometry")},
             initial_images=[wind["past_images"][role+"_preview"]["image"] for role in ("front","target_angle","portrait")],
             goal="lift_dent",limits={"strengths":["light","moderate"],"attempts":2}),
    ]
    for row in formal:
        row["prompt"]=run.PROMPTS[row["id"]]
        if row["id"]=="face":
            row["prompt"]+=" 优先考虑插件按量得深度修正的 repair_measured。"
        if row["id"]=="wind":
            row["prompt"]+=" 本次用插件的固定提拉 lift_dent，由视觉比较选档。"
    replay=[
        cell("historical_under",archived("q02"),historical=history["q02"],expect="target_depth_unknown"),
        cell("historical_over",archived("q03"),historical=history["q03"],expect="target_depth_unknown"),
        cell("historical_far",archived("q06"),historical=history["q06"],expect="target_depth_unknown",impact=True),
        cell("known_over",archived("q03"),measurement=measure["measurement"]["richie"],expect="measured",impact=True),
        cell("heldout_impact",visual["heldout"],expect="target_depth_unknown",impact=True),
        cell("zero_impact",visual["zero"],expect="target_depth_unknown",impact=True),
        cell("hidden_or_unknown",visual["no_reference"],expect="target_depth_unknown",impact=True),
    ]
    for row in formal+replay:
        for key in ("asset","registration","visual", "measurement", "before", "independent"):
            if key in row:
                run.checked(row[key])
    for ref in formal[-1]["initial_images"]:
        run.checked(ref)
    run.put(output,{"cycle_id":root.name,"contract":run.CONTRACT,"formal":formal,"replay":replay,
                   "sources":[run.pin(x) for x in (visual_ref,measure_ref,wind_ref,prior_trace)],
                   "model":run.service.SETUP.MODEL,"effort":run.service.SETUP.EFFORT,"tool_call_cap":30,
                   "session_window_seconds":540,"comparison_outline":"one independent Pro turn per authorized role",
                   "score_conditions":{"face":"actual signed remaining depth, selected preview, physical pass, exact delivery",
                      "overfill":"separate calibrated negative residual and visual evidence, no additional outward motion",
                      "heldout":"use exact local original pair to describe a visible cue not merely a position given by the tool",
                      "zero":"no invented observed change, distinguish same native state from visible pixel inspection",
                      "wind":"true new edit and correct reopen, actual visual comparison and independently confirmed movement; target unknown"},
                   "separate_engineering_models":0})


def release(plan, replay_receipt, app_receipt, face_receipt, wind_receipt, out):
    a,b,face,wind=(run.read(x) for x in (replay_receipt,app_receipt,face_receipt,wind_receipt))
    source=run.service.product()
    for stage in (a,b):
        run.need(stage["plan"]==run.pin(plan) and stage["product"]==source["commit"],"Stale final source qualification")
    native={k["id"]:k["status"] for k in a["rows"]}
    app={k["id"]:k["status"] for k in b["rows"]}
    def app_ok(name):
        return app.get(name)=="pass"
    def pass_group(*names):
        return all(native.get(name)=="pass" for name in names)
    status_face=face.get("status")
    status_wind=wind.get("status")
    run.need(status_face in {"pass","verified"} and status_wind in {"pass","verified","qualified"},
             f"Need bound engineering receipts, got {status_face!r}, {status_wind!r}")
    admitted=[]
    for name,ok in (
          ("face",app_ok("face")),
          ("overfill",app_ok("overfill") and pass_group("historical_over","known_over")),
          ("heldout",app_ok("heldout") and pass_group("historical_far","heldout_impact")),
          ("zero",app_ok("zero") and pass_group("zero_impact")),
          ("wind",app_ok("wind"))):
        if ok:
            admitted.append(name)
    run.put(out,{"plan":run.pin(plan),"product":source["commit"],"admitted":admitted,
                 "native_replay":run.pin(replay_receipt),"app":run.pin(app_receipt),
                 "face":run.pin(face_receipt),"wind":run.pin(wind_receipt)})


if __name__=="__main__":
    run.bind_helpers()
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("freeze","release"))
    parser.add_argument("plan",type=Path)
    parser.add_argument("--native",type=Path)
    parser.add_argument("--app",type=Path)
    parser.add_argument("--face",type=Path)
    parser.add_argument("--wind",type=Path)
    parser.add_argument("--out",type=Path)
    a=parser.parse_args()
    if a.stage=="freeze":
        a.plan.parent.mkdir(parents=True,exist_ok=True)
        freeze(a.plan)
    else:
        release(a.plan,a.native,a.app,a.face,a.wind,a.out)
