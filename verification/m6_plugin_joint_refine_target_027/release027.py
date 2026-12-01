"""Release only the gates established by real 027 outputs."""
from __future__ import annotations

import argparse
from pathlib import Path

from run027 import ROOT, checked, need, pin, put, read


def seal(qualification):
    model = ROOT/"intake/MODEL_PLAN.json"
    app=read(qualification)
    need(app["status"]=="pass" and app["model_sessions"]==0 and app["plan"]==pin(model),
         "The exact real client qualification has not passed")
    views=ROOT/"engineering/live_002"
    controls=("normal","conflict","no_target","shared_infeasible","external_edit")
    receipts={k:read(views/k/"RESULT.json") for k in controls}
    need(all(receipts[k]["status"]=="kept_original" and receipts[k]["rejection_expected"] for k in controls[:3])
         and receipts["shared_infeasible"]["status"]=="denied_infeasible_and_original_restored"
         and receipts["external_edit"]["status"]=="denied_external_change", "A required no-write control failed")
    score={k:read(ROOT/"scoring"/k/"QUALITY.json") for k in ("face","holdout","new_config")}
    need(score["face"]["status"]==score["holdout"]["status"]=="pass", "Both mandatory endpoint grades are required")
    passed={r["id"] for r in app["slots"] if r["status"]=="pass"}
    ids=["s01","s02"]
    engineering={"s01":pin(ROOT/"scoring/holdout/QUALITY.json"),"s02":pin(views/"no_target/RESULT.json")}
    if "s03" in passed and score["new_config"]["status"]=="pass":
        ids.append("s03")
        engineering["s03"]=pin(ROOT/"scoring/new_config/QUALITY.json")
    source = read(checked(read(ROOT/"intake/RECOVERY.json")["final_candidate"]))
    expected = {"commit":source["commit"],"source_sha256":source["product"]["identity"]["source_sha256"]}
    need(app["product"]==expected,"Real client did not use final candidate")
    put(ROOT/"intake/FORMAL_RELEASE.json",{"status":"pass","plan":pin(model),"product":expected,
            "qualification":pin(qualification),"admitted":ids,"engineering":engineering,
            "additional_engineering":{"face":pin(ROOT/"scoring/face/QUALITY.json"),
                **{name:pin(views/name/"RESULT.json") for name in controls}}})


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("qualification",type=Path)
    seal(cli.parse_args().qualification)
