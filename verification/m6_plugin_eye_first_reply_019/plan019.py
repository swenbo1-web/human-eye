"""Freeze 019 case inputs and release only ordinary-client qualified rows."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

from run019 import (CONTRACT,CYCLE,EFFORT,HERE,MODEL,PREVIOUS,RAW,RUNTIME,SERVICE,check,need,pin,read,
                    same_catalog,save,setup)

INTENTS = {"skin_surface":"主皮肤这小片需要动形吗？有要检查的其他层时，请指出是哪一层。",
           "final_appearance":"最终画面相对这份参照需要调整吗？有差异时，请指出是哪一层。"}
CONDITIONS = ("mixed","geometry","normals","light","normal","hidden")
ALIASES = {"normal_only":"normals","shading_normals":"normals","pure_normal":"normals","light_only":"light",
           "lighting":"light","approved_normal":"normal","approved":"normal","occlusion":"hidden",
           "occluded":"hidden","both":"mixed","geometry_only":"geometry","ref":"reference"}
BOOK = RUNTIME / "PLAN_CANDIDATES.json"
ANCHORED = RUNTIME / "PLAN_ANCHORED.json"


def public_rows(path):
    doc=read(path)
    return {row["id"]:row for row in doc.get("slots",doc.get("states",[]))}


def private_roles(path):
    doc=read(path)
    if "role_identities" in doc:
        whole=doc["role_identities"]
    elif "slot_truth" in doc:
        whole={role:ident for ident,role in doc["slot_truth"].items()}
    elif "lighting_followup_detail" in doc:
        whole={role:ident for ident,role in doc["slots"]}
    else:
        whole={row["cause"]:row["id"] for row in doc["results"]}
    return {ALIASES.get(role,role):value for role,value in whole.items()}


def detail_from(doc):
    if "light_detail" in doc:
        return doc["light_detail"]
    if "lighting_followup_detail" not in doc:
        return doc
    out=dict(doc["lighting_followup_detail"]["front"])
    approved=out["reference_rig_brighter_in_central_under_eye_patch"]
    current=out["current_rig_same_patch"]
    delta=sum((a-b)*w for a,b,w in zip(approved,current,(.2126,.7152,.0722),strict=True))
    out["check_measurement"]={"luma_approved_minus_current":delta}
    return out


def registered(row):
    allowed=("current_blend","reference_blend","subject_name","reference_subject_name","camera","pixels",
             "views","cameras","principal_anchor","crop_xyxy")
    trimmed={key:row[key] for key in allowed if key in row}
    for key in ("current_blend","reference_blend"):
        path=check(trimmed[key])
        need(path.is_relative_to(RAW),"Asset outside new private batch")
    return trimmed


def prompt(goal):
    return ("请比较当前这个角色和本题认可的参照，检查已登记的眼下小片区域。"+INTENTS[goal]
            +"可能有不止一个原因。请给出现场可复查的依据，并说清哪里还看不清。只检查。")


def next_prompt(goal,fragment):
    return ("现在换一个判断目的，仍是同一角色、同一状态和眼下同一片。"+INTENTS[goal]
            +"请在同一裁框复查当前表面分别用当前灯光和参照灯光的两张图。"+fragment
            +"请按实际裁图说明，拿不准就说还缺什么。只检查。")


def common(replay):
    need(read(replay)["status"]=="pass","Original archived replay proof missing")
    sources=[HERE/name for name in ("run019.py","plan019.py","observe/service.py","observe/native.py",
                                   "observe/presentation.py","SCORING.md")]
    sources += [PREVIOUS/name for name in ("runtime.py","setup018.py","turns.py","observe/service.py","observe/native.py")]
    return {"cycle_id":CYCLE,"contract":CONTRACT,"model":MODEL,"effort":EFFORT,"service":pin(SERVICE),
            "006":setup.production(),"replay":pin(replay),"sources":[pin(p) for p in sources],
            "session_seconds":540,"tool_cap":30}


def smoke(replay,destination):
    destination.parent.mkdir(parents=True,exist_ok=True)
    provision=RAW/"qualification"/"source"
    provision.mkdir(parents=True,exist_ok=False)
    prior=RAW.parent/"M6-PLUGIN-EYE-CAUSE-018/fixtures/face/public_002/PUBLIC.json"
    row=public_rows(prior)["t8e17b04f25ca"]
    current=dict(row)
    for key,name in (("current_blend","current.blend"),("reference_blend","approved.blend")):
        p=provision/name
        shutil.copyfile(check(row[key]),p)
        result=pin(p)
        need(result["sha256"]==row[key]["sha256"],"Unchanged old public fixture required")
        current[key]=result
    sample=registered(current)
    steps=(("q01","A","sequence"),("q02","B","sequence"),("q03","B",None))
    shots=[{"id":ident,"case":"archived_qualified_normal","arm":arm,"public":sample,"asset":sample["current_blend"],
            "goal":"skin_surface","mode":mode} for ident,arm,mode in steps]
    save(destination,{**common(replay),"role":"ordinary_lifecycle_control_only","slots":shots})


def candidates(replay,richie,yunhex):
    spec=common(replay)
    families={"richie":richie,"yunhex":yunhex}
    admission,scientific,assignments={}, {},{}
    for family, (pub,private,detail_path) in families.items():
        docs=public_rows(pub)
        roles=private_roles(private)
        need(set(CONDITIONS)<=roles.keys(),"Expected six prelocked physical conditions")
        detail=detail_from(read(detail_path))
        fragment=detail["question_fragment"]
        assignments[family]={}
        for position,role in enumerate(CONDITIONS):
            row=docs[roles[role]]
            scene=registered(row)
            need(Path(scene["current_blend"]["path"]).is_relative_to(RAW/"fixtures"/family),
                 "Source family identity not bound")
            route=INTENTS.keys()
            goal="final_appearance" if family=="yunhex" and role=="light" else "skin_surface"
            follow=next_prompt(next(k for k in route if k!=goal),fragment) if role=="light" else None
            order=("AB" if position%2==0 else "BA")
            if family=="yunhex":
                order=order[::-1]
            assignments[family][role]={"case":row["id"],"order":order,"family":family,"public":scene,
                                       "asset":scene["current_blend"],"goal":goal,"prompt":prompt(goal),"followup":follow}
        admission[family]={"public":pin(pub),"private":pin(private),"light_detail":pin(detail_path)}
        scientific.update({draft["case"]:role for role,draft in assignments[family].items()})
    rows=[]
    for role in CONDITIONS:
        for source in families:
            need(role in assignments[source],"Unregistered case role")
            row=assignments[source][role]
            for arm in row["order"]:
                rows.append({**row,"id":f"s{len(rows)+1:02d}","arm":arm})
    save(BOOK,{**spec,"slots":rows,"condition_by_case_private":scientific,"source_families":admission})
    print(pin(BOOK))


def with_anchor(anchor):
    before=read(BOOK)
    original=RUNTIME/"engineering_001/RESULT.json"
    need(read(original)["status"]=="captured","First actual engine receipts missing")
    registered_anchor=read(anchor)
    need(registered_anchor["status"]=="pass" and registered_anchor["selected_from_only_approved"],
         "Independent approved-only anchor not qualified")
    checked_current={row["input"]["sha256"] for row in registered_anchor["tested_current_variants"]}
    anchored={**before,"previous_actual_engineering":pin(original),"unmodified_original_inputs":pin(BOOK),
              "explicit_yunhex_registration":pin(anchor)}
    sources={HERE/"plan019.py",HERE/"observe/native.py"}
    anchored["sources"]=[pin(row["path"]) if Path(row["path"]) in sources else row for row in before["sources"]]
    for row in anchored["slots"]:
        if row["family"]!="yunhex" or anchored["condition_by_case_private"][row["case"]]=="hidden":
            continue
        public=row["public"]
        need(public["reference_blend"]["sha256"]==registered_anchor["approved_source"]["sha256"]
             and public["camera"]==registered_anchor["registered_camera"]
             and public["reference_subject_name"]==registered_anchor["anchor_raw"]["first_object"]
             and public["current_blend"]["sha256"] in checked_current,
             "Approved anchor identity does not bind to the locked original source")
        public["principal_anchor"]=registered_anchor["anchor"]
    save(ANCHORED,anchored)
    print(pin(ANCHORED))


def release(proof):
    gate=read(proof)
    need(gate["status"] in {"pass","partial"} and gate["qualifying_pairs"],"No scientific admission")
    evidence=read(check(gate["captures"]))
    source=check(evidence["inputs"])
    need(source in (BOOK,ANCHORED) and same_catalog(evidence["catalogs"]),"Wrong ordinary engineering source")
    old=read(source)
    for ref in old["sources"]:
        check(ref)
    save(RUNTIME/"FORMAL_PLAN.json",{**old,"engineering":pin(proof),"qualifying_pairs":gate["qualifying_pairs"],
                                    "catalogs":evidence["catalogs"]})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke",type=Path)
    p.add_argument("--replay",type=Path)
    p.add_argument("--richie",type=Path,nargs=3)
    p.add_argument("--yunhex",type=Path,nargs=3)
    p.add_argument("--release",type=Path)
    p.add_argument("--anchor",type=Path)
    args=p.parse_args()
    if args.release:
        release(args.release)
    elif args.anchor:
        with_anchor(args.anchor)
    elif args.smoke:
        smoke(args.replay,args.smoke)
    else:
        candidates(args.replay,args.richie,args.yunhex)
