"""Run the 019 study through the existing read-only App/Blender controller."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_eye_cause_018"
sys.path.insert(0,str(PREVIOUS))
import setup018 as setup
import runtime as base

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019")
RUNTIME = RAW / "runtime"
SERVICE = HERE / "observe/service.py"
CONTRACT = "472bf1bb28a3484e0ac582e5bb375b293e75cc69:docs/M6_PLUGIN_EYE_FIRST_REPLY_019_TASK.md"
PARENT = "856f1c11cb53988786fdf6763abdd174ca0ae24f"
CYCLE = RAW.name
EYE_SERVER, EYE_TOOL = setup.EYE_SERVER, setup.EYE_TOOL
MODEL, EFFORT = setup.MODEL,setup.EFFORT
check, need, now, pin, read, save = setup.check,setup.need,setup.now,setup.pin,setup.read,setup.save
setup.CYCLE = base.CYCLE = CYCLE
setup.RUNTIME = base.RUNTIME = RUNTIME
owners = {}
base_configure = base.configure


def configure(leaf, work, owner, row, official, service):
    owners[leaf] = owner
    return base_configure(leaf,work,owner,row,official,service)


base.configure = configure


def observe(args):
    return {"server":EYE_SERVER,"tool":EYE_TOOL,"args":args}


def text_content(reply):
    return json.loads(next(block["text"] for block in reply["content"] if block["type"]=="text"))


def action(leaf,n):
    return read(leaf/f"CLIENT_ACTION_{n:02}.json")


def same_catalog(catalogs):
    a,b = (read(check(catalogs[arm])) for arm in ("A","B"))
    archived = RAW.parent/"M6-PLUGIN-EYE-CAUSE-018/runtime/engineering_002/RESULT.json"
    original = read(check(read(archived)["catalogs"]["B"]))
    need(a==b==original and set(a[EYE_SERVER])=={EYE_TOOL},"The actual model-visible tools changed")
    need(set(a[EYE_SERVER][EYE_TOOL]["inputSchema"]["properties"])==
         {"intent","evidence","evidence_ref","include_images"},"018 intent catalog missing")
    return True


class LifecycleProbes:
    def __init__(self,leaf,row,mode):
        self.leaf,self.row,self.mode = leaf,row,mode

    def __iter__(self):
        intent={"intent":self.row["goal"]}
        yield observe(intent)
        if self.mode != "sequence":
            return
        first=text_content(action(self.leaf,1)["reply"])
        photo=next(s["evidence_ref"] for s in first["sections"] if s["evidence"]=="appearance")
        yield observe(intent)
        yield observe({"evidence_ref":photo,"include_images":True})
        owner=owners[self.leaf]
        subject=self.row["public"]["subject_name"]
        code = ("import bpy, json, os\n"
                f"ob=bpy.context.scene.objects[{subject!r}]\n"
                "point=min(ob.data.vertices,key=lambda v:v.co.z)\n"
                "old=tuple(point.co)\n"
                "point.co.z -= 0.00390625\n"
                "ob.data.update()\n"
                "bpy.context.view_layer.update()\n"
                "print(json.dumps({'pid':os.getpid(),'vertex':point.index,'before':old,'after':tuple(point.co)}))")
        edit=owner.run(code,timeout_s=15)
        need(edit["response"]["status"]=="success","Private in-memory geometry edit failed")
        save(self.leaf/"QASTATE_EDIT.json",edit)
        yield observe(intent)
        yield observe({"evidence_ref":photo,"include_images":True})
        yield observe(intent)


def checked_spec(path):
    spec=read(path)
    need(spec["cycle_id"]==CYCLE and spec["model"]==MODEL and spec["effort"]==EFFORT,
         "Frozen session scope drift")
    for source in spec["sources"]:
        check(source)
    return spec


def run_engineering(path,generation):
    spec=checked_spec(path)
    dst=RUNTIME/generation
    dst.mkdir(parents=True,exist_ok=False)
    began=now()
    scheduled=spec["slots"]
    gui,support=setup.prepare_gui([row["asset"] for row in scheduled])
    found,catalogs=[],{}
    for row in scheduled:
        leaf=dst/row["id"]
        probes=LifecycleProbes(leaf,row,row.get("mode"))
        done=base.metered.attempt(leaf,row,spec,gui,support,probes)
        if done.get("opened"):
            fresh=done["opened"]["catalog"]
            known=catalogs.setdefault(row["arm"],fresh)
            need(read(check(fresh))==read(check(known)),"Evidence catalog drift across assets")
        found.append({"slot":row["id"],"case":row["case"],"arm":row["arm"],"mode":row.get("mode"),
                      "receipt":pin(leaf/"RESULT.json"),"status":done["status"]})
        owners.pop(leaf,None)
        if base.unusable(done):
            break
    catalog_guard=set(catalogs)==set("AB") and same_catalog(catalogs)
    save(dst/"RESULT.json",{"status":"captured" if catalog_guard and len(found)==len(scheduled) else "incomplete",
                            "inputs":pin(path),"catalogs":catalogs,"slots":found,"wall_ns":now()-began})


def run_formal(path):
    spec=checked_spec(path)
    gate=read(check(spec["engineering"]))
    qualified=gate["qualifying_pairs"]
    need(qualified==spec["qualifying_pairs"] and qualified and gate["status"] in {"pass","partial"},
         "No released genuine ordinary-client case")
    same_catalog(spec["catalogs"])
    scheduled=spec["slots"]
    need(len(scheduled)==24 and len({row["id"] for row in scheduled})==24,"Formal denominator drift")
    dst=RUNTIME/"formal_001"
    dst.mkdir(exist_ok=False)
    started=now()
    gui,support=setup.prepare_gui([row["asset"] for row in scheduled if row["case"] in qualified])
    found,blocked=[],False
    for row in scheduled:
        if blocked or row["case"] not in qualified:
            found.append({"id":row["id"],"case":row["case"],"arm":row["arm"],"observed_turn_submissions":0,
                          "status":"unrun_ownership" if blocked else "unrun_engineering"})
            continue
        attempts=[]
        for attempt in (1,2):
            leaf=dst/(row["id"] if attempt==1 else row["id"]+"_attempt_002")
            outcome=base.metered.attempt(leaf,row,spec,gui,support)
            attempts.append(pin(leaf/"RESULT.json"))
            blocked=base.unusable(outcome)
            owners.pop(leaf,None)
            if blocked or outcome["observed_turn_submissions"] != 0 or list(leaf.glob("turn_*/SUBMISSION_INTENT.json")):
                break
        status={"id":row["id"],"case":row["case"],"arm":row["arm"],"receipt":attempts[-1],"attempts":attempts,
                "observed_turn_submissions":outcome["observed_turn_submissions"],"status":outcome["status"]}
        found.append(status)
        save(dst/(row["id"]+"_STATUS.json"),status)
    save(dst/"RESULT.json",{"status":"held_for_custody" if blocked else "complete","plan":pin(path),"slots":found,
                            "first_sessions":sum(r["observed_turn_submissions"] in (1,2) for r in found),
                            "followup_turns":sum(r["observed_turn_submissions"]==2 for r in found),
                            "paid_api_calls":0,"wall_ns":now()-started})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("engineering","formal"))
    p.add_argument("plan",type=Path)
    p.add_argument("--generation",default="engineering_001")
    p.add_argument("--confirm",action="store_true")
    args=p.parse_args()
    base.old.accounting.install(base.metered,base.ctl,base.lifetimes,save)
    if args.stage=="engineering":
        run_engineering(args.plan,args.generation)
    else:
        need(args.confirm,"Explicit coordinator release required after engineering")
        run_formal(args.plan)
