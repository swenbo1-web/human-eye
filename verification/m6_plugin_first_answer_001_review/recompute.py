"""Rebuild the first-answer comparison from the app and production stdio records."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import subprocess


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-ANSWER-001")
IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
BASE = Path("D:/HumanEye/runs/M6-049-R3-FINAL-REPLACEMENT/candidate")
HERE = Path(__file__).resolve().parent
COMMIT = "977f46fbb9b4ca77bf921e54212f6b835f8e9d16"
PARENT = "0fdbf065bf6efc6a648d950172cd322838f9dc18"
SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
INVENTORY = "ee8bae090a702b6e9833ee05cdf2a10ce0f9226b8c48a0c1468ed1fcfce7036f"
WHEEL = "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"
OBSERVE = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"


def read(path):
    return json.loads(Path(path).read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def integrity():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(IMPL), *args])

    assert git("rev-parse", COMMIT + "^").decode().strip() == PARENT
    blobs = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in blobs:
        assert name.startswith("verification/m6_plugin_first_answer_001/")
        assert git("show", f"{COMMIT}:{name}") == (IMPL / name).read_bytes()
    path = RAW / "RAW_INVENTORY.json"
    assert digest(path) == INVENTORY
    inventory = read(path)
    members = inventory["files"]
    names = {m["relative_path"] for m in members}
    assert len(names) == len(members) == inventory["count"]
    assert {p.relative_to(RAW).as_posix() for p in RAW.rglob("*") if p.is_file()} == names | {path.name}
    for m in members:
        p = RAW / m["relative_path"]
        assert p.stat().st_size == m["bytes"] and digest(p) == m["sha256"]
    pins = read(BASE / "PINS.json")
    assert pins["source_sha256"] == SOURCE and digest(pins["wheel"]["path"]) == WHEEL
    package = BASE / ".human-eye/releases/9.7.2+k049final/site-packages"
    for ref in pins["source_manifest"]:
        assert digest(package / ref["path"]) == ref["sha256"]
    assert digest(RAW / "TRIAL_PLAN_002.json") == read(RAW / "FORMAL_RUN_GATE.json")["trial"]["sha256"]
    return dict(git_files=len(blobs), raw_files=len(members), raw_bytes=sum(m["bytes"] for m in members),
                manifest=INVENTORY, verified_installed_sources=len(pins["source_manifest"]))


def events(slot):
    protocol = slot / "app_protocol"
    offset, previous = 0, 0
    result = []
    for line, sample in zip((protocol / "RX.jsonl").read_bytes().splitlines(keepends=True),
                            lines(protocol / "RX_TIMES.jsonl"), strict=True):
        t = sample["at_ns"]
        assert offset == sample["offset"] and len(line) == sample["bytes"] and t >= previous
        offset, previous = offset + len(line), t
        result.append((t, json.loads(line)))
    return result


def business(slot):
    calls = []
    for req in slot.glob("scene_link_*/rpc_*/RELAY_TX.bin"):
        request = read(req)
        if request["method"] != "tools/call":
            continue
        rpc = req.parent
        params = request["params"]
        args = params["arguments"]
        timing = read(rpc / "TIMING.json")
        reply = read(rpc / "RELAY_RX.bin")["result"]
        raw = read(rpc / "ORDINARY_RX.bin")["result"]
        ordinary = read(rpc / "ORDINARY_TX.bin")["params"]
        identity = read(rpc.parent / "rpc_001/IDENTITY.json")
        assert identity["source_sha256"] == SOURCE and identity["production_mode"]
        assert ordinary["name"] == OBSERVE
        assert reply["isError"] == raw["isError"]
        error = reply["isError"]
        if error:
            assert args == ordinary["arguments"] and "focal_id" in args["query"]
            kind, payload = "invalid_arguments", {}
        else:
            mapped = ordinary["arguments"]
            assert mapped["session_id"] == "current-scene"
            if params["name"] == SHORT:
                assert mapped["query"] == {"mode": "surface_nearest", "objects": [args["target"]]}
                assert mapped["include_image"] is False
            else:
                assert mapped == {**args, "session_id": "current-scene"}
            payload = json.loads(reply["content"][0]["text"])
            original = json.loads(raw["content"][0]["text"])
            for k in ("result_kind", "status", "unit", "trace_id", "coverage", "objects", "facts", "focal",
                      "distance_m", "nearest_objects", "best_known_distance_m", "best_known_objects", "unresolved"):
                assert original.get(k) == payload.get(k)
            assert original["binding"]["runtime_source_sha256"] == SOURCE
            audit, = [a for a in lines(rpc.parent / "AUDIT.jsonl") if a.get("event") == "observe"
                      and a.get("trace_id") == original["trace_id"]]
            assert audit["identity_check"]["compatible"] and audit["session_id"] == "current-scene"
            kind = payload["result_kind"]
        calls.append(dict(tool=params["name"], args=args, kind=kind, reply=reply["content"], payload=payload,
                          error=error, service=rpc.parent.name, received=timing["monotonic_received_ns"],
                          sent=timing["monotonic_sent_ns"]))
    assert len({c["service"] for c in calls}) == 1
    return sorted(calls, key=lambda row: row["received"])


def first_evidence(calls, truth, key):
    acquired_pairs = set()
    located = key != "C1"
    success = []
    for i, call in enumerate(calls):
        data = call["payload"]
        if call["kind"] == "scene_directory" and key == "C1":
            objects = data["objects"]
            assert sorted(o["name"] for o in objects) == truth["objects"]
            assert max(objects, key=lambda o: o["center"][0])["name"] == truth["focal"]
            located = True
        elif call["kind"] == "task_query" and key == "C1":
            fact = data["facts"]["surface_proximity"]
            left, right = [x["name"] for x in data["binding"]["objects"]]
            assert left == truth["focal"] and fact["status"] == "measured"
            assert fact["value"]["distance_m"] == truth["per_object_m"][right] and located
            acquired_pairs.add(right)
            if acquired_pairs == set(truth["objects"]) - {left}:
                success.append(i)
        elif call["kind"] == "surface_nearest":
            assert located and data["focal"]["name"] == truth["focal"] and data["unit"] == "m"
            cov = data["coverage"]
            assert cov["targets_excluding_focal"] == len(truth["objects"]) - 1
            assert sum(cov[k] for k in ("distance_valid", "strictly_excluded", "unresolved")) == cov["targets_excluding_focal"]
            assert cov["unresolved"] == len(truth["pending"])
            assert sorted(o["name"] for o in data["unresolved"]) == truth["pending"]
            if truth["pending"]:
                assert data["status"] == "partial" and data["distance_m"] is None and data["nearest_objects"] is None
                assert all(o["reason"] == "surface_geometry_work_limit" for o in data["unresolved"])
            else:
                assert data["status"] == "complete" and data["distance_m"] == truth["m"]
                assert sorted(o["name"] for o in data["nearest_objects"]) == truth["winners"]
            assert data["best_known_distance_m"] == truth["m"]
            assert sorted(o["name"] for o in data["best_known_objects"]) == truth["winners"]
            success.append(i)
    assert success
    return min(success, key=lambda i: calls[i]["delivered"])


def answer_present(text, truth, key):
    names = set(re.findall(r"\b[A-Za-z]+_\d+\b", text, flags=re.ASCII))
    if not set(truth["winners"]) <= names:
        return False
    if not re.search(r"(?<![\d.])" + re.escape(truth["mm"]) + r"\s*(?:毫[米]|mm)(?![a-z])", text):
        return False
    if key == "C1":
        return truth["focal"] in names
    if key == "C2":
        return (set(truth["pending"]) <= names and
                ("可能更近" in text or ("仍可能改变" in text and "未能得到" in text)))
    return True


def score(slot, arm, case, truth):
    key = case["case_id"]
    result, turn = read(slot / "RESULT.json"), read(slot / "turn_1/TURN.json")
    posted = turn["posted_ns"]
    sent, = [r for r in lines(slot / "app_protocol/TX.jsonl") if r.get("method") == "turn/start"]
    assert sent["id"] == turn["request_id"] and sent["params"]["threadId"] == result["thread_id"]
    assert sent["params"]["input"] == [{"type": "text", "text": case["prompt"], "text_elements": []}]
    assert sent["params"]["model"] == "gpt-5.6-sol" and sent["params"]["effort"] == "medium"
    assert result["GUI_closed"]["process_reaped"] and result["GUI_closed"]["source_unchanged"]
    assert result["app_closed"]["exit_code"] == 0 and not result["app_closed"]["pids"]
    before = read(slot / "BEFORE.json")["geometry"]
    assert before == read(slot / "AFTER.json")["geometry"]
    native = read(case["native"]["path"])["geometry"]
    assert set(native) == set(before)
    assert all(all(before[n][k] == v for k, v in row.items()) for n, row in native.items())
    assert digest(read(slot / "BEFORE.json")["asset"]) == case["asset"]["sha256"]
    calls = business(slot)
    opened, complete, messages, accumulated = {}, {}, {}, {}
    streams = []
    usage = None
    for now, frame in events(slot):
        p = frame.get("params") or {}
        if p.get("threadId") != result["thread_id"] or p.get("turnId") != turn["turn_id"]:
            continue
        item = p.get("item") or {}
        method = frame.get("method")
        if item.get("type") == "mcpToolCall":
            assert item["server"] == "current_scene"
            if method == "item/started":
                opened[item["id"]] = now
            elif method == "item/completed":
                complete[item["id"]] = (now, item)
        elif item.get("type") == "agentMessage" and method == "item/completed":
            messages[item["id"]] = (now, item)
        elif method == "item/agentMessage/delta":
            mid = p["itemId"]
            accumulated[mid] = accumulated.get(mid, "") + p["delta"]
            streams.append((now, mid, accumulated[mid]))
        elif method == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert complete.keys() == opened.keys() and len(calls) == len(complete)
    for mid, (now, item) in complete.items():
        match, = [c for c in calls if c["tool"] == item["tool"] and c["args"] == item["arguments"]
                  and c["reply"] == item["result"]["content"] and c["sent"] <= now]
        assert "delivered" not in match and match["error"] == (item["status"] == "failed")
        match.update(delivered=now, first=min(match["received"], opened[mid]))
    idx = first_evidence(calls, truth, key)
    evidence = calls[idx]["delivered"]
    final_t, final = messages[turn["final"]["item_id"]]
    assert final["phase"] == "final_answer" and final_t == turn["final_ns"]
    assert final["text"] == (slot / "turn_1/FINAL.txt").read_text(encoding="utf8")
    assert all(messages[mid][1]["text"] == buf for mid, buf in accumulated.items())
    assert answer_present(final["text"], truth, key)
    if key != "C2":
        mentioned = set(re.findall(r"\b[A-Za-z]+_\d+\b", final["text"], flags=re.ASCII))
        assert mentioned <= set(truth["winners"]) | {truth["focal"]}
    visible = min(now for now, mid, buf in streams if now >= evidence and
                  messages[mid][1].get("phase") in ("commentary", "final_answer", None) and answer_present(buf, truth, key))
    first = min(c["first"] for c in calls)
    assert calls[0]["first"] == first and posted <= first <= evidence <= visible <= final_t
    return dict(slot=slot.name, case=key, arm=arm, first_ns=first-posted, evidence_ns=evidence-posted,
                visible_ns=visible-posted, final_ns=final_t-posted, first_enough=idx == 0,
                first_tool=calls[0]["tool"], first_kind=calls[0]["kind"], evidence_call=idx + 1,
                calls=len(calls), rejected=sum(c["error"] for c in calls), short=sum(c["tool"] == SHORT for c in calls),
                returned_text_bytes=sum(len(b["text"].encode("utf8")) for c in calls for b in c["reply"] if b["type"] == "text"),
                relay_ns=union([(c["received"], c["sent"]) for c in calls]),
                lifecycle_ns=result["ended_ns"] - result["began_ns"], usage=usage)


def union(intervals):
    accumulated, previous = 0, 0
    for left, right in sorted(intervals):
        accumulated += max(0, right - max(left, previous))
        previous = max(previous, right)
    return accumulated


def preflight_cost():
    root = RAW / "runtime/preflight_002"
    sealed = read(root / "SEALED_ANSWERS.json")
    assert not sealed["unrun"] and sealed["model_turn_requests"] == 2
    counts, wait_ns = Counter(), 0
    for entry in sealed["slots"]:
        slot = root / entry["slot"]
        turn = read(slot / "turn_1/TURN.json")
        usage = [frame["params"]["tokenUsage"]["total"] for _, frame in events(slot)
                 if frame.get("method") == "thread/tokenUsage/updated"
                 and frame["params"].get("turnId") == turn["turn_id"]]
        assert usage and entry["status"] == "pass"
        counts.update(usage[-1])
        wait_ns += turn["final_ns"] - turn["posted_ns"]
    return dict(turns=2, usage=dict(counts), wait_ns=wait_ns)


def main():
    sources = integrity()
    plan = read(RAW / "TRIAL_PLAN_002.json")
    truths = read(HERE / "GEOMETRY.json")
    cases = {case["case_id"]: case for case in plan["cases"]}
    root = RAW / "runtime/formal_001"
    seal = read(root / "SEALED_ANSWERS.json")
    assert not seal["unrun"] and len(seal["slots"]) == seal["model_turn_requests"] == 20
    schedule = ["X1 AB", "Y1 BA", "X2 BA", "Y2 AB", "X3 BA", "Y3 AB", "X4 AB", "Y4 BA", "C1 AB", "C2 BA"]
    expected = [(key, arm) for item in schedule for key, order in [item.split()] for arm in order]
    assert [(s["case_id"], s["arm"]) for s in plan["slots"]] == expected
    assert cases["X1"]["prompt"] == cases["X2"]["prompt"] and truths["X1"]["winners"] != truths["X2"]["winners"]
    cells, catalogs, settings, threads = [], {}, {}, set()
    for alloc, entry in zip(plan["slots"], seal["slots"], strict=True):
        key, arm, label = alloc["case_id"], alloc["arm"], alloc["slot"]
        assert label == entry["slot"] and entry["turn_requests"] == 1
        slot = root / label
        list_ = read(slot / "VISIBLE_CATALOG.json")
        assert catalogs.setdefault(arm, list_) == list_
        cfg = read(slot / "RESULT.json")["effective"]
        thread = read(slot / "THREAD_START.json")["thread"]["id"]
        assert thread == read(slot / "RESULT.json")["thread_id"] and thread not in threads
        threads.add(thread)
        config = {k: v for k, v in cfg.items() if k not in {"tools", "managed"}}
        assert config["approval_policy"] == "never" and config["sandbox_mode"] == "read-only"
        assert cfg["tools"] == {k: "approve" for k in list_}
        assert settings.setdefault("common", config) == config
        cells.append(score(slot, arm, cases[key], truths[key]))
    assert set(catalogs["A"]) == {OBSERVE, "get_scene_info", "get_object_info"}
    assert {k: v for k, v in catalogs["B"].items() if k != SHORT} == catalogs["A"] and SHORT in catalogs["B"]
    for recorded in root.glob("s*/scene_link_*/ALIAS_DEFINITION.json"):
        definition = read(recorded)["descriptor"]
        assert {k: definition[k] for k in catalogs["B"][SHORT]} == catalogs["B"][SHORT]
        assert definition["annotations"]["readOnlyHint"] is True
    paired = []
    for key in cases:
        a, b = sorted([r for r in cells if r["case"] == key], key=lambda r: r["arm"])
        paired.append(dict(case=key, evidence_saved_s=(a["evidence_ns"]-b["evidence_ns"])/1e9,
                           visible_saved_s=(a["visible_ns"]-b["visible_ns"])/1e9,
                           final_saved_s=(a["final_ns"]-b["final_ns"])/1e9,
                           final_gain=1-b["final_ns"]/a["final_ns"]))
    named = [p for p in paired if not p["case"].startswith("C")]
    families = {}
    for f in ("X", "Y"):
        group = [p for p in named if p["case"].startswith(f)]
        families[f] = dict(earlier_evidence=sum(p["evidence_saved_s"] > 0 for p in group),
                           earlier_final=sum(p["final_saved_s"] > 0 for p in group),
                           median_paired_gain=median(p["final_gain"] for p in group))
    totals, firsts = {}, {}
    for arm in ("A", "B"):
        group = [r for r in cells if r["arm"] == arm]
        totals[arm] = {k: sum(c[k] for c in group)
                       for k in ("calls", "rejected", "returned_text_bytes", "relay_ns", "final_ns", "lifecycle_ns")}
        totals[arm]["usage"] = dict(sum((Counter(c["usage"]) for c in group), Counter()))
        primary = [r for r in group if not r["case"].startswith("C")]
        firsts[arm] = sum(c["first_enough"] for c in primary)
    accepted = firsts["B"] >= 7 and all(f["earlier_evidence"] >= 3 and f["earlier_final"] >= 3
                  and f["median_paired_gain"] >= .10 for f in families.values())
    # Compare author aggregates only after rebuilding all times and decisions.
    author = {p["case_id"]: p for p in read(RAW / "evaluation/VERDICT.json")["pairs"]}
    timing_diff = []
    for c in cells:
        t = author[c["case"]]["arms"][c["arm"]]["timing"]
        for k, ref in (("first_ns", "first_scene_ns"), ("evidence_ns", "first_evidence_ns"),
                       ("visible_ns", "visible_answer_ns"), ("final_ns", "final_answer_ns")):
            if c[k] != t[ref]:
                timing_diff.append([c["slot"], k, c[k], t[ref]])
    result = dict(sources=sources, pinned_commit=COMMIT, first_sufficient=firsts, families=families, totals=totals,
                  separate_preflight=preflight_cost(),
                  named_earlier_visible=sum(p["visible_saved_s"] > 0 for p in named),
                  median_named_visible_saved_s=median(p["visible_saved_s"] for p in named), pairs=paired,
                  cells=cells, independent_timing_differences=timing_diff, reaches_integration_review=accepted)
    (HERE / "RESULTS.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf8", newline="\n")
    print(json.dumps({k: result[k] for k in ("first_sufficient", "families", "named_earlier_visible",
            "median_named_visible_saved_s", "independent_timing_differences", "reaches_integration_review")}))


if __name__ == "__main__":
    main()
