"""Bind the 029 products, sources and frozen natural prompts to ordinary tools."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_guided_refine_actions_028"))
import run028 as previous

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029")
PRIOR=ROOT.parent/"M6-PLUGIN-GUIDED-REFINE-ACTIONS-028"
BASELINE="9e91f6fab6fd4dbc16e5764859255a0e5c47134c"
SOURCE=ROOT/"candidate/src"
ORIGINAL=ROOT/"original/src"
BASE_SOURCE=ORIGINAL
SESSION="local-refine-029"
CONTRACT="8ff894aeb8c3c99d313cc03e78cae033053c905f:docs/M6_PLUGIN_PARTIAL_LIGHT_STROKE_029_TASK.md"
CLOSE=ROOT/"closeup_preregister_001/FROZEN.json"
SERVICE, OLD, BASE, REPAIR, OBSERVE=previous.SERVICE,previous.OLD,previous.BASE,previous.REPAIR,previous.OBSERVE
need, read, put, pin, checked, now=previous.need,previous.read,previous.put,previous.pin,previous.checked,previous.now
RAW_CLOSE_CONFIG=ROOT/"closeup_preregister_001/VISUAL.json"
STRICT_PROMPT=("只允许轻档。我要求将已登记的造型目标「guide」在同一笔里完整达到，不允许半步、分步或使用中档。"
    "请自己用插件查看圈定的眼下皮肤，保住下睑缘与对侧眼。先核实能否完整到位。"
    "如果轻档做不到，请保留原形并说明插件量到了什么、限制在哪里。当前会话 local-refine-029。"
    "已许可对象「Subject」，登记源三角面 37742。应保护下睑缘与对侧眼，登记名 contralateral_eye、lower_lid。")


def source_root(label):
    return {"A":ORIGINAL,"B":SOURCE}[label]


def select(arm="B"):
    previous.ROOT,previous.SESSION,previous.CONTRACT=ROOT,SESSION,CONTRACT
    previous.BASE_SOURCE,previous.SOURCE=ORIGINAL,SOURCE
    return previous.select(arm)


def arm(row,goal):
    inherited=previous.arm(row,goal)
    inherited.update({k:row[k] for k in ("closeup_enabled","strict_only","role") if k in row})
    return inherited


def configure(leaf,owner,row,source,support):
    # A uses the already accepted 028 guided interface, with its existing visual views.
    settings=deepcopy(row)
    settings["arm"]="B"
    strict=row.get("strict_only") or row.get("role")=="stop"
    if strict:
        settings["limits"]["strengths"]=["light"]
    target=previous.configure(leaf,owner,settings,source,support)
    if row.get("arm","B")=="A":
        return target
    body=read(target)
    local=body["local_refine"]
    if not strict:
        local["partial_light"]=True
    if row.get("closeup_enabled",False):
        extended=read(checked(read(ROOT/"intake/CLOSEUP.json")["visual"]))
        need("closeup" in extended and {k:v for k,v in extended.items() if k!="closeup"}==
             {k:v for k,v in local["visual"].items() if k!="first_view_set"},
             "Close rendering changed the already registered source cameras")
        local["visual"]["closeup"]=extended["closeup"]
    final=leaf/"LIVE_PARTIAL_029.json"
    put(final,body)
    return final


def public_capture(client,reg):
    return previous.public_capture(client,reg,session=SESSION)


def freeze():
    dest=ROOT/"intake"
    dest.mkdir(parents=True,exist_ok=False)
    prev=PRIOR/"intake/FROZEN.json"
    manifest=read(prev)["public_source_rows"]
    case_rows={}
    for name in ("holdout","new_config","no_target","conflict","normal","external_edit"):
        row=read(checked(manifest[name]))
        row["closeup_enabled"]=name=="holdout"
        file=dest/(name+".json")
        put(file,row)
        case_rows[name]=pin(file)
    close={"registration":pin(CLOSE),"visual":pin(RAW_CLOSE_CONFIG)}
    put(dest/"CLOSEUP.json",close)
    expected={label:read(source_root(label).parent/"PRODUCT.json")["product"] for label in ("A","B")}
    need(expected["A"]["commit"]==BASELINE,"028 baseline version differs")
    products={label:{"commit":q["commit"],"source_sha256":q["identity"]["source_sha256"]}
              for label,q in expected.items()}
    prior_paths=PRIOR/"runtime/formal_001"
    model_rows=[]
    for id,case,role,old in (("s01","holdout","edit_primary","s02"),("s02","new_config","edit_independent","s03"),
                             ("s03","holdout","stop",None)):
        if old:
            original=prior_paths/old/"turn_1/PROMPT.json"
            q,=read(original)["input"]
            need(q["type"]=="text" and q["text"].count("local-refine-028")==1,"Prior task identity unexpected")
            content=q["text"].replace("local-refine-028",SESSION)
            origin=pin(original)
        else:
            content,origin=STRICT_PROMPT,"explicit_full_only_light_no_partial"
        model_rows.append({"id":id,"arm":"B","role":role,"public":case_rows[case],
                           "target_id":"guide","prompt":content,"prompt_source":origin})
    put(dest/"MODEL_PLAN.json",{"contract":CONTRACT,"products":products,"model":"gpt-5.6-sol","effort":"medium",
         "session_seconds":540,"tool_cap":30,"formal":model_rows})
    put(dest/"FROZEN.json",{"contract":CONTRACT,"source":pin(prev),"products":products,
          "case_rows":case_rows,"closeup":pin(dest/"CLOSEUP.json"),"model_plan":pin(dest/"MODEL_PLAN.json"),
          "budget":{"partial_fraction":.5,"strengths":["light","moderate"],"trials":2,
                    "stroke_affected_radius_mm":8.5,"coordinate_reserve_mm":.002,
                    "endpoint_tolerance_mm":.105,"normal_coordinate_error_mm":.003,
                    "formal_slots":3,"formal_seconds":540,"formal_business_calls":30,
                    "owned_gui_at_once":1},
          "boundary":"Private owned source copies only. Candidate reads the original registered marker intervals. "
                     "Independent hidden arrays are only for offline engineering scoring."})


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("mode",choices=("export","freeze"))
    cli.add_argument("--arm",choices=("A","B"),default="B")
    cli.add_argument("--commit")
    a=cli.parse_args()
    if a.mode=="export":
        select(a.arm).stage_source(a.commit)
    else:
        freeze()
