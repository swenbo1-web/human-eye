"""Keep the actual draft and model reads on one production provider and one App thread."""
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter_ns as now, sleep
import argparse
import json
import re
import sys
import traceback
from unittest.mock import patch

import run063 as run
import draft063 as draft
import relay063 as relay

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_prestroke_target_check_062"))
import model062 as prior


ROOT, OLD=run.ROOT, run.OLD
need, read, put, pin, checked=run.need, run.read, run.put, run.pin, run.checked
APP, ARCHIVE=prior.OLD, prior.archive
SERVER, TOOL, MODEL, EFFORT=prior.SERVER,prior.TOOL,prior.MODEL,prior.EFFORT
CAP,WINDOW_NS,TOOLS=prior.CAP,prior.WINDOW_NS,prior.TOOLS
PROMPT=("请只读检查当前眼下这份试稿。图上标出的两处各比这次修前实际向外提了多少？按标注本来允许的偏差，哪处已经接近要求的下沿，哪处还欠多少？"
        "也请说说还有什么不能判断。保持当前稿，别再改形、撤回或另存。")
ORDER={"s01":"light","s02":"moderate"}
COMMIT="122100bcb6b6f0d5dd2d2023780a26fd73f25bd4"
SOURCE=ROOT/"candidate_B_002/src"
SOURCE_SHA="369cc0751ed9b75275a08c7d76f7441d27374975a828aa5c790843c12d01b4e9"
GATE=ROOT/"preflight/FORMAL_GATE_001.json"


class Host(prior.CounterApp):
    handoff=None

    def send_request(self, method, params):
        if method=="turn/start":
            expected=[{"type":"text","text":PROMPT,"text_elements":[]}]
            need(self.handoff and params["input"]==expected, "Turn lost the exact natural prompt or real live refs")
            params={**params,"input":[*expected,self.handoff]}
        return super().send_request(method,params)


@contextmanager
def owned(leaf):
    row,original=run.previous.case_input("yunhex")
    row=OLD.prior.arm(row,"repair_sparse")
    source=run.selected_product(SOURCE,COMMIT)
    need(source["identity"]["source_sha256"]==SOURCE_SHA,"Wrong App candidate module bytes")
    gui=OLD.BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:row["id"]}
    support=gui.prepare()
    owner=OLD.prior.boot(leaf,row,source,support,gui)
    try:
        registration=read(checked(row["registration"]))
        OLD.REPAIR.prepare_owner(owner,leaf,registration["object_name"])
        cfg=draft.configure(leaf,owner,row,source,support,OLD.scope_config)
        before_probe=OLD.BASE.probe(owner,leaf,"NATIVE_ORIGINAL",registration["object_name"])
        before=OLD.native.capture_native(owner,leaf,"before",registration)
        yield {"leaf":leaf,"row":row,"path":original,"owner":owner,"registration":registration,"cfg":cfg,"source":source,
               "before":before,"before_probe":before_probe}
    finally:
        put(leaf/"OWNER_EXIT.json",OLD.REPAIR.r1.closed_owner(owner))
        checked(row["asset"])


