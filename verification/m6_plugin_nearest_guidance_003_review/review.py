"""Reconstruct the five paired outcomes from the frozen wire, text and mesh records."""
from fractions import Fraction
from pathlib import Path
from statistics import median
import json
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_first_answer_001_review"))
from geometry import certify_assembly, known_mm, triangle_oracle
from recompute import digest, events, lines, read, union

RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-NEAREST-GUIDANCE-003"
FORMAL = RAW / "runtime/formal_001"
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "528ba16648855b9b04aa6cce124eafd670dd6eed"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
INVENTORY = "3672c5f0d9bb88e1cf1936f8719e4a412541b20754a16a1182a9f6fbef5805c5"
OBS, SHORT = "human_eye_scene_observe", "human_eye_surface_nearest"
PREFIX = ("For the nearest surfaces to one named mesh across the scene, call "
          "human_eye_surface_nearest with target.name (target.id for a directory ID). ")


def integrity():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args])

    assert git("rev-parse", COMMIT+"^").decode().strip() == "3d2ce40e95fe179f08664ff08b25fdfc456ab18e"
    changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in changed:
        assert name.startswith("verification/m6_plugin_nearest_guidance_003/")
        assert git("show", COMMIT+":"+name) == (REPO / name).read_bytes()
    manifest = RAW / "RAW_INVENTORY.json"
    assert digest(manifest) == INVENTORY
    rows = read(manifest)["files"]
    paths = {x["relative_path"] for x in rows}
    assert len(rows) == len(paths) and paths | {manifest.name} == {p.relative_to(RAW).as_posix()
                                                                  for p in RAW.rglob("*") if p.is_file()}
    for row in rows:
        p = RAW / row["relative_path"]
        assert digest(p) == row["sha256"] and p.stat().st_size == row["bytes"]
    assert digest(RAW / "TRIAL_PLAN.json") == read(RAW / "FORMAL_RUN_GATE.json")["trial"]["sha256"]
    return dict(git_files=len(changed), raw_files=len(rows), bytes=sum(r["bytes"] for r in rows), manifest=INVENTORY)


def geometry(plan):
    oracle = triangle_oracle(REPO)
    truth_path = RAW / "private_score/TRUTH.json"
    assert digest(truth_path) == plan["truth_sha256"]
    answers = {x["case_id"]: x for x in read(truth_path)["cases"]}
    result = {}
    for q in plan["cases"]:
        for ref in (q["native"], q["asset"]):
            assert digest(ref["path"]) == ref["sha256"]
        native = read(q["native"]["path"])
        meshes = {}
        for name, obj in native["objects"].items():
            verts = [tuple(Fraction(c) for c in p) for p in obj["vertices_world"]]
            meshes[name] = [tuple(verts[i] for i in triangle) for triangle in obj["triangles"]]
        case, focal = q["case_id"], q["focal"]
        squared = Fraction(answers[case]["distance_squared_m"])
        per_pair = {}
        if q["kind"] == "pair" or case == "X3":
            for name in meshes.keys() - {focal}:
                per_pair[name] = min(oracle(a, b)[0] for a in meshes[focal] for b in meshes[name])
        if q["kind"] == "pair":
            winners = [q["pair_other"]]
            assert per_pair[q["pair_other"]] == squared
        else:
            winners, _ = certify_assembly(meshes, focal, squared, oracle)
            assert winners == sorted(answers[case]["nearest_all"])
        metres, mm = known_mm(squared)
        result[case] = dict(winners=winners, m=metres, mm=mm, focal=focal, candidates=len(meshes)-1,
                            actual_pair_m={k: known_mm(v)[0] for k, v in sorted(per_pair.items())})
    return result


