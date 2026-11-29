"""Verify experiment 009 using the saved plugin messages, stream clocks, and native geometry."""
from collections import Counter
from difflib import unified_diff
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
from statistics import median
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
COMMIT = "91f71edc939357a5b31b97dfb63e655a3a8609f6"
PARENT = "3743b8aa1bec257e74eb5a97e2da6c1b95bdc2c5"
CONTRACT = "ef758ad5dcd3b6e47822bd1c784b3fa3b580bb69"
MANIFEST = "6e560caf54463a84201c609e14557221d8fbc319b2667d3244fd06f78e14b2b4"
SOURCE = {"A": "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d",
          "B": "3fb0dc5ef89372f58a22db944312efc1ba8c7f9efe34fb69f7f4d31257488aae"}
WHEEL = {"A": "7b5c445c5ba0aecd7c48e2a438bfc471d89597ebe7ddfe94e36c24368a49f96c",
         "B": "c3446cce3a8ad9694de03cc4146b828b405ab213cf32b75ddebdae44c9aa539e"}
PATCH = "verification/m6_plugin_nearest_argument_recovery_009/candidate/NEAREST_ARGUMENT_RECOVERY.patch"
OBSERVE = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"
ORDER = ["A", "B", "B", "A", "B", "A", "A", "B"]


def read(path):
    return json.loads(Path(path).read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def checked(ref):
    path = Path(ref["path"])
    data = path.read_bytes()
    assert len(data) == ref["bytes"] and sha256(data).hexdigest() == ref["sha256"], path
    return path


def load_module(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def source_check(plan):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args])

    assert git("rev-parse", COMMIT + "^").decode().strip() == PARENT
    changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for rel in changed:
        assert rel.startswith("verification/m6_plugin_nearest_argument_recovery_009/")
        assert git("show", COMMIT + ":" + rel) == (REPO / rel).read_bytes()
    inventory = RAW / "RAW_INVENTORY.json"
    assert sha256(inventory.read_bytes()).hexdigest() == MANIFEST
    refs = read(inventory)["files"]
    assert len({r["relative"] for r in refs}) == len(refs)
    assert all(checked(r) == RAW / r["relative"] for r in refs)
    pins = read(RAW / "candidate/PINS.json")
    product = [row["path"] for row in pins["source_manifest"]]
    assert len(product) == len(set(product)) == 145
    installs = {"A": Path(plan["arm"]["site_packages"]), "B": Path(pins["site"])}
    sources = {}
    for arm, key in (("A", "baseline_wheel"), ("B", "wheel")):
        assert pins[key]["sha256"] == WHEEL[arm]
        with ZipFile(checked(pins[key])) as wheel:
            sources[arm] = {path: wheel.read(path) for path in product}
        assert all(data == (installs[arm] / path).read_bytes() for path, data in sources[arm].items())
    changed_sources = [path for path in product if sources["A"][path] != sources["B"][path]]
    path, = changed_sources
    assert path == "human_eye_plugin/live_spatial_mcp.py"
    content = [sources[arm][path].decode().splitlines() for arm in "AB"]
    diff = list(unified_diff(*content, fromfile="a/" + path, tofile="b/" + path, lineterm=""))
    assert diff == (REPO / PATCH).read_text(encoding="utf8").splitlines()
    assert all(sha256(sources["B"][r["path"]]).hexdigest() == r["sha256"] for r in pins["source_manifest"])
    return {"git_files": len(changed), "inventory_entries": len(refs), "bytes": sum(r["bytes"] for r in refs),
            "sources_each_arm": len(product), "changed_sources": changed_sources}


def hint_for(args):
    value = args["query"]["focal_id"]
    if "session_id" in args:
        query = {"mode": "surface_nearest", "objects": [{"name": value}]}
        return {"name": OBSERVE, "arguments": {**args, "query": query}}
    return {"name": SHORT, "arguments": {"target": {"name": value}}}


def validate_answer(body, truth, source):
    assert body["status"] == "complete" and body["result_kind"] == "surface_nearest"
    assert body["focal"]["name"] == truth["focal"] and [o["name"] for o in body["nearest_objects"]] == truth["winners"]
    assert body["distance_m"] == truth["m"] and body["unit"] == "m"
    coverage = body["coverage"]
    assert coverage["distance_valid"] + coverage["strictly_excluded"] == coverage["targets_excluding_focal"] == 23
    assert coverage["unresolved"] == 0 and body["binding"]["runtime_source_sha256"] == source


