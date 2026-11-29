"""Reconcile all 009 submissions, actual launcher settings, resource closure and visible costs."""
from __future__ import annotations

from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
RUNTIME = ROOT / "runtime"
FORMAL = RUNTIME / "formal_001"
REFERENCE = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer"
TOKENS = ("totalTokens", "inputTokens", "cachedInputTokens", "cacheWriteInputTokens",
          "outputTokens", "reasoningOutputTokens")


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(path.read_bytes())


def checked(ref):
    path = Path(ref["path"])
    assert pin(path) == ref, path
    return path


def packets(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()] if path.is_file() else []


def launch(folder, target_launcher):
    command = read(folder / "app_protocol/COMMAND.json")
    assert command[1] == "--cd" and Path(command[2]).resolve() == (folder / "work").resolve()
    assert command[-3:] == ["app-server", "--listen", "stdio://"]
    assert all(item == "-c" for item in command[3:-3:2])
    settings = dict(arg.split("=", 1) for arg in command[4:-3:2])
    assert len(settings) == len(command[4:-3:2])
    for path, replacement in [(folder / "work", "SLOT/work"), (folder / "LIVE_SERVICE.json", "SLOT/config"),
                              (target_launcher, "INSTALLED_RELEASE/target_runtime_entry.py")]:
        escaped = str(path).replace("\\", "\\\\")
        assert settings["mcp_servers.current_scene"].count(escaped) == 1
        settings["mcp_servers.current_scene"] = settings["mcp_servers.current_scene"].replace(escaped, replacement)
    return command[0], settings


def verify_group(row, spec, case, expected, installs, catalog):
    assert all(row[key] == spec[key] for key in ("slot", "group", "position", "case_id", "arm", "model"))
    entry = {**spec, "status": row["status"], "receipt": row["receipt"], "submissions": 0,
             "all_attempts_ns": 0, "usage": None}
    for attempt in row["attempts"]:
        doc = read(checked(attempt))
        native = Path(attempt["path"]).parent
        tx = packets(native / "app_protocol/TX.jsonl")
        n = sum(packet.get("method") == "turn/start" for packet in tx)
        assert n == doc["science_invocations"] <= 1
        entry["submissions"] += n
        entry["all_attempts_ns"] += doc["wall_ns"]
    assert entry["submissions"] == row.get("science_invocations", 0) <= 1
    if not entry["submissions"]:
        return entry
    path = checked(row["receipt"])
    receipt = read(path)
    folder = path.parent
    app_tx = packets(folder / "app_protocol/TX.jsonl")
    app_rx = packets(folder / "app_protocol/RX.jsonl")
    submitted, = [packet["params"] for packet in app_tx if packet.get("method") == "turn/start"]
    assert submitted["input"] == [{"type":"text", "text":case["prompt"], "text_elements":[]}]
    assert submitted["model"] == receipt["thread_model"] == spec["model"] == "gpt-5.6-sol"
    assert submitted["threadId"] == receipt["thread_id"]
    assert submitted["effort"] == receipt["model_reasoning_effort"] == "medium"
    assert launch(folder, installs[row["arm"]]) == expected
    assert read(checked(receipt["catalog"])) == catalog
    assert not list((folder / "work").iterdir())
    app_close = receipt["app_closed"]
    gui_close = receipt["GUI_closed"]
    assert app_close["exit_code"] == 0 and not app_close["pids"] and app_close["readers_joined"]
    assert gui_close["exit_code"] == 0 and gui_close["process_reaped"] and not gui_close["released_port"]["any_listener"]
    assert receipt["geometry_unchanged"] and not (folder / "STATE.json").exists()
    calls = read(checked(receipt["call_evidence"]))
    assert not calls["write_events"]
    turn = receipt["turns"][0]
    counts = [m["params"]["tokenUsage"]["total"] for m in app_rx
              if m.get("method") == "thread/tokenUsage/updated" and m["params"]["turnId"] == turn["turn_id"]]
    observed = counts[-1] if counts else None
    if observed:
        assert observed["totalTokens"] == observed["inputTokens"] + observed["outputTokens"]
    events = Counter(m["method"] for m in app_rx
                     if m.get("method","").startswith("model/") or "serviceTier" in m.get("method","")
                     or m.get("method") == "account/rateLimits/updated")
    return {**entry,"model_visible_tools":list(catalog), "usage":observed,"thread":receipt["thread_id"],
            "app_events":dict(events),"posted_ns":turn["posted_ns"],"full_wall_ns":receipt["wall_ns"],
            "ready_before_prompt_ns":receipt["ready_ns"] - receipt["began_ns"],
            "turn_terminal_ns":turn.get("turn_terminal_ns"),"closed_ns":receipt["ended_ns"],
            "model_attempts":calls["started_attempt_count"], "failures":receipt["failures"]}


def main():
    plan = read(RUNTIME / "PLAN.json")
    results = read(FORMAL / "RESULT.json")
    arms = {key: read(checked(value))["arm"] for key,value in results["arm_installation"].items()}
    installs = {key: Path(arm["command_prefix"][-1]) for key,arm in arms.items()}
    expected = launch(REFERENCE / "live_001", installs["A"])
    catalog = read(checked(plan["catalog"]))
    rows = [verify_group(r, p, plan["cases"][p["case_id"]], expected, installs, catalog)
            for r,p in zip(results["slots"], plan["slots"], strict=True)]
    assert sum(row["submissions"] for row in rows) == results["submitted"]
    threads = [row["thread"] for row in rows if "thread" in row]
    assert len(threads) == len(set(threads))
    assert pin(Path("D:/hefe/.codex/config.toml"))["sha256"] == "69d6bf131d3e894398b3c77cdd069a3efb3b77318b97d0dc1d6ecde83e6e7a1b"
    assert pin(Path("D:/hefe/.codex/hooks.json"))["sha256"] == "e342c1e22cd229e2f78c420550ba7d461f1bcc917e8c514d14e096bbe6d59b66"
    totals = [row["usage"] for row in rows if row["usage"]]
    costs = {name:sum(doc.get(name,0) for doc in totals) for name in TOKENS}
    answer = {"status":"pass","runtime":pin(FORMAL / "RESULT.json"),"rows":rows,"cost":costs,"usage_slots":len(totals),
              "formal_total_wall_ns":results["ended_ns"] - results["started_ns"],
              "paid_api_calls":0,"provider_money":"unknown from the client"}
    target = ROOT / "OPERATIONS.json"
    with target.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(answer, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
    print(pin(target))


if __name__ == "__main__":
    main()