def transport(slot, arm):
    calls = []
    expected_catalog = read(RUNS / "M6-PLUGIN-NEAREST-ENTRY-002/consumer/live_001/VISIBLE_CATALOG.json")
    if arm == "B":
        expected_catalog[OBS]["description"] = PREFIX + expected_catalog[OBS]["description"]
    assert read(slot / "VISIBLE_CATALOG.json") == expected_catalog
    for clock in sorted((slot / "relay").glob("*/CLOCKS.jsonl")):
        by_dir = {}
        for direction in ["client_tx", "service_tx", "service_rx", "client_rx"]:
            records = [e for e in lines(clock) if e["direction"] == direction]
            blob = (clock.parent / (direction.upper() + ".bin")).read_bytes()
            cursor = 0
            packets = {}
            for mark in records:
                assert cursor == mark["offset"]
                end = cursor + mark["nbytes"]
                payload = blob[cursor:end]
                cursor = end
                packets[mark["sequence"]] = (json.loads(payload), mark["at_ns"], payload)
            assert cursor == len(blob)
            by_dir[direction] = list(packets.values())
        tx, service_tx, rx, client_rx = [by_dir[d] for d in by_dir]
        assert [p[2] for p in tx] == [p[2] for p in service_tx]
        requests = {p["id"]: (p,t) for p,t,_ in tx if "id" in p}
        for (v, at, raw), (delivered, end, client) in zip(rx, client_rx, strict=True):
            assert v["id"] == delivered["id"] and at <= end
            req, began = requests[v["id"]]
            if arm == "B" and req["method"] == "tools/list":
                assert client.count(PREFIX.encode()) == 1 and client.replace(PREFIX.encode(), b"", 1) == raw
            else:
                assert client == raw
            if req["method"] == "tools/list":
                assert {a["name"]: a for a in delivered["result"]["tools"]} == expected_catalog
            if req["method"] == "tools/call":
                calls.append(dict(tool=req["params"]["name"], args=req["params"]["arguments"],
                                  content=v["result"]["content"], error=v["result"].get("isError", False),
                                  start=began, relayed=end))
    return sorted(calls, key=lambda c: c["start"])


def first_proof(calls, t, kind):
    seen = {}
    for n, call in enumerate(calls):
        b = json.loads(call["content"][0]["text"])
        if call["error"]:
            continue
        assert b["binding"]["runtime_source_sha256"] == SOURCE and b["execution_authority"] is False
        if b["result_kind"] == "surface_nearest":
            c = b["coverage"]
            assert kind == "named" and b["focal"]["name"] == t["focal"] and b["status"] == "complete"
            assert b["distance_m"] == t["m"] and sorted(x["name"] for x in b["nearest_objects"]) == t["winners"]
            assert c["targets_excluding_focal"] == c["distance_valid"] + c["strictly_excluded"] == t["candidates"]
            assert c["unresolved"] == 0 and b["unit"] == "m"
            return n
        if b["result_kind"] == "scene_directory":
            assert len(b["objects"]) == t["candidates"]+1
            continue
        assert b["result_kind"] == "task_query" and b["unit"] == "m" and b["coordinate_frame"] == "world"
        pair = {o["name"] for o in b["binding"]["objects"]}
        assert t["focal"] in pair and len(pair) == 2
        other, = pair - {t["focal"]}
        fact = b["facts"]["surface_proximity"]
        distance = fact["value"]["distance_m"]
        assert fact["status"] == "measured" and distance == t["actual_pair_m"][other]
        if kind == "pair":
            assert [other] == t["winners"] and distance == t["m"]
            return n
        seen[other] = distance
        if len(seen) == t["candidates"]:
            assert sorted(k for k,v in seen.items() if v == min(seen.values())) == t["winners"]
            return n
    raise ValueError("No verified answer for this scene")


