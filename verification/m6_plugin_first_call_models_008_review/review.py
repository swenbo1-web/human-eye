"""Independently reconstruct the counterbalanced 008 experiment from saved native and app records."""
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008")
COMMIT = "3743b8aa1bec257e74eb5a97e2da6c1b95bdc2c5"
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
PIN = "081ca029aa4ca1315cd68b88d59b9dc9a7e9847f57009aefb1b4fddde0fd0452"
ORDER = ["sol terra luna", "sol luna terra", "terra luna sol", "luna terra sol", "luna sol terra", "terra sol luna"]


def read(path):
    return json.loads(Path(path).read_bytes())


def checked(ref):
    path = Path(ref["path"])
    data = path.read_bytes()
    assert len(data) == ref["bytes"] and sha256(data).hexdigest() == ref["sha256"], path
    return path


def helper(path, name):
    spec = spec_from_file_location(name, path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def source_check():
    manifest = RAW / "RAW_INVENTORY.json"
    assert sha256(manifest.read_bytes()).hexdigest() == PIN
    inventory = read(manifest)
    names = set()
    for row in inventory["files"]:
        path = checked(row)
        assert path == RAW / row["relative"] and path not in names
        names.add(path)
    assert names == {f for f in RAW.rglob("*") if f.is_file()} - {manifest}
    assert inventory["file_bytes"] == sum(f.stat().st_size for f in names)
    def git(*args):
        return subprocess.check_output(["git", "-C", str(IMPL), *args])
    assert git("rev-parse", COMMIT + "^").decode().strip() == "b10aebe5cc139b5b7d245574098d8bfa5c0c339c"
    paths = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for p in paths:
        assert p.startswith("verification/m6_plugin_first_call_models_008/")
        assert git("show", COMMIT + ":" + p) == (IMPL / p).read_bytes()
    return {"raw_files": len(names), "raw_bytes": inventory["file_bytes"], "git_files": len(paths), "manifest": PIN}


def ground_truth(plan):
    geom = helper(HERE.parent / "m6_plugin_first_answer_001_review/geometry.py", "independent_geometry")
    exact = geom.triangle_oracle(IMPL)
    truth = read(RAW / "inputs/private_score/TRUTH.json")["cases"]
    result = {}
    for case, config in plan["cases"].items():
        checked(config["asset"])
        snap = read(checked(config["native"]))
        focal = config["focal"]
        triangles = {}
        for name, obj in snap["objects"].items():
            vertices = [tuple(Fraction(c) for c in v) for v in obj["vertices_world"]]
            triangles[name] = [tuple(vertices[i] for i in indices) for indices in obj["triangles"]]
            assert obj["visible"]
        if case == "B02":
            sq = Fraction(truth[case]["exact_squared_m"])
            winners, audit = geom.certify_assembly(triangles, focal, sq, exact)
        else:
            assert all(len(tris) == 1 for tris in triangles.values())
            gaps = {name: exact(triangles[focal][0], tris[0])[0] for name, tris in triangles.items() if name != focal}
            sq = min(gaps.values())
            winners = sorted(name for name, gap in gaps.items() if gap == sq)
            audit = {"exact_tests": len(gaps)}
        metres, mm = geom.known_mm(sq)
        assert winners == sorted(truth[case]["nearest_all"]) and mm == truth[case]["display_mm"]
        result[case] = {"focal": focal, "winners": winners, "m": metres, "mm": mm, "exact_squared_m": str(sq), "audit": audit}
    return result


def run_slot(info, case, truth, catalog, receive):
    result_path = checked(info["receipt"])
    folder = result_path.parent
    assert folder.parent.name == info["slot"] and len(info["attempts"]) == 1
    result = read(result_path)
    turn = read(folder / "turn_1/TURN.json")
    post = turn["posted_ns"]
    turn_id = turn["turn_id"]
    assert result["ready_ns"] <= post and result["science_invocations"] == 1
    cfg = result["effective"]
    assert cfg["model"] == result["thread_model"] == result["model"] == info["model"]
    assert cfg["effort"] == result["model_reasoning_effort"] == "medium" and result["service_tier"] == "default"
    assert result["account"]["planType"] == "pro" and "0.152.1" in result["app_initialize"]["userAgent"]
    assert cfg["sandbox_mode"] == "read-only" and read(folder / "VISIBLE_CATALOG.json") == catalog
    assert result["GUI_closed"]["released_port"] and result["GUI_closed"]["process_reaped"] and result["GUI_closed"]["exit_code"] == 0
    assert result["app_closed"]["exit_code"] == 0 and not result["app_closed"]["pids"]
    native = read(checked(case["native"]))["geometry"]
    before = read(folder / "BEFORE.json")["geometry"]
    assert before == read(folder / "AFTER.json")["geometry"] and set(before) == set(native)
    assert all(fields == {k: before[name][k] for k in fields} for name, fields in native.items())
    tx = [json.loads(line) for line in (folder / "app_protocol/TX.jsonl").read_bytes().splitlines()]
    sent, = [f for f in tx if f.get("method") == "turn/start"]
    params = sent["params"]
    assert params["model"] == info["model"] and params["effort"] == "medium" and params["threadId"] == result["thread_id"]
    assert params["input"] == [{"type":"text","text":case["prompt"],"text_elements":[]}]
    rx = list(receive(folder / "app_protocol"))
    catalog_request, = [f["id"] for f in tx if f.get("method") == "mcpServerStatus/list"
                        and f["params"].get("threadId") == result["thread_id"]]
    catalog_reply, = [f["result"]["data"] for _, f in rx if f.get("id") == catalog_request and "result" in f]
    app_tools, = [server["tools"] for server in catalog_reply if server["name"] == "current_scene"]
    assert app_tools == catalog and list(app_tools) == list(read(folder / "VISIBLE_CATALOG.json"))
    related = [(t, f["method"], f["params"]) for t, f in rx if f.get("params", {}).get("threadId") == result["thread_id"]
               and f["params"].get("turnId") == turn_id]
    terminal, = [f["params"]["turn"]["status"] for _, f in rx if f.get("method") == "turn/completed"
                 and f["params"]["turn"]["id"] == turn_id]
    assert not any(m == "model/rerouted" for _, m, p in related)
    closed = [(t, p["item"]) for t, m, p in related if m == "item/completed"]
    start = {p["item"]["id"]: t for t, m, p in related if m == "item/started"}
    calls = [(t, it) for t, it in closed if it["type"] == "mcpToolCall"]
    attempts = [(t, it) for t, it in calls if it["server"] == "current_scene"]
    logs = [json.loads(l) for l in (folder / "AUDIT.jsonl").read_bytes().splitlines()]
    traces = [l for l in logs if l["event"] == "request_trace" and l["trace"]["operation"] == "mcp.observe"]
    assert len(traces) == len(attempts)
    evidence = first_success = None
    route, nested_errors = [], []
    host_reads = host_ns = service_ns = 0
    for (t, it), record in zip(attempts, traces, strict=True):
        body = json.loads(it["result"]["content"][0]["text"])
        trace = record["trace"]
        assert record["identity_check"]["actual"]["source_sha256"] == SOURCE
        service_ns += trace["duration_ns"]
        spans = [s for s in trace["spans"] if s["name"] == "host.capture"]
        host_reads += len(spans)
        host_ns += sum(s["duration_ns"] for s in spans)
        if it["status"] == "failed":
            assert body["status"] == "error" and not spans and body["executed"] is False
            route.append("parameter_refused")
            if "focal_id" in it["arguments"].get("query", {}):
                nested_errors.append(it["arguments"])
            continue
        assert it["status"] == "completed" and body["binding"]["runtime_source_sha256"] == SOURCE
        assert body["trace_id"] == trace["trace_id"] and len(spans) == 1
        if first_success is None:
            first_success = t
        route.append(body["result_kind"])
        if body["result_kind"] == "scene_directory":
            continue
        cov = body["coverage"]
        assert body["result_kind"] == "surface_nearest" and body["status"] == "complete" and body["unit"] == "m"
        assert sorted(o["name"] for o in body["nearest_objects"]) == truth["winners"]
        assert body["focal"]["name"] == truth["focal"] and body["distance_m"] == truth["m"]
        assert cov["distance_valid"] + cov["strictly_excluded"] == len(native)-1 and cov["unresolved"] == 0
        if evidence is None:
            evidence = t
    first = min((start[it["id"]] for _, it in attempts), default=None)
    phases = {it["id"]: it["phase"] for _, it in closed if it["type"] == "agentMessage"}
    streams = defaultdict(str)
    first_visible = initial_text = None
    mm = re.compile(r"(?<![\d.])" + re.escape(truth["mm"]) + r"\s*(?:毫米|mm)(?![A-Za-z])")
    for t, method, p in related:
        if method != "item/agentMessage/delta":
            continue
        mid = p["itemId"]
        streams[mid] += p["delta"]
        if initial_text is None and p["delta"].strip() and phases.get(mid) == "commentary":
            initial_text = t
        if evidence and t >= evidence and first_visible is None:
            if mm.search(streams[mid]) and all(n in streams[mid] for n in truth["winners"]):
                first_visible = t
    assert all(streams[it["id"]] == it["text"] for _, it in closed if it["type"] == "agentMessage")
    final = [(t, it["text"]) for t, it in closed if it.get("phase") == "final_answer"]
    if final:
        assert terminal == "completed" and len(final) == 1 and first_visible and final[0][0] >= first_visible
        names = set(re.findall(r"\b[A-Za-z]+_\d+\b", final[0][1], flags=re.ASCII))
        assert names - {truth["focal"]} == set(truth["winners"]) and mm.search(final[0][1])
        assert final[0][1] == (folder/"turn_1/FINAL.txt").read_text(encoding="utf8")
    else:
        assert info["slot"] == "s11" and terminal == "interrupted" and not attempts
        assert len(calls) == 1 and calls[0][1]["tool"] == "list_mcp_resources"
        assert json.loads(calls[0][1]["result"]["content"][0]["text"]) == {"resources":[]}
        assert any(f.get("method") == "turn/interrupt" and f["params"]["turnId"] == turn_id for f in tx)
        warnings = (folder / "app_protocol/STDERR.bin").read_bytes()
        assert b'Method not found: resources/list' in warnings and b"current_scene" in warnings
    commentary_end = [t for t, it in closed if it.get("phase") == "commentary" and first and t <= first]
    usage = [p["tokenUsage"]["total"] for t, m, p in related if m == "thread/tokenUsage/updated"]
    first_any = min(start[it["id"]] for _, it in calls)
    early_usage = [t-post for t, m, p in related if m == "thread/tokenUsage/updated" and t < first_any]
    # The interrupted run's partial usage, if any, is not an end-of-turn total.
    age = lambda t: t-post if t is not None else None
    return {"slot":info["slot"], "case":info["case_id"], "group":info["group"], "model":info["model"].split("-")[-1],
            "thread_id":result["thread_id"], "account_binding":result["account"]["same_visible_account_hash"],
            "status_catalog_order":list(app_tools),
            "tool_perms":cfg["tools"], "terminal":terminal, "initial_text_ns":age(initial_text),
            "first_commentary_end_to_scene_ns":first-commentary_end[0] if commentary_end else None,
            "commentary_end_to_first_ns":first-commentary_end[-1] if commentary_end else None,
            "first_scene_attempt_ns":age(first), "first_successful_scene_read_ns":age(first_success),
            "sufficient_evidence_ns":age(evidence), "first_correct_visible_ns":age(first_visible),
            "first_any_tool_ns":first_any-post, "usage_before_first_any_tool_ns":early_usage,
            "final_ns":age(final[0][0]) if final else None,
            "first_full":bool(attempts and evidence==attempts[0][0]), "route":route, "nested_errors":nested_errors,
            "host_reads":host_reads, "service_ns":service_ns, "host_ns":host_ns,
            "usage":usage[-1] if usage and final else None}


def replay_misplaced_names():
    """Exercise the argument parser of installed 006 without opening a scene."""
    plan = read(RAW / "inputs/PLAN.json")
    entry = helper(plan["arm"]["command_prefix"][3], "first_call_review_entry")
    binding = entry.validate_binding(expected_python=sys.executable)
    assert binding["source_sha256"] == SOURCE
    sys.path.insert(0, binding["module_root"])
    entry.verify_imported_runtime(binding)
    from human_eye_plugin.live_spatial_mcp import _validate_arguments

    def calls(slot):
        return read(RAW / "runtime/formal_001" / slot / "attempt_001/turn_1/CALL_EVIDENCE.json")["calls"]

    def verify_rejection(record):
        recorded_error = json.loads(record["result"]["content"][0]["text"])["error"]
        try:
            _validate_arguments(record["tool"], record["arguments"])
        except ValueError as exc:
            assert str(exc) == recorded_error
            return recorded_error
        raise AssertionError("The original rejection did not reproduce")

    verified = []
    for slot in ("s01", "s13"):
        attempts = calls(slot)
        original = attempts[0]
        errors = [verify_rejection(original)]
        corrected = deepcopy(original["arguments"])
        name = corrected["query"].pop("focal_id")
        corrected["query"]["objects"] = [{"name":name}]
        assert corrected == attempts[1]["arguments"]
        if slot == "s01":
            tool = original["tool"]
            witness = attempts[1]
            witness_slot = "s01/2"
        else:
            errors.append(verify_rejection(attempts[1]))
            tool = "human_eye_surface_nearest"
            corrected = {"target":{"name":name}}
            witness = calls("s02")[0]
            witness_slot = "s02/1"
        assert (tool, corrected) == (witness["tool"], witness["arguments"])
        actual = json.loads(witness["result"]["content"][0]["text"])
        assert actual["result_kind"] == "surface_nearest" and actual["status"] == "complete"
        _validate_arguments(tool, corrected)
        verified.append({"slot":slot, "errors":errors, "accepted_tool":tool,
                         "actual_successful_slot_and_call":witness_slot})
    return verified


def main():
    custody = source_check()
    plan = read(RAW / "inputs/PLAN.json")
    assert plan["contract"] == "7b91be76ec38ea888309e9086d0e5c8a4a6e6020" and plan["arm"]["source_sha256"] == SOURCE
    truth = ground_truth(plan)
    catalog = read(checked(plan["catalog"]))
    assert len(catalog) == 6
    receive = helper(HERE.parent/"m6_plugin_first_call_models_008_plan/history.py", "first_history").receive_events
    formal = read(RAW / "runtime/formal_001/RESULT.json")
    rows = []
    for i, info in enumerate(formal["slots"]):
        case = ["B02","X3"][(i//3) % 2]
        assert info["case_id"] == case and info["group"] == i//3+1 and info["position"] == i%3+1
        assert info["model"].split("-")[-1] == ORDER[i//3].split()[i%3]
        rows.append(run_slot(info, plan["cases"][case], truth[case], catalog, receive))
    assert len(rows) == len({r["thread_id"] for r in rows}) == 18
    assert len({r.pop("account_binding") for r in rows}) == 1
    assert len({json.dumps(r.pop("tool_perms"), sort_keys=True) for r in rows}) == 1
    orders = {tuple(r["status_catalog_order"]) for r in rows}
    score = read(RAW/"score/RESULT.json")
    differences = []
    for row, other in zip(rows, score["slots"], strict=True):
        assert other["slot"] == row["slot"] and other["first_call_sufficient"] == row["first_full"]
        for metric in ("first_scene_attempt_ns","first_successful_scene_read_ns","sufficient_evidence_ns","first_correct_visible_ns","final_ns"):
            if row[metric] != other[metric]:
                differences.append([row["slot"], metric, row[metric], other[metric]])
    gains = {}
    for name in ("terra","luna"):
        paired = []
        for group in range(1,7):
            a, = [r for r in rows if r["group"]==group and r["model"]=="sol"]
            b, = [r for r in rows if r["group"]==group and r["model"]==name]
            if b["first_correct_visible_ns"] is not None:
                metrics = ("first_scene_attempt_ns","first_correct_visible_ns","initial_text_ns",
                           "first_commentary_end_to_scene_ns","commentary_end_to_first_ns")
                paired.append({k:(a[k]-b[k])/1e9 for k in metrics})
        gains[name] = {"pairs":len(paired), "earlier_first_calls":sum(p["first_scene_attempt_ns"]>0 for p in paired),
                       "median_sol_minus_comparison_s": {k:median(p[k] for p in paired) for k in paired[0]}}
    tokens = Counter()
    for row in rows:
        if row["usage"]:
            tokens.update(row["usage"])
    validator_command = [*plan["arm"]["command_prefix"][:3], str(Path(__file__).resolve()), "--validate-names"]
    validated_arguments = json.loads(subprocess.check_output(validator_command))
    out = {"source":custody, "implementation_commit":COMMIT, "truth":truth, "rows":rows,
           "original_006_argument_checks":validated_arguments,
           "gains":gains, "score_clock_disagreements":differences, "17_reported_usage":tokens,
           "distinct_orderings_in_client_status_map":len(orders),
           "service_seconds":sum(r["service_ns"] for r in rows)/1e9,
           "host_capture_seconds":sum(r["host_ns"] for r in rows)/1e9,
           "formal_seconds":(formal["ended_ns"]-formal["started_ns"])/1e9}
    (HERE/"RESULTS.json").write_text(json.dumps(out, indent=2, ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
    assert not differences, differences
    print(json.dumps({k:v for k,v in out.items() if k!="rows"},ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1:] == ["--validate-names"]:
        print(json.dumps(replay_misplaced_names()))
    else:
        main()
