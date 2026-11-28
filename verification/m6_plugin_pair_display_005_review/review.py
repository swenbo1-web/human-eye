"""Recompute the four unit-display comparisons from native meshes, MCP frames and app events."""
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
from struct import pack
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_first_answer_001_review"))
from geometry import certify_assembly, triangle_oracle
from recompute import digest, events, lines, read

IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-PAIR-DISPLAY-005"
FORMAL = ROOT / "runtime/formal_001"
COMMIT = "ee8faa2622a8cb5c0458164cb0ff0eb54758d37d"
PARENT = "da5f3d0de7ef66d8358a8d045f2cb0b327370ab8"
MANIFEST = "5771e007ac635e034f01d345caa03d2631f62d1f442e25f8ee28b0024acce300"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
OBSERVE = "human_eye_scene_observe"
NUMBER = re.compile(r"(?<![.0-9A-Za-z_])(\d+(?:\.\d+)?)\s*(毫米|米)")


def git(*args):
    return subprocess.check_output(["git", "-C", str(IMPL), *args])


def integrity():
    assert git("rev-parse", COMMIT + "^").decode().strip() == PARENT
    names = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in names:
        assert name.startswith("verification/m6_plugin_pair_display_005/")
        assert git("show", COMMIT + ":" + name) == (IMPL / name).read_bytes()
    manifest = ROOT / "RAW_INVENTORY.json"
    assert digest(manifest) == MANIFEST
    files = read(manifest)["files"]
    expected = {item["relative_path"] for item in files}
    assert len(expected) == len(files)
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()}
    assert actual == expected | {manifest.name}
    for item in files:
        p = ROOT / item["relative_path"]
        assert p.stat().st_size == item["bytes"] and digest(p) == item["sha256"]
    return dict(commit=COMMIT, git_files=len(names), raw_files=len(files),
                raw_bytes=sum(f["bytes"] for f in files), manifest=MANIFEST)


def same_geometry(left, right):
    def static(source):
        return {name: {k: v for k, v in row.items() if k != "instance"} for name, row in source.items()}
    assert static(left) == static(right)


def true_pair(fixture, record, oracle):
    """Check the entire two-object triangle cross-product against a rational squared minimum."""
    target, other = fixture["objects"]
    meshes = {}
    if fixture["case_id"] == "G508_pair":
        path = RUNS / "M6-R3-PAIR-PARALLEL-001/serial/exports/G508_NEAREST_TASKS.json"
        assert digest(path) == "8af298a58b9f84527852fc2536289507757f53484c9bdce54989c8d109d76b04"
        task, = [t for t in read(path)["tasks"] if (t["left"]["name"], t["right"]["name"]) == (target, other)]
        for obj in [task["left"], task["right"]]:
            name = obj["name"]
            vertices = obj["vertices"]
            faces = obj["faces"]
            geometry = fixture["geometry"][name]
            vh = sha256(b"".join(pack("<ddd", *p) for p in vertices)).hexdigest()
            assert vh == obj["vertices_f64_sha256"]
            # Target's QA world-transform arithmetic differs from the archived product arithmetic.
            assert (vh != geometry["world_sha256"]) == (name == target)
            assert sha256(b"".join(pack("<iii", *f) for f in faces)).hexdigest() == geometry["triangles_sha256"]
            points = [tuple(map(Fraction, p)) for p in vertices]
            meshes[name] = [tuple(points[i] for i in face) for face in faces]
    else:
        ref = record["proof"]["native_reopen"]
        assert digest(ref["path"]) == ref["sha256"]
        snapshot = read(ref["path"])["objects"]
        for name in (target, other):
            row = snapshot[name]
            geometry = fixture["geometry"][name]
            vertices = row["vertices_world"]
            faces = row["triangles"]
            assert sha256(b"".join(pack("<ddd", *p) for p in vertices)).hexdigest() == geometry["world_sha256"]
            assert sha256(b"".join(pack("<iii", *f) for f in faces)).hexdigest() == geometry["triangles_sha256"]
            points = [tuple(map(Fraction, p)) for p in vertices]
            meshes[name] = [tuple(points[i] for i in f) for f in faces]
    squared = Fraction(record["exact_squared_m"])
    winners, checks = certify_assembly(meshes, target, squared, oracle)
    assert winners == [other]
    count = len(meshes[target]) * len(meshes[other])
    assert checks["exact_tests"] + checks["strict_bounds"] == count
    with localcontext() as ctx:
        ctx.prec = 100
        metres = (Decimal(squared.numerator) / Decimal(squared.denominator)).sqrt()
        unit = fixture["requested_unit"]
        displayed = metres * (1000 if unit == "mm" else 1)
        text = format(displayed, "." + str(fixture["requested_precision"]) + "f")
    assert text == record["display_value"]
    return dict(metres=float(metres), squared=str(squared), unit=unit, text=text,
                triangle_pairs=count, **checks)


