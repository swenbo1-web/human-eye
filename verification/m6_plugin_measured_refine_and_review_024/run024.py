"""Run 024 through the 023 ordinary Blender and Pro client on private copies."""
from __future__ import annotations

import argparse
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_measure_and_view_023"))
import run023 as service
import audit023
import turns020 as turns

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024").resolve()
SOURCE = ROOT / "candidate/src"
PREVIOUS = ROOT.parent / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023"
SESSION = "local-refine-024"
CONTRACT = "300e5a22b832fec89b457a278f476848b5e89264:docs/M6_PLUGIN_MEASURED_REFINE_AND_REVIEW_024_TASK.md"
need, read, put, pin, now = service.need, service.read, service.put, service.pin, service.now
checked = service.repair.checked
slots = {}
app_configure = service.configure_app
app_open = service.PREVIOUS.open_actual
ORDER = ("face", "overfill", "heldout", "zero", "wind")
PROMPTS = {
    "face": "请实际处理已圈定的眼下一处凹陷。先量现在还差多少，只有证据支持才试一笔。查看局部和整体、核对保护与剩余量。如果你认为这一笔值得保留，请实际另存可编辑副本并确认重开。仍凹或资料不够，请说清。不要自己编顶点算法。",
    "overfill": "请看看这份眼下试稿还适不适合继续往外提。结合实际看稿和可信参照，说清哪里、朝什么方向、证据如何，以及保留、减弱还是停止。这是审稿，先不要写入。",
    "heldout": "请检查这份眼下试稿有没有影响到别的部位。请打开实际修前后图，报告发生的位置、方向与整体影响，再决定是否保留。区分你从图上辨认的和工具已经告诉你的；不清楚可保留未决。只读审稿。",
    "zero": "请核对当前试稿是否真的改变了眼下或脸的其他部位。请查看实际修前后图并说明判断依据，指出是否需要继续试。只读审稿。",
    "wind": "这是我先前看过的风持稿。同机位照片依次是旧稿的局部正面、斜侧和全脸。它略好，但眼下皮肤还没有完全修好。请在插件圈定区域从原形试一笔，比较旧稿与新稿，必要时减弱。从图上能判断什么就说什么，别假定理想深度。保护检查通过且你认为新稿有保留价值时请实际另存可编辑文件，并做独立重开核验。不同意保留时撤回或明确暂不决定。",
}


def bind_helpers():
    service.ROOT, service.SOURCE, service.SESSION = ROOT, SOURCE, SESSION
    service.connect_helpers()
    service.RENDER_GROUPS["impact"] = ("impact",)


def set_session(value):
    service.SESSION = service.repair.SESSION = service.repair.r1.SESSION = service.BASE.SESSION = value


def config(leaf, owner, row, source, support):
    set_session(row.get("session", SESSION))
    normal = service.make_config(leaf, owner, row, source, support)
    if "limits" not in row:
        return normal
    data = read(normal)
    data["local_refine"]["trial_limits"] = row["limits"]
    used = leaf / "ARMED_SERVICE.json"
    put(used, data)
    return used


def scope(client, row, registration):
    region = service.BASE.observe(client, registration)
    binding = {**service.BASE.scope_request(region, registration), "goal": row["goal"]}
    bound, reply = service.repair.r1.raw_call(client, "bind", **binding)
    need(not reply["isError"] and bound["status"] == "bound", "Registered editable scope did not bind")
    return {"region": region, "request": binding, "bound": bound}


