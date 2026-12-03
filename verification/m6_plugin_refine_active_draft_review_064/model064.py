"""Open the real normal tool catalog and ask one natural question without a receipt handoff."""
import argparse
import json
from pathlib import Path
import re
from time import perf_counter_ns as now
import traceback
from unittest.mock import patch

import run064 as run
import model063 as earlier
import relay063 as relay


ROOT, OLD, draft=run.ROOT,run.OLD,run.draft
need,read,put,pin,checked=run.need,run.read,run.put,run.pin,run.checked
APP,ARCHIVE, SERVER,TOOL=earlier.APP,earlier.ARCHIVE,earlier.SERVER,earlier.TOOL
MODEL,EFFORT,CAP,WINDOW_NS=earlier.MODEL,earlier.EFFORT,earlier.CAP,earlier.WINDOW_NS
PROMPT=("请只读核对现在眼下的试稿。当前有正在生效的试稿吗？如果有，图上两处比这次修前各实际向外提了多少，距离各自标注要求的下沿还差多少，"
        "是否已在允许的偏差内？如果没有，就说明当前状态。请保持现状，不要改形、撤回或另存。")
ORDER={"s01":"live","s02":"reverted"}
GATE=ROOT/"preflight/FORMAL_GATE_001.json"


def open_model(app,binding,leaf):
    def ordinary_thread(client,work):
        params={"model":MODEL,"modelProvider":"nearest_study_chatgpt","approvalPolicy":"never","sandbox":"read-only",
                "cwd":str(work),"ephemeral":True,"allowProviderModelFallback":False,"experimentalRawEvents":True}
        result=client.request("thread/start",params,timeout_s=90)
        need(result["model"]==MODEL and result["reasoningEffort"]==EFFORT and result["modelProvider"]==params["modelProvider"] and
             result["thread"]["ephemeral"] and not result["thread"]["turns"] and not result["instructionSources"],
             "Actual App opened a different model, existing history or externally supplied instruction")
        return result
    with patch.object(APP.PREVIOUS.ctl.r1,"open_cell",ordinary_thread):
        opened=APP.PREVIOUS.open_actual(app,binding,None)
    effective=app.request("config/read",{"cwd":str(app.workspace),"includeLayers":False})["config"]
    current=effective["mcp_servers"][SERVER]
    need(effective["approval_policy"]=="never" and effective["sandbox_mode"]=="read-only"
         and set(current["enabled_tools"])==run.TOOLS,"Real App reader permissions changed")
    put(leaf/"EFFECTIVE_READONLY.json",{"tool_route":current,"approval_policy":effective["approval_policy"],
        "sandbox":effective["sandbox_mode"],"model":effective["model"],"reasoning_effort":effective["model_reasoning_effort"]})
    tools=read(checked(opened["catalog"]))[SERVER]
    need(set(tools)==run.TOOLS,"Ordinary App did not publish its seven existing tools")
    return opened,tools


def setup_grant(ledger,tag,tool,args):
    if tag.startswith("READER_") or (tag=="OPERATOR_REVERT" and args.get("op")=="revert"):
        with relay.counter.connect(ledger) as db,relay.counter._transaction(db):
            phase,thread,_=db.execute("SELECT * FROM phase063").fetchone()
            if phase=="setup":
                need(thread and not db.execute("SELECT 1 FROM grant063 WHERE sequence IS NULL").fetchone(),
                     "Direct App initial read/revert already has an outstanding operation")
                if tag.startswith("READER_"):
                    need(relay.formal_read({"name":tool,"arguments":args}),"Preparation cannot grant a reader mutation")
                else:
                    need(not any(json.loads(row[0]).get("op")=="revert" for row in db.execute(
                        "SELECT canonical_args FROM grant063 WHERE phase='setup'")),"Prepared revoked slot may call revert once")
                return db.execute("INSERT INTO grant063(phase,tool,canonical_args,due_ns) VALUES(?,?,?,?)",
                    (phase,tool,relay.exact_arguments(args),now()+90_000_000_000)).lastrowid
    return relay.allow_once(ledger,tag,tool,args)


def submission(leaf, opened, direct):
    path=leaf/"app_protocol/TX.jsonl"
    if not path.is_file():
        return 0
    frames=[request for _,request in run.inherited.wire(path)]
    starts=[request["params"] for request in frames if request.get("method")=="turn/start"]
    need(not any(r.get("method")=="turn/steer" for r in frames) and len(starts)<=(0 if direct else 1),
         "Formal prompt repeated or acquired hidden steering")
    if starts:
        item,=starts
        need(item["input"]==[{"type":"text","text":PROMPT,"text_elements":[]}] and item["threadId"]==opened["thread_id"]
             and item["model"]==MODEL and item["effort"]==EFFORT,"Real turn contained a second input or incorrect prompt/model")
    return len(starts)


