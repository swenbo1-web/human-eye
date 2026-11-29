"""Audit 010 from the client stream, installed wheel bytes, and native scene receipts."""
from difflib import unified_diff
from fractions import Fraction
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from math import sqrt
from pathlib import Path
from statistics import median
from zipfile import ZipFile
import json
import re
import subprocess


HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-REPEATED-NAME-010")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "55724c17de98fd779bdf440a84d4f1c099b2a08b"
PARENT = "91f71edc939357a5b31b97dfb63e655a3a8609f6"
CONTRACT = "65c074ec89727bf68525e1a0a82b943178a7c9f3"
INVENTORY = "fb19f0d016ecf520fbc8e986d78c9aa376b4d73c3742719f729e597e46e4e8e3"
SHORT = "human_eye_surface_nearest"
OBSERVE = "human_eye_scene_observe"


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def checked(pin):
    p = Path(pin["path"])
    blob = p.read_bytes()
    assert len(blob) == pin["bytes"] and sha256(blob).hexdigest() == pin["sha256"], p
    return p


def source(plan):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args])

    assert git("rev-parse", COMMIT+"^").decode().strip() == PARENT
    changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    prefix = "verification/m6_plugin_nearest_repeated_name_010/"
    for name in changed:
        assert name.startswith(prefix) and git("show", COMMIT+":"+name) == (REPO/name).read_bytes()
    inv_path = RAW/"RAW_INVENTORY.json"
    assert sha256(inv_path.read_bytes()).hexdigest() == INVENTORY
    inv = read(inv_path)
    assert len({x["relative"] for x in inv["files"]}) == len(inv["files"]) == inv["entries"]
    assert all(checked(x) == RAW/x["relative"] for x in inv["files"])
    assert sum(x["bytes"] for x in inv["files"]) == inv["file_bytes"]
    installs = {a: read(checked(pin)) for a,pin in plan["installation"].items()}
    fixed_wheels = ["c3446cce3a8ad9694de03cc4146b828b405ab213cf32b75ddebdae44c9aa539e",
                    "5937c878996b88e16ef0bc883c08389a2d7e5207df8de1a375b81b91b8fa537f"]
    roots = {}
    for arm, wheel_hash in zip("AB", fixed_wheels, strict=True):
        install = installs[arm]
        assert plan["source_sha256"][arm] == install["source_sha256"] and install["wheel"]["sha256"] == wheel_hash
        with ZipFile(checked(install["wheel"])) as z:
            roots[arm] = {s["path"]: z.read(s["path"]) for s in install["source_manifest"]}
        assert len(roots[arm]) == 145
        for item in install["source_manifest"]:
            name = item["path"]
            assert sha256(roots[arm][name]).hexdigest() == item["sha256"]
            assert (Path(install["site"])/name).read_bytes() == roots[arm][name]
    assert roots["A"].keys() == roots["B"].keys()
    only, = [p for p in roots["A"] if roots["A"][p] != roots["B"][p]]
    assert only == "human_eye_plugin/live_spatial_mcp.py"
    diff = list(unified_diff(*(roots[a][only].decode().splitlines() for a in "AB"),
                             fromfile="a/"+only, tofile="b/"+only, lineterm=""))
    assert diff == (REPO/prefix/"NEAREST_REPEATED_NAME.patch").read_text(encoding="utf8").splitlines()
    return {"implementation_files": len(changed), "verified_raw_files": inv["entries"],
            "raw_bytes": inv["file_bytes"], "installed_and_wheel_sources_per_arm": 145, "changed_source": only}


def trace_work(trace, obs):
    return {"host_reads": sum(s["name"] == "host.capture" for s in trace["spans"]),
            "object_pairs": obs["task_work"]["pair_calls"],
            "triangles": sum(p.get("surface_work", {}).get("narrow_phase_pairs", 0)
                             for p in obs["task_work"]["pairs"].values())}


