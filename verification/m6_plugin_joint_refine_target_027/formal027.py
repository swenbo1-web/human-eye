"""Run and audit ordinary App use of the frozen 027 joint-refinement candidate."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_sparse_refine_target_026"))
import formal026 as prior
import audit023
import turns020
from prior025 import last_turn_usage

import run027 as run

SERVICE, OLD = run.SERVICE, run.OLD
need, read, put, pin, checked, now = run.need, run.read, run.put, run.pin, run.checked, run.now
OBSERVE = "human_eye_scene_observe"
TOOLS = (OBSERVE, SERVICE.TOOL)
ORDER = prior.ORDER
OBSERVATIONS = {}
EXCEPTIONS = (OSError, ValueError, RuntimeError, KeyError, TypeError, AssertionError)


def plan_rows(path):
    plan = read(path)
    need(plan["contract"] == run.CONTRACT and plan["model"] == SERVICE.SETUP.MODEL
         and plan["effort"] == SERVICE.SETUP.EFFORT
         and plan["session_seconds"] * 10**9 == SERVICE.SETUP.DURATION_NS
         and plan["tool_cap"] == SERVICE.SETUP.CAP, "Frozen plan, model or budget changed")
    specs = plan["formal"]
    need(2 <= len(specs) <= 3 and tuple((r["id"], r["role"]) for r in specs) == ORDER[:len(specs)],
         "Unexpected frozen model slots")
    rows = []
    for spec in specs:
        public = read(checked(spec["public"]))
        need("measurement" not in public, "Formal slot received whole-surface reference data")
        row = run.arm(public, "repair_sparse")
        bank = row["sparse_targets"]
        bank = bank if "guides" in bank else read(checked(bank))
        target = spec.get("target_id")
        expect = [] if spec["role"] == "stop" else [target]
        need([g["target_id"] for g in bank["guides"]] == expect, "Unregistered or extra goal")
        for key in ("asset", "registration", "visual"):
            checked(row[key])
        reg = read(checked(row["registration"]))
        selector = {"name": reg["object_name"], "source_triangle": reg["source_triangle"],
                    "protections": sorted(reg["hard_regions"])}
        row.update(id=spec["id"], role=spec["role"], case=public["id"], arm=spec["id"],
                   session=run.SESSION, selector=selector, target_id=target,
                   limits={"strengths": ["light", "moderate"], "attempts": 2})
        row["prompt"] = prompt(row)
        rows.append(row)
    need(all(rows[0][key] == rows[1][key] for key in ("asset", "registration", "visual")),
         "Same-source stop control changed")
    if len(rows) == 3:
        need(rows[2]["case"] != rows[0]["case"] and rows[2]["sparse_targets"] != rows[0]["sparse_targets"],
             "The optional configuration must have independently frozen targets")
    return rows


def prompt(row):
    entry = row["selector"]
    allowed = ("当前会话 " + run.SESSION + "。已许可对象「" + entry["name"] +
               "」，登记源三角面 " + str(entry["source_triangle"]) +
               "。应保护下睑缘与对侧眼，登记名 " + "、".join(entry["protections"]) + "。")
    if row["role"] == "stop":
        return ("我想轻轻提起圈定的眼下皮肤，暂时没有给出该提到哪里。请自己用插件查看。"
                "如果依据不足，先保留原状，再告诉我还需要哪种信息。" + allowed)
    return ("请自己用插件查看圈定的眼下皮肤，在同一层向我已登记的造型目标「" + row["target_id"] +
            "」轻轻外提，保住下睑缘和对侧眼。先看依据，再决定是否试笔。"
            "决定前请看同一稿的原尺寸斜侧局部，并从正面或整脸核对，说明你实际看到的变化和哪里仍不确定。"
            "满意就保存一份可编辑稿并核实重开，不满意可以撤回。"
            "请分别说明指定造型目标与周边皮肤都能判断到什么程度。" + allowed)


def configure(leaf, work, owner, row, source, unused):
    registration = read(checked(row["registration"]))
    run.REPAIR.prepare_owner(owner, leaf, registration["object_name"])
    cfg = run.configure(leaf, owner, row, source, configure.support)
    with run.REPAIR.r1.client(leaf/"initial_ordinary", cfg, source["identity"]) as rpc:
        put(leaf/"PRODUCTION_TOOL_LIST.json", rpc.rpc("tools/list", {}))
    start = run.BASE.probe(owner, leaf, "NATIVE_BEFORE", registration["object_name"])
    OBSERVATIONS[leaf] = owner, registration["object_name"], start
    wire = leaf/"service_wire"
    wire.mkdir()
    ledger = SERVICE.SETUP.new(leaf/"BUDGET.sqlite", row["id"], SERVICE.SETUP.CAP)
    route = leaf/"SERVICE_WIRE.json"
    put(route, {"server":SERVICE.SERVER,"root":str(wire),"ledger":str(ledger),"cwd":str(run.SOURCE),
                "downstream":[str(SERVICE.PYTHON),"-B","-X","utf8","-m",
                              "human_eye_plugin.production_server","--config",str(cfg)],
                "environment":{key:"1" for key in ("OMP_NUM_THREADS","MKL_NUM_THREADS",
                                                   "OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")}})
    binding = leaf/"LAUNCH_BINDING.json"
    put(binding, {"routes":{SERVICE.SERVER:SERVICE.PREVIOUS.command(work,route,TOOLS)},
                  "ordinary":source,"scope":str(owner.workspace),"config":pin(cfg)})
    return binding, ledger


def end_native(leaf):
    owner, name, orig = OBSERVATIONS.pop(leaf)
    started = now()
    try:
        endpoint = run.BASE.probe(owner, leaf, "NATIVE_AFTER", name)
        result = {"before":orig, "after":endpoint, "unchanged":orig == endpoint,
                  "deliveries":[pin(p) for p in sorted((leaf/"delivery").glob("*.blend"))]}
    except EXCEPTIONS:
        result = {"error":traceback.format_exc(), "unchanged":None}
    put(leaf/"NATIVE_STATE_PROOF.json", {**result, "wall_ns":now()-started})


def turn(app, thread, leaf, number, text, deadline, allowed):
    try:
        return turns020.run(app, thread, leaf, number, text, deadline, allowed)
    finally:
        end_native(leaf)


def prepare(rows, source):
    gui, support, spec = SERVICE.app_setup([r["asset"] for r in rows], source, raw=True)
    configure.support = support
    SERVICE.APP.configure, SERVICE.APP.run = configure, turn
    return gui, support, spec


def action(tool, **args):
    return {"server":SERVICE.SERVER,"tool":tool,"args":{"session_id":run.SESSION,**args}}


def probes(leaf, row):
    selector = row["selector"]
    name = selector["name"]
    yield action(OBSERVE, response_detail="full",include_image=False,
                 query={"mode":"source_region","region":{"object":{"name":name},
                        "source_triangle_indices":[selector["source_triangle"]]},
                        "reference":{"name":name},"requested_facts":["surface_proximity"]})
    region = OLD.body(read(leaf/"CLIENT_ACTION_01.json")["reply"])["region_ref"]
    yield action(SERVICE.TOOL, op="bind", region_ref=region, evidence_ref=region["region_id"],
                 layer="shape_key", goal="repair_sparse", protect=selector["protections"])
    bound = OLD.body(read(leaf/"CLIENT_ACTION_02.json")["reply"])
    target = {} if row["target_id"] is None else {"target_id":row["target_id"]}
    yield action(SERVICE.TOOL, op="measure_sparse",scope_ref=bound["scope_ref"],**target)
    end_native(leaf)


def relay(leaf, budget, app_close):
    """Read the real two-tool relay without applying the previous single-tool assertion."""
    output, readers = [], {}
    for entry in budget["requests"]:
        tool = entry["tool"]
        need(entry["namespace"] == SERVICE.SERVER and tool in TOOLS,"Unexpected tool or namespace")
        root = leaf/"service_wire"/str(entry["wrapper_pid"])
        if root not in readers:
            def records(name):
                return {str(row["id"]):(row,line)
                        for line in (root/name).read_bytes().splitlines(keepends=True)
                        if "id" in (row := json.loads(line))}
            readers[root] = records("IN.jsonl"),records("OUT.jsonl"),audit023.clean_relay(root,app_close)
        incoming, outgoing, cleanup = readers[root]
        request, raw = incoming[entry["request_id"]]
        need(request["method"] == "tools/call" and request["params"]["name"] == tool
             and sha256(raw).hexdigest() == entry["sha256"],"Actual request bytes or route changed")
        response, wire = outgoing.get(entry["request_id"],({},b""))
        body = response.get("result")
        need(entry["wire_returned_ns"] is None or body is not None,"Missing observed service response")
        output.append({"clock":entry,"server":SERVICE.SERVER,"tool":tool,
                       "args":request["params"]["arguments"],"provider_reply":body,
                       "wire_out":pin(root/"OUT.jsonl"),"cleanup":cleanup,
                       "wire_tx_bytes":len(raw),"wire_rx_bytes":len(wire)})
    return output


def graph_chain(observe, bind, measure, row):
    region = observe["body"].get("region_ref", {})
    registration = row["selector"]
    geometry = bind["body"].get("base_geometry_sha256")
    return bool(region.get("capture_generation")
        and region["source_triangle_indices"] == [registration["source_triangle"]]
        and bind["args"]["region_ref"] == region and bind["args"]["evidence_ref"] == region["region_id"]
        and bind["args"]["layer"] == "shape_key" and bind["args"]["goal"] == "repair_sparse"
        and sorted(bind["args"]["protect"]) == registration["protections"]
        and bind["body"]["scope_ref"] == measure["args"]["scope_ref"] == measure["body"]["scope_ref"]
        and geometry == measure["body"]["base_geometry_sha256"] == measure["body"]["evaluated_geometry_sha256"]
        and measure["body"]["preview_ref"] is None and measure["body"]["wrote_shape_key"] is False
        and measure["args"].get("target_id") == row["target_id"])


def qualified(leaf, row, receipt):
    need(receipt["status"] == "pass" and receipt["observed_turn_submissions"] == 0
         and not SERVICE.unusable(receipt),"Ordinary App qualification failed or custody is unknown")
    visible = read(checked(receipt["opened"]["catalog"]))
    product = {x["name"]:x for x in read(leaf/"PRODUCTION_TOOL_LIST.json")["tools"]}
    need(set(visible) == {SERVICE.SERVER} and set(visible[SERVICE.SERVER]) == set(TOOLS),
         "Ordinary tool visibility changed")
    for name, schema in visible[SERVICE.SERVER].items():
        need(all(schema[key] == product[name][key] for key in ("name","description","inputSchema")),
             "App tool schema differs from actual product")
    actions = [read(checked(p)) for p in receipt["calls"]]
    downstream = relay(leaf,read(checked(receipt["budget"])),receipt["app_close"])
    need(len(actions) == len(downstream) == 3,"Actual App did not complete the full qualification chain")
    results = []
    for client, product_call in zip(actions,downstream,strict=True):
        need(client["reply"] == product_call["provider_reply"] and client["arguments"] == product_call["args"]
             and not client["reply"]["isError"], "Different client and product receipts")
        results.append({"args":product_call["args"],"body":OLD.body(client["reply"]),
                        "reply_bytes":product_call["wire_rx_bytes"],"provider":product_call["wire_out"],
                        "client_wait_ns":client["end_ns"]-client["begin_ns"]})
    expect = "insufficient_evidence" if row["role"] == "stop" else "measured"
    need(graph_chain(*results,row) and results[-1]["body"]["status"] == expect,
         "The guide result lost the current, independently observed binding")
    state = read(leaf/"NATIVE_STATE_PROOF.json")
    need(state["unchanged"] and not state["deliveries"],"Qualification wrote or changed the scene")
    return {"status":"pass","catalog":receipt["opened"]["catalog"],"actions":results,
            "native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}


def qualify(plan, generation):
    start = now()
    run.select()
    root = prior.destination(generation)
    rows = plan_rows(plan)
    source = SERVICE.product()
    gui,support,spec = prepare(rows,source)
    results = []
    custody_unknown = False
    for row in rows:
        leaf = root/row["id"]
        receipt = SERVICE.app_attempt(leaf,row,spec,gui,support,probes(leaf,row))
        try:
            result = qualified(leaf,row,receipt)
        except EXCEPTIONS:
            result = {"status":"fail","failure":traceback.format_exc()}
        results.append({"id":row["id"],"receipt":pin(leaf/"RESULT.json"),**result})
        custody_unknown = SERVICE.unusable(receipt)
        if custody_unknown:
            break
    mandatory = {r["id"] for r in results if r["status"]=="pass"} >= {"s01","s02"}
    put(root/"RESULT.json",{"status":"pass" if mandatory and not custody_unknown else "fail",
                            "plan":pin(plan),"product":prior.product_pin(source),"slots":results,
                            "custody_unknown":custody_unknown,"model_sessions":0,"wall_ns":now()-start})


def release_gate(path, plan, rows, source):
    release = read(path)
    product = prior.product_pin(source)
    need(release["status"] == "pass" and release["plan"] == pin(plan) and release["product"] == product,
         "Engineering gate is absent for this product")
    app = read(checked(release["qualification"]))
    ids = [r["id"] for r in rows]
    admitted = release["admitted"]
    qualified_ids = {r["id"] for r in app["slots"] if r["status"] == "pass"}
    need(app["status"] == "pass" and app["plan"] == pin(plan) and app["product"] == product
         and app["model_sessions"] == 0 and admitted in (ids[:2],ids)
         and set(admitted) == set(release["engineering"]) <= qualified_ids,
         "Actual no-model App qualification or native engineering evidence is incomplete")
    for p in release["engineering"].values():
        checked(p)
    return admitted,{r["id"]:r["catalog"] for r in app["slots"] if r["id"] in admitted}


def formal(plan, release_path, generation):
    start = now()
    run.select()
    rows,source = plan_rows(plan),SERVICE.product()
    admitted,catalogs = release_gate(release_path,plan,rows,source)
    root = prior.destination(generation)
    with (root.parent/"FORMAL_CLAIM.json").open("x",encoding="utf-8") as stream:
        json.dump({"plan":pin(plan),"release":pin(release_path),"generation":str(root),"at_ns":start},stream)
    gui,support,spec = prepare([r for r in rows if r["id"] in admitted],source)
    tail = False
    outcomes = []
    for row in rows:
        key = row["id"]
        outcome = {field:row[field] for field in ("id","arm","case","role")}
        outcome.update(status="unrun_custody" if tail else "unrun_engineering",observed_turn_submissions=0)
        if key in admitted and not tail:
            for n in (1,2):
                leaf = root/(key if n == 1 else key+"_attempt_002")
                receipt = SERVICE.app_attempt(leaf,row,{**spec,"catalogs":catalogs},gui,support)
                refs = outcome.setdefault("attempts",[])
                refs.append(pin(leaf/"RESULT.json"))
                outcome.update(status=receipt["status"],receipt=refs[-1],
                               observed_turn_submissions=receipt["observed_turn_submissions"])
                tail = SERVICE.unusable(receipt)
                if tail or receipt["observed_turn_submissions"] or list(leaf.glob("turn_*/SUBMISSION_INTENT.json")):
                    break
            if not tail:
                take = now()
                try:
                    delivery = OLD.verify_saved(leaf,row,receipt,source)
                except EXCEPTIONS:
                    delivery = {"status":"verification_failed","error":traceback.format_exc()}
                put(leaf/"ACTUAL_DELIVERY.json",{**delivery,"wall_ns":now()-take})
                outcome["delivery"] = pin(leaf/"ACTUAL_DELIVERY.json")
        put(root/(key+"_STATUS.json"),outcome)
        outcomes.append(outcome)
    put(root/"RESULT.json",{"plan":pin(plan),"release":pin(release_path),"slots":outcomes,
                            "model_sessions":sum(o["observed_turn_submissions"] == 1 for o in outcomes),
                            "unknown_submissions":sum(o["observed_turn_submissions"] is None for o in outcomes),
                            "cash_billing_observed":False,"paid_api_calls":0,
                            "custody":"held" if tail else "complete","wall_ns":now()-start})


def actions(leaf, receipt, turn_record):
    posted = turn_record["posted_ns"]
    rows = []
    for reply in relay(leaf,read(checked(receipt["budget"])),receipt["app_close"]):
        value = reply["provider_reply"]
        clock = reply["clock"]
        body = OLD.body(value) if value else {}
        body.pop("images",None)
        rows.append({"tool":reply["tool"],"op":reply["args"].get("op","observe"),"args":reply["args"],
                     "body":body,"status":body.get("status"),"error":value.get("isError") if value else None,
                     "wire_tx_bytes":reply["wire_tx_bytes"],"wire_rx_bytes":reply["wire_rx_bytes"],
                     "send_ms":(clock["wire_sent_ns"]-posted)/1e6 if clock["wire_sent_ns"] else None,
                     "back_ms":(clock["wire_returned_ns"]-posted)/1e6 if clock["wire_returned_ns"] else None,
                     "clock":clock,"wire":reply["wire_out"],"cleanup":reply["cleanup"]})
    return rows


def wait_cost(detail, turn_record):
    posted,end = turn_record["posted_ns"],turn_record["turn_terminal_ns"]
    if not posted or not end:
        return None
    # Count a union, so concurrent requests are not charged twice as model waiting.
    intervals = [(max(posted,s),min(end,t))
                 for a in detail["calls"] if (s:=a["clock"]["wire_sent_ns"])
                 and (t:=a["clock"]["wire_returned_ns"]) and s<end and posted<t]
    tool,previous = 0,posted
    for left,right in sorted(intervals):
        tool += max(0,right-max(left,previous))
        previous = max(previous,right)
    return {"terminal_ns":end-posted, "observed_tool_wire_union_ns":tool,
            "remaining_model_host_and_transport_ns":end-posted-tool}


def focus(leaf, slot, row, call, media):
    def good(op, status=None):
        return [v for v in call if v["op"] == op and not v["error"] and v["back_ms"] is not None
                and (status is None or v["status"] == status)]
    observations,bindings,measures = good("observe"),good("bind","bound"),good("measure_sparse")
    chain = [(a,b,m) for a in observations for b in bindings for m in measures
             if a["back_ms"] <= b["send_ms"] and b["back_ms"] <= m["send_ms"]
             and graph_chain(a,b,m,row)]
    drafts = good("preview","previewed")
    decisions = sorted([*good("revert","reverted"),*good("commit","saved")],key=lambda a:a["send_ms"])
    result = {"ordinary_observe_bind_measure":bool(chain),
              "first_target_evidence_ms":min((m["back_ms"] for _,_,m in chain),default=None),
              "first_native_decision":decisions[0] if decisions else None,"successful_drafts":drafts,
              "choice_and_actual_appearance": "requires_visible_text_grade"}
    native = leaf/"NATIVE_STATE_PROOF.json"
    if native.is_file():
        result["native_state"] = read(native)
    if slot.get("delivery"):
        result["delivery"] = read(checked(slot["delivery"]))
    chosen = result.get("delivery",{})
    if row["role"] == "stop":
        result["preservation_witnessed"] = bool(any(m["status"] == "insufficient_evidence" for _,_,m in chain)
            and not drafts and not decisions and result.get("native_state",{}).get("unchanged")
            and not result["native_state"]["deliveries"])
    # Keep the first choice and independently bind the ultimately saved draft when present.
    saved = [d for d in decisions if d["op"]=="commit"]
    selected = saved[0] if saved else decisions[0] if decisions else None
    if selected:
        result["recorded_output_choice"] = selected
        identifier = selected["args"]["preview_ref"]
        same = [draft for draft in drafts if draft["body"]["preview_ref"] == identifier]
        if len(same) == 1:
            candidate = same[0]
            imageproof = []
            for delivery in media:
                time = delivery.get("model_evidence_ms")
                if time is None:
                    continue
                for pic in delivery["pictures"].values():
                    if pic["preview_ref"] == identifier:
                        imageproof.append({"at_ms":time,"role":pic["role"],"bytes":pic["bytes"],
                                           "sha256":pic["sha256"],"dimensions":pic["dimensions"],"file":pic["file"],
                                           "before_decision":time <= selected["send_ms"]})
            roles = {x["role"] for x in imageproof if x["before_decision"]}
            result["decision_images"] = imageproof
            frontal = any({name+"_before",name+"_preview"} <= roles or name+"_shared" in roles
                          for name in ("front","portrait"))
            result["paired_local_and_overall_before_decision"] = (
                {"target_angle_before","target_angle_preview"} <= roles and frontal)
            result["qualified_original_measure_before_preview"] = any(
                m["status"]=="measured" and m["back_ms"] <= candidate["send_ms"]
                and m["args"]["scope_ref"] == candidate["args"]["scope_ref"]
                for _,_,m in chain)
            if chosen.get("status") == "verified":
                reread = chosen["reopen"]["verification"]["readback"]
                result["selected_equals_reopen"] = all(reread[k] == candidate["body"][k] for k in
                                                        ("evaluated_geometry_sha256","shape_key_coordinate_sha256"))
            result["measurements_on_decision_draft"] = [m for m in measures if m["args"].get("preview_ref") == identifier
                                                         and m["back_ms"] <= selected["send_ms"]]
    return result


def rerender_saved(leaf, output, detail):
    """Re-render the saved native file in one isolated Blender using the product worker."""
    focus = detail["focus"]
    final = focus.get("delivery", {})
    if final.get("status") != "verified":
        return {"status":"no_verified_saved_draft"}
    proof = final["reopen"]
    saved = proof["save_receipt"]
    file = checked(final["file"])
    matching = [call for call in detail["calls"] if call["op"] == "view_preview" and not call["error"]
                and call["body"].get("preview_ref") == saved["preview_ref"]]
    if not matching:
        return {"status":"unavailable","reason":"No product render identity for the chosen draft"}
    appearance = {c["body"]["render_appearance_sha256"] for c in matching}
    need(len(appearance)==1,"Selected draft view appearance changed")
    appearance, = appearance
    cfg = read(checked(read(leaf/"LAUNCH_BINDING.json")["config"]))["local_refine"]
    blender = Path(cfg["reopen"]["blender_path"])
    need(pin(blender)["sha256"] == cfg["reopen"]["blender_sha256"],"Saved render Blender changed")
    output.mkdir()
    worker = run.SOURCE/"human_eye_plugin/local_refine_visual.py"
    began = now()
    req = output/"REQUEST.json"
    roles = ["front","target_angle","portrait"]
    put(req, {"snapshot_path":str(file),"snapshot":{k:final["file"][k] for k in ("bytes","sha256")},
              "config":cfg["visual"],"roles":roles,"object":saved["object"],
              "expected_geometry_sha256":saved["evaluated_geometry_sha256"],
              "appearance_sha256":appearance,"native_identity":None,
              "source_gui_pid":saved["saved_host_pid"],"deadline_ns":began+95*10**9})
    command = [str(blender),"--background","--factory-startup","--disable-autoexec","-t","2",str(file),
               "--python-exit-code","21","--python",str(worker),"--",str(req)]
    env = {key:value for key,value in os.environ.items()
           if not key.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    forced = False
    with TemporaryDirectory(prefix="profile_",dir=output) as profile, (output/"BLENDER.log").open("xb") as log:
        for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS",
                    "APPDATA","LOCALAPPDATA","TEMP","TMP"):
            env[key] = profile
        child = subprocess.Popen(command,cwd=output,env=env,stdin=subprocess.DEVNULL,stdout=log,
                                 stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            child.wait(timeout=max(.001,(began+95*10**9-now())/1e9))
        except subprocess.TimeoutExpired:
            forced = True
            child.kill()
            child.wait(timeout=5)
    put(output/"PROCESS.json",{"pid":child.pid,"exit_code":child.returncode,"forced":forced,
        "elapsed_ns":now()-began,"profile_removed":not Path(profile).exists(),"worker":pin(worker),"argv":command})
    need(not forced and child.returncode == 0 and not Path(profile).exists()
         and checked(final["file"]) == file,"Independent saved-image process failed or file changed")
    new = read(output/"RENDER_RESULT.json")
    need(new["pid"] == child.pid != saved["saved_host_pid"]
         and new["geometry_sha256"] == saved["evaluated_geometry_sha256"]
         and new["appearance_sha256"] == appearance and set(new["frames"]) == set(roles),
         "Fresh render does not match the saved-state identity")
    supplied = focus.get("decision_images", [])
    matches = []
    for role, view in new["frames"].items():
        file_pin = pin(Path(view["path"]))
        need(file_pin["sha256"] == view["sha256"] and file_pin["bytes"] == view["bytes"],
             "Independent render PNG changed")
        candidates = [im for im in supplied if im["role"] in {role+"_preview",role+"_shared"}]
        matches.append({"role":role,"file":file_pin,"dimensions":[view["width"],view["height"]],
                        "actual_model_received":bool(candidates),
                        "exact_match_to_actual_model_pixels":any(im["sha256"]==view["sha256"] for im in candidates)})
    return {"status":"rendered","record":pin(output/"RENDER_RESULT.json"),"process":pin(output/"PROCESS.json"),
            "frames":matches,"elapsed_ns":now()-began}


def audit(plan, batch, generation):
    start = now()
    run.select()
    root = prior.destination(generation)
    rows = {r["id"]:r for r in plan_rows(plan)}
    formal_receipts = read(batch)
    need(formal_receipts["plan"] == pin(plan) and list(rows) == [r["id"] for r in formal_receipts["slots"]],
         "Formal denominator drift")
    SERVICE.role_frames = prior.run.previous.publication
    audit023.responses = relay
    slots = []
    for row in formal_receipts["slots"]:
        result = dict(row)
        if row.get("receipt"):
            leaf = checked(row["receipt"]).parent
            receipt = read(leaf/"RESULT.json")
            try:
                if receipt["turns"]:
                    turn_record, = (read(checked(x)) for x in receipt["turns"])
                    detail = audit023.audit_slot(leaf/"RESULT.json",root/row["id"])
                    detail["calls"] = actions(leaf,receipt,turn_record)
                    detail["cost"] = wait_cost(detail,turn_record)
                    detail["settled_usage"] = last_turn_usage(leaf,receipt,turn_record)
                    detail["focus"] = focus(leaf,row,rows[row["id"]],detail["calls"],detail["actual_calls"])
                    result["detail"] = detail
                    try:
                        detail["saved_pixel_recheck"] = rerender_saved(leaf,root/row["id"]/"saved_view",detail)
                    except (*EXCEPTIONS,subprocess.TimeoutExpired):
                        detail["saved_pixel_recheck"] = {"status":"failure","failure":traceback.format_exc()}
            except EXCEPTIONS:
                result["audit_failure"] = traceback.format_exc()
        slots.append(result)
    put(root/"AUDIT.json",{"batch":pin(batch),"plan":pin(plan),"slots":slots,"analysis_ns":now()-start})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    for name in ("qualify","formal","audit"):
        sub = modes.add_parser(name)
        sub.add_argument("plan",type=Path)
        if name != "qualify":
            sub.add_argument("artifact",type=Path)
        sub.add_argument("--generation",required=True)
    options = parser.parse_args()
    if options.mode == "qualify":
        qualify(options.plan,options.generation)
    elif options.mode == "formal":
        formal(options.plan,options.artifact,options.generation)
    else:
        audit(options.plan,options.artifact,options.generation)
