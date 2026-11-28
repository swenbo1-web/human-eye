"""Read the frozen files directly, without starting Blender, a model, or a plugin."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_first_answer_001_review"))
from geometry import certify_assembly, known_mm, triangle_oracle
from recompute import events, union

RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-NEAREST-ENTRY-002"
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "3d2ce40e95fe179f08664ff08b25fdfc456ab18e"
OLD = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
NEW = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
INVENTORY = "233ac7e95020ce981d2ded8c56dac8571351d3e4f1374176a2a4bd77b98dda05"
SHORT = "human_eye_surface_nearest"
OBS = "human_eye_scene_observe"


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def verify_files():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args])

    assert git("rev-parse", COMMIT + "^").decode().strip() == "977f46fbb9b4ca77bf921e54212f6b835f8e9d16"
    files = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in files:
        assert name.startswith("verification/m6_plugin_nearest_entry_002/")
        assert git("show", f"{COMMIT}:{name}") == (REPO / name).read_bytes()
    catalog = ROOT / "RAW_INVENTORY.json"
    assert digest(catalog) == INVENTORY
    inventory = read(catalog)
    refs = {row["relative_path"]: row for row in inventory["files"]}
    assert len(refs) == inventory["count"] == len(inventory["files"])
    assert {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()} == set(refs) | {catalog.name}
    for name, ref in refs.items():
        p = ROOT / name
        assert p.stat().st_size == ref["bytes"] and digest(p) == ref["sha256"]
    pins = read(ROOT / "candidate/PINS.json")
    old = read(pins["baseline"]["path"])
    source_lists = []
    for install, expected, wheel_hash in [
        (old, OLD, "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"),
        (pins, NEW, "6a1c971da66c968e160ac034707c2f4e564545c6867b60e9d23ef42d93107a3c"),
    ]:
        wheel = install["wheel"]["path"]
        assert install["source_sha256"] == expected and digest(wheel) == wheel_hash
        listing = {s["path"]: s["sha256"] for s in install["source_manifest"]}
        with ZipFile(wheel) as archive:
            for name, fingerprint in listing.items():
                assert sha256(archive.read(name)).hexdigest() == fingerprint == digest(Path(install["site"]) / name)
        source_lists.append(listing)
    first, second = source_lists
    assert first.keys() == second.keys() and len(second) == 145
    changed = [name for name in second if first[name] != second[name]]
    assert changed == ["human_eye_plugin/live_spatial_mcp.py"]
    return dict(commit=COMMIT, git_files=len(files), evidence_files=len(refs),
                evidence_bytes=sum(ref["bytes"] for ref in refs.values()), inventory=INVENTORY,
                installed_sources_per_version=len(second), changed=changed)


def body(result):
    return json.loads(result["content"][0]["text"])


def named(rows):
    return sorted(row["name"] for row in rows)


def semantics(reply):
    return {k: reply[k] for k in ["result_kind", "status", "focal", "distance_m", "best_known_distance_m",
                                    "unit", "coverage", "nearest_objects", "best_known_objects", "unresolved",
                                    "execution_authority"]}


def service(folder):
    log = read(folder / "RESULT.json")
    source = log["identity"]["handshake"]["source_sha256"]
    assert source == (NEW if folder.name.startswith("candidate") else OLD)
    parsed, calls = {}, 0
    for op in log["attempted"]:
        request, reply = (read(op[k]["path"]) for k in ["tx", "rx"])
        assert request["id"] == reply["id"] and reply == op["reply"]
        if op["label"] == "invalid_rpc":
            assert "error" in reply and "result" not in reply
        elif request["method"] == "tools/call":
            calls += 1
            parsed[op["label"]] = body(reply["result"])
        elif request["method"] == "tools/list":
            parsed["catalog"] = reply["result"]["tools"]
        elif request["method"] == "ping":
            assert reply["result"] == {}
    close = read(log["close"]["path"])
    assert close["clean"] and close["exit_code"] == 0 and close["reader_joined"]
    audit = [json.loads(b) for b in (folder / "AUDIT.jsonl").read_bytes().splitlines()]
    observed = {a["trace_id"]: a for a in audit if a["event"] == "observe"}
    for label, result in parsed.items():
        if isinstance(result, dict) and result.get("result_kind") == "surface_nearest":
            row = observed[result["trace_id"]]
            assert row["pid"] == log["identity"]["service_pid"]
            assert result["binding"]["runtime_source_sha256"] == source and not result["execution_authority"]
            if folder.name == "candidate":
                if label.startswith("alias"):
                    assert row["session_id"].startswith("mcp-")
                else:
                    assert row["session_id"] == "engineering-explicit-session"
    return parsed, observed, calls


def engineering():
    base = ROOT / "qualify/attempt_001"
    total, pids = 0, set()
    for case in ["X3", "C2"]:
        src = base / case
        arms = {}
        for folder in (src / "service").iterdir():
            parsed, obs, count = service(folder)
            arms[folder.name] = parsed
            pids.add(read(folder / "RESULT.json")["identity"]["service_pid"])
            total += count
            if folder.name == "candidate":
                candidate_events = obs
        a, b = arms["original"], arms["candidate"]
        assert b["catalog"][:-1] == a["catalog"] and len(a["catalog"]) == 5 and b["catalog"][-1]["name"] == SHORT
        for label in ["nearest_name", "nearest_id"]:
            assert semantics(a[label]) == semantics(b[label]) == semantics(b[label.replace("nearest", "alias")])
        for label in ["ordinary_missing_session", "ordinary_bad_selector", "ordinary_absent_target",
                      "arm_twist_invalid_read", "dedicated_only_not_exposed"]:
            assert a[label]["error"] == b[label]["error"] and not b[label]["executed"]
        for label in ["alias_bad_selector", "alias_missing_argument", "alias_illegal_session", "alias_absent_target"]:
            assert b[label]["error"] and not b[label]["executed"]
        before = read(src / "BEFORE.json")["geometry"]
        if case == "C2":
            incomplete = b["alias_name"]
            assert incomplete["distance_m"] is None and named(incomplete["best_known_objects"]) == ["Avo_392"]
            assert named(incomplete["unresolved"]) == ["Miku_686"] and before == read(src / "AFTER.json")["geometry"]
            continue
        dedicated = arms["candidate_dedicated"]["catalog"]
        assert dedicated == arms["original_dedicated"]["catalog"] and len(dedicated) == 2 and b["catalog"][-1] in dedicated
        initial, final = b["alias_repeated_before_edit"], b["alias_first_after_edit"]
        assert named(initial["nearest_objects"]) == ["Sima_173", "Tera_536"] and initial["distance_m"] == 0.0380859375
        assert named(final["nearest_objects"]) == ["Sima_173"] and final["distance_m"] == 0.0224609375
        assert semantics(final) == semantics(b["ordinary_after_edit"])
        assert candidate_events[initial["trace_id"]]["task_work"]["result_cache_hit"]
        work = candidate_events[final["trace_id"]]["task_work"]
        assert not work["result_cache_hit"] and work["kernel_calls"] == 1
        after = read(src / "AFTER_EDIT.json")["geometry"]
        assert before.keys() == after.keys() and [n for n in before if before[n] != after[n]] == ["Sima_173"]
        left, right = before["Sima_173"], after["Sima_173"]
        assert left["local_sha256"] == right["local_sha256"] and left["triangles_sha256"] == right["triangles_sha256"]
        assert [right["matrix"][i][j] - left["matrix"][i][j] for i in range(4) for j in range(4)] == [0]*11 + [1/64] + [0]*4
    retry = read(ROOT / "qualify/recovery_root_001/RESULT.json")
    assert retry["direct_calls_repeated"] == retry["native_edit_repeated"] == 0
    return dict(services=len(pids), business_requests=total, merge_failures=retry["original_failure_labels"],
                old_catalog=5, private_catalog=6, dedicated_catalog=2, tied_mm=38.0859375, edited_mm=22.4609375)


def consumer():
    slot = ROOT / "consumer/live_001"
    plan, report = read(ROOT / "CONSUMER_PLAN.json"), read(slot / "RESULT.json")
    assert digest(plan["native"]["path"]) == plan["native"]["sha256"]
    truth_path = ROOT / "private_score/TRUTH.json"
    assert digest(truth_path) == plan["truth_sha256"]
    truth = read(truth_path)
    value = Fraction(truth["distance_squared_m"])
    meshes = {}
    for name, mesh in read(plan["native"]["path"])["objects"].items():
        vertices = [tuple(Fraction(c) for c in v) for v in mesh["vertices_world"]]
        meshes[name] = [tuple(vertices[i] for i in tri) for tri in mesh["triangles"]]
    winner, checks = certify_assembly(meshes, plan["focal"], value, triangle_oracle(REPO))
    assert plan["focal"] == "Obj_024" and winner == ["Obj_001"] and known_mm(value)[1] == "3.000"
    catalog = read(slot / "VISIBLE_CATALOG.json")
    ordinary = read(ROOT / "qualify/attempt_001/X3/service/candidate/003_catalog/RX.bin")["result"]["tools"]
    assert {tool["name"]: tool for tool in ordinary} == catalog
    assert SHORT not in catalog[OBS]["description"] and '"target":{"name"' in catalog[SHORT]["description"]
    assert "focal_id" not in catalog[OBS]["inputSchema"]["properties"]["query"]["properties"]
    assert report["effective"]["tools"][SHORT] == "approve"
    history = events(slot)
    t0 = report["turns"][0]["posted_ns"]
    starts, ends, replies, args, clock = {}, {}, [], [], []
    for at, event in history:
        method, params = event.get("method"), event.get("params", {})
        item = params.get("item", {})
        if item.get("type") == "mcpToolCall":
            assert item["tool"] == OBS
            if method == "item/started":
                starts[item["id"]] = at
            if method == "item/completed":
                ends[item["id"]] = at
                replies.append(body(item["result"]))
                args.append(item["arguments"])
                clock.append((at-t0)/1e9)
        if method == "thread/tokenUsage/updated":
            usage = params["tokenUsage"]["total"]
        if method == "item/completed" and item.get("type") == "agentMessage" and item.get("phase") == "final_answer":
            final_at, final_text = at, item["text"]
    assert starts.keys() == ends.keys() and len(ends) == 4 and len(replies) == 4
    assert args[0]["query"]["focal_id"] == args[1]["focal_id"] == "Obj_024"
    assert args[0]["query"]["objects"] == args[3]["query"]["objects"] == [{"name": "Obj_024"}]
    assert "only mode" in replies[0]["error"] and "acquisition_object_coverage" in replies[1]["error"]
    assert replies[2]["result_kind"] == "scene_directory" and len(replies[2]["objects"]) == 24
    last = replies[3]
    assert last["binding"]["runtime_source_sha256"] == NEW and named(last["nearest_objects"]) == winner
    assert last["coverage"] == dict(targets_excluding_focal=23, distance_valid=8, strictly_excluded=15, unresolved=0)
    assert last["distance_m"] == known_mm(value)[0] and last["unit"] == "m" and not last["execution_authority"]
    assert final_at >= max(ends.values()) and final_text.strip() == (slot / "turn_1/FINAL.txt").read_text("utf8").strip()
    assert all(word in final_text for word in ["Obj_001", "3.000 mm", "没有其他并列"])
    records = [json.loads(line) for line in (slot / "AUDIT.jsonl").read_bytes().splitlines()]
    assert {"observe", "request_trace"} <= {e["event"] for e in records if e.get("trace_id") == last["trace_id"]}
    assert report["GUI_closed"]["process_reaped"] and report["GUI_closed"]["released_port"] and not report["app_closed"]["pids"]
    return dict(focal=plan["focal"], winner=winner, exact_squared_metres=str(value), geometry=checks, coverage=last["coverage"],
                tool_calls=4, short_calls=0, sufficient_first=0, receipt_seconds=clock, final_seconds=(final_at-t0)/1e9,
                mcp_interval_seconds=union([(starts[i], ends[i]) for i in starts])/1e9,
                full_slot_seconds=(report["ended_ns"]-report["began_ns"])/1e9, token_usage=usage)


def previous_errors():
    counts = {}
    for batch in ["M6-R3-NEAREST-ANSWER-002-R2", "M6-PLUGIN-FIRST-ANSWER-001"]:
        entries = []
        for path in sorted((RUNS / batch / "runtime/formal_001").glob("*/scene_link_*/rpc_*/RELAY_TX.bin")):
            req = read(path)
            if req.get("method") != "tools/call":
                continue
            query = req["params"]["arguments"].get("query", {})
            if req["params"]["name"] == OBS and "focal_id" in query:
                assert read(path.with_name("RELAY_RX.bin"))["result"]["isError"]
                entries.append({"slot": path.parents[2].name, "rpc": path.parent.name,
                                "also_supplied_selector": "objects" in query})
        counts[batch] = entries
    return counts


if __name__ == "__main__":
    result = dict(integrity=verify_files(), engineering=engineering(), consumer=consumer(),
                  historical_nested_field_errors=previous_errors())
    print(json.dumps(result, ensure_ascii=False, indent=2))
