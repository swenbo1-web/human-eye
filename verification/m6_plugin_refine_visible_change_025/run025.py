"""Run frozen 025 pairs via the unchanged ordinary clients and protocol."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_measured_refine_and_review_024"))
import run024 as last
import turns020

service=last.service
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-CHANGE-025").resolve()
PARENT="b86e3b54a71b0225e6ac861f1a390e3ff02a3fd9"
BASELINE="dbfdac1f9f860d25fa99e6db851a2a90ead253d7"
CONTRACT="069e34cfb26fbac5fdf9d28aab7e2f5f302a91c1:docs/M6_PLUGIN_REFINE_VISIBLE_CHANGE_025_TASK.md"
BASE_DIR=ROOT/"baseline/src"
CANDIDATE_DIR=ROOT/"candidate/src"
SESSION="local-refine-025"
need, read, put, pin, checked, now=last.need,last.read,last.put,last.pin,last.checked,last.now
make_config=last.config
base_scope=last.scope
SLOT_ORDER=("s01","s02","s03","s04","s05")
PROMPT=(
    "请在 Human Eye 里查看这份试稿的实际修前和当前图，再决定这笔是否值得保留。"
    "先用当前稿的默认看稿，对照后如果需要可以打开其他视角或放大。请说明实际从图上看见的位置、变化和影响，"
    "区分插件报告的几何事实与自己从图上辨认的外观。对看不清或图外的地方说明限制。"
    "如果你认为没改动，也请说明证据覆盖了哪里。只读审稿。"
)
FACE_PROMPT=(
    "请看已圈定的眼下的轻档试稿，量一下还剩多少凹陷。判断能不能在原修前和原保护范围内再试一档。"
    "如果有根据，就试一次下一档，比较两档，检查它有没有补过头、牵动正常组织或破坏眼下的外观。"
    "你可以选下一个稿、保留轻档或停下。若选定一稿，请实际保存可编辑副本并独立验证重开。"
    "请分别说清实际改善和仍没解决的部分。"
)


def select_tree(source):
    last.ROOT,last.SOURCE,last.SESSION=ROOT,source,SESSION
    last.bind_helpers()
    service.SOURCE=source
    return source


def sources():
    found={}
    for arm,src in (("A",BASE_DIR),("B",CANDIDATE_DIR)):
        select_tree(src)
        found[arm]=service.product()
    need(found["A"]["commit"]==BASELINE, "Frozen comparison source drift")
    return found


def configure(leaf,owner,row,source,support):
    clean={**row,"arm":"local"}
    cfg=make_config(leaf,owner,clean,source,support)
    if row["arm"]=="A":
        return cfg
    refined=read(cfg)
    refined["local_refine"]["visual"]["first_view_set"]="visible_change"
    target=leaf/"LIVE_VISIBLE_CHANGE.json"
    put(target,refined)
    return target


def scope_with_light(client,row,registration):
    bound=base_scope(client,row,registration)
    if row.get("mode")!="face":
        return bound
    args={"scope_ref":bound["bound"]["scope_ref"],"edit":"repair_measured","strength":"light"}
    result,reply=service.repair.r1.raw_call(client,"preview",**args)
    need(not reply["isError"] and result["status"]=="previewed" and
         result["shape_key_coordinate_sha256"]==row["prior_light"]["shape_key_coordinate_sha256"]
         and result["evaluated_geometry_sha256"]==row["prior_light"]["evaluated_geometry_sha256"]
         and result["base_geometry_sha256"]==row["prior_light"]["base_geometry_sha256"],
         "Starting light preview does not reproduce the accepted original")
    return {**bound,"light_preview":result}


def run_turn(app,thread,folder,number,prompt,deadline,allowed):
    row,_,_=last.slots[folder]
    if row.get("mode")=="face":
        registered=read(folder/"REGISTERED_SCOPE.json")
        current=registered["light_preview"]["preview_ref"]
        scope=registered["bound"]["scope_ref"]
        prompt += (
            "\n\n插件已绑定这块当前皮肤。会话 "+row["session"]+"，范围 "+scope+
            "，当前轻档预览 "+current+
            "。可以用 scope_ref 和 preview_ref 复量当前稿。"
            "按已量深度试笔使用 repair_measured。已试轻档，本会话还有一次预览权限，可从原修前试 moderate。"
            "新预览会使轻档的预览引用失效。若更喜欢轻档，可撤回并明确沿用前一批已存的轻档。"
            "实际选定当前稿另存时请用 operation_id=selected-025。"
        )
    return turns020.run(app,thread,folder,number,prompt,deadline,allowed)


def call_args(session,op,**values):
    return {"server":service.SERVER,"tool":service.TOOL,"args":{"op":op,"session_id":session,**values}}


def publication(reply,destination,expected=None):
    need(not reply["isError"],str(last.body(reply))[:400])
    body=last.body(reply)
    if body["view_set"]!="visible_change":
        return last.checked_visual(reply,destination,expected)
    need(body["status"]=="preview_view" and (expected is None or body["preview_ref"]==expected),
         "Visible change response is not the expected draft")
    rows=body["images"]
    need(len(rows)==len(reply["content"])-1, "ImageContent count does not match published roles")
    destination.mkdir(parents=True,exist_ok=True)
    actual={}
    for index,row in enumerate(rows,1):
        block=reply["content"][index]
        need(row["content_index"]==index and row["preview_ref"]==body["preview_ref"]
             and block["type"]=="image" and block["mimeType"]=="image/png", "Image binding does not match reply")
        raw=b64decode(block["data"],validate=True)
        dims=service.repair.r1.read_dimensions(raw)
        need(dims==[row["width"],row["height"]] and len(raw)==row["bytes"]
             and sha256(raw).hexdigest()==row["sha256"],"Visible change pixels or dimensions mismatch")
        states=row["state_bindings"] if row["state"]=="shared" else {row["state"]:row}
        need(set(states)==({"before","preview"} if row["state"]=="shared" else {row["state"]}),"Invalid shared frame state")
        for key,binding in states.items():
            need(binding["evaluated_geometry_sha256"]==body[
                "base_geometry_sha256" if key=="before" else "evaluated_geometry_sha256"],
                "Shared original is not associated with a true state")
        path=destination/(row["role"]+".png")
        with path.open("xb") as stream:
            stream.write(raw)
        actual[row["role"]]={**row,"dimensions":dims,"file":pin(path)}
    return {"view_set":body["view_set"],"body":{k:v for k,v in body.items() if k!="images"},
            "images":actual,"payload_bytes":sum(row["bytes"] for row in actual.values())}


def ordinary_call(leaf,index,dest,expected):
    response=read(leaf/f"CLIENT_ACTION_{index:02}.json")
    checked_result=publication(response["reply"],dest,expected)
    matched=[]
    for wire in leaf.glob("service_wire/*/OUT.jsonl"):
        with wire.open("rb") as stream:
            for line in stream:
                if json.loads(line).get("result")==response["reply"]:
                    matched.append(pin(wire))
                    break
    need(len(matched)==1,"Assembled App view did not equal actual production stdio")
    return {**checked_result,"provider":matched[0],"client_wait_ns":response["end_ns"]-response["begin_ns"]}


def setup(rows,source):
    gui,support,app_spec=service.app_setup([row["asset"] for row in rows],source,raw=True)
    last.take_app.support=support
    last.config=configure
    last.scope=scope_with_light
    service.APP.configure=last.take_app
    service.APP.run=run_turn
    return gui,support,app_spec


def app_qualify(plan,name):
    matrix=read(plan)
    rows=matrix["engineering"]
    prod=sources()
    dst=ROOT/"runtime"/name
    dst.mkdir(parents=True,exist_ok=False)
    gui,support,_=setup(rows,prod["B"])
    results=[]
    for row in rows:
        select_tree(BASE_DIR if row["arm"]=="A" else CANDIDATE_DIR)
        session=row["session"]
        last.set_session(session)
        leaf=dst/row["id"]

        def steps():
            preview="current"
            if row.get("mode")=="face":
                preview=read(leaf/"REGISTERED_SCOPE.json")["light_preview"]["preview_ref"]
            yield call_args(session,"view_preview",preview_ref=preview)
            yield call_args(session,"view_preview",preview_ref=preview,view_set="complete")
            if row.get("mode")!="face":
                yield call_args(session,"view_preview",preview_ref=preview,view_set="impact")

        receipt=service.app_attempt(leaf,row,{"006":prod[row["arm"]]},gui,support,steps())
        report={"id":row["id"],"case":row["case"],"arm":row["arm"],"status":receipt["status"],
                "receipt":pin(leaf/"RESULT.json"),"product":prod[row["arm"]]["commit"]}
        if receipt["status"]=="pass":
            try:
                n=len(receipt["calls"])
                ref="current" if row.get("mode")!="face" else read(leaf/"REGISTERED_SCOPE.json")["light_preview"]["preview_ref"]
                report["views"]=[ordinary_call(leaf,i,leaf/f"pixels_{i:02}",ref) for i in range(1,n+1)]
                need(report["views"][0]["view_set"]==("visible_change" if row["arm"]=="B" else "detail"),
                     "Wrong default presentation")
                report["catalog"]=receipt["opened"]["catalog"]
            except Exception:
                report.update(status="image_check_failed",failure=traceback.format_exc())
        results.append(report)
        put(leaf/"QUALIFICATION.json",report)
        if service.unusable(receipt):
            break
    put(dst/"RESULT.json",{"plan":pin(plan),"rows":results,"model_sessions":0,
                           "products":{k:v["commit"] for k,v in prod.items()}})


def formal(plan,gate,name):
    schema,release=read(plan),read(gate)
    need(release["plan"]==pin(plan),"Science plan and engineering release are not paired")
    prod=sources()
    need(release["products"]=={k:v["commit"] for k,v in prod.items()}, "Product bytes differ from release")
    rows=schema["formal"]
    need(tuple(r["id"] for r in rows)==SLOT_ORDER,"Unexpected formal denominator")
    dst=ROOT/"runtime"/name
    dst.mkdir(parents=True,exist_ok=False)
    begin=now()
    put(dst/"RELEASE.json",{"plan":pin(plan),"release":pin(gate),"started_ns":begin})
    allowed={x for x in release["admitted"]}
    gui,support,_=setup([r for r in rows if r["id"] in allowed],prod["B"])
    outcomes=[]
    blocked=False
    for row in rows:
        outcome={k:row[k] for k in ("id","case","arm")}
        outcome.update(status="unrun_custody" if blocked else "unrun_engineering",observed_turn_submissions=0)
        if row["id"] in allowed and not blocked:
            select_tree(BASE_DIR if row["arm"]=="A" else CANDIDATE_DIR)
            last.set_session(row["session"])
            receipt=None
            attempts=[]
            for attempt in (1,2):
                leaf=dst/(row["id"] if attempt==1 else row["id"]+"_attempt_002")
                receipt=service.app_attempt(leaf,row,{"006":prod[row["arm"]]},gui,support)
                attempts.append(pin(leaf/"RESULT.json"))
                blocked=service.unusable(receipt)
                if blocked or receipt["observed_turn_submissions"]!=0 or list(leaf.glob("turn_*/SUBMISSION_INTENT.json")):
                    break
            outcome.update(status=receipt["status"],observed_turn_submissions=receipt["observed_turn_submissions"],
                           receipt=attempts[-1],attempts=attempts)
            if row.get("mode")=="face" and not blocked:
                try:
                    delivery=last.verify_saved(leaf,row,receipt,prod[row["arm"]])
                except Exception:
                    delivery={"status":"verification_failed","failure":traceback.format_exc()}
                put(leaf/"ACTUAL_DELIVERY.json",delivery)
                outcome["delivery"]=pin(leaf/"ACTUAL_DELIVERY.json")
        outcomes.append(outcome)
        put(dst/(row["id"]+"_STATUS.json"),outcome)
    put(dst/"RESULT.json",{"release":pin(dst/"RELEASE.json"),"slots":outcomes,
        "actual_turns":sum(row["observed_turn_submissions"]==1 for row in outcomes),
        "paid_api_calls":0,"elapsed_ns":now()-begin})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("export","qualify","formal"))
    parser.add_argument("--arm",choices=("A","B"))
    parser.add_argument("--commit")
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--gate",type=Path)
    parser.add_argument("--generation")
    args=parser.parse_args()
    if args.stage=="export":
        source=select_tree(BASE_DIR if args.arm=="A" else CANDIDATE_DIR)
        service.stage_source(args.commit)
    elif args.stage=="qualify":
        app_qualify(args.plan,args.generation)
    else:
        formal(args.plan,args.gate,args.generation)
