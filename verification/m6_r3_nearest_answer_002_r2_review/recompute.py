"""Independently score the saved answers and time the R2 calls. No model or Blender starts."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import subprocess


RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-R3-NEAREST-ANSWER-002-R2"
PREVIOUS = RUNS / "M6-R3-NEAREST-ANSWER-002"
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "0fdbf065bf6efc6a648d950172cd322838f9dc18"
FOLDER = "verification/m6_r3_nearest_answer_002_r2/"
VERIFY = Path(__file__).resolve().parents[1]
KEY = VERIFY / "m6_r3_nearest_answer_002_plan/FROZEN_SCORE.json"
TOOLS = {"human_eye_scene_observe", "get_scene_info", "get_object_info"}


def load(path):
    return json.loads(Path(path).read_bytes())


def frames(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def check(path, ref):
    data = Path(path).read_bytes()
    assert len(data) == ref["bytes"] and sha256(data).hexdigest() == ref["sha256"], path


def integrity():
    git = ["git", "-C", str(REPO)]
    names = subprocess.check_output(git + ["diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT]).decode().splitlines()
    for n in names:
        assert n.startswith(FOLDER) and subprocess.check_output(git + ["show", f"{COMMIT}:{n}"]) == (REPO/n).read_bytes()
    ref = load(REPO/FOLDER/"EVIDENCE.json")["raw"]
    manifest = ROOT/"RAW_INVENTORY.json"
    check(manifest, ref)
    members = load(manifest)["files"]
    assert {f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*") if f.is_file()} == set(members) | {manifest.name}
    for n, entry in members.items():
        check(ROOT/n, entry)
    return dict(commit=COMMIT, git_files=len(names), files=len(members), bytes=sum(r["bytes"] for r in members.values()),
                manifest_sha256=ref["sha256"])


def unique(items):
    value, = items
    return value


def union_ns(intervals):
    total, end = 0, 0
    for a, b in sorted(intervals):
        assert b >= a
        total += max(0, b-max(a, end))
        end = max(end, b)
    return total


def relay_calls(slot, source):
    calls = []
    for link in sorted(slot.glob("scene_link_*")):
        identity = load(link/"rpc_001/ORDINARY_RX.bin")["result"]["_meta"]["human_eye"]
        assert identity["source_sha256"] == source
        audit = {r["trace_id"]:r for r in frames(link/"AUDIT.jsonl") if r.get("event") == "observe"}
        for tx in sorted(link.glob("rpc_*/RELAY_TX.bin")):
            request, folder = load(tx), tx.parent
            if request["method"] != "tools/call":
                continue
            timing = load(folder/"TIMING.json")
            reply = load(folder/"RELAY_RX.bin")["result"]
            params = request["params"]
            record = dict(name=params["name"], args=params["arguments"], public=reply["content"],
                          interval=(timing["monotonic_received_ns"], timing["monotonic_sent_ns"]))
            if params["name"] != "human_eye_scene_observe":
                assert params["name"] == "get_scene_info" and params["arguments"] == {}
                assert load(folder/"BLENDER_TX.bin") == {"type": "get_scene_info", "params": {}}
                assert load(folder/"BLENDER_RX.bin")["status"] == "success" and not reply.get("isError", False)
                record["kind"] = "native_scene"
            else:
                raw = load(folder/"ORDINARY_RX.bin")["result"]
                assert load(folder/"ORDINARY_TX.bin")["params"] == params
                body = json.loads(raw["content"][0]["text"])
                if raw.get("isError"):
                    assert reply["isError"] and "focal_id" in params["arguments"]["query"]
                    assert body["error"] == "surface_nearest query accepts only mode and optionally one object selector"
                    assert "focal_id" not in record["public"][0]["text"]
                    record["kind"] = "wrong_nested_focal_id"
                else:
                    assert not reply["isError"] and body["binding"]["runtime_source_sha256"] == source
                    seen = json.loads(reply["content"][0]["text"])
                    obs = audit[body["trace_id"]]
                    record.update(kind=body["result_kind"], pid=obs["pid"])
                    if record["kind"] == "surface_nearest":
                        assert body["status"] == "complete" and not body["unresolved"]
                        for key in ("distance_m", "nearest_objects", "coverage", "best_known_evidence"):
                            assert seen[key] == body[key]
                        assert not obs["task_work"]["result_cache_hit"]
                        assert obs["task_work"]["kernel_calls"] == body["coverage"]["distance_valid"] > 0
                        record.update(distance=body["distance_m"], winners=[o["name"] for o in body["nearest_objects"]],
                                      coverage=body["coverage"])
                    elif record["kind"] == "task_query":
                        fact = body["facts"]["surface_proximity"]
                        assert fact["status"] == "measured" and fact == seen["facts"]["surface_proximity"]
                        work = obs["task_work"]
                        assert work["surface_pair_count"] == 1 and not work["surface_pair_cache_hit"] and not work["result_cache_hit"]
                        record.update(distance=fact["value"]["distance_m"],
                                      names=[o["name"] for o in params["arguments"]["query"]["objects"]])
                    else:
                        assert record["kind"] == "scene_directory"
            calls.append(record)
    return calls


def score_slot(folder, prompts, truth, source, arm):
    cell = load(folder/"RESULT.json")
    home = folder/"app_protocol"
    events = frames(home/"RX.jsonl")
    clocks = frames(home/"RX_TIMES.jsonl")
    assert len(events) == len(clocks)
    thread = cell["thread_id"]
    tx = [e["params"] for e in frames(home/"TX.jsonl") if e.get("method") == "turn/start"]
    assert len(tx) == len(prompts)
    assert all(x["threadId"] == thread and x["model"] == "gpt-5.6-sol" and x["effort"] == "medium" for x in tx)
    assert [unique(x["input"])["text"] for x in tx] == prompts
    configs = [e["result"]["config"] for e in events if isinstance(e.get("result"),dict) and "config" in e["result"]]
    assert configs
    for cfg in configs:
        srv = cfg["mcp_servers"]["current_scene"]
        assert set(srv["enabled_tools"]) == set(srv["tools"]) == TOOLS
        assert all(v["approval_mode"] == "approve" for v in srv["tools"].values())
        assert cfg["approval_policy"] == "never" and cfg["sandbox_mode"] == "read-only"
    assert cell["account"].get("planType") == "pro"
    before = load(folder/"BEFORE.json")
    assert sha256(Path(before["asset"]).read_bytes()).hexdigest() == truth["asset_sha256"]
    assert before["geometry"] == load(folder/"AFTER.json")["geometry"] and cell["geometry_unchanged"]
    assert cell["app_closed"]["pids"] == [] and cell["app_closed"]["exit_code"] == 0
    assert cell["GUI_closed"]["process_reaped"] and cell["GUI_closed"]["exit_code"] == 0
    calls = relay_calls(folder, source)
    turns = []
    for n in range(1, len(prompts)+1):
        t = load(folder/f"turn_{n}/TURN.json")
        feed = [(e["params"]["item"], clk["at_ns"]) for e,clk in zip(events,clocks)
                if e.get("method") == "item/completed" and e["params"]["threadId"] == thread
                and e["params"]["turnId"] == t["turn_id"]]
        final, end = unique((i["text"], stamp) for i,stamp in feed if i["type"] == "agentMessage" and i["phase"] == "final_answer")
        assert final.strip() == (folder/f"turn_{n}/FINAL.txt").read_text(encoding="utf8").strip()
        assert end == t["final_ns"] and (not turns or turns[-1]["end_ns"] < t["posted_ns"])
        used = [c for c in calls if t["posted_ns"] <= c["interval"][0] <= c["interval"][1] <= end]
        items = [(i,stamp) for i,stamp in feed if i["type"] == "mcpToolCall"]
        assert len(used) == len(items)
        matched_items = set()
        for c in used:
            item, stamp = unique((i,s) for i,s in items if i["server"] == "current_scene" and i["tool"] == c["name"]
                                 and i["arguments"] == c["args"] and i["result"]["content"] == c["public"])
            assert item["id"] not in matched_items
            matched_items.add(item["id"])
            assert c["interval"][1] <= stamp < end and (item["status"] == "failed") == (c["kind"] == "wrong_nested_focal_id")
        if n == 1:
            measured = unique(x for x in used if x["kind"] == "surface_nearest")
            assert measured["winners"] == truth["nearest_all"] and measured["distance"] == truth["reported_m"]
            cov = measured["coverage"]
            assert cov["targets_excluding_focal"] == cov["distance_valid"]+cov["strictly_excluded"] == truth["directory_other_objects"]
            assert cov["unresolved"] == 0 and all(w in final for w in truth["nearest_all"])
            assert not any(name in final for name in set(before["geometry"]) - set(truth["nearest_all"]) - {truth["focal"]})
            for extra in (x for x in used if x["kind"] == "task_query"):
                assert extra["distance"] == measured["distance"] and set(extra["names"]) == {truth["focal"], *truth["nearest_all"]}
            display = truth["display_mm"]
        else:
            measured = unique(x for x in used if x["kind"] == "task_query")
            assert measured["pid"] == turns[0]["pid"] and measured["distance"] == truth["follow_up"]["reported_m"]
            assert set(measured["names"]) == {"Target","Near_008"} and all(name in final for name in measured["names"])
            display = truth["follow_up"]["display_mm"]
        assert re.search(r"(?<![0-9.])"+re.escape(display)+r"\s*(?:mm|毫米)", final.replace("*",""))
        usage = [e["params"]["tokenUsage"]["total"] for e in events if e.get("method") == "thread/tokenUsage/updated"
                 and e["params"]["threadId"] == thread and e["params"]["turnId"] == t["turn_id"]][-1]
        turns.append(dict(active_ns=end-t["posted_ns"], end_ns=end, pid=measured["pid"],
                          tool_ns=union_ns(c["interval"] for c in used),
                          after_requested_measurement_ns=end-measured["interval"][1], calls=len(used)))
    assert sum(t["calls"] for t in turns) == len(calls)
    return dict(arm=arm, thread=thread, turns=turns, began_ns=cell["began_ns"], ended_ns=cell["ended_ns"],
                active_ns=sum(t["active_ns"] for t in turns),
                tool_ns=sum(t["tool_ns"] for t in turns), slot_ns=cell["ended_ns"]-cell["began_ns"],
                kinds=dict(Counter(c["kind"] for c in calls)), usage=usage)


def totals(cells):
    kinds, usage = Counter(), Counter()
    for c in cells:
        kinds.update(c["kinds"])
        usage.update(c["usage"])
    return dict(sessions=len(cells), turns=sum(len(c["turns"]) for c in cells), kinds=dict(kinds), usage=dict(usage),
                active_ns=sum(c["active_ns"] for c in cells), tool_ns=sum(c["tool_ns"] for c in cells),
                slot_ns=sum(c["slot_ns"] for c in cells))


def main():
    result = dict(integrity=integrity())
    scope = load(ROOT/"SCOPE.json")
    assert sha256(KEY.read_bytes()).hexdigest() == scope["formal_private_score_sha256"] == "38dba7909243e65ffc9b83ce670677e23f6795c66979db07c82018a42e648613"
    cases = load(KEY)["cases"]
    check(PREVIOUS/"STUDY_PLAN.json", scope["original_question_plan"])
    plan = load(PREVIOUS/"STUDY_PLAN.json")["consumer"]
    sources = {k:v["source_sha256"] for k,v in scope["installation_bindings"].items()}
    assert sources["A"] == load(KEY)["f049_source_sha256"]
    assert sources["B"] == "3cbff5e191efcd7ef58c9e154afd2780e64615f2e2637c25075b4d8dd8473be6"
    truth = load(RUNS/"M6-R3-NEAREST-ANSWER-002-R1/fixture/TRUTH.json")
    fixture = dict(focal=truth["focal"], nearest_all=truth["nearest_all"], reported_m=truth["distance_m"],
                   display_mm=truth["rounded_mm"], directory_other_objects=truth["expected_other_objects"], asset_sha256=truth["asset"]["sha256"])
    pre = [score_slot(ROOT/"runtime/preflight_001"/f"p0{i}", [load(ROOT/"PREFLIGHT_PROMPT.json")["prompt"]],
                      fixture,sources[arm],arm) for i,arm in enumerate(("A","B"),1)]
    formal = {}
    for spec in plan["slots"]:
        arm = spec["arm"]
        prompts = [p for p in [spec["initial_prompt"],spec["followup_after_real_first_final"]] if p]
        formal[spec["neutral_slot"]] = score_slot(ROOT/"runtime/formal_001"/spec["neutral_slot"], prompts,
                                                   cases[spec["family"]],sources[arm],arm)
    ordered = pre + list(formal.values())
    assert len({c["thread"] for c in ordered}) == 10
    assert all(a["ended_ns"] <= b["began_ns"] for a, b in zip(ordered, ordered[1:]))
    catalogs = list(ROOT.glob("runtime/formal_001/s*/VISIBLE_CATALOG.json")) + list(ROOT.glob("runtime/preflight_001/p*/VISIBLE_CATALOG.json"))
    assert len(catalogs) == 10 and len({p.read_bytes() for p in catalogs}) == 1
    sealed = load(ROOT/"runtime/formal_001/SEALED_ANSWERS.json")
    assert not sealed["unrun"] and not sealed["scores_accessed"] and sealed["model_turn_requests"] == 10
    rows = []
    for group in plan["pairs"]:
        arms = {formal[s]["arm"]:formal[s] for s in group["slots"]}
        a,b = arms["A"],arms["B"]
        rows.append(dict(pair=group["pair"], family=group["family"], A_seconds=a["active_ns"]/1e9,
                         B_seconds=b["active_ns"]/1e9, fraction_saved=1-b["active_ns"]/a["active_ns"],
                         A_tool_seconds=a["tool_ns"]/1e9, B_tool_seconds=b["tool_ns"]/1e9))
    ft,pt = totals(list(formal.values())),totals(pre)
    old = load(VERIFY/"m6_r3_nearest_answer_002_r1_review/RESULTS.json")["costs"]["cumulative"]
    all_usage = Counter(old["usage"])+Counter(pt["usage"])+Counter(ft["usage"])
    faster = sum(r["fraction_saved"]>0 for r in rows)
    middle = median(r["fraction_saved"] for r in rows)
    eligible = len(rows) == 4 and faster >= plan["strictly_faster_pairs"] and middle > plan["minimum_median_relative_saving_exclusive"]
    reported = load(ROOT/"evaluator/CONSUMER_GATE.json")
    assert (len(rows),faster,middle,eligible) == (reported["supported_and_correct_pair_denominator"],reported["strictly_faster_supported_pairs"],
                                                 reported["supported_pair_median_relative"],reported["worth_repeating_for_user_wait"])
    result.update(pairs=rows, grounded_correct_turns=ft["turns"], quality_matched_pairs=len(rows),
                  faster=faster, median_saved=middle, passes_preregistered_wait_gate=eligible,
                  slots=formal, by_arm={arm:totals([c for c in formal.values() if c["arm"]==arm]) for arm in ("A","B")},
                  preflight=pt, formal=ft, formal_cells_with_wrong_nested_field=sum("wrong_nested_focal_id" in c["kinds"] for c in formal.values()),
                  cumulative=dict(sessions=old["sessions"]+pt["sessions"]+ft["sessions"], turns=old["turns"]+pt["turns"]+ft["turns"],
                                  active_ns=old["active_wait_ns"]+pt["active_ns"]+ft["active_ns"],
                                  slot_ns=old["slot_ns"]+pt["slot_ns"]+ft["slot_ns"], usage=dict(all_usage), provider_fee=None))
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
