"""Freeze the 030 source families and launch the exact ordinary products."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_partial_light_stroke_029"))
import run029 as previous

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030")
RUNS=ROOT.parent
PRIOR="c760edc1c2c3807270ba58c490ea76aaf32fbcb9"
BASELINE="df9d757a2921e96e16d71efd45ce5bfb639f4435"
CONTRACT="237c1b61b75e7da4ab0b583c4217c520a868a669:docs/M6_PLUGIN_REFINE_KEEP_CENTER_030_TASK.md"
SOURCE=ROOT/"candidate/src"
ORIGINAL=ROOT/"original/src"
BASE_SOURCE=ORIGINAL
SESSION="local-refine-030"
A23=RUNS/"M6-PLUGIN-DENT-MEASURE-AND-VIEW-023"
A24=RUNS/"M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024"
A25=RUNS/"M6-PLUGIN-REFINE-VISIBLE-CHANGE-025"
OLD_MODEL_025=A25/"runtime/formal_001/s05/ACTUAL_DELIVERY.json"
BASE, REPAIR, OLD, SERVICE=previous.BASE,previous.REPAIR,previous.OLD,previous.SERVICE
need,read,put,pin,checked,now=previous.need,previous.read,previous.put,previous.pin,previous.checked,previous.now
STD=previous.previous.previous.prior
CASES=("face","richie")


def src(arm):
    return {"A":ORIGINAL,"B":SOURCE}[arm]


def select(arm="B"):
    previous.ROOT,previous.SOURCE,previous.ORIGINAL=ROOT,SOURCE,ORIGINAL
    previous.SESSION,previous.CONTRACT=SESSION,CONTRACT
    return previous.select(arm)


def arm(public,measured=True,**fields):
    row={k:public[k] for k in ("id","asset","registration","visual")}
    if measured and "measurement" in public:
        row["measurement"]=public["measurement"]
    return {**row,"session":SESSION,"limits":{"strengths":["moderate"],"attempts":2},
            "goal":"repair_measured" if measured else "lift_dent",**fields}


def configure(leaf,owner,row,source,support):
    settings=deepcopy(row)
    normal=OLD.config(leaf,owner,settings,source,support)
    spec=read(normal)
    edit=spec["local_refine"]
    edit["visual"]["first_view_set"]="visible_change"
    if row.get("permission") is not None:
        edit["regional_permission"]=row["permission"]
    if row.get("regional_visual") is not None:
        edit["regional_visual"]=read(checked(row["regional_visual"]))
    output=leaf/"LIVE_KEEP_CENTER_030.json"
    put(output,spec)
    return output


def public_capture(client,reg):
    return previous.previous.public_capture(client,reg,session=SESSION)


def source_rows():
    face=read(A25/"face_engineering_001/FROZEN.json")["row"]
    plan=A23/"intake/FINAL_MEASUREMENT_PLAN.json"
    pre=read(plan)
    richie=next(row for row in pre["rows"] if row["id"]=="richie_s21_samepose")
    richie={**richie,"visual":pin(A23/"view_settings/RICHIE_VISUAL.json")}
    samples=read(A23/"measurement_assets_002/QUALIFIED_INPUTS.json")
    rows={}
    for name,old,state,normal,extra in (("face",face,"s61","s86",3.60),("richie",richie,"s21","s40",.85)):
        row={k:old[k] for k in ("asset","registration","visual","measurement")}
        reg=read(checked(row["registration"]))
        for artifact in row.values():
            checked(artifact)
        rows[name]={**row,"id":name,"authorized_transition_native_vertices":reg["transition_vertices"],
            "max_extra_total_mm":extra,"old_original_native":samples[name][state]["reader"],
            "score_normal_native":samples[name][normal]["reader"],
            "selected_origin":"025 actual Pro-selected draft" if name=="face" else "030 engineering medium baseline"}
    return rows


def freeze_inputs():
    dest=ROOT/"intake"
    dest.mkdir(parents=True,exist_ok=False)
    rows={}
    for k,v in source_rows().items():
        put(dest/(k+".json"),v)
        rows[k]=pin(dest/(k+".json"))
    put(dest/"INPUTS.json",{"contract":CONTRACT,"original_product":BASELINE,"implementation_start":PRIOR,
          "case_rows":rows,"historical_face_model":pin(OLD_MODEL_025),
          "threshold_mm":.105,"independent_error_mm":.003,"expected_gains":{"face":14,"richie":1},
          "extra_budgets_mm":{"face":3.60,"richie":.85},"peak_mm":1.02,"slope":.55,
          "model":"gpt-5.6-sol","effort":"medium","model_turn_s":540,"business_calls_per_turn":30,
          "writes_per_scope":2,
          "boundary":"Original registered active medium and explicitly permitted native transition vertices. "
                     "Old complete brush support and permanent/exterior boundaries remain fixed. "
                     "The whole accepted reference is provided to both real operations."})


def product_pin(side):
    value=read(src(side).parent/"PRODUCT.json")["product"]
    return {"commit":value["commit"],"source_sha256":value["identity"]["source_sha256"]}


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("phase",choices=("export","freeze"))
    cli.add_argument("--arm",choices=("A","B"),default="B")
    cli.add_argument("--commit")
    a=cli.parse_args()
    if a.phase=="export":
        select(a.arm).stage_source(a.commit)
    else:
        freeze_inputs()