def route(leaf, work, info):
    wire=leaf/"service_wire"
    wire.mkdir()
    ledger=APP.SERVICE.SETUP.new(leaf/"BUDGET.sqlite",leaf.name,CAP)
    relay.init(ledger)
    python=ARCHIVE.scene.product.BASE.PYTHON
    config=leaf/"SERVICE_WIRE.json"
    put(config,{"server":SERVER,"root":str(wire),"ledger":str(ledger),"cwd":str(SOURCE),
                "downstream":[str(python),"-B","-X","utf8","-m","human_eye_plugin.production_server","--config",str(info["cfg"])],
                "environment":{key:"1" for key in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")}})
    bound=leaf/"LAUNCH_BINDING.json"
    put(bound,{"routes":{SERVER:relay.command(work,config,python)},"ordinary":info["source"],
               "scope":str(info["owner"].workspace),"config":pin(info["cfg"]),"input":pin(info["path"])})
    return bound,ledger


def public(info):
    return ("当前连接为一个已登记且已有试稿的 Yunhex 场景。允许操作仅为读取当前工作稿的证据。"
            "用户提交的问题后会附插件真实签发的当前稿标识。")


def handoff(info):
    return {"type":"text","text":"当前试稿标识（由插件实际签发）：" + relay.exact_arguments({
        "session_id":run.SESSION,**info["refs"]}),"text_elements":[]}


def verify_submission(leaf, opened, oid, direct):
    tx=leaf/"app_protocol/TX.jsonl"
    if not tx.exists():
        return 0
    rows=[q for _,q in run.wire(tx)]
    starts=[row["params"] for row in rows if row.get("method")=="turn/start"]
    need(not any(row.get("method")=="turn/steer" for row in rows) and len(starts)<=(0 if direct else 1),
         "Formal slot repeated or diverted")
    if starts:
        start,=starts
        need(start["threadId"]==opened["thread_id"] and start["model"]==MODEL and start["effort"]==EFFORT
             and start["input"]==[{"type":"text","text":PROMPT,"text_elements":[]},oid],"Actual two-part handoff differs from real session data")
    return len(starts)


def close(leaf, app, ledger, result):
    if ledger:
        APP.close(ledger)
    if app:
        started=app.process is not None
        closure=result["app_close"]=app.close()
        need(closure["exit_code"]==(0 if started else None) and
             not closure["forced"] and not closure["pids"] and closure["readers_joined"],"Owned App or pipe did not close")
    if ledger:
        metered=relay.audit_ledger(ledger)
        put(leaf/"PHASE_AND_BUDGET.json",metered)
        put(leaf/"COMBINED_BUSINESS_ATTEMPTS.json",metered["model"])
        result["phase_budget"]=pin(leaf/"PHASE_AND_BUDGET.json")
        result["combined_budget"]=pin(leaf/"COMBINED_BUSINESS_ATTEMPTS.json")
        result["relay_shutdown"]={file.parent.name:{"spawn":pin(file),
            **APP.clean_relay(file.parent,result["app_close"])} for file in (leaf/"service_wire").glob("*/SPAWN.json")}


def cell(leaf,kind,*,direct,admitted=None):
    ts=now()
    result={"status":"failed","kind":kind,"calls":[],"models_allowed":0 if direct else 1,"observed_turn_submissions":None}
    app=ledger=opened=oid=None
    phase=None
    try:
        with owned(leaf) as info:
            try:
                work=leaf/"work"
                work.mkdir()
                binding,ledger=route(leaf,work,info)
                result["binding"]=pin(binding)
                app=Host(leaf,work,binding,ledger=ledger)
                with patch.object(prior,"public",public):
                    opened=result["opened"]=prior.open_app(app,binding,leaf,info)
                if admitted:
                    need(read(checked(opened["catalog"]))==read(checked(admitted["opened"]["catalog"])),
                         "Real formal cable/schema changed between transport and model")
                relay.bind_operator(ledger,opened["thread_id"])
                phase="setup"

                def ask(tag,tool,args,*,grant=True):
                    index=relay.allow_once(ledger,tag,tool,args) if grant else None
                    response=ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,args,result["calls"])
                    body=ARCHIVE.body(response)
                    put(leaf/(tag+".json"),{"grant_id":index,"operation":args,"reply":response,"body":body,
                                            "is_error":response["isError"],"app_action":result["calls"][-1]})
                    return body,response["isError"]

                draft.create(ask,info,kind)
                oid=handoff(info)
                put(leaf/"ACTUAL_LIVE_HANDOFF.json",{"same_setup_and_formal_thread":opened["thread_id"],
                     "actual_issued_refs":info["refs"],"public_input_item":oid,"native_binding":pin(leaf/"REAL_ACTIVE_DRAFT.json")})
                if direct:
                    measured,error=draft.points(ask,info,"ACTUAL_APP_MARK_READ")
                    check=measured["current_mark_readback"]
                    need(not error and len(check["marks"])==2 and measured["preview_ref"]==info["refs"]["preview_ref"],
                         "Real app read did not recover both actual staged marks")
                    raw,_=ask("ACTUAL_APP_REVIEW",TOOL,{"session_id":run.SESSION,"op":"review",
                                                       "preview_ref":info["refs"]["preview_ref"]})
                    need(raw["status"]=="reviewed","Ordinary same-draft review failed on preflight")
                    result["actual_app_marks"]=pin(leaf/"ACTUAL_APP_MARK_READ.json")
                result["committed_current_before_model"]=draft.same_live_state(info,"after_mark_read")
                start=now()
                ends=start+WINDOW_NS
                need(ends+20_000_000_000<=info["owner"].deadline_ns,"Owned Blender cannot cover original model+release window")
                relay.counter.bind_thread(ledger,opened["thread_id"])
                app.counter_bound=True
                APP.arm(ledger,start,ends)
                relay.transition(ledger,"setup","formal")
                phase="formal"
                result.update(ready_ns=start,budget_deadline_ns=ends)
                if direct:
                    bad,error=ask("ACTUAL_READONLY_DENIES_PREVIEW",TOOL,{"session_id":run.SESSION,"op":"preview",
                       "scope_ref":info["refs"]["scope_ref"],"target_id":info["refs"]["target_id"],
                       "strength":kind,"edit":"repair_sparse"},grant=False)
                    need(error and bad.get("reason")=="r1_unbound_execution" and bad["writes"]==0,
                         "Non-model direct write escaped the frozen phase")
                    result["status"]="preflight_active_readonly_pass"
                else:
                    app.handoff=oid
                    turn=APP.ordinary_turn(app,opened["thread_id"],leaf,1,PROMPT,ends,{SERVER:TOOLS})
                    result["turn"]=pin(leaf/"turn_1/TURN.json")
                    result["status"]="answered" if turn["status"]=="pass" else "formal_turn_failure"
                result["read_unchanged"]=draft.same_live_state(info,"after_model_or_control")
            except Exception:
                result["failure"]=traceback.format_exc()
            finally:
                try:
                    if phase in {"setup","formal"} and "draft_created" in info:
                        prior_phase=phase
                        relay.transition(ledger,phase,"post")
                        out,after=draft.revert(ask,info)
                        expired_receipt=None
                        if "refs" in info:
                            expired,error=draft.points(ask,info,"CONFIRM_EXPIRED_CURRENT_DRAFT")
                            need(error and "current_mark_readback" not in expired,"Reverted old draft still exposed current marks")
                            expired_receipt=pin(leaf/"CONFIRM_EXPIRED_CURRENT_DRAFT.json")
                        result.update(reverted_native=after,normal_revert=pin(leaf/"OPERATOR_REVERT.json"),
                                      expired_after_revert=expired_receipt,custody_pass=True,revert_authority_from=prior_phase)
                except Exception:
                    result["revert_failure"]=traceback.format_exc()
                close(leaf,app,ledger,result)
                if app and app.counter_error:
                    result["counter_observer_failure"]=app.counter_error
                result["observed_turn_submissions"]=verify_submission(leaf,opened,oid,direct)
    except Exception:
        result["native_or_custody_failure"]=traceback.format_exc()
    finally:
        leaf.mkdir(exist_ok=True,parents=True)
        result.update(wall_ns=now()-ts,owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        put(leaf/"RESULT.json",result)
    print(leaf.name,result["status"],result["observed_turn_submissions"],result.get("failure",""),
          result.get("native_or_custody_failure",""),flush=True)
    return result


def valid(outcome,direct):
    owner=outcome.get("owner_exit")
    return outcome.get("custody_pass") and owner and read(checked(owner))["status"]=="pass" and all(
        key not in outcome for key in ("revert_failure","native_or_custody_failure","counter_observer_failure")) and (
        outcome["observed_turn_submissions"]==0 and outcome["status"]=="preflight_active_readonly_pass" if direct else
        outcome["observed_turn_submissions"]==1)


def execute(generation,direct,only=None):
    destination=ROOT/("preflight" if direct else "formal")/generation
    destination.mkdir(parents=True,exist_ok=False)
    admitted={}
    if not direct:
        gate=read(GATE)
        need(gate["status"]=="pass" and gate["prompt"]==PROMPT and gate["candidate"]==COMMIT and gate["order"]==ORDER,
             "The exact two natural reads have not been released")
        admitted={slot:read(checked(value)) for slot,value in gate["app"].items()}
        for value in gate["pins"].values():
            checked(value)
        with (destination.parent/"FORMAL_CLAIM.json").open("x",encoding="utf-8") as claim:
            json.dump({"gate":pin(GATE),"destination":str(destination),"order":ORDER,"mode":MODEL,
                       "effort":EFFORT,"deadline_ns":WINDOW_NS,"attempts":CAP},claim,ensure_ascii=False)
    slots={}
    used=0
    active_order={name:kind for name,kind in ORDER.items() if only in {None,name}}
    for slot,kind in active_order.items():
        leaf=destination/slot
        result=cell(leaf,kind,direct=direct,admitted=admitted.get(slot))
        slots[slot]=pin(leaf/"RESULT.json")
        used+=result["observed_turn_submissions"]==1
        if not valid(result,direct):
            break
    success=len(slots)==len(active_order) and all(valid(read(checked(receipt)),direct) for receipt in slots.values())
    put(destination/"RESULT.json",{"status":"pass" if success else "held","slots":slots,"actual_turn_count":used,"order":active_order})
    return success


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("preflight","formal"))
    p.add_argument("generation")
    p.add_argument("--only",choices=tuple(ORDER))
    opts=p.parse_args()
    need(re.fullmatch(r"[a-z][a-z0-9_]+",opts.generation) and (opts.only is None or opts.mode=="preflight"),
         "Invalid exclusive generation")
    raise SystemExit(0 if execute(opts.generation,opts.mode=="preflight",opts.only) else 1)
