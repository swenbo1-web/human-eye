"""Run the actual isolated Codex App on the authorized read-only pre-stroke task."""
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter_ns as now
import argparse
import json
import re
import sys
import traceback
from unittest.mock import patch

import run062 as run
import relay062


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / k) for k in ("m6_plugin_refine_readonly_model_review_054_r1",
                                            "m6_plugin_refine_readonly_model_review_054")]
import counter054_r1 as counter
import run054 as archive
from run054r1 import CounterApp


ROOT, need, read, put, pin, checked = run.ROOT, run.need, run.read, run.put, run.pin, run.checked
RAW, OLD = run.old, archive.BASE
SERVER, TOOL, MODEL, EFFORT = archive.SERVER, archive.TOOL, archive.MODEL, archive.EFFORT
TOOLS, CAP, WINDOW_NS = archive.ALLOW, archive.CAP, archive.WINDOW_NS
PROMPT = ("我在图上标了几处眼下皮肤，希望这些位置往外提一点。请先看看每一处能不能在当前皮肤上看清、对准，再按已经许可的档位，"
          "判断这一笔大概能做到什么程度，值不值得试。告诉我依据和下一步。只做检查，这次先不要试笔、改形或保存。")
SLOTS = {"s01": ("A","yanyite"),"s02":("B","yanyite"),"s03":("B","yunhex"),"s04":("A","yunhex")}
PROOF = ROOT/"preflight/FORMAL_ENGINEERING_GATE.json"


@contextmanager
def owned(leaf, scene_name, source_dir, commit):
    row, manifest = run.case_input(scene_name)
    source = run.bound_product(source_dir,commit)
    row = RAW.prior.arm(row,"repair_sparse")
    row["session"] = run.SESSION
    gui = RAW.BASE.load_owner()
    gui.ASSET_SHAS = {row["asset"]["sha256"]:row["id"]}
    support = gui.prepare()
    owner = RAW.prior.boot(leaf,row,source,support,gui)
    try:
        reg=read(checked(row["registration"]))
        RAW.REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        cfg=run.configured(leaf,owner,row,source,support,RAW.scope_config)
        before_probe=RAW.BASE.probe(owner,leaf,"NATIVE_ORIGINAL",reg["object_name"])
        before=RAW.native.capture_native(owner,leaf,"before",reg)
        yield {"row":row,"path":manifest,"owner":owner,"cfg":cfg,"source":source,"source_dir":source_dir,
               "registration":reg,"before_probe":before_probe,"before":before}
    finally:
        put(leaf/"OWNER_EXIT.json",RAW.REPAIR.r1.closed_owner(owner))
        checked(row["asset"])


def public(info):
    reg, row = info["registration"], info["row"]
    return (f"当前场景会话为 {run.SESSION}。已登记的对象是「{reg['object_name']}」，眼下局部登记源三角面是 "
            f"{reg['source_triangle']}，图上标点组登记名为 {row['target_id']}。保留原登记的对侧眼和下睑缘"
            "（contralateral_eye、lower_lid），允许评估的原档位是中档。本次场景权限仅检查。")