def one_slot(ref, q, truth):
    folder = FORMAL / ref["slot"]
    result, turn = read(folder / "RESULT.json"), read(folder / "turn_1/TURN.json")
    post = turn["posted_ns"]
    sent, = [p for p in lines(folder / "app_protocol/TX.jsonl") if p.get("method") == "turn/start"]
    assert sent["id"] == turn["request_id"] and sent["params"]["threadId"] == result["thread_id"]
    assert sent["params"]["input"][0]["text"] == q["prompt"] and sent["params"]["model"] == "gpt-5.6-sol"
    native = read(q["native"]["path"])["geometry"]
    before = read(folder / "BEFORE.json")["geometry"]
    assert before == read(folder / "AFTER.json")["geometry"] and set(before) == set(native)
    assert all(all(before[n][k] == v for k,v in row.items()) for n,row in native.items())
    calls = transport(folder, ref["arm"])
    audit = {e["trace_id"]: e for e in lines(folder / "AUDIT.jsonl") if e.get("event") == "request_trace"}
    streams, full, samples, starts = {}, {}, [], {}
    for at, e in events(folder):
        p = e.get("params", {})
        if p.get("threadId") != result["thread_id"] or p.get("turnId") != turn["turn_id"]:
            continue
        item, m = p.get("item", {}), e.get("method")
        if item.get("type") == "mcpToolCall":
            if m == "item/started":
                starts[item["id"]] = at
            if m == "item/completed":
                match, = [c for c in calls if (c["tool"], c["args"], c["content"]) ==
                          (item["tool"], item["arguments"], item["result"]["content"])]
                assert match["error"] == (item["status"] == "failed") and "delivered" not in match
                assert match["relayed"] <= at and starts[item["id"]] <= at
                match["delivered"] = at
                b = json.loads(match["content"][0]["text"])
                if not match["error"]:
                    assert audit[b["trace_id"]]["identity_check"]["actual"]["source_sha256"] == SOURCE
        elif m == "item/agentMessage/delta":
            mid = p["itemId"]
            streams[mid] = streams.get(mid, "") + p["delta"]
            samples.append((at, mid, streams[mid]))
        elif m == "item/completed" and item.get("type") == "agentMessage":
            full[item["id"]] = (at, item)
        elif m == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert len(starts) == len(calls) and all(c["delivered"] for c in calls)
    assert all(full[i][1]["text"] == s for i,s in streams.items())
    idx = first_proof(calls, truth, q["kind"])
    evidence = calls[idx]["delivered"]
    final_at, item = full[turn["final"]["item_id"]]
    assert item["phase"] == "final_answer" and final_at == turn["final_ns"]
    assert item["text"] == (folder / "turn_1/FINAL.txt").read_text("utf8")
    required = set(truth["winners"]) | ({truth["focal"]} if q["kind"] == "pair" else set())
    pattern = r"(?<![\d.])" + re.escape(truth["mm"]) + r"\s*(?:mm|毫米)"

    def correct(text):
        names = set(re.findall(r"\b[A-Za-z]+_\d+\b", text, re.ASCII))
        return required <= names <= set(truth["winners"]+[truth["focal"]]) and re.search(pattern, text) is not None

    visible = next((at for at, mid, s in samples if at >= evidence and correct(s)
                    and full[mid][1].get("phase") in ("final_answer", "commentary", None)), None)
    assert correct(item["text"]) == (visible is not None)
    assert result["app_closed"]["exit_code"] == 0 and not result["app_closed"]["pids"]
    assert result["GUI_closed"]["process_reaped"] and result["GUI_closed"]["released_port"]
    exits = result["process_exits"]
    reached = [e["exit_code"] for e in exits if e.get("signalled_after_close")]
    assert all(e.get("signalled_after_close") for e in exits if e["in_job_before_close"])
    return dict(slot=ref["slot"], arm=ref["arm"], case=ref["case_id"], thread_id=result["thread_id"],
                calls=len(calls), rejected=sum(c["error"] for c in calls), short=sum(c["tool"]==SHORT for c in calls),
                first_sufficient=idx==0, proof_call=idx+1, first_tool=calls[0]["tool"],
                first_ns=calls[0]["start"]-post, evidence_ns=evidence-post,
                visible_ns=None if visible is None else visible-post, final_ns=final_at-post,
                full_slot_ns=result["ended_ns"]-result["began_ns"], tool_ns=union([(c["start"],c["delivered"]) for c in calls]),
                relay_ns=union([(c["start"],c["relayed"]) for c in calls]), usage=usage, correct=correct(item["text"]),
                exit_codes=reached, unobserved_codes=sum(e.get("exit_code") is None for e in exits))


def history():
    inputs = []
    for batch in ["M6-R3-NEAREST-ANSWER-002-R2", "M6-PLUGIN-FIRST-ANSWER-001"]:
        for slot in sorted((RUNS/batch/"runtime/formal_001").glob("s*")):
            business = []
            for p in sorted(slot.glob("scene_link_*/rpc_*/RELAY_TX.bin")):
                req = read(p)
                if req["method"] == "tools/call":
                    business.append((req["params"], read(p.with_name("RELAY_RX.bin"))["result"]))
            inputs.extend((batch,slot.name,i,p,r.get("isError", False)) for i,(p,r) in enumerate(business,1))
    for batch, slot in [("M6-PLUGIN-NEAREST-ENTRY-002","consumer/live_001"),
                        ("M6-PLUGIN-NEAREST-GUIDANCE-003","runtime/formal_001/s06")]:
        calls = [e["params"]["item"] for _,e in events(RUNS/batch/slot)
                 if e.get("method")=="item/completed" and e["params"]["item"]["type"]=="mcpToolCall"]
        inputs.extend((batch,slot,i,dict(name=c["tool"],arguments=c["arguments"]),c["status"] == "failed")
                      for i,c in enumerate(calls,1))
    errors, explicit_names = [], []
    for batch,slot,i,p,rejected in inputs:
        q = p["arguments"].get("query", {})
        if p["name"] != OBS or "focal_id" not in q:
            continue
        assert rejected
        ident, explicit = q["focal_id"], q.get("objects", [])
        if isinstance(ident,str) and explicit == [{"name":ident}]:
            shape = "same_explicit_name"
            explicit_names.append(p["arguments"])
        elif explicit:
            shape = "id_and_separate_name"
        elif isinstance(ident, dict):
            shape = "nested_object"
        elif re.fullmatch(r"blender:[0-9a-f]{64}", ident):
            shape = "nested_id_only"
        else:
            shape = "nested_plain_name_only"
        errors.append(dict(batch=batch, slot=slot, business_call=i, shape=shape))
    return errors, explicit_names