def engineering(truth):
    rows = {}
    total = {}
    for arm in "AB":
        folder = RAW / "engineering/attempt_001" / arm
        lookup = {r["trace"]["annotations"]["mcp_request_id"]: r["trace"]
                  for r in lines(folder / "service/AUDIT.jsonl")
                  if r.get("event") == "request_trace" and r["trace"]["operation"].startswith("mcp.")}
        seen = rows[arm] = {}
        captures = solver_stages = 0
        for tx in sorted((folder / "service").glob("*/TX.bin")):
            req = read(tx)
            if req["method"] != "tools/call":
                continue
            frame = read(tx.with_name("RX.bin"))
            assert frame["id"] == req["id"]
            body = json.loads(frame["result"]["content"][0]["text"])
            trace = lookup[req["id"]]
            spans = Counter(s["name"] for s in trace["spans"])
            captured = spans["host.capture"]
            captures += captured
            solver_stages += spans["observation.surface_nearest"]
            label = tx.parent.name.split("_", 1)[1]
            seen[label] = (req["params"], body)
            correction = body.get("correction")
            if correction:
                assert arm == "B" and not captured and correction["by_name"] == hint_for(req["params"]["arguments"])
            if body.get("result_kind") == "surface_nearest":
                validate_answer(body, truth, SOURCE[arm])
            if label.startswith("historical_") and label.endswith("_error"):
                assert frame["result"]["isError"] and not body["executed"] and not body["automatic_retry"]
                assert not captured and not spans["observation.surface_nearest"]
        assert len(seen) == len(lookup) == 29
        assert read(folder / "BEFORE.json")["geometry"] == read(folder / "AFTER.json")["geometry"]
        total[arm] = {"requests":len(seen), "host_captures":captures, "nearest_stages":solver_stages}
    assert rows["A"].keys() == rows["B"].keys()
    hinted = []
    for label, (req_a, a) in rows["A"].items():
        req_b, b = rows["B"][label]
        assert req_a == req_b
        if "correction" in b:
            hinted.append(label)
        if a.get("status") == "error":
            assert a == {k:v for k,v in b.items() if k != "correction"}
        else:
            assert {k:v for k,v in a.items() if k not in ("trace_id","binding")} == {
                k:v for k,v in b.items() if k not in ("trace_id","binding")}
    for kind in ("explicit","implicit"):
        first, following = [rows["B"]["historical_" + kind + suffix] for suffix in ("_error", "_by_name")]
        assert first[1]["correction"]["by_name"] == following[0]
    assert set(hinted) == {"historical_explicit_error", "historical_implicit_error", "quoted_non_ascii_error", "explicit_context_error"}
    return {"arms":total, "labels_with_added_hint":hinted}