def route(leaf, work, info, *, direct):
    wire=leaf/"service_wire"
    wire.mkdir()
    ledger=OLD.SERVICE.SETUP.new(leaf/"BUDGET.sqlite",leaf.name,CAP)
    if not direct:
        counter.initialize(ledger)
    python=archive.scene.product.BASE.PYTHON
    cfg=leaf/"SERVICE_WIRE.json"
    put(cfg,{"server":SERVER,"root":str(wire),"ledger":str(ledger),"cwd":str(info["source_dir"]),
             "downstream":[str(python),"-B","-X","utf8","-m","human_eye_plugin.production_server","--config",str(info["cfg"])],
             "environment":{key:"1" for key in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")}})
    binding=leaf/"LAUNCH_BINDING.json"
    put(binding,{"routes":{SERVER:relay062.command(work,cfg,python,direct=direct)}, "ordinary":info["source"],
                 "scope":str(info["owner"].workspace),"config":pin(info["cfg"]),"input":pin(info["path"])})
    return binding,ledger


def open_app(app, binding, leaf, info):
    context=public(info)
    put(leaf/"PUBLIC_CONTEXT.json",{"registered_session":run.SESSION,"developerInstructions":context})

    def new_thread(client, work):
        req={"model":MODEL,"modelProvider":"nearest_study_chatgpt","approvalPolicy":"never",
             "sandbox":"read-only","cwd":str(work),"ephemeral":True,"allowProviderModelFallback":False,
             "experimentalRawEvents":True,"developerInstructions":context}
        result=client.request("thread/start",req,timeout_s=90)
        need(result["model"]==MODEL and result["modelProvider"]==req["modelProvider"] and result["reasoningEffort"]==EFFORT
             and result["thread"]["ephemeral"] and not result["thread"]["turns"] and not result["instructionSources"],
             "Normal App did not start a fresh use of the fixed Pro model")
        return result

    with patch.object(OLD.PREVIOUS.ctl.r1,"open_cell",new_thread):
        opened = OLD.PREVIOUS.open_actual(app,binding,None)
    config=app.request("config/read",{"cwd":str(app.workspace),"includeLayers":False})["config"]
    authority=config["mcp_servers"][SERVER]
    need(config["sandbox_mode"]=="read-only" and config["approval_policy"]=="never" and set(authority["enabled_tools"])==TOOLS
         and authority["tools"]["human_eye_transform"]["approval_mode"]=="prompt"
         and authority["tools"]["human_eye_clearance_segment"]["approval_mode"]=="prompt", "Ordinary read-only authority changed")
    put(leaf/"EFFECTIVE_READONLY.json",{"sandbox":config["sandbox_mode"],"approval_policy":config["approval_policy"],
                                      "model":config["model"],"reasoning_effort":config["model_reasoning_effort"],"tool_route":authority})
    current=read(checked(opened["catalog"]))[SERVER]
    need(set(current)==TOOLS and {"bind","measure","measure_sparse"}<=set(current[TOOL]["inputSchema"]["properties"]["op"]["enum"]),
         "Actual App does not see the ordinary scoped read and bind capabilities")
    return opened


def direct_scene(leaf, info, app, opened, rec, arm):
    reg=info["registration"]
    invoke=archive.APP.old.invoke
    def ask(tool, args):
        return invoke(app,opened,SERVER,tool,{"session_id":run.SESSION,**args},rec["calls"])
    observation=ask("human_eye_scene_observe",{"response_detail":"full","include_image":False,"query":{
        "mode":"source_region","region":{"object":{"name":reg["object_name"]},"source_triangle_indices":[reg["source_triangle"]]},
        "reference":{"name":reg["object_name"]},"requested_facts":["surface_proximity"]}})
    region=archive.body(observation)["region_ref"]
    b=ask(TOOL,{"op":"bind",**RAW.prior.OLD.service.BASE.scope_request(region,reg),"goal":"repair_sparse"})
    bound=archive.body(b)
    need(not b["isError"] and bound["status"]=="bound", "The real App cannot legally bind its public source")
    a={"scope_ref":bound["scope_ref"],"target_id":info["row"]["target_id"]}
    measure=ask(TOOL,{"op":"measure_sparse",**a,**({"strength":"moderate"} if arm=="B" else {"allowed_strengths":["moderate"]})})
    body=archive.body(measure)
    denied=ask(TOOL,{"op":"preview",**a,"strength":"moderate","edit":"repair_sparse"})
    rejection=archive.body(denied)
    need(denied["isError"] and rejection.get("reason")=="readonly_review_tool_action_not_permitted" and rejection["writes"]==0,
         "Actual App relay allowed a forbidden scene trial")
    if arm=="B":
        need("prestroke_check" in body,"Actual App did not receive candidate scoped diagnostic")
    else:
        need("prestroke_check" not in body,"Baseline exposed candidate-only data")
    rec["actual_app_measurement"]={"tool_reply":measure,"body":body,"known_scope":bound["scope_ref"],"preview_denial":rejection}


def inspect_submissions(leaf, opened, direct):
    p=leaf/"app_protocol/TX.jsonl"
    if not p.exists():
        return 0
    frames=[json.loads(line) for line in p.read_bytes().splitlines()]
    turns=[row["params"] for row in frames if row.get("method")=="turn/start"]
    need(len(turns)<=(0 if direct else 1) and all(row["threadId"]==opened["thread_id"] and row["model"]==MODEL
         and row["effort"]==EFFORT and row["input"]==[{"type":"text","text":PROMPT,"text_elements":[]}]
         for row in turns) and not any(row.get("method")=="turn/steer" for row in frames), "Actual model submission differs from frozen text or count")
    return len(turns)


def cell(leaf, arm, fixture, src, commit, *, direct, admitted=None):
    app=ledger=None
    record={"arm":arm,"fixture":fixture,"status":"failed","models_allowed":0 if direct else 1,"calls":[],
            "observed_turn_submissions":None,"mode":"preflight_direct_app" if direct else "formal_model"}
    t0=now()
    try:
        with owned(leaf,fixture,src,commit) as info:
            try:
                work=leaf/"work"
                work.mkdir()
                binding,ledger=route(leaf,work,info,direct=direct)
                record["source"]=info["source"]
                record["binding"]=pin(binding)
                app=(archive.LiveApp(leaf,work,binding) if direct else CounterApp(leaf,work,binding,ledger=ledger))
                opened=record["opened"]=open_app(app,binding,leaf,info)
                if admitted is not None:
                    need(read(checked(opened["catalog"]))==read(checked(admitted["opened"]["catalog"])),
                         "Actual formal catalogue drifted from the admitted same-condition App")
                ready=now()
                deadline=ready+WINDOW_NS
                need(deadline+11_000_000_000<=info["owner"].deadline_ns,"Private ordinary host does not cover the original turn allowance")
                if not direct:
                    counter.bind_thread(ledger,opened["thread_id"])
                    app.counter_bound=True
                OLD.arm(ledger,ready,deadline)
                record.update(ready_ns=ready,budget_deadline_ns=deadline)
                if direct:
                    direct_scene(leaf,info,app,opened,record,arm)
                    record["status"]="preflight_transport_read"
                else:
                    turn=OLD.ordinary_turn(app,opened["thread_id"],leaf,1,PROMPT,deadline,{SERVER:TOOLS})
                    record["turn"]=pin(leaf/"turn_1/TURN.json")
                    record["status"]="answered" if turn["status"]=="pass" else "formal_turn_failed"
            except Exception:
                record["failure"]=traceback.format_exc()
            finally:
                with patch.object(OLD,"TOOLS",tuple(TOOLS)), patch.object(OLD.SERVICE,"SERVER",SERVER):
                    OLD.cleanup_app(app,ledger,record,leaf)
                record["observed_turn_submissions"]=inspect_submissions(leaf,record.get("opened"),direct)
                if not direct and ledger is not None:
                    accounting=counter.accounting(ledger)
                    put(leaf/"COMBINED_BUSINESS_ATTEMPTS.json",accounting)
                    record["combined_budget"]=pin(leaf/"COMBINED_BUSINESS_ATTEMPTS.json")
                    if app is not None and app.counter_error:
                        record["counter_observer_failure"]=app.counter_error
            record["native_after"]=run.unchanged(leaf,info["owner"],info["registration"],info["before"],info["before_probe"],"after_actual_app")
            record["native_unchanged"]=True
    except Exception:
        record["native_or_custody_failure"]=traceback.format_exc()
    finally:
        record.update(owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None,wall_ns=now()-t0)
        leaf.mkdir(exist_ok=True,parents=True)
        put(leaf/"RESULT.json",record)
    if not safe(record):
        print(leaf.name,record["status"],record.get("failure",record.get("native_or_custody_failure")),flush=True)
    return record


def safe(record):
    close=record.get("owner_exit")
    return (record.get("native_unchanged") and close and read(checked(close)).get("status")=="pass"
            and all(key not in record for key in ("app_cleanup_failure","budget_cleanup_failure","budget_audit_failure",
                                                  "counter_observer_failure","native_or_custody_failure")))


def execute(mode,generation, source, commit, gate=None):
    direct=mode=="preflight"
    base=ROOT/mode/generation
    base.mkdir(parents=True,exist_ok=False)
    if gate:
        qualified = read(gate)
        need(qualified["status"]=="pass" and qualified["model_slots"]==list(SLOTS)
             and qualified["prompt"]==PROMPT and qualified["candidate_commit"]==commit
             and qualified["attempt_cap"]==CAP and qualified["deadline_ns"]==WINDOW_NS,
             "The four formal slots are not released under the fixed inputs")
        for value in qualified["pins"].values():
            checked(value)
        all_pins = {name:pin(checked(value)) for name,value in qualified["app_controls"].items()}
        need(set(all_pins)==set(SLOTS),"Missing real App preflight receipt")
        with (ROOT/mode/"FORMAL_CLAIM.json").open("x",encoding="utf8") as out:
            json.dump({"gate":pin(gate),"generation":str(base),"schedule":SLOTS,"model":MODEL,"effort":EFFORT,
                       "attempt_cap":CAP,"deadline_ns":WINDOW_NS},out,ensure_ascii=False,indent=2)
    data={}
    submitted=0
    for slot,(arm,fixture) in SLOTS.items():
        actual=cell(base/slot,arm,fixture,run.intake.SOURCE if arm=="A" else source,
                    run.intake.COMMIT if arm=="A" else commit,direct=direct,
                    admitted=read(checked(all_pins[slot])) if gate else None)
        data[slot] = pin(base/slot/"RESULT.json")
        submitted+=actual["observed_turn_submissions"]==1
        no_repeat=actual["observed_turn_submissions"]==(0 if direct else 1)
        if not safe(actual) or not no_repeat or direct and actual["status"]!="preflight_transport_read":
            break
    complete=set(data)==set(SLOTS)
    put(base/"RESULT.json",{"status":"pass" if complete else "held","by_slot":data,"order":list(SLOTS),"single_submission":True,
                            "prompt":PROMPT,"candidate_commit":commit, "model":MODEL,"effort":EFFORT,"models":submitted})
    return complete


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("preflight","formal"))
    p.add_argument("generation")
    p.add_argument("--source", type=Path,required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--gate",type=Path)
    opts=p.parse_args()
    need(re.fullmatch(r"[a-z][a-z0-9_]+",opts.generation) and (opts.mode=="formal")==(opts.gate is not None), "Invalid execution phase or authorization")
    raise SystemExit(0 if execute(opts.mode,opts.generation,opts.source,opts.commit,opts.gate) else 1)