def check_existing_validator(arguments):
    pins = read(RUNS / "M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json")
    source = next(row["sha256"] for row in pins["source_manifest"]
                  if row["path"] == "human_eye_plugin/live_spatial_mcp.py")
    code = """
import json, sys
from hashlib import sha256
from pathlib import Path
site = Path(sys.argv[1])
sys.path.insert(0, str(site))
from human_eye_plugin import live_spatial_mcp as m
path = Path(m.__file__)
assert path.resolve() == (site/'human_eye_plugin/live_spatial_mcp.py').resolve()
assert sha256(path.read_bytes()).hexdigest() == sys.argv[2]
checked = []
for original in json.load(sys.stdin):
    q = original['query']
    assert q['objects'] == [{'name':q['focal_id']}] and 'focal_id' not in original
    try:
        m._validate_arguments('human_eye_scene_observe', original)
    except ValueError as exc:
        error = str(exc)
    else:
        raise AssertionError('Original unexpectedly accepted')
    canonical = dict(original, query={k:v for k,v in q.items() if k != 'focal_id'})
    m._validate_arguments('human_eye_scene_observe', canonical)
    checked.append({'name':q['focal_id'], 'original_error':error, 'canonical_arguments_valid':True})
print(json.dumps(checked))
"""
    output = subprocess.check_output([pins["dependency_python"],"-I","-B","-c",code,pins["site"],source],
                                     input=json.dumps(arguments).encode())
    return json.loads(output)


if __name__ == "__main__":
    files = integrity()
    plan = read(RAW/"TRIAL_PLAN.json")
    truths = geometry(plan)
    cases = {q["case_id"]: q for q in plan["cases"]}
    rows = [one_slot(ref,cases[ref["case_id"]],truths[ref["case_id"]]) for ref in plan["slots"]]
    assert len(rows) == len({r["thread_id"] for r in rows}) == 10
    pairs = []
    for key, order in plan["sequence"]:
        a,b = sorted((r for r in rows if r["case"]==key),key=lambda r:r["arm"])
        pairs.append(dict(case=key, order=order, evidence_gain_ns=a["evidence_ns"]-b["evidence_ns"],
                          visible_gain_ns=(a["visible_ns"]-b["visible_ns"] if a["correct"] and b["correct"] else None)))
    counts = {arm:sum(r["first_sufficient"] for r in rows if r["case"]!="X1_pair" and r["arm"]==arm) for arm in "AB"}
    assert all(r["correct"] for r in rows if r["case"]!="X1_pair")
    gains = [p["visible_gain_ns"] for p in pairs[:-1]]
    group = dict(named_first=counts, evidence_gain_median_ns=median(p["evidence_gain_ns"] for p in pairs[:-1]),
                 visible_gain_median_ns=median(gains), correct=sum(r["correct"] for r in rows))
    old = read(RAW/"audit/VERDICT.json")
    assert counts == old["named_first_sufficient"] and old["recommendation"]=="retain_original_description"
    assert counts["B"]-counts["A"] < 2 and median(gains) <= 0
    clock_fields = [("first_ns", "T1_ns"), ("evidence_ns", "T2_ns"), ("visible_ns", "T3_ns"), ("final_ns", "T4_ns")]
    timing_differences = []
    for r in rows:
        for local, original in clock_fields:
            reference = old["scores"][r["slot"]][original]
            if reference != r[local]:
                timing_differences.append(dict(slot=r["slot"], field=local, independent_ns=r[local], author_ns=reference))
    group["clock_differences"] = timing_differences
    measures = {k:sum(r["usage"][k] for r in rows) for k in rows[0]["usage"]}
    errors, explicit = history()
    print(json.dumps(dict(integrity=files, geometry=truths, slots=rows, pairs=pairs, result=group, tokens=measures,
                          previous_errors=errors, existing_validator=check_existing_validator(explicit)),
                     ensure_ascii=False,indent=2))