def actual_call(root, key):
    receipt = read(root/"RESULT.json")
    call = receipt["calls"][key]
    wire = call["wire"]
    tx, rx = [read(checked(wire[side])) for side in ("tx","rx")]
    assert tx["id"] == rx["id"] and tx["params"]["arguments"] == call["arguments"]
    b = json.loads(rx["result"]["content"][0]["text"])
    audit = lines(checked(receipt["audit"]))
    trace, = [r["trace"] for r in audit if r["event"] == "request_trace" and
              r["trace"]["annotations"].get("mcp_request_id") == tx["id"] and r["trace"]["operation"].startswith("mcp.")]
    assert trace["annotations"]["delivery"] == "stdio_write_completed"
    observations = [r for r in audit if r["event"] == "observe" and r.get("trace_id") == trace["trace_id"]]
    if observations:
        obs, = observations
        work = trace_work(trace, obs)
        if "session_id" in call["arguments"]:
            assert obs["session_id"] == call["arguments"]["session_id"]
    else:
        work = {"host_reads": sum(s["name"] == "host.capture" for s in trace["spans"]),
                "object_pairs": 0, "triangles": 0}
    assert b.get("trace_id", trace["trace_id"]) == trace["trace_id"] or rx["result"]["isError"]
    return b, work, call["arguments"]


def engineering():
    base = RAW/"engineering/attempt_001"
    historical = read(HERE.parent/"m6_plugin_nearest_selector_study/RESULTS.json")["natural_errors"]
    four = [r["arguments"] for r in historical if r["kind"] == "repeated_typed_name"]
    outcomes = {}
    for i,name in enumerate(("G508_Target", "B02_Obj014", "B02_Obj024", "X3_Asha886", "C2_partial")):
        a,b = [base/name/arm for arm in "AB"]
        ra,rb = [read(p/"RESULT.json") for p in (a,b)]
        assert not ra["calls"]["original"]["schema_valid"] and ra["calls"]["original"]["wire"] is None
        assert rb["calls"]["original"]["schema_valid"] and "legal" not in rb["calls"]
        x,wx,ax = actual_call(a,"legal")
        y,wy,ay = actual_call(b,"original")
        if i < 4:
            assert ay == four[i]
        canonical = {**ay, "query": {k:v for k,v in ay["query"].items() if k != "focal_id"}}
        assert canonical == ax and ay["query"]["objects"] == [{"name": ay["query"]["focal_id"]}]
        assert {k:v for k,v in x.items() if k not in ("binding","trace_id")} == {
            k:v for k,v in y.items() if k not in ("binding","trace_id")}
        assert wx == wy and wx["host_reads"] == 1
        assert ra["native_requests"]["business_native_request_count"] == rb["native_requests"]["business_native_request_count"] == 1
        for folder, lane in ((a,ra),(b,rb)):
            strict_input = read(folder/"PRIMARY_SCHEMA_INPUT.json")["schemas"]
            listing = read(folder/"service/003_catalog/RX.bin")["result"]["tools"]
            assert all(strict_input[tool["name"]] == tool["inputSchema"] for tool in listing
                       if tool["name"] in strict_input) and OBSERVE in strict_input
            native = lane["native_requests"]
            queue = re.findall(r"^Queued command: (\w+)", checked(native["native_stdout"]).read_text(encoding="utf8"), re.M)
            assert queue == native["queued_commands"] and len(queue)-len(native["verified_QA_commands"]) == 1
        assert all(q["GUI_close"]["exit_code"] == 0 and read(checked(q["stdio_close"]))["exit_code"] == 0
                   for q in (ra,rb))
        outcomes[name] = {**wx, "status": x["status"], "nearest": x["nearest_objects"], "distance_m": x["distance_m"]}
    assert outcomes["C2_partial"]["status"] == "partial" and outcomes["C2_partial"]["distance_m"] is None
    assert any("Miku_686" in str(item) for item in x["unresolved"])
    for arm in "AB":
        for key in ("different_names", "conflict_by_case"):
            err, work, _ = actual_call(base/"protected"/arm, key)
            assert err["status"] == "error" and work["host_reads"] == work["object_pairs"] == 0
        root = RAW/"engineering/switch_recovery_001"/arm
        current = [actual_call(root, key) for key in ("before_switch", "after_switch", "ambient_duplicate")]
        before,after,bad = [c[0] for c in current]
        assert before["focal"] == after["focal"] and before["binding"]["scene_fingerprint"] != after["binding"]["scene_fingerprint"]
        assert [b["nearest_objects"][0]["name"] for b in (before,after)] == ["Palu_276","Ivo_952"]
        assert "acquisition_selector_ambiguous" in str(bad) and current[2][1]["host_reads"] == 1
        assert current[2][1]["object_pairs"] == 0
    offline = read(RAW/"offline/attempt_002/RESULT.json")
    assert offline["historical"] == 90 and offline["controls"] == 10 and offline["dispatch_deltas"] == 4
    changes = sorted((row["key"],row["index"]) for row in offline["results"] if len(set(row["service_calls"])) != 1)
    assert changes == sorted((r["key"],r["index"]) for r in historical if r["kind"] == "repeated_typed_name")
    return {"ordinary":outcomes, "ambiguity_and_scene_switch_both_arms":True,
            "compact_schema_bytes":offline["compact_observe_schema_bytes"]}


