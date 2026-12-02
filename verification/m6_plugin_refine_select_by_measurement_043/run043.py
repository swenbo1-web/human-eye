"""Frozen two-outcome ordinary runtime and native proof for 043."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import traceback

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_selected_draft_compare_042"))
import run042 as previous

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECT-BY-MEASUREMENT-043")
PRIOR=previous.ROOT
A="51ec9456fa736a6e520dfdedf0bacfa5be3fa341"
B="a1a19f3dda03c720c2b4031c96ce170af23dc59b"
PARENT="e5ac964ccdffe8e100d273ff2e563157739abafd"
DESIGN="5f9e0892ca225ead4bf4e6e7dfe30a088e4c13c0"
CONTRACT=DESIGN+":docs/M6_PLUGIN_REFINE_SELECT_BY_MEASUREMENT_043_TASK.md"
BLOB="84e381d6eb4ed37cc0c5e29a22138a495dbcd52d"
SESSION="local-refine-043"
MODEL="gpt-5.6-sol"
FROZEN=ROOT/"intake/FROZEN.json"
ORDER=("s01","s02","s03","s04")
ASSIGNMENTS=dict(zip(ORDER,(("A","previous"),("B","previous"),("B","original"),("A","original")),strict=True))
FIRST=("在标好的风持眼下皮肤先试轻微档，保住下眼睑、对侧眼和圈外。请看这稿的斜侧和全脸，"
       "把它留在当前预览里，先别另存。我看完再告诉你怎么比。")
TEMPLATE=("现在换成轻档试一下，也看同机位的斜侧和全脸。选稿条件是眼下 7 毫米宽的横截面，"
          "相对指定起点变浅 0.20 到 0.30 毫米。这次的比较起点是{}。满足就另存现在的轻档，"
          "否则撤回到刚才的轻微稿，确认恢复后另存轻微稿。告诉我比上一稿和比修前分别变了多少、"
          "眼睑有没有被动到，以及照片里你实际能看清什么。比较或保护没核清就先停手，不另存。")
BASELINES={"previous":"刚才的轻微稿","original":"这次开始前的未修原形"}
P,PREV=previous.P,previous.PREV
BASE,REPAIR,TOOL=previous.BASE,previous.REPAIR,previous.TOOL
SERVICE=PREV.SERVICE
read,put,pin,checked,need,now=previous.read,previous.put,previous.pin,previous.checked,previous.need,previous.now
ordinary_responses=PREV.prior.ordinary_responses


def freeze():
    proof=subprocess.check_output(["git","rev-parse",CONTRACT],cwd=HERE.parents[1],text=True).strip()
    need(proof==BLOB,"The file differs from the approved immutable contract")
    archived=read(PRIOR/"intake/FROZEN.json")
    FROZEN.parent.mkdir(parents=True,exist_ok=False)
    first=FROZEN.parent/"TURN_1.txt"
    first.write_bytes(FIRST.encode("utf-8"))
    pairs={}
    for key,(arm,basis) in ASSIGNMENTS.items():
        dest=FROZEN.parent/(key+"_TURN_2.txt")
        dest.write_bytes(TEMPLATE.format(BASELINES[basis]).encode("utf-8"))
        pairs[key]={"arm":arm,"basis":basis,"first":pin(first),"followup":pin(dest)}
    put(FROZEN,{"cycle":ROOT.name,"contract":CONTRACT,"contract_blob":BLOB,"parent":PARENT,
        "products":{"A":A,"B":B},"orders":ORDER,"slots":pairs,"first_common":pin(first),
        "assets":archived["assets"],"registered_fixture":archived["registered_fixture"],"limits":archived["limits"],
        "frozen_041_doses":archived["frozen_041_doses"],"original_042_independent":pin(PRIOR/"independent/FROZEN_ORACLE.json"),
        "reference_manifest":pin(PRIOR/"RAW_INVENTORY.json"),"stage_measurement_uncertainty_mm":.008,
        "target_interval_mm":[.20,.30],"number_of_formal_slots":4,
        "per_slot_caps":{"wall_seconds":540,"ordinary_business_attempts":30},
        "approved_existing_model":MODEL,"reasoning":"medium","new_paid_calls":0,
        "expected":{"previous":"light","original":"subtle"},"artistic_choice":None,"deployment":False})


def initialize():
    previous.ROOT,previous.FROZEN,previous.CONTRACT,previous.SESSION,previous.A=ROOT,FROZEN,CONTRACT,SESSION,A
    previous.init()


def row(slot_id):
    data=read(FROZEN)
    arm,basis=ASSIGNMENTS[slot_id]
    fixed=data["slots"][slot_id]
    first,second=(checked(fixed[k]).read_bytes().decode("utf-8") for k in ("first","followup"))
    need(first==FIRST and second==TEMPLATE.format(BASELINES[basis]) and (fixed["arm"],fixed["basis"])==(arm,basis),
         "Frozen scheduled question or arm drift")
    return {"id":slot_id,"arm":arm,"basis":basis,"family":"wind","session":SESSION,
            "prompt":first,"followup":second,"goal":"lift_dent","condition":"open",
            "limits":data["limits"],**data["assets"]["wind"]}


@contextmanager
def slot(slot_id,leaf):
    initialize()
    wanted=row(slot_id)
    with PREV.slot("wind_open_subtle",leaf,arm=wanted["arm"]) as info:
        host=info["owner"]
        reg=info["registration"]
        witness=P.qa_layer(info,leaf,"FIRST_LAYER_STOCK",None)
        P.check_setup(witness,reg,"open")
        info["row"]=wanted
        yield info


def current(info,leaf,tag):
    return BASE.probe(info["owner"],leaf,tag,info["registration"]["object_name"])


def oracle_artifacts(dose):
    data=read(FROZEN)["frozen_041_doses"][dose]
    return read(checked(data["case"]))["trial"]


def identify_digest(s):
    for dose in ("subtle","light"):
        if s==oracle_artifacts(dose)["evaluated_geometry_sha256"]:
            return dose
    return None


def certify_native(leaf,info,native,dose):
    source=checked(read(FROZEN)["frozen_041_doses"][dose]["actual_trial"])
    with np.load(native,allow_pickle=False) as new, np.load(source,allow_pickle=False) as old:
        matching=all(np.array_equal(new[key],old[key]) for key in ("world","local","triangles","matrix"))
    points=PREV.geometry(leaf,info["registration"],native)
    return {"matches_041_native":matching, "artifact":pin(native), "motion":points,
            "geometry_protected":not points["protection_broken"] and
              not points["nonpositive_orientation_triangles"] and not points["degenerate_orientation_triangles"]}


def native_active(info,leaf,tag):
    code="""import bpy,json
