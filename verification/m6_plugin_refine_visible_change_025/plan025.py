"""Freeze ordinary 025 cases and validate actual transmitted default and re-reads."""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image
import run025 as run


def row(key,case,arm,native,**more):
    return {**native,"id":key,"case":case,"arm":arm,"session":run.SESSION,**more}


def freeze(out):
    root=run.ROOT
    matrix=root/"prior025/REPLAY_INPUTS.json"
    inputs=run.read(matrix)
    engineering=[]
    ids={}
    fixtures=inputs["historical_replays"]
    for case in ("023_q08","024_heldout","024_zero","023_q07","024_overfill"):
        native=fixtures[case]
        key=tuple(native[k]["sha256"] for k in ("asset","before","registration","visual"))
        if key not in ids:
            ids[key]=f"g{len(ids)+1:02}"
            engineering += [row(ids[key]+arm.lower(),case,arm,native) for arm in "AB"]
    case_links={case: ids[tuple(native[k]["sha256"] for k in ("asset","before","registration","visual"))]
                for case,native in fixtures.items()}
    face_freeze=root/"face_engineering_001/FROZEN.json"
    face=run.read(face_freeze)["row"]
    face={k:face[k] for k in ("asset","registration","visual","measurement")}
    source=run.last.ROOT.parent/"M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024"
    prior_light=source/"measured_face_engineering_002/face_measured/PREVIEW.json"
    pv=run.read(prior_light)["business"]
    face_slot=row("s05","face","B",face,mode="face",goal="repair_measured",
        limits={"strengths":["light","moderate"],"attempts":2},
        prior_light={k:pv[k] for k in ("shape_key_coordinate_sha256","evaluated_geometry_sha256","base_geometry_sha256")},
        prompt=run.FACE_PROMPT)
    engineering.append({**face_slot,"id":"faceb"})
    hold=inputs["formal_cases"]
    series=(("s01","outside","A",hold["sample_41"]),("s02","outside","B",hold["sample_41"]),
            ("s03","zero","B",hold["sample_92"]),("s04","zero","A",hold["sample_92"]))
    consumer=[row(key,case,arm,native,prompt=run.PROMPT) for key,case,arm,native in series]+[face_slot]
    for r in engineering+consumer:
        for k in ("asset","before","registration","visual","measurement","independent"):
            if k in r:
                run.checked(r[k])
    run.put(out,{"cycle":root.name,"contract":run.CONTRACT,"baseline":run.BASELINE,
        "engineering":engineering,"historical_rows":case_links,"formal":consumer,"prior_inputs":run.pin(matrix),
        "face_input":run.pin(face_freeze),"accepted_024_light":run.pin(prior_light),
        "existing_model":run.service.SETUP.MODEL,"effort":run.service.SETUP.EFFORT,
        "per_turn_tool_cap":30,"per_turn_seconds":540,
        "study_rule":{
            "outside":"Need actual change crop and correct local evidence or supported visual uncertainty, not merely repeated native facts.",
            "zero":"Need plausible absence of change limited to coverage of evidence, including whole-face or pinned-pose geometry and corresponding views. Eye equality alone insufficient.",
            "face":"From truly existing light draft to one permitted new strength, not accumulated. Independent readback of actual selection. May stop when justified."
        },"model_plan":"AB then BA, one model turn per predefined slot; Face separate"})


def normalized(rows):
    d={}
    for row in rows.values():
        for state in ("before","preview") if row["state"]=="shared" else (row["state"],):
            d[row["view"],state]=row
    return d


def image_equal(a,b):
    p,q=(run.checked(x["file"]) for x in (a,b))
    with Image.open(p) as before,Image.open(q) as after:
        return before.mode==after.mode and before.size==after.size and before.tobytes()==after.tobytes()


def counts(result):
    return {k:len(x["images"]) for k,x in zip(("default","all","impact"),result["views"])}


def same_camera(first,second):
    return first["camera"]==second["camera"] and first["dimensions"]==second["dimensions"]


def matching_views(primary,other):
    edges=normalized(primary["images"])
    expect=normalized(other["images"])
    run.need(set(edges)==set(expect),"Both explicit reads have different source roles")
    for k in edges:
        a,b=edges[k],expect[k]
        run.need(same_camera(a,b) and a["evaluated_geometry_sha256"]==b["evaluated_geometry_sha256"] and
                 a["sha256"]==b["sha256"], "Original complete or impact image changed across products")