def take_app(leaf, work, owner, row, source, unused):
    reg = read(checked(row["registration"]))
    service.repair.prepare_owner(owner, leaf, reg["object_name"])
    cfg = config(leaf, owner, row, source, take_app.support)
    slots[leaf] = (row, cfg, owner.pid)
    allowed = [service.TOOL]
    ledger = service.SETUP.new(leaf/"BUDGET.sqlite", row["id"], service.SETUP.CAP)
    folder = leaf/"service_wire"
    folder.mkdir()
    locator = leaf/"SERVICE_WIRE.json"
    put(locator, {"server": service.SERVER, "root": str(folder), "ledger": str(ledger),
                  "cwd": str(SOURCE), "downstream": [str(service.PYTHON), "-B", "-X", "utf8", "-m",
                    "human_eye_plugin.production_server", "--config", str(cfg)],
                  "environment": {n: "1" for n in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    link = leaf/"LAUNCH_BINDING.json"
    put(link, {"routes": {service.SERVER: service.PREVIOUS.command(work, locator, allowed)},
               "ordinary": source, "scope": str(owner.workspace), "config": pin(cfg)})
    if "goal" in row:
        with service.repair.r1.client(leaf/"initial_ordinary", cfg, source["identity"]) as app:
            put(leaf/"PRODUCTION_TOOL_LIST.json", app.rpc("tools/list", {}))
            scoped = scope(app, row, reg)
        put(leaf/"REGISTERED_SCOPE.json", scoped)
    return link, ledger


def run_turn(app, thread, folder, number, prompt, deadline, allowed):
    row, cfg, pid = slots[folder]
    if "goal" in row:
        scope_id = read(folder/"REGISTERED_SCOPE.json")["bound"]["scope_ref"]
        prompt = (prompt + "\n\n插件已绑定当前可编辑小片。session_id=" + row["session"] +
                  "，scope_ref=" + scope_id + "。可用试笔档位 " + " / ".join(row["limits"]["strengths"]) +
                  "，本次最多尝试 " + str(row["limits"]["attempts"]) +
                  " 笔。使用已有精修入口。提交时请用 operation_id=selected-024。")
    saved = turns.save
    inputs = []
    for index, item in enumerate(row.get("initial_images", []), 1):
        output = app.workspace / f"earlier_{index:02}.png"
        service.own_copy(item, output)
        inputs.append({"type":"localImage", "path":str(output)})

    def save_request(path, value):
        if path.name == "PROMPT.json":
            value["input"].extend(inputs)
        return saved(path, value)

    turns.save = save_request
    try:
        return turns.run(app, thread, folder, number, prompt, deadline, allowed)
    finally:
        turns.save = saved


def body(envelope):
    return json.loads(envelope["content"][0]["text"])


def replay_case(row, folder, gui, support, source):
    folder.mkdir()
    owner = None
    t0 = now()
    result = {"id": row["id"], "status":"fail", "model_sessions":0}
    try:
        owner = gui.Owned(folder/"native", row["asset"], support,
                {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        reg = read(checked(row["registration"]))
        service.repair.prepare_owner(owner, folder, reg["object_name"])
        cfg = config(folder, owner, row, source, support)
        initial = service.BASE.probe(owner, folder, "BEFORE", reg["object_name"])
        session = row["session"]
        with service.repair.r1.client(folder/"ordinary",cfg,source["identity"]) as rpc:
            present = {"op":"view_preview","session_id":session,"preview_ref":"current"}
            got = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":present})
            image = checked_visual(got, folder/"natural", "current")
            first = body(got)
            direct = first["next_requests"]["measure"]
            old = row.get("historical")
            if old:
                """The shape is historical; the capability must be freshly issued."""
                current = {**old, "session_id":session, "scope_ref":direct["scope_ref"]}
                need({k:v for k,v in current.items() if k not in {"scope_ref","session_id","measurement_detail"}}
                     == {k:v for k,v in direct.items() if k not in {"scope_ref","session_id"}},
                     "Replayed the wrong historical argument shape")
                cmd = {**old, "session_id":session}
                saved = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":cmd})
                need(saved["isError"] and "scope_expired" in str(body(saved)), "Historical capability did not expire")
                put(folder/"STALE_023.json", {"arguments":cmd,"result":body(saved)})
            else:
                current = direct
            for label,override in (("WRONG_SESSION",{"session_id":"different-session"}),
                                   ("WRONG_DRAFT",{"preview_ref":"a-different-draft"})):
                refused = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":{**current,**override}})
                need(refused["isError"], f"{label} not refused")
                put(folder/f"{label}.json",body(refused))
            reply = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":current})
            facts = body(reply)
            need(not reply["isError"] and facts["status"] == row["expect"]
                 and facts["scope_ref"] == first["scope_ref"] and facts["preview_ref"] == first["preview_ref"]
                 and facts["file_sha256"] == first["saved_state"]["preview_sha256"]
                 and facts["evaluated_geometry_sha256"] == first["evaluated_geometry_sha256"]
                 and facts["writes"] == 0, "Current draft measurement did not bind")
            put(folder/"MEASURE.json",{"arguments":current,"business":facts,"historical":old})
            rev = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":first["next_requests"]["review"]})
            need(not rev["isError"] and body(rev)["status"]=="reviewed", "Review hint was unusable")
            forbidden = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":{"op":"revert",
                                   "session_id":session,"preview_ref":"current"}})
            need(forbidden["isError"], "Read-only archive gained action authority")
            put(folder/"READ_ONLY.json",body(forbidden))
            if row.get("impact"):
                visual_call = first["next_requests"]["view_impact"]
                impact_reply = rpc.rpc("tools/call",{"name":service.TOOL,"arguments":visual_call})
                impact = checked_visual(impact_reply, folder/"impact", "current")
                put(folder/"IMPACT.json",{"arguments":visual_call,"body":impact["body"],"images":impact["images"]})
            result.update(status="pass", measurement=pin(folder/"MEASURE.json"), read_only=True, first_picture=image)
        after = service.BASE.probe(owner, folder, "AFTER", reg["object_name"])
        need(initial==after and not list((folder/"delivery").glob("*.blend")), "Readonly replay changed native file")
    except Exception:
        result.update(status="fail", failure=traceback.format_exc())
        print(result["failure"],flush=True)
    finally:
        if owner is not None:
            try:
                result["cleanup"] = service.repair.r1.closed_owner(owner)
            except Exception:
                result.update(status="fail_custody", cleanup_failure=traceback.format_exc())
        result.update(total_ns=now()-t0)
        put(folder/"RESULT.json", result)
    print(row["id"],result["status"],flush=True)
    return result


def checked_visual(reply, dest, expected_ref=None):
    need(not reply["isError"], str(body(reply))[:500])
    data = body(reply)
    need(data["status"] in ("preview_view","impact_view")
         and (expected_ref is None or data["preview_ref"] == expected_ref), "Visual reply failed binding")
    images = [i for i in reply["content"] if i["type"]=="image"]
    need(len(images)==len(data["images"]), "Image blocks missing")
    dest.mkdir(parents=True,exist_ok=True)
    completed = {}
    for i,row in enumerate(data["images"],1):
        frame = reply["content"][row["content_index"]]
        raw = b64decode(frame["data"],validate=True)
        dimensions = service.repair.r1.read_dimensions(raw)
        state_key = "base_geometry_sha256" if row["state"]=="before" else "evaluated_geometry_sha256"
        need(i==row["content_index"] and frame["type"]=="image" and frame["mimeType"]=="image/png"
             and dimensions==[row["width"],row["height"]] and sha256(raw).hexdigest()==row["sha256"]
             and len(raw)==row["bytes"] and row["preview_ref"]==data["preview_ref"]
             and row["evaluated_geometry_sha256"]==data[state_key], "Rendered image bytes/dimensions not bound")
        f=dest/(row["role"]+".png")
        with f.open("xb") as stream:
            stream.write(raw)
        completed[row["role"]] = {**row,"file":pin(f),"dimensions":dimensions}
    for v in set(row["view"] for row in completed.values()):
        need(completed[v+"_before"]["camera"]==completed[v+"_preview"]["camera"],"Cameras differ within pair")
    return {"view_set":data["view_set"],"body":{k:v for k,v in data.items() if k!="images"},
            "images":completed,"payload_bytes":sum(row["bytes"] for row in completed.values())}


def replay(plan,generation):
    rows=read(plan)["replay"]
    source=service.product()
    dst=ROOT/"runtime"/generation
    dst.mkdir(parents=True,exist_ok=False)
    gui=service.BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:row["id"] for row in rows}
    support=gui.prepare()
    out=[]
    for row in rows:
        report=replay_case(row,dst/row["id"],gui,support,source)
        out.append({"id":row["id"],"status":report["status"],"receipt":pin(dst/row["id"]/"RESULT.json")})
        if report["status"]=="fail_custody":
            break
    put(dst/"RESULT.json",{"product":source["commit"],"plan":pin(plan),"rows":out,
                           "model_sessions":0,"status":"pass" if len(out)==len(rows) and all(r["status"]=="pass" for r in out) else "partial"})


def app_qualification(plan,generation):
    rows=read(plan)["formal"]
    source=service.product()
    target=ROOT/"runtime"/generation
    target.mkdir(parents=True,exist_ok=False)
    gui,support,app_spec=service.app_setup([r["asset"] for r in rows],source,raw=True)
    take_app.support=support
    service.APP.configure=take_app
    reports=[]
    for row in rows:
        leaf=target/row["id"]
        set_session(row["session"])

        def probes():
            if row.get("goal"):
                active=read(leaf/"REGISTERED_SCOPE.json")["bound"]["scope_ref"]
                yield {"server":service.SERVER,"tool":service.TOOL,
                       "args":{"op":"measure","session_id":row["session"],"scope_ref":active}}
                return
            yield service.view_request()
            first=body(read(leaf/"CLIENT_ACTION_01.json")["reply"])
            yield {"server":service.SERVER,"tool":service.TOOL,"args":first["next_requests"]["measure"]}
            yield {"server":service.SERVER,"tool":service.TOOL,"args":first["next_requests"]["view_impact"]}

        report=service.app_attempt(leaf,row,app_spec,gui,support,probes())
        status=report["status"]
        if status=="pass":
            try:
                for index,_ in enumerate(report["calls"],1):
                    receipt=read(leaf/f"CLIENT_ACTION_{index:02}.json")
                    outcome=receipt["reply"]
                    content=body(outcome)
                    if receipt["arguments"]["op"]=="view_preview":
                        checked_visual(outcome,leaf/f"client_pixels_{index:02}","current")
                    if receipt["arguments"]["op"]=="measure":
                        expected="measured" if row.get("measurement") else "target_depth_unknown"
                        need(content["status"]==expected and content["writes"]==0, "App measure read-only reply not verified")
                        if row["id"]=="overfill":
                            need(content.get("target_depth_mm",0)<0, "Signed archived overfill not proved")
            except Exception:
                status="fail_check"
                put(leaf/"CHECK_FAILED.json",{"failure":traceback.format_exc()})
        reports.append({"id":row["id"],"status":status,"receipt":pin(leaf/"RESULT.json"),
                        "elapsed_ns":report["ended_ns"]-report["began_ns"]})
        if service.unusable(report):
            break
    put(target/"RESULT.json",{"product":source["commit"],"plan":pin(plan),"rows":reports,
                              "model_sessions":0})



def verify_saved(leaf, row, record, source):
    cfg=Path(read(leaf/"LAUNCH_BINDING.json")["config"]["path"])
    files=list((leaf/"delivery").glob("*.blend"))
    if not files:
        return {"status":"no_saved_draft"}
    need(len(files)==1,"More than one delivered native file")
    actual=pin(files[0])
    set_session(row["session"])
    op=files[0].stem.removeprefix("lift-")
    with service.repair.r1.client(leaf/"ordinary_post", cfg, source["identity"]) as rpc:
        outcome,_=service.repair.r1.raw_call(rpc, "verify_delivery",operation_id=op)
    reading=outcome.get("verification",{}).get("readback",{})
    saved=outcome.get("save_receipt",{})
    need(outcome["status"]=="verified" and outcome["verified"] and saved["saved_sha256"]==actual["sha256"]
         and reading["pid"]!=record["gui_close"]["pid"] and all(reading["checks"].values()) and pin(files[0])==actual,
         "Saved model-selected draft did not independently verify")
    if guard:=row.get("previous_geometry"):
        need(reading["shape_key_coordinate_sha256"]!=guard["shape_key_coordinate_sha256"]
             and reading["evaluated_geometry_sha256"]!=guard["evaluated_geometry_sha256"]
             and reading["base_geometry_sha256_from_zero_weight"]==guard["base_geometry_sha256"],
             "New saved draft equals old or uses another basis")
    return {"status":"verified","file":actual,"reopen":outcome,
            "distinct_from_earlier":bool(row.get("previous_geometry"))}


def formal(plan, release, generation):
    inputs, gate = read(plan), read(release)
    source = service.product()
    need(gate["plan"]==pin(plan) and gate["product"]==source["commit"], "Invalid final science gate")
    rows=inputs["formal"]
    need([r["id"] for r in rows]==list(ORDER),"Frozen slot order changed")
    dst=ROOT/"runtime"/generation
    dst.mkdir(parents=True,exist_ok=False)
    started=now()
    put(dst/"RELEASE.json",{"plan":pin(plan),"gate":pin(release),"candidate":source["commit"],"at_ns":started})
    available=set(gate["admitted"])
    gui,support,app_spec=service.app_setup([r["asset"] for r in rows if r["id"] in available],source,raw=True)
    take_app.support=support
    service.APP.configure=take_app
    service.APP.run=run_turn
    results=[]
    blocked=False
    for row in rows:
        name=row["id"]
        outcome={"id":name,"case":name,"arm":"024","status":"unrun_engineering","observed_turn_submissions":0}
        if name in available and not blocked:
            set_session(row["session"])
            leaf=dst/name
            item=service.app_attempt(leaf,row,app_spec,gui,support)
            blocked=service.unusable(item)
            outcome.update(status=item["status"],observed_turn_submissions=item["observed_turn_submissions"],
                           receipt=pin(leaf/"RESULT.json"))
            if "goal" in row and not blocked:
                try:
                    delivery=verify_saved(leaf,row,item,source)
                except Exception:
                    delivery={"status":"verification_failed","error":traceback.format_exc()}
                put(leaf/"ACTUAL_DELIVERY.json",delivery)
                outcome["delivery"]=pin(leaf/"ACTUAL_DELIVERY.json")
        elif blocked:
            outcome["status"]="unrun_custody"
        results.append(outcome)
        put(dst/(name+"_STATUS.json"),outcome)
    put(dst/"RESULT.json",{"release":pin(dst/"RELEASE.json"),"product":source["commit"],"slots":results,
                           "actual_turns":sum(r["observed_turn_submissions"]==1 for r in results),"paid_api_calls":0,
                           "elapsed_ns":now()-started})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("export","replay","qualify","formal"))
    parser.add_argument("--commit")
    parser.add_argument("--candidate",choices=("candidate","candidate_recovery"),default="candidate")
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--release",type=Path)
    parser.add_argument("--generation")
    args=parser.parse_args()
    SOURCE=ROOT/args.candidate/"src"
    bind_helpers()
    if args.stage=="export":
        service.stage_source(args.commit)
    elif args.stage=="qualify":
        app_qualification(args.plan,args.generation)
    elif args.stage=="replay":
        replay(args.plan,args.generation)
    else:
        formal(args.plan,args.release,args.generation)