def business_wire(slot):
    observations = []
    for clocks in sorted((slot / "relay").glob("*/CLOCKS.jsonl")):
        packets = {}
        for direction in ("client_tx", "service_tx", "service_rx", "client_rx"):
            buf = (clocks.parent / (direction.upper() + ".bin")).read_bytes()
            offset = 0
            table = {}
            for row in (r for r in lines(clocks) if r["direction"] == direction):
                assert row["offset"] == offset
                end = offset + row["nbytes"]
                table[row["id"]] = (buf[offset:end], row["at_ns"])
                offset = end
            assert offset == len(buf)
            packets[direction] = table
        for i, (raw, sent) in packets["client_tx"].items():
            assert packets["service_tx"][i][0] == raw
            req = json.loads(raw)
            if req["method"] == "tools/call":
                source, t1 = packets["service_rx"][i]
                shown, t2 = packets["client_rx"][i]
                assert sent <= t1 <= t2
                observations.append((req["params"], raw, source, shown))
    entry, = observations
    native = slot / "native"
    stdout = (native / "GUI.stdout.txt").read_text("utf8").splitlines()
    commands = Counter(line.removeprefix("Queued command: ") for line in stdout if line.startswith("Queued command: "))
    assert sum(commands.values()) == sum(line.startswith("Connected to client:") for line in stdout)
    for tx in (native / "qa_wire").glob("*.TX.bin"):
        command = read(tx)["type"]
        assert commands[command] > 0 and read(tx.with_name(tx.name.replace(".TX.", ".RX.")))["status"] == "success"
        commands[command] -= 1
    assert +commands == Counter(execute_code=1)
    return entry


def one_slot(slot, rule, fixture, truth, catalog):
    rec = read(slot / "RESULT.json")
    arm = rule["arm"]
    assert rec["arm"] == arm and rec["science_invocations"] == 1
    assert read(slot / "VISIBLE_CATALOG.json") == catalog
    assert digest(slot / "native/input.blend") == fixture["asset"]["sha256"]
    before = read(slot / "BEFORE.json")
    assert before["geometry"] == read(slot / "AFTER.json")["geometry"]
    same_geometry(before["geometry"], fixture["geometry"])

    params, req_bytes, original, shown = business_wire(slot)
    assert params["name"] == OBSERVE
    query = params["arguments"]["query"]
    names = fixture["objects"]
    assert query == dict(objects=[{"name": n} for n in names], mode="task", requested_facts=["surface_proximity"])
    prod = json.loads(original)["result"]
    out = json.loads(shown)["result"]
    assert not prod["isError"] and not out["isError"] and len(prod["content"]) == len(out["content"]) == 1
    body = json.loads(prod["content"][0]["text"])
    published = json.loads(out["content"][0]["text"])
    factor = truth["metres"] * 1000
    if arm == "B":
        assert published["facts"]["surface_proximity"]["value"].pop("distance_mm") == factor
        token = (',\\"distance_mm\\":' + json.dumps(factor)).encode()
        assert shown.count(token) == 1 and shown.replace(token, b"", 1) == original
    else:
        assert shown == original
    assert body == published and body["binding"]["runtime_source_sha256"] == SOURCE
    assert body["unit"] == "m" and body["coordinate_frame"] == "world"
    assert [o["name"] for o in body["binding"]["objects"]] == names
    fact = body["facts"]["surface_proximity"]
    assert fact["status"] == "measured" and fact["value"]["distance_m"] == truth["metres"]
    audit = lines(slot / "AUDIT.jsonl")
    seen, = [x for x in audit if x["event"] == "observe"]
    assert seen["trace_id"] == body["trace_id"] and seen["identity_check"]["compatible"]
    work = seen["task_work"]
    assert work["surface_pair_count"] == 1 and not work["surface_pair_cache_hit"] and not work["result_cache_hit"]
    spans = [s for x in audit if x["event"] == "request_trace" and x["trace_id"] == body["trace_id"]
             for s in x["trace"]["spans"]]
    assert sum(s["name"] == "host.capture" for s in spans) == 1

    turn = read(slot / "turn_1/TURN.json")
    start = turn["posted_ns"]
    req, = [r for r in lines(slot / "app_protocol/TX.jsonl") if r.get("method") == "turn/start"]
    assert req["params"]["input"][0]["text"] == fixture["prompt"]
    assert req["params"]["model"] == "gpt-5.6-sol" and req["params"]["effort"] == "medium"
    messages = defaultdict(str)
    explicit = []
    notified = []
    answers = []
    usage = {}
    for at, ev in events(slot):
        method, data = ev.get("method"), ev.get("params", {})
        if data.get("turnId") != turn["turn_id"]:
            continue
        assert data.get("threadId") == req["params"]["threadId"]
        item = data.get("item", {})
        if method == "item/completed" and item["type"] == "mcpToolCall":
            assert item["tool"] == params["name"] and item["arguments"] == params["arguments"]
            assert item["status"] == "completed" and item["result"]["content"] == out["content"]
            notified.append(at)
        elif method == "thread/tokenUsage/updated":
            usage = data["tokenUsage"]["total"]
        elif method == "item/agentMessage/delta":
            message_id = data["itemId"]
            previous = messages[message_id]
            messages[message_id] += data["delta"]
            text = messages[message_id]
            match = NUMBER.search(text)
            if match and not NUMBER.search(previous):
                assert all(n in text for n in names)
                explicit.append((at, match.group(1), match.group(2)))
        elif method == "item/completed" and item["type"] == "agentMessage":
            assert messages[item["id"]] == item["text"]
            if item.get("phase") == "final_answer":
                answers.append((at, item["text"]))
    evidence_at, = notified
    (first_at, number, unit), = explicit
    (final_at, final_text), = answers
    assert final_text == (slot / "turn_1/FINAL.txt").read_text("utf8").strip()
    assert NUMBER.findall(final_text) == [(number, unit)]
    assert start <= evidence_at <= first_at <= final_at == turn["final_ns"]
    assert usage["totalTokens"] == usage["inputTokens"] + usage["outputTokens"]
    held = [p for p in rec["process_exits"] if p["in_job_before_close"]]
    earlier = [p for p in rec["process_exits"] if not p["in_job_before_close"]]
    assert len(held) == len(earlier) == 2 and all(p["signalled_after_close"] for p in held)
    assert rec["app_closed"]["exit_code"] == 0 and not rec["app_closed"]["pids"]
    assert rec["GUI_closed"]["process_reaped"] and not rec["GUI_closed"]["released_port"]["any_listener"]
    correct = number == truth["text"] and unit == {"mm": "毫米", "m": "米"}[truth["unit"]]
    return dict(arm=arm, unit=unit, first_and_final=number, correct=correct,
                evidence_ns=evidence_at - start, first_number_ns=first_at - start,
                first_correct_ns=first_at - start if correct else None, final_ns=final_at - start,
                wall_ns=rec["ended_ns"] - rec["began_ns"], thread_id=req["params"]["threadId"],
                request_bytes=len(req_bytes), original_bytes=len(original), model_bytes=len(shown),
                added_bytes=len(shown) - len(original), usage=usage, held_exit_codes=[p["exit_code"] for p in held],
                earlier_missing_codes=sum(p.get("exit_code") is None for p in earlier)), fact, params["arguments"]