def validate_first(base,fresh):
    for k in ("base_geometry_sha256","evaluated_geometry_sha256","camera_registration_sha256","side_guide"):
        run.need(base["views"][0]["body"][k]==fresh["views"][0]["body"][k],"Default source binding differs")
    first,all_views,impact=fresh["views"]
    meta=first["body"]["visible_change"]
    references={**normalized(all_views["images"]),**normalized(impact["images"])}
    current=normalized(first["images"])
    for role,row in current.items():
        exact=references[role]
        run.need(same_camera(row,exact) and image_equal(row,exact),"Default role changed original RGB or camera")
        bound=row["state_bindings"][role[-1]] if row["state"]=="shared" else row
        run.need(bound["evaluated_geometry_sha256"]==exact["evaluated_geometry_sha256"],
                 "Shared role re-used the wrong state")
        if row["state"]=="shared":
            run.need(bound["sha256"]==exact["sha256"], "A shared source does not point to the true encoded original")
    classification=meta["classification"]
    if base["case"]=="024_heldout":
        run.need(classification=="outside_local_frames_witnessed" and
                 list(first["images"])[:2]==["impact_before","impact_preview"],
                 "Outside movement was not prioritised as the first exact pair")
    if base["case"] in ("023_q08","023_q07","024_zero"):
        run.need(classification=="same_in_registered_studio_views" and len(first["images"])==3
                 and all(row["state"]=="shared" for row in first["images"].values()),
                 "Zero proof did not offer limited whole-face evidence and exact de-duplication")
    matching_views(base["views"][1],all_views)
    matching_views(base["views"][2],impact)
    return {"kind":classification,"actual_default_counts":{"A":counts(base),"B":counts(fresh)},
            "transferred_bytes":{"A":base["views"][0]["payload_bytes"],"B":first["payload_bytes"]},
            "default_client_ns":{"A":base["views"][0]["client_wait_ns"],"B":first["client_wait_ns"]},
            "shape_identity_equal":True,"explicit_originals_equal":True,"default_role_pixels_equal_originals":True,
            "default_work":{"A":base["views"][0]["body"].get("work"),"B":first["body"].get("work")},
            "description":meta}


def gate(plan,qualification,face,live,out):
    cfg,q,physical,live_guard=map(run.read,(plan,qualification,face,live))
    run.need(q["plan"]==run.pin(plan),"Preflight used another freeze")
    rows={r["id"]:r for r in q["rows"]}
    records={}
    for key in sorted(set(cfg["historical_rows"].values())):
        a,b=(rows.get(key+s) for s in "ab")
        if not a or not b or a["status"]!="pass" or b["status"]!="pass":
            records[key]={"status":"unqualified","reason":"App capture failed"}
            continue
        try:
            run.need(run.checked(a["catalog"]).read_bytes()==run.checked(b["catalog"]).read_bytes(),
                     "Model-visible product catalogs differ")
            records[key]={"status":"pass",**validate_first(a,b)}
        except (OSError,ValueError,KeyError) as e:
            records[key]={"status":"unqualified","reason":str(e)}
    box=cfg["historical_rows"]["024_heldout"]
    zero=cfg["historical_rows"]["024_zero"]
    admitted=[]
    live_ok=live_guard.get("status")=="pass"
    if live_ok and all(r["status"]=="pass" for r in records.values()):
        admitted.extend(("s01","s02","s03","s04"))
    if live_ok and rows.get("faceb",{}).get("status")=="pass" and physical.get("model_gate") is True:
        admitted.append("s05")
    run.put(out,{"plan":run.pin(plan),"ordinary":run.pin(qualification),"face_engineering":run.pin(face),
                 "products":q["products"],"admitted":admitted,"live_guard":run.pin(live),"history_checks":records,
                 "formal_started":0,"status":"pass" if len(admitted)==5 else "partial" if admitted else "fail"})


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("stage",choices=("freeze","release"))
    cli.add_argument("plan",type=Path)
    cli.add_argument("--app",type=Path)
    cli.add_argument("--face",type=Path)
    cli.add_argument("--live",type=Path)
    cli.add_argument("--out",type=Path)
    a=cli.parse_args()
    if a.stage=="freeze":
        a.plan.parent.mkdir(parents=True,exist_ok=True)
        freeze(a.plan)
    else:
        gate(a.plan,a.app,a.face,a.live,a.out)
