"""Review frozen R1 evidence. The only fresh CLI command lists features for a disabled server."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess


RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-R3-NEAREST-ANSWER-002-R1"
PARENT = RUNS / "M6-R3-NEAREST-ANSWER-002"
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "0cb4c32bcaf6d841232c1d839ed04424b77b2976"
FOLDER = "verification/m6_r3_nearest_answer_002_r1/"
TOOLS = {"human_eye_scene_observe", "get_scene_info", "get_object_info"}
ERROR = "MCP tool call requires approval, but approval policy is never"


def load(p):
    return json.loads(Path(p).read_bytes())


def frames(p):
    return [json.loads(line) for line in p.read_bytes().splitlines() if line]


def check_bytes(p, ref):
    data = Path(p).read_bytes()
    assert len(data) == ref["bytes"] and sha256(data).hexdigest() == ref["sha256"], p


def files():
    git = ["git", "-C", str(REPO)]
    names = subprocess.check_output(git + ["diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT]).decode().splitlines()
    for name in names:
        assert name.startswith(FOLDER)
        assert subprocess.check_output(git + ["show", f"{COMMIT}:{name}"]) == (REPO / name).read_bytes()
    ref = load(REPO / FOLDER / "EVIDENCE.json")["R1"]
    manifest = ROOT / "RAW_INVENTORY.json"
    check_bytes(manifest, ref)
    members = load(manifest)["files"]
    assert {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()} == set(members) | {manifest.name}
    for name, entry in members.items():
        check_bytes(ROOT / name, entry)
    return dict(git_commit=COMMIT, git_files=len(names), raw_files=len(members),
                raw_bytes=sum(e["bytes"] for e in members.values()), manifest_sha256=ref["sha256"])


def fixture():
    freeze = load(ROOT / "fixture/FREEZE.json")
    for key in ("asset", "native_readback", "driver_truth", "public_spec"):
        check_bytes(freeze[key]["path"], freeze[key])
    native = load(freeze["native_readback"]["path"])
    truth = load(freeze["driver_truth"]["path"])
    prompt = load(freeze["public_spec"]["path"])["prompt"]
    assert native["scale"] == 1 and truth["focal"] in str(prompt)
    xy = None
    heights = {}
    for name, obj in native["objects"].items():
        v = [tuple(map(Fraction, p)) for p in obj["vertices_world"]]
        assert obj["visible"] and obj["triangles"] == [[0, 1, 2]] and len(v) == 3
        projected = [p[:2] for p in v]
        if xy is None:
            xy = projected
            a, b, c = xy
            assert (b[0]-a[0])*(c[1]-a[1]) != (c[0]-a[0])*(b[1]-a[1])
        assert xy == projected and len({p[2] for p in v}) == 1
        heights[name] = v[0][2]
    reference = heights.pop(truth["focal"])
    distances = {name: abs(z-reference) for name, z in heights.items()}
    best = min(distances.values())
    winners = [n for n, dist in distances.items() if dist == best]
    assert len(winners) == 1 and winners == truth["nearest_all"] and str(best) == truth["distance_fraction_m"]
    assert winners[0] not in str(prompt) and truth["rounded_mm"] not in str(prompt)
    return dict(triangles=len(heights)+1, possible_neighbors=len(distances), unique_nearest=True,
                answer_withheld_from_prompt=True)


def observed(slot):
    r = load(slot / "RESULT.json")
    turns = [load(p) for p in sorted(slot.glob("turn_*/TURN.json"))]
    assert turns
    usage = [x["params"]["tokenUsage"]["total"] for x in frames(slot / "app_protocol/RX.jsonl")
             if x.get("method") == "thread/tokenUsage/updated"
             and x["params"]["threadId"] == r["thread_id"] and x["params"]["turnId"] == turns[-1]["turn_id"]][-1]
    return dict(turns=len(turns), active_wait_ns=sum(t["final_ns"]-t["posted_ns"] for t in turns),
                slot_ns=r["ended_ns"]-r["began_ns"], usage=usage)


def approval():
    cell = ROOT / "runtime/preflight_001/p01"
    raw = frames(cell / "app_protocol/RX.jsonl")
    r = load(cell / "RESULT.json")
    turn = load(cell / "turn_1/TURN.json")
    config, = [x["result"]["config"] for x in raw if isinstance(x.get("result"), dict) and "config" in x["result"]]
    server = config["mcp_servers"]["current_scene"]
    assert set(server["enabled_tools"]) == TOOLS and not server.get("tools") and not server.get("default_tools_approval_mode")
    assert config["approval_policy"] == "never" and config["sandbox_mode"] == "read-only"
    assert config["features"]["code_mode_host"] is True and config["features"]["code_mode"] is False
    items = [x["params"]["item"] for x in raw if x.get("method") == "item/completed"
             and x["params"]["threadId"] == r["thread_id"] and x["params"]["turnId"] == turn["turn_id"]
             and x["params"]["item"].get("type") == "mcpToolCall"]
    calls = [i["tool"] for i in items]
    assert calls == ["human_eye_scene_observe", "human_eye_scene_observe", "get_scene_info"]
    assert all(i["server"] == "current_scene" and i["status"] == "failed" and i["durationMs"] == 0
               and i["result"] is None and i["error"]["message"] == ERROR for i in items)
    links = sorted(cell.glob("scene_link_*"))
    for link in links:
        methods = [load(f)["method"] for f in sorted(link.glob("rpc_*/RELAY_TX.bin"))]
        assert methods == ["initialize", "notifications/initialized", "tools/list"]
        entries = {t["name"]: t for t in load(link / "rpc_003/RELAY_RX.bin")["result"]["tools"]}
        assert set(entries) == TOOLS
        query = entries["human_eye_scene_observe"]["inputSchema"]["properties"]["query"]
        assert query["additionalProperties"] is False
        extra = sorted(set(items[0]["arguments"]["query"]) - query["properties"].keys())
        assert extra == ["focal_id"]
    assert ERROR in (cell / "turn_1/FINAL.txt").read_text(encoding="utf8")
    seal = load(ROOT / "runtime/preflight_001/SEALED_ANSWERS.json")
    assert len(links) == 2 and seal["unrun"] == ["p02"] and seal["qualification_pass"] is False
    assert seal["model_sessions_started"] == seal["model_turn_requests"] == 1
    gate = load(ROOT / "R1_GATE.json")
    assert gate["formal_sessions"] == 0 and r["geometry_unchanged"]
    assert r["app_closed"]["pids"] == [] and r["app_closed"]["exit_code"] == 0
    assert r["GUI_closed"]["process_reaped"] and r["GUI_closed"]["exit_code"] == 0 and r["GUI_closed"]["source_unchanged"]
    return dict(configured_tools=sorted(TOOLS), named_grants_present=False, attempted=calls,
                error=ERROR, relay_connections=len(links), relayed_tool_calls=0, formal_sessions=0,
                first_request_undeclared_query_keys=extra)


def cost():
    old = [observed(p) for p in sorted((PARENT / "consumer/attempt_001").glob("s[0-9][0-9]"))]
    new = observed(ROOT / "runtime/preflight_001/p01")
    records = old + [new]
    tokens = Counter()
    for item in records:
        tokens.update(item["usage"])
    sums = dict(sessions=len(records), turns=sum(x["turns"] for x in records),
                active_wait_ns=sum(x["active_wait_ns"] for x in records),
                slot_ns=sum(x["slot_ns"] for x in records), usage=dict(tokens), provider_fee=None)
    assert sums["sessions"] == 9 and sums["turns"] == 11
    reported = load(ROOT / "audit/FINAL_RECOMPUTE.json")["accumulated_totals"]
    assert sums["usage"] == reported["tokens_observed"]
    assert sums["active_wait_ns"] == reported["time_by_scope"]["active_reply_wait_ns"]["sum_ns_when_observed"]
    assert sums["slot_ns"] == reported["time_by_scope"]["complete_slot_controller_elapsed_ns"]["sum_ns_when_observed"]
    return dict(R1_preflight=new, cumulative=sums)


def schema_only():
    ref = load(ROOT / "SCOPE.json")["codex_executable"]
    check_bytes(ref["path"], ref)
    values = {}
    for value in ("schema_test_invalid", "approve"):
        server = 'mcp_servers.read_config_schema_only={command="disabled-schema-probe",enabled=false,tools={human_eye_scene_observe={approval_mode="' + value + '"}}}'
        p = subprocess.run([ref["path"], "-c", 'approval_policy="never"', "-c", 'sandbox_mode="read-only"',
                            "-c", server, "features", "list"], capture_output=True, timeout=20)
        if value == "schema_test_invalid":
            assert p.returncode != 0 and b"unknown variant" in p.stderr and b"approval_mode" in p.stderr
        else:
            assert p.returncode == 0
        values[value] = p.returncode
    return dict(executable_sha256=ref["sha256"], command="features list", server_enabled=False,
                exit_codes=values, model_turns=0, actual_permission_or_call_test=False)


if __name__ == "__main__":
    print(json.dumps(dict(integrity=files(), source=fixture(), gateway=approval(),
                          costs=cost(), local_config_format=schema_only()), indent=2))