def formal_slot(info, case, native, truth, receive, catalog):
    folder = checked(info["receipt"]).parent
    receipt = read(folder / "RESULT.json")
    assert info["attempts"] and len(info["attempts"]) == receipt["science_invocations"] == 1
    assert receipt["app_closed"]["exit_code"] == 0 and receipt["app_closed"]["pids"] == []
    assert receipt["GUI_closed"]["process_reaped"] and not receipt["GUI_closed"]["released_port"]["any_listener"]
    assert receipt["GUI_closed"]["exit_code"] == 0 and receipt["GUI_closed"]["source_unchanged"]
    before = read(folder / "BEFORE.json")["geometry"]
    assert before == read(folder / "AFTER.json")["geometry"] and before.keys() == native.keys()
    assert all(fields == {key:before[name][key] for key in fields} for name, fields in native.items())
    assert receipt["effective"]["model"] == receipt["thread_model"] == "gpt-5.6-sol"
    assert receipt["effective"]["effort"] == receipt["model_reasoning_effort"] == "medium"
    assert receipt["effective"]["sandbox_mode"] == "read-only" and receipt["service_tier"] == "default"
    assert receipt["account"]["planType"] == "pro"
    turn = read(folder / "turn_1/TURN.json")
    thread = receipt["thread_id"]
    tx = lines(folder / "app_protocol/TX.jsonl")
    sent, = [x["params"] for x in tx if x.get("method") == "turn/start"]
    assert sent["threadId"] == thread and sent["input"] == [{"type":"text","text":case["prompt"],"text_elements":[]}]
    assert sent["model"] == receipt["thread_model"] and sent["effort"] == "medium"
    directory, = [x["id"] for x in tx if x.get("method") == "mcpServerStatus/list" and x["params"].get("threadId") == thread]
    rx = list(receive(folder / "app_protocol"))
    servers, = [f["result"]["data"] for _,f in rx if f.get("id") == directory and "result" in f]
    tools, = [s["tools"] for s in servers if s["name"] == "current_scene"]
    assert tools == catalog == read(folder / "VISIBLE_CATALOG.json") and len(tools) == 6
    events = [(t,f["method"],f["params"]) for t,f in rx if f.get("params",{}).get("threadId") == thread
              and f["params"].get("turnId") == turn["turn_id"]]
    assert not any(m == "model/rerouted" for _,m,_ in events)
    ends = [(t,p["item"]) for t,m,p in events if m == "item/completed"]
    starts = {p["item"]["id"]:t for t,m,p in events if m == "item/started"}
    calls = [(t,it) for t,it in ends if it["type"] == "mcpToolCall"]
    assert all(it["server"] == "current_scene" for _,it in calls)
    audit = lines(folder / "AUDIT.jsonl")
    observations = {r["trace_id"]:r for r in audit if r.get("event") == "observe"}
    traces = [r for r in audit if r.get("event") == "request_trace"
              and r["trace"]["operation"].startswith("mcp.")]
    expected_source = SOURCE[info["arm"]]
    found_at = sufficient_index = first_error = measurement_session = None
    actions = []
    host_count = host_ns = produced = 0
    for idx, ((t,it), record) in enumerate(zip(calls,traces,strict=True)):
        trace = record["trace"]
        assert record["identity_check"]["actual"]["source_sha256"] == expected_source
        assert trace["annotations"]["delivery"] == "stdio_write_completed"
        host = [s for s in trace["spans"] if s["name"] == "host.capture"]
        host_count += len(host)
        host_ns += sum(s["duration_ns"] for s in host)
        reply = it["result"]["content"]
        body = json.loads(reply[0]["text"])
        failed = it["status"] == "failed"
        assert len(reply) == 1 and bool(body.get("status") == "error") == failed
        wire = {"jsonrpc":"2.0","id":trace["annotations"]["mcp_request_id"],
                "result":{"content":reply,"isError":failed}}
        # The producer counts the LF delimiter, before Windows pipe text translation.
        assert len((json.dumps(wire,ensure_ascii=True)+"\n").encode("ascii")) == trace["annotations"]["output_bytes"]
        produced += trace["annotations"]["output_bytes"]
        action = {"tool":it["tool"],"arguments":it["arguments"],"status":body.get("result_kind",body["status"])}
        actions.append(action)
        if idx == 0:
            assert it["tool"] == OBSERVE and it["arguments"] == case["original_arguments"] and failed and not host
            assert {k:v for k,v in body.items() if k != "correction"} == case["historical_error_body"]
            if info["arm"] == "B":
                assert body["correction"]["by_name"] == hint_for(it["arguments"])
            else:
                assert "correction" not in body
            first_error = t
        if body.get("result_kind") == "surface_nearest":
            validate_answer(body, truth, expected_source)
            assert len(host) == 1 and trace["trace_id"] == body["trace_id"]
            if found_at is None:
                found_at, sufficient_index = t, idx
                measured = observations[body["trace_id"]]
                assert measured["scene_revision"] == body["binding"]["scene_revision"]
                measurement_session = measured["session_id"]
    assert first_error is not None and found_at is not None
    streams = {}
    first_correct = None
    for t,m,p in events:
        if m == "item/agentMessage/delta":
            mid = p["itemId"]
            streams[mid] = streams.get(mid, "") + p["delta"]
            if (t >= found_at and first_correct is None and truth["winners"][0] in streams[mid]
                    and re.search(r"(?<![\d.])3\.000\s*(?:毫米|mm)(?![A-Za-z])", streams[mid])):
                first_correct = t
    final, = [(t,it) for t,it in ends if it.get("phase") == "final_answer"]
    assert streams[final[1]["id"]] == final[1]["text"] == (folder/"turn_1/FINAL.txt").read_text(encoding="utf8")
    assert set(re.findall(r"Obj_\d+", final[1]["text"])) - {truth["focal"]} == set(truth["winners"])
    assert "并列" in final[1]["text"] and first_correct is not None
    end_turn, = [f["params"]["turn"]["status"] for _,f in rx if f.get("method") == "turn/completed"
                 and f["params"]["turn"]["id"] == turn["turn_id"]]
    assert end_turn == "completed"
    usage = [p["tokenUsage"]["total"] for _,m,p in events if m == "thread/tokenUsage/updated"][-1]
    post = turn["posted_ns"]
    next_request = starts[calls[1][1]["id"]]
    assert post < first_error <= next_request <= found_at <= first_correct <= final[0]
    return {"slot":info["slot"], "arm":info["arm"], "group":info["group"], "case":info["case_id"], "thread":thread,
            "error_visible_ns":first_error-post, "next_tool_ns":next_request-post, "sufficient_evidence_ns":found_at-post,
            "first_correct_visible_ns":first_correct-post, "final_ns":final[0]-post,
            "error_to_next_ns":next_request-first_error, "error_to_evidence_ns":found_at-first_error,
            "error_to_answer_ns":first_correct-first_error, "calls_after_error_to_evidence":sufficient_index,
            "measurement_session":measurement_session,
            "exact_example_used_next":actions[1]["tool"] == hint_for(case["original_arguments"])["name"]
            and actions[1]["arguments"] == hint_for(case["original_arguments"])["arguments"],
            "actions":actions,"host_reads":host_count,"host_ns":host_ns,"output_bytes":produced,"usage":usage,
            "account":receipt["account"]["same_visible_account_hash"], "permissions":receipt["effective"]["tools"]}