def cell(leaf,state,source,revision,source_sha,*,direct,baseline=False,admitted=None):
    start=now()
    app=ledger=opened=phase=None
    output={"status":"failed","prepared_scene_kind":state,"observed_turn_submissions":None,"calls":[],
            "outside_context_injected":False,"models_allowed":0 if direct else 1}
    run.product(source,revision)
    try:
        with patch.multiple(earlier,SOURCE=source,COMMIT=revision,SOURCE_SHA=source_sha),earlier.owned(leaf) as info:
            already_reverted=False
            try:
                work=leaf/"work"
                work.mkdir()
                binding,ledger=earlier.route(leaf,work,info)
                output["binding"]=pin(binding)
                app=earlier.prior.CounterApp(leaf,work,binding,ledger=ledger)
                opened,tools=open_model(app,binding,leaf)
                output["opened"]=opened
                if admitted is not None:
                    need(read(checked(opened["catalog"]))==read(checked(admitted["opened"]["catalog"])),
                         "Real native production catalog drifted from the same-state ordinary App gate")
                relay.bind_operator(ledger,opened["thread_id"])
                phase="setup"

                def ask(tag,tool,args,*,grant=True):
                    admitted=setup_grant(ledger,tag,tool,args) if grant else None
                    raw=ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,args,output["calls"])
                    body=ARCHIVE.body(raw)
                    put(leaf/(tag+".json"),{"grant_id":admitted,"actor":"reader" if tag.startswith("READER_") else "operator",
                             "arguments":args,"reply":raw,"body":body,"is_error":raw["isError"],"app_action":output["calls"][-1]})
                    return body,raw["isError"]

                draft.create(ask,info,"light")
                if state=="reverted":
                    body,before=draft.revert(ask,info)
                    already_reverted=True
                    output.update(operator_revert=pin(leaf/"OPERATOR_REVERT.json"),reverted_native=before)
                existing=read(leaf/"THREAD_START.json")
                history=app.request("thread/read",{"threadId":opened["thread_id"],"includeTurns":False})
                need(history["thread"]["id"]==existing["thread"]["id"]==opened["thread_id"] and history["thread"]["ephemeral"]
                     and not existing["thread"]["turns"] and not existing["instructionSources"], "App changed its initial ephemeral conversation")
                put(leaf/"EMPTY_READER_HISTORY.json",{"thread":opened["thread_id"],"thread_start":pin(leaf/"THREAD_START.json"),
                    "method":"normal thread/start empty; thread/read metadata only because ephemeral excludes includeTurns",
                    "catalog":opened["catalog"],"user_context_seeded":False,"developer_context_seeded":False})
                if direct and baseline:
                    output["ordinary_reader"]=run.public_reader(ask,tools,info)
                elif direct:
                    body,error=run.current(ask,"READER_MEASURE_CURRENT",tools[TOOL]["inputSchema"]["properties"]["session_id"]["const"])
                    if state=="reverted":
                        run.no_draft(body,error)
                    else:
                        need(not error,"Canonical ordinary App lookup cannot read its true active state")
                        run.mark_check(body,info)
                    output["ordinary_reader"]=pin(leaf/"READER_MEASURE_CURRENT.json")
                ready=now()
                ends=ready+WINDOW_NS
                need(ends+20_000_000_000<=info["owner"].deadline_ns,"Owned GUI cannot keep both the original turn deadline and return path")
                relay.counter.bind_thread(ledger,opened["thread_id"])
                app.counter_bound=True
                APP.arm(ledger,ready,ends)
                relay.transition(ledger,"setup","formal")
                phase="formal"
                output.update(ready_ns=ready,budget_deadline_ns=ends)
                if direct:
                    denied,error=ask("DIRECT_PREVIEW_NOT_GRANTED",TOOL,{"session_id":run.SESSION,"op":"preview",
                                       "edit":"repair_sparse","strength":"light","preview_ref":"current"},grant=False)
                    need(error and denied.get("reason")=="r1_unbound_execution" and denied["writes"]==0,
                         "Actual direct App attempt could write in readonly model phase")
                    output["status"]="preflight_no_handoff_pass"
                else:
                    turn=APP.ordinary_turn(app,opened["thread_id"],leaf,1,PROMPT,ends,{SERVER:run.TOOLS})
                    output["turn"]=pin(leaf/"turn_1/TURN.json")
                    output["status"]="answered" if turn["status"]=="pass" else "formal_turn_failure"
                after=(run.previous.unchanged(leaf,info["owner"],info["registration"],info["before"],info["before_probe"],"after_reader")
                       if already_reverted else draft.same_live_state(info,"after_reader"))
                output["readonly_unchanged"]=after
            except Exception:
                output["failure"]=traceback.format_exc()
            finally:
                try:
                    if "draft_created" in info and not already_reverted and phase in {"setup","formal"}:
                        relay.transition(ledger,phase,"post")
                        _,after=draft.revert(ask,info)
                        output.update(operator_revert=pin(leaf/"OPERATOR_REVERT.json"),reverted_native=after)
                    if "reverted_native" in output and "readonly_unchanged" in output:
                        output["native_custody_pass"]=True
                except Exception:
                    output["revert_failure"]=traceback.format_exc()
                earlier.close(leaf,app,ledger,output)
                if app and app.counter_error:
                    output["counter_observer_failure"]=app.counter_error
                output["observed_turn_submissions"]=submission(leaf,opened,direct)
    except Exception:
        output["native_or_custody_failure"]=traceback.format_exc()
    finally:
        leaf.mkdir(parents=True,exist_ok=True)
        output.update(wall_ns=now()-start,owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").is_file() else None)
        put(leaf/"RESULT.json",output)
    print(leaf.name, output["status"],output["observed_turn_submissions"],output.get("failure",""),
          output.get("native_or_custody_failure",""),output.get("revert_failure",""),flush=True)
    return output


def okay(result,direct):
    owner=result.get("owner_exit")
    return result.get("native_custody_pass") and owner and read(checked(owner))["status"]=="pass" and all(
        key not in result for key in ("revert_failure","native_or_custody_failure","counter_observer_failure")) and (
        result["observed_turn_submissions"]==0 and result["status"]=="preflight_no_handoff_pass" if direct else
        result["observed_turn_submissions"]==1)


def execute(generation,phase,source,commit,sha,*,only=None):
    direct=phase!="formal"
    base=ROOT/("preflight" if direct else "formal")/generation
    base.mkdir(parents=True,exist_ok=False)
    admitted={}
    if not direct:
        gate=read(GATE)
        need(gate["status"]=="pass" and gate["prompt"]==PROMPT and gate["candidate"]==commit and gate["order"]==ORDER,
             "No exact release for this two-slot formal protocol")
        admitted={slot:read(checked(v)) for slot,v in gate["app"].items()}
        for item in gate["pins"].values():
            checked(item)
        with (base.parent/"FORMAL_CLAIM.json").open("x",encoding="utf8") as file:
            json.dump({"gate":pin(GATE),"destination":str(base),"order":ORDER,"prompt":PROMPT,
                       "model":MODEL,"effort":EFFORT,"cap":CAP,"window_ns":WINDOW_NS},file,ensure_ascii=False)
    fixed={slot:state for slot,state in ORDER.items() if only in {None,slot}}
    slots={}
    sent=0
    for slot,state in fixed.items():
        leaf=base/slot
        result=cell(leaf,state,source,commit,sha,direct=direct,baseline=phase=="baseline",admitted=admitted.get(slot))
        slots[slot]=pin(leaf/"RESULT.json")
        sent+=result["observed_turn_submissions"]==1
        if not okay(result,direct):
            break
    success=len(slots)==len(fixed) and all(okay(read(checked(pin)),direct) for pin in slots.values())
    put(base/"RESULT.json",{"status":"pass" if success else "held","slots":slots,"actual_model_turns":sent,"order":fixed})
    return success


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("baseline","preflight","formal"))
    p.add_argument("generation")
    p.add_argument("--source",type=Path,default=run.A)
    p.add_argument("--commit",default=run.A_COMMIT)
    p.add_argument("--sha",default=run.A_SHA)
    p.add_argument("--only",choices=tuple(ORDER))
    opts=p.parse_args()
    need(re.fullmatch(r"[a-z][a-z0-9_]+",opts.generation) and (opts.only is None or opts.phase!="formal"),"Invalid phase control")
    raise SystemExit(0 if execute(opts.generation,opts.phase,opts.source,opts.commit,opts.sha,only=opts.only) else 1)