def run():
    checked = integrity()
    oracle = triangle_oracle(IMPL)
    plan = read(ROOT / "TRIAL_PLAN.json")
    fixtures = {f["case_id"]: f for f in read(ROOT / "fixtures/FREEZE.json")["cases"]}
    truth = {r["case_id"]: true_pair(fixtures[r["case_id"]], r, oracle) for r in read(ROOT / "fixtures/TRUTH.json")["cases"]}
    catalog = read(RUNS / "M6-PLUGIN-NEAREST-ENTRY-002/consumer/qualification_001/VISIBLE_CATALOG.json")
    assert len(catalog) == 6
    slots, facts, requests = {}, defaultdict(list), defaultdict(list)
    for row in plan["slots"]:
        key = row["case_id"]
        result, fact, args = one_slot(FORMAL / row["slot"], row, fixtures[key], truth[key], catalog)
        slots[row["slot"]] = dict(case_id=key, **result)
        facts[key].append(fact)
        requests[key].append(args)
    assert len({s["thread_id"] for s in slots.values()}) == len(slots) == 8
    timings = defaultdict(list)
    pairs = {}
    for key, (v1, v2) in facts.items():
        assert v1 == v2
        a, b = sorted((s for s in slots.values() if s["case_id"] == key), key=lambda s: s["arm"])
        arg_a, arg_b = requests[key]
        assert {"response_detail": "full", **arg_a} == {"response_detail": "full", **arg_b}
        pairs[key] = {"A": a["first_and_final"], "B": b["first_and_final"], "both_correct": a["correct"] and b["correct"]}
        if pairs[key]["both_correct"]:
            for k in ("evidence_ns", "first_correct_ns", "final_ns"):
                timings[k].append(a[k] - b[k])
    good = {arm: sum(s["correct"] for s in slots.values() if s["arm"] == arm) for arm in ("A", "B")}
    assert good == {"A": 3, "B": 4}
    totals = Counter()
    for s in slots.values():
        totals.update(s["usage"])
    sealed = read(FORMAL / "SEALED_ANSWERS.json")
    return dict(files=checked, truth=truth, slots=slots, pairs=pairs, correct=good,
                comparable_pairs=len(timings["first_correct_ns"]),
                paired_median_earlier_ns={k: median(v) for k, v in timings.items()},
                extra_bytes=sum(s["added_bytes"] for s in slots.values()),
                wall_ns=sum(s["wall_ns"] for s in slots.values()),
                to_seal_ns=sealed["sealed_ns"] - read(FORMAL / "OPEN.json")["at_ns"], usage=totals)


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