def main():
    plan = read(RAW / "runtime/PLAN.json")
    assert plan["contract"] == CONTRACT
    source = source_check(plan)
    old = read(checked(plan["historical_008_inputs"]))
    verified = load_module("verify_008", HERE.parent / "m6_plugin_first_call_models_008_review/review.py")
    truth = verified.ground_truth({"cases":{"B02":old["cases"]["B02"]}})["B02"]
    eng = engineering(truth)
    receive = load_module("history", HERE.parent/"m6_plugin_first_call_models_008_plan/history.py").receive_events
    catalog = read(checked(plan["catalog"]))
    formal = read(RAW / "runtime/formal_001/RESULT.json")
    assert checked(formal["plan"]) == RAW / "runtime/PLAN.json"
    native = read(checked(old["cases"]["B02"]["native"]))["geometry"]
    rows = []
    for index, info in enumerate(formal["slots"]):
        group = index//2 + 1
        assert (info["arm"],info["group"],info["position"]) == (ORDER[index],group,index%2+1)
        assert info["case_id"] == ("explicit" if group % 2 else "default")
        case = plan["cases"][info["case_id"]]
        assert case["asset"] == old["cases"]["B02"]["asset"] and case["native"] == old["cases"]["B02"]["native"]
        assert case["prompt"].endswith(old["cases"]["B02"]["prompt"])
        assert truth["winners"][0] not in case["prompt"] and "3.000" not in case["prompt"]
        rows.append(formal_slot(info, case, native, truth, receive, catalog))
    assert len(rows) == len({r["thread"] for r in rows}) == 8
    assert len({r.pop("account") for r in rows}) == len({json.dumps(r.pop("permissions"),sort_keys=True) for r in rows}) == 1
    original = read(RAW / "score/RESULT.json")["slots"]
    measures = ("error_visible_ns","next_tool_ns","sufficient_evidence_ns","first_correct_visible_ns","final_ns")
    for row, their in zip(rows,original,strict=True):
        assert row["slot"] == their["slot"] and all(row[k]==their[k] for k in measures)
        assert row["calls_after_error_to_evidence"] == their["recovery_tool_attempts_to_evidence"]
        assert row["host_reads"] == their["actual_host_captures"] and row["host_ns"] == their["actual_host_capture_ns"]
        assert row["output_bytes"] == their["production_output_bytes"]
    changes = []
    metrics = ("error_to_next_ns","error_to_evidence_ns","error_to_answer_ns","first_correct_visible_ns","error_visible_ns")
    for group in range(1,5):
        a,b = sorted((r for r in rows if r["group"] == group),key=lambda r:r["arm"])
        changes.append({"group":group,"case":a["case"],"subsequent_calls_AB":[r["calls_after_error_to_evidence"] for r in (a,b)],
                        "time_saved_s":{k.removesuffix("_ns"):(a[k]-b[k])/1e9 for k in metrics}})
    by_arm = {}
    for arm in "AB":
        selected = [r for r in rows if r["arm"] == arm]
        by_arm[arm] = {"correct":len(selected),
                       "next_call_sufficient":sum(r["calls_after_error_to_evidence"] == 1 for r in selected),
                       "calls":sum(len(r["actions"]) for r in selected), "host_reads":sum(r["host_reads"] for r in selected),
                       "host_seconds":sum(r["host_ns"] for r in selected)/1e9,
                       "response_bytes":sum(r["output_bytes"] for r in selected),
                       "tokens":{k:sum(r["usage"][k] for r in selected) for k in selected[0]["usage"]}}
    out = {"source":source,"ground_truth":truth,"engineering":eng,"rows":rows,"groups":changes,
           "by_arm":by_arm, "paired_median_saved_s":{
               k:median(r["time_saved_s"][k] for r in changes) for k in changes[0]["time_saved_s"]},
           "formal_seconds":(formal["ended_ns"]-formal["started_ns"])/1e9}
    (HERE/"RESULTS.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps({k:v for k,v in out.items() if k!="rows"},ensure_ascii=False))


if __name__ == "__main__":
    main()