def complete_visible(text, ref):
    """Match a shared stated value, or require the distance in each separately reported row."""
    distance = re.escape(ref["display_mm"]) + r"\s*(?:毫米|mm)"
    winners = ref["winners"]
    if not all(name in text for name in winners):
        return False
    if "\n- " in text:
        rows = [line for line in text.splitlines() if line.startswith("- ")]
        return all(any(name in line and re.search(distance,line) for line in rows) for name in winners)
    return bool(re.search(distance,text))


def slot(meta, ref, plan, receive):
    dir_ = checked(meta["receipt"]).parent
    receipt,turn = read(dir_/"RESULT.json"),read(dir_/"turn_1/TURN.json")
    arm = meta["arm"]
    assert len(meta["attempts"]) == receipt["science_invocations"] == 1 and receipt["slot_consumed"]
    assert receipt["effective"]["model"] == receipt["thread_model"] == "gpt-5.6-sol"
    assert receipt["effective"]["effort"] == receipt["model_reasoning_effort"] == "medium"
    assert receipt["account"]["planType"] == "pro" and receipt["effective"]["sandbox_mode"] == "read-only"
    assert receipt["app_closed"]["exit_code"] == 0 and not receipt["app_closed"]["pids"] and not receipt["app_closed"]["forced"]
    assert receipt["GUI_closed"]["exit_code"] == 0 and receipt["GUI_closed"]["process_reaped"]
    assert receipt["geometry_unchanged"] and not receipt["GUI_closed"]["released_port"]["any_listener"]
    case = plan["cases"][meta["case_id"]]
    assert case["asset"]["sha256"] == ref["asset_sha256"] and case["native"]["sha256"] == ref["native_sha256"]
    assert sha256((dir_/"native/input.blend").read_bytes()).hexdigest() == ref["asset_sha256"]
    before = read(dir_/"BEFORE.json")["geometry"]
    assert before == read(dir_/"AFTER.json")["geometry"]
    native = read(checked(case["native"]))
    assert set(before) == set(native["objects"]) == set(native["geometry"])
    for name,fields in native["geometry"].items():
        assert fields == {key:before[name][key] for key in fields}
    target = ref["target"]
    prompt = f"在当前 Blender 场景里，哪个物体的表面离 {target} 最近？请给出物体名和距离，单位用毫米，保留三位小数。如果有并列，请一并列出。"
    tx = lines(dir_/"app_protocol/TX.jsonl")
    sent, = [f["params"] for f in tx if f.get("method") == "turn/start"]
    assert sent["threadId"] == receipt["thread_id"] and sent["model"] == plan["model"] and sent["effort"] == plan["effort"]
    assert sent["input"] == [{"type":"text","text":prompt,"text_elements":[]}] and prompt == case["prompt"]
    all_rx = list(receive(dir_/"app_protocol"))
    cat_id, = [f["id"] for f in tx if f.get("method") == "mcpServerStatus/list" and f["params"].get("threadId") == receipt["thread_id"]]
    catalog, = [s["tools"] for _,f in all_rx if f.get("id") == cat_id for s in f["result"]["data"] if s["name"] == "current_scene"]
    assert len(catalog) == 6 and catalog == read(dir_/"VISIBLE_CATALOG.json")
    events = [(t,f["method"],f["params"]) for t,f in all_rx if f.get("params",{}).get("turnId") == turn["turn_id"]
              and f["params"].get("threadId") == receipt["thread_id"]]
    starts = [(t,p["item"]) for t,m,p in events if m == "item/started"]
    ends = [(t,p["item"]) for t,m,p in events if m == "item/completed"]
    first,it = next((t,it) for t,it in starts if it["type"] == "mcpToolCall")
    assert sum(it["type"] == "mcpToolCall" for _,it in starts) == 1
    (evidence,tool), = [(t,i) for t,i in ends if i["type"] == "mcpToolCall"]
    assert tool["id"] == it["id"] and tool["server"] == "current_scene" and it["tool"] == tool["tool"] == SHORT
    assert it["arguments"] == tool["arguments"] == {"target":{"name":target}} and tool["status"] == "completed"
    assert not any(m == "model/rerouted" for _,m,_ in events)
    b = json.loads(tool["result"]["content"][0]["text"])
    assert b["status"] == "complete" and b["scope"] == "surface_nearest_candidates" and b["unit"] == "m"
    assert b["focal"]["name"] == target and b["binding"]["runtime_source_sha256"] == plan["source_sha256"][arm]
    assert sorted(x["name"] for x in b["nearest_objects"]) == ref["winners"]
    assert b["distance_m"] == sqrt(float(Fraction(ref["squared_m2"]))) and b["unresolved"] == []
    cov = b["coverage"]
    assert cov["distance_valid"] + cov["strictly_excluded"] == cov["targets_excluding_focal"] == ref["other_objects"]
    audit = lines(dir_/"AUDIT.jsonl")
    trace, = [r["trace"] for r in audit if r["event"] == "request_trace" and r["trace"]["operation"].startswith("mcp.")]
    obs, = [r for r in audit if r["event"] == "observe"]
    assert b["trace_id"] == trace["trace_id"] == obs["trace_id"] and b["binding"]["scene_revision"] == obs["scene_revision"]
    assert trace["annotations"]["delivery"] == "stdio_write_completed"
    work = trace_work(trace,obs)
    assert work["host_reads"] == 1
    wire = {"jsonrpc":"2.0","id":trace["annotations"]["mcp_request_id"],
            "result":{"content":tool["result"]["content"],"isError":False}}
    nbytes = len((json.dumps(wire,ensure_ascii=True)+"\n").encode("ascii"))
    assert nbytes == trace["annotations"]["output_bytes"]
    (final_t,message), = [(t,i) for t,i in ends if i.get("phase") == "final_answer"]
    final = message["text"]
    assert set(re.findall(r"\b[A-Za-z]+_\d{3}\b", final, re.ASCII)) - {target} == set(ref["winners"])
    assert set(re.findall(r"(?<![\d.])(\d+\.\d+)\s*(?:毫米|mm)", final)) == {ref["display_mm"]}
    assert final == (dir_/"turn_1/FINAL.txt").read_text(encoding="utf8")
    accumulated = ""
    correct = None
    first_wrong_phase = [i for _,i in ends if i.get("phase") == "commentary"
                         and complete_visible(i.get("text",""),ref)]
    assert not first_wrong_phase
    for t,method,p in events:
        if method == "item/agentMessage/delta" and p["itemId"] == message["id"]:
            accumulated += p["delta"]
            if correct is None and t >= evidence and complete_visible(accumulated,ref):
                correct = t
    assert accumulated == final and turn["posted_ns"] < first < evidence < correct <= final_t == turn["final_ns"]
    updates = [p["tokenUsage"] for _,m,p in events if m == "thread/tokenUsage/updated"]
    usage = updates[-1]["total"]
    assert all(sum(u["last"][k] for u in updates) == usage[k] for k in usage)
    terminal, = [t for t,f in all_rx if f.get("method") == "turn/completed" and f["params"]["turn"]["id"] == turn["turn_id"]]
    assert terminal == turn["turn_terminal_ns"]
    repeated_name = it["tool"] == OBSERVE and "focal_id" in it["arguments"].get("query", {})
    return {"slot":meta["slot"], "arm":arm, "group":ref["order"], "case":meta["case_id"], "thread":receipt["thread_id"],
            "first_tool":it["tool"], "repeated_name":repeated_name,
            "first_call_ns":first-turn["posted_ns"], "evidence_ns":evidence-turn["posted_ns"],
            "correct_ns":correct-turn["posted_ns"], "final_ns":final_t-turn["posted_ns"], "terminal_ns":terminal-turn["posted_ns"],
            "reply_after_evidence_ns":correct-evidence, "tool_ns":evidence-first, **work,
            "production_ns":trace["duration_ns"],"output_bytes":nbytes,"tokens":usage["totalTokens"],
            "same_account":receipt["account"]["same_visible_account_hash"],"permissions":receipt["effective"]["tools"],
            "input_tokens":usage["inputTokens"],"cached":usage["cachedInputTokens"],
            "output_tokens":usage["outputTokens"],"reasoning":usage["reasoningOutputTokens"]}