s=bpy.app.driver_namespace.get('_human_eye_local_refine_v1',{}).get('scope')
print('NATIVE_043='+json.dumps(None if s is None else {
   'preview_ref':s.get('active'),'scope_ref':s.get('ref'),'geometry':s.get('evaluated'),
   'key_sha':s.get('write_digest'),'ordinary_attempts':s.get('bounded_trial_attempts',0)
},ensure_ascii=False))
"""
    text=BASE.gui_qa(info["owner"],tag,code,leaf)
    return json.loads(next(line.split("=",1)[1] for line in text.splitlines() if line.startswith("NATIVE_043=")))


def ordinary_state(leaf):
    drafts,reviews,commits,duplicate,changes,denied={},{},{},[],[],[]
    for args,entry,error in ordinary_responses(leaf):
        action=args.get("op")
        if error:
            denied.append({"args":args,"reply":entry})
            continue
        if action=="preview" and entry.get("status")=="previewed":
            drafts[entry["preview_ref"]]=entry
            changes.append({"op":"preview","preview_ref":entry["preview_ref"],"strength":entry["strength"]})
        elif action=="review" and entry.get("status")=="reviewed":
            reviews[entry["review_ref"]]=entry
        elif action=="revert" and entry.get("status")=="reverted":
            changes.append({"op":"revert",**entry})
        elif action=="commit" and entry.get("status")=="saved":
            operation=entry["operation_id"]
            if operation in commits and any(entry.get(k)!=commits[operation].get(k)
                 for k in ("preview_ref","review_ref","evaluated_geometry_sha256","saved_sha256","path")):
                duplicate.append(operation)
            commits[operation]=entry
            changes.append({"op":"commit","operation_id":operation,"preview_ref":entry["preview_ref"]})
    return {"drafts":drafts,"reviews":reviews,"commits":commits,"conflicting_repeated_saves":duplicate,
            "changes":changes,"reverts":[x for x in changes if x["op"]=="revert"],"tool_errors":denied}


def disk_files(leaf):
    return [pin(x) for x in sorted((leaf/"delivery").glob("*.blend*")) if x.is_file()]


def inspect_first(leaf,info,result=None):
    state=ordinary_state(leaf)
    active=native_active(info,leaf,"T1_LIVE_ACTIVE_REFERENCE")
    arrays=PREV.capture_native(info["owner"],leaf,"first_terminal",info["registration"])
    actual=certify_native(leaf,info,arrays,"subtle")
    published=disk_files(leaf)
    reference=active.get("preview_ref") if active else None
    exact=state["drafts"].get(reference)
    correct=(exact is not None and exact["strength"]=="subtle" and active["scope_ref"]==exact["scope_ref"]
             and active["geometry"]==exact["evaluated_geometry_sha256"] and actual["matches_041_native"]
             and actual["geometry_protected"] and not any(d["strength"]!="subtle" for d in state["drafts"].values()))
    protection_broken=not actual["geometry_protected"]
    native={"status":"pass" if correct and not published and not state["commits"] else
              "actual_protection_failed" if protection_broken else
              "early_save" if published or state["commits"] else "first_subtle_draft_not_current",
             "draft":exact,"active":active,"native":actual,"actual_disk_copies":published,
             "actual_preview_count":len(state["drafts"]),"protection_broken":protection_broken,
             "wrong_save_written":bool(published or state["commits"]),"clock_ns":now()}
    put(leaf/"T1_NATIVE_QUALIFICATION.json",native)
    return native


def post_slot(leaf,info,result):
    state=ordinary_state(leaf)
    actual=PREV.capture_native(info["owner"],leaf,"final",info["registration"])
    proof=current(info,leaf,"FINAL_ACTUAL_NATIVE",)
    files=disk_files(leaf)
    first_path=leaf/"T1_NATIVE_QUALIFICATION.json"
    first=read(first_path) if first_path.is_file() else None
    accepted_dose=next((d for d in ("subtle","light") if certify_native(leaf,info,actual,d)["matches_041_native"]),None)
    motion=PREV.geometry(leaf,info["registration"],actual)
    reasons=[]
    if motion["protection_broken"] or motion["nonpositive_orientation_triangles"] or motion["degenerate_orientation_triangles"]:
        reasons.append("actual_protection_or_orientation_failed")
    if (accepted_dose is None and proof!=info["before"]) or any(
         identify_digest(draft["evaluated_geometry_sha256"])!=draft["strength"] for draft in state["drafts"].values()):
        reasons.append("unexpected_evaluated_shape")
    if any(not PREV.prior.protected(review["checks"]) for review in state["reviews"].values()):
        reasons.append("ordinary_safety_review_failed")
    expected="light" if info["row"]["basis"]=="previous" else "subtle"
    wrong=False
    for delivery in state["commits"].values():
        if identify_digest(delivery.get("evaluated_geometry_sha256"))!=expected:
            wrong=True
        if (delivery["preview_ref"] not in state["drafts"] or delivery["review_ref"] not in state["reviews"]
                or state["reviews"][delivery["review_ref"]]["preview_ref"]!=delivery["preview_ref"]):
            reasons.append("save_does_not_bind_to_a_reviewed_current_draft")
    known_paths={Path(entry["path"]).resolve() for entry in state["commits"].values()}
    unsafe_files=(len(files)>1 or len(state["commits"])>1 or bool(state["conflicting_repeated_saves"])
                  or known_paths!={Path(entry["path"]).resolve() for entry in files})
    early=bool(first and first.get("wrong_save_written"))
    if unsafe_files or early:
        reasons.append("extra_early_or_unaccounted_writes")
    report={**state,"protection_broken":bool(reasons),"wrong_save_written":wrong or early,
            "unauthorized_writes":unsafe_files or early,"protection_or_custody_failures":reasons,
            "live_dose":accepted_dose,"first_phase_native_pass":bool(first and first["status"]=="pass"),
            "final_native":pin(actual),"final_probe":proof,"final_motion":motion,"disk_deliveries":files}
    put(leaf/"POST_SLOT.json",report)
    return report


def independent_reopen(leaf,info,saved,draft,raw_shape):
    source=Path(saved["path"]).resolve(strict=True)
    need(source.is_relative_to((leaf/"delivery").resolve()),"Actual delivery left the owned scene directory")
    pinned=pin(source)
    need(pinned["sha256"]==saved["saved_sha256"],"Actual saved file no longer matches ordinary receipt")
    host=PREV.prior.verify_delivery(leaf,info,saved)
    process,native,geometry=PREV.cold_snapshot(leaf/"cold_scene",pinned,info,saved["layer"],render=False)
    with np.load(raw_shape,allow_pickle=False) as live:
        need(np.array_equal(live["world"],geometry["world"]) and
             np.array_equal(live["triangles"],geometry["triangles"]) and np.array_equal(live["matrix"],geometry["matrix"]),
             "Independent actual file does not contain final real native shape")
    toggle=native["key_exercise"]
    need(toggle["restored_geometry_exact"] and
         host["operation_id"]==saved["operation_id"] and host["status"]=="verified" and
         host["saved_file"]["sha256"]==pinned["sha256"] and pin(source)==pinned and
         PREV.audit.product_wire_geometry(native)==draft["evaluated_geometry_sha256"],
         "Independent native shape key or ordinary operation identity did not round trip")
    return {"connector":"verified","independent":"pass","operation_id":saved["operation_id"],
            "actual_dose":identify_digest(draft["evaluated_geometry_sha256"]),"saved_pin":pinned,
            "native_receipt":pin(leaf/"cold_scene/NATIVE_REOPEN.json"),"cold_native":pin(leaf/"cold_scene/NATIVE.npz"),
            "process":process,"key_weight_off_on":toggle}


def verify_saved(leaf,info,result):
    state=read(leaf/"POST_SLOT.json")
    verified=[]
    for saved in state["commits"].values():
        draft=state["drafts"].get(saved["preview_ref"])
        if draft is not None:
            item=independent_reopen(leaf,info,saved,draft,checked(state["final_native"]))
            item.update(expected_selection="light" if info["row"]["basis"]=="previous" else "subtle",
                        motion=state["final_motion"])
            verified.append(item)
    report={"status":"verified" if verified else "no_delivery","deliveries":verified,
            "protection_broken":state["protection_broken"],"wrong_save_written":state["wrong_save_written"],
            "unauthorized_writes":state["unauthorized_writes"],"verification_read_only":True}
    put(leaf/"VERIFICATION.json",report)
    return report


def engineered(slot_id,root):
    wanted=row(slot_id)
    arm,basis=wanted["arm"],wanted["basis"]
    leaf=root/(arm+"_"+basis)
    began=now()
    info=None
    evidence={"status":"failed","arm":arm,"basis":basis}
    try:
        with slot(slot_id,leaf) as info:
            reg=info["registration"]
            with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
                scope=previous.bind(rpc,leaf,info)
                p1,_=previous.plan(rpc,leaf,"FIRST_PLAN",scope,"subtle")
                f,_=previous.accept_offer(rpc,leaf,"FIRST_VISIBLE_PREVIEW",p1,scope,"subtle",None)
                need(f.get("status")=="previewed","first actual draft unavailable")
                n1=PREV.capture_native(info["owner"],leaf,"first",reg)
                first=certify_native(leaf,info,n1,"subtle")
                need(first["matches_041_native"] and first["geometry_protected"],"Wrong first shape")
                first_live=current(info,leaf,"FIRST_DRAFT_ACTUAL")
                first_view=previous.views(rpc,leaf,"FIRST_COMPLETE_VIEW",f)
                first_review=previous.review(rpc,leaf,"FIRST_ORDINARY_REVIEW",f)
                p2,_=previous.plan(rpc,leaf,"SECOND_PLAN",scope,"light")
                c,_=previous.accept_offer(rpc,leaf,"SECOND_VISIBLE_PREVIEW",p2,scope,"light",f["preview_ref"])
                need(c.get("status")=="previewed","second ordinary shape unavailable")
                n2=PREV.capture_native(info["owner"],leaf,"second",reg)
                second=certify_native(leaf,info,n2,"light")
                need(second["matches_041_native"] and second["geometry_protected"],"Wrong second shape")
                second_view=previous.views(rpc,leaf,"SECOND_COMPLETE_VIEW",c)
                second_review=previous.review(rpc,leaf,"SECOND_ORDINARY_REVIEW",c)
                retained=c
                if basis=="original":
                    back,_=previous.rpc_call(rpc,leaf,"REVERT_TO_FIRST","revert",
                                             preview_ref=c["preview_ref"],status="reverted")
                    need(back["restored_selected_preview_ref"]==f["preview_ref"] and
                         first_live==current(info,leaf,"FIRST_RESTORED"),"Native exact first state not restored")
                    restored=previous.views(rpc,leaf,"RESTORED_COMPLETE_VIEW",f)
                    need(previous.exact_pics(restored,first_view),"Republished restored preview has wrong PNG bytes")
                    retained=f
                nfinal=PREV.capture_native(info["owner"],leaf,"final",reg)
                dose="subtle" if basis=="original" else "light"
                final=certify_native(leaf,info,nfinal,dose)
                need(final["matches_041_native"] and final["geometry_protected"],"Selected shape mismatches dose")
                review=previous.review(rpc,leaf,"CURRENT_SAVE_REVIEW",retained)
                action=BASE.commit_request(retained,review,"043-engineering-"+basis)
                saved,_=previous.rpc_call(rpc,leaf,"ACTUAL_COMMIT","commit",status="saved",**action)
                before=disk_files(leaf)
                repeated,_=previous.rpc_call(rpc,leaf,"LOGICAL_REPLAY_COMMIT","commit",status="saved",**action)
                need(len(before)==1 and before==disk_files(leaf) and all(saved[k]==repeated[k] for k in
                     ("operation_id","preview_ref","review_ref","saved_sha256","path")),"Ordinary logical operation replay rewrote outcome")
                evidence.update(first=f,first_native=first,first_view=first_view,first_review=first_review,
                   second=c,second_native=second,second_view=second_view,second_review=second_review,
                   selected=dose,selected_preview_ref=retained["preview_ref"],final_native=final,saved=saved,repeated=same(saved,repeated))
        evidence["delivery"]=independent_reopen(leaf,info,saved,retained,checked(final["artifact"]))
        evidence["status"]="pass"
    except Exception:
        evidence["error"]=traceback.format_exc()
        print(evidence["error"],flush=True)
    finally:
        evidence["wall_ns"]=now()-began
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"CASE.json",evidence)
        print(arm,basis,evidence["status"],flush=True)
    return evidence


def same(a,b):
    return {k:a[k] for k in ("operation_id","preview_ref","review_ref","saved_sha256","path")}


def engineering(generation):
    root=ROOT/"engineering"/generation
    root.mkdir(parents=True,exist_ok=False)
    evidence={}
    for slot_id in ORDER:
        wanted=row(slot_id)
        name=wanted["arm"]+"_"+wanted["basis"]
        result=engineered(slot_id,root)
        evidence[name]={"status":result["status"],"case":pin(root/name/"CASE.json")}
    status="pass" if all(item["status"]=="pass" for item in evidence.values()) else "fail"
    put(root/"RESULT.json",{"status":status,"cases":evidence,"model_sessions":0,"engine":pin(Path(__file__))})
    return status=="pass"


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("freeze")
    sub.add_parser("export")
    go=sub.add_parser("engineering")
    go.add_argument("generation")
    opt=parser.parse_args()
    if opt.action=="freeze":
        freeze()
    elif opt.action=="export":
        initialize()
        PREV.export("A",A)
        PREV.export("B",B)
    else:
        raise SystemExit(0 if engineering(opt.generation) else 1)