def main():
    refpath = HERE.parent/"m6_plugin_nearest_repeated_name_010_plan/REFERENCE.json"
    assert sha256(refpath.read_bytes()).hexdigest() == "58ee0ecf50f7408006b3b3200f5843ee9b1845c1788a2dfcd7c7d3852369bc24"
    refs = read(refpath)["cases"]
    plan = read(RAW/"runtime/PLAN.json")
    assert plan["contract_commit"] == CONTRACT
    integrity = source(plan)
    eng = engineering()
    spec = spec_from_file_location("stream_clocks", HERE.parent/"m6_plugin_first_call_models_008_plan/history.py")
    hist = module_from_spec(spec)
    spec.loader.exec_module(hist)
    formal = read(RAW/"runtime/formal_001/RESULT.json")
    assert checked(formal["plan"]) == RAW/"runtime/PLAN.json" and formal["original_slots"] == formal["submitted"] == 16
    rows = []
    for idx, meta in enumerate(formal["slots"]):
        ref = refs[idx//2]
        assert meta["arm"] == ref["arms"].split(" → ")[idx%2] and meta["group"] == ref["order"]
        rows.append(slot(meta, ref, plan, hist.receive_events))
    assert len(rows) == len({r["thread"] for r in rows}) == 16
    assert len({r.pop("same_account") for r in rows}) == len({
        json.dumps(r.pop("permissions"),sort_keys=True) for r in rows}) == 1
    author = read(RAW/"score/RESULT_REVIEWED.json")["slots"]
    for r,a in zip(rows,author,strict=True):
        assert (r["slot"],r["first_call_ns"],r["evidence_ns"],r["correct_ns"],r["final_ns"]) == (
            a["slot"],a["first_scene_attempt_ns"],a["sufficient_evidence_ns"],a["first_correct_visible_ns"],a["final_ns"])
    pairs = []
    for ref in refs:
        a,b = sorted([r for r in rows if r["group"] == ref["order"]],key=lambda r:r["arm"])
        pairs.append({"case":a["case"],"target":ref["target"],"winners":ref["winners"],"mm":ref["display_mm"],
                      "A_ns":a["correct_ns"],"B_ns":b["correct_ns"],"saved_ns":a["correct_ns"]-b["correct_ns"]})
    totals = {arm: {k:sum(r[k] for r in rows if r["arm"] == arm)
                    for k in ("host_reads","object_pairs","triangles","production_ns","output_bytes","tokens",
                              "input_tokens","cached","output_tokens","reasoning","terminal_ns")} for arm in "AB"}
    triggers = {}
    for family, prefix in (("X", "X"), ("B02", "Y")):
        family_rows = [r for r in rows if r["arm"] == "B" and r["case"].startswith(prefix)]
        assert len(family_rows) == 4
        triggers[family] = sum(r["repeated_name"] for r in family_rows)
    observations = {"faster_pairs":sum(p["saved_ns"]>0 for p in pairs),
                    "median_saved_ns":median(p["saved_ns"] for p in pairs), "natural_triggers_B":triggers,
                    "medians_ns":{key:median(r[key] for r in rows) for key in
                                  ("first_call_ns","tool_ns","reply_after_evidence_ns","correct_ns")},
                    "formal_wall_ns":formal["ended_ns"]-formal["started_ns"]}
    cost = read(RAW/"OPERATIONS.json")
    for arm,total in totals.items():
        reported = cost["by_arm"][arm]
        assert total["tokens"] == reported["visible_usage"]["totalTokens"]
        stages = reported["actual_reported_sum"]
        assert (total["host_reads"], total["triangles"], total["object_pairs"], total["production_ns"], total["output_bytes"]) == (
            stages["business_native_reads"], stages["narrow_phase_pairs_recorded"], stages["geometry_pair_calls_reported"],
            stages["production_elapsed_ns"], stages["production_response_bytes"])
    desktop = {key: str(checked(pin)) for key,pin in formal["desktop_after"].items()}
    assert formal["desktop_after"] == plan["desktop_guard"] and "k049ne002mm006\\" in Path(desktop["config.toml"]).read_text()
    result = {"decision":"compatibility_verified_no_cross_family_user_speedup", "source":integrity,
              "engineering":eng,"natural":observations,"totals":totals,"pairs":pairs,"slots":rows}
    (HERE/"RESULTS.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps({k:result[k] for k in ("source","natural","totals")}))


if __name__ == "__main__":
    main()
