"""Read the 002 archives and the planning-side answer key. No product or model runs."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from struct import pack
import subprocess


ROOT = Path("D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002")
IMPLEM = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
PREFIX = "verification/m6_r3_nearest_answer_002/"
COMMIT = "cba35219c9184bab60956ced14efda231a53e0e6"
KEY = Path(__file__).resolve().parents[1] / "m6_r3_nearest_answer_002_plan/FROZEN_SCORE.json"
BASE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
CANDIDATE = "3cbff5e191efcd7ef58c9e154afd2780e64615f2e2637c25075b4d8dd8473be6"


def load(path):
    return json.loads(Path(path).read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def checked(ref):
    path = Path(ref["path"])
    assert path.stat().st_size == ref["bytes"] and sha256(path.read_bytes()).hexdigest() == ref["sha256"]
    return path


def inventory():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(IMPLEM), *args])
    names = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for name in names:
        assert name.startswith(PREFIX) and git("show", f"{COMMIT}:{name}") == (IMPLEM / name).read_bytes()
    manifest = json.loads(git("show", f"{COMMIT}:{PREFIX}EVIDENCE.json"))["local_private_raw_inventory"]
    files = load(checked(manifest))["files"]
    assert {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()} == set(files) | {"RAW_INVENTORY.json"}
    for name, ref in files.items():
        checked(dict(ref, path=ROOT / name))
    assert sha256(KEY.read_bytes()).hexdigest() == "38dba7909243e65ffc9b83ce670677e23f6795c66979db07c82018a42e648613"
    return {"commit": COMMIT, "git_files": len(names), "files": len(files),
            "bytes": sum(v["bytes"] for v in files.values()), "manifest_sha256": manifest["sha256"]}


def squared(key):
    n, d, exponent = key
    return Fraction(n, d) * Fraction(2) ** exponent


def reference(family, current):
    prior = ROOT.parent / "M6-R3-PAIR-PARALLEL-001"
    if family == "B02":
        archive = ROOT.parent / "M6-038-NEAREST-WINDOWS-SPAWN/archive"
        objects = load(checked(load(archive / "ASSEMBLY_FROZEN.json")["source_refs"]["actual_native_original"]))["objects"]
        meshes = [(x["object_id"], x["name"], x["evaluated"]["vertices_world_m"], x["evaluated"]["triangles"])
                  for x in objects]
        truth = {x["object_id"]: Fraction(x["distance_squared"])
                 for x in load(archive / "ASSEMBLY_TRUTH.json")["retained_pair_truth"]}
    else:
        tasks = load(prior / f"serial/exports/{family}_NEAREST_TASKS.json")["tasks"]
        meshes = [(t[k]["object_id"], t[k]["name"], t[k]["vertices"], t[k]["faces"])
                  for t in tasks for k in ("left", "right")]
        pairs = load(prior / f"certificate/{family}/attempt_001/FULL_REFERENCE.json")["rows"]
        truth = {p["right"]["object_id"]: squared(p["measured_result"]["_exact_distance_sq"]) for p in pairs}
        old = load(prior / f"serial/attempt_001/{family}/BEFORE.json")["geometry"]
        for name, record in current.items():
            for k in ("matrix", "world_sha256", "local_sha256", "triangles_sha256", "visible"):
                assert record[k] == old[name][k]
    points = {}
    for oid, name, vertices, faces in meshes:
        if oid in points:
            continue
        assert sha256(b"".join(pack("<iii", *f) for f in faces)).hexdigest() == current[name]["triangles_sha256"]
        if family == "B02":
            assert sha256(b"".join(pack("<ddd", *p) for p in vertices)).hexdigest() == current[name]["world_sha256"]
        points[oid] = [tuple(map(Fraction, vertices[i])) for i in sorted({i for f in faces for i in f})]
    return points, truth


def verify_proofs(row, event, points, truth):
    work = event["task_work"]
    proof = work["preproof"]
    binding = row["binding"]
    assert proof["source_binding"] == {k: binding[k] for k in ["scene_fingerprint", "directory_sha256"]}
    assert len(proof["certificates"]) + proof["catalog_strictly_excluded"] == row["coverage"]["strictly_excluded"]
    assert work["kernel_calls"] == row["coverage"]["distance_valid"]
    checked_ids = set()
    for item in proof["certificates"]:
        seed, oid, cert = item["incumbent_object_id"], item["excluded_object_id"], item["proof_receipt"]
        assert seed < oid and work["pairs"][seed]["surface_pair_count"] == 1
        assert oid not in work["pairs"] and oid not in checked_ids
        checked_ids.add(oid)
        assert squared(cert["upper_bound_sq_key"]) == truth[seed]
        if item["proof_kind"] == "pretree_root_aabb":
            axes = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
        else:
            assert item["proof_kind"] == "pretree_root_axis"
            axes = [cert["axis"]]
        lower = Fraction()
        for axis in axes:
            intervals = []
            for obj in (row["focal"]["id"], oid):
                values = [sum(c * a for c, a in zip(p, axis)) for p in points[obj]]
                intervals.append((min(values), max(values)))
            (a, b), (c, d) = intervals
            gap = max(0, c - b, a - d)
            lower += Fraction(gap ** 2, sum(x * x for x in axis))
        assert truth[seed] < lower <= truth[oid]
    return len(checked_ids)


def wire(path):
    packet = load(path)["result"]
    assert not packet["isError"]
    return json.loads(packet["content"][0]["text"])


def observe(path, body):
    event, = [e for e in lines(path / "client/AUDIT.jsonl")
              if e.get("event") == "observe" and e["trace_id"] == body["trace_id"]]
    return event


def ordinary():
    output = {}
    for family, answer in load(KEY)["cases"].items():
        base = ROOT / "live/main_001" / family
        before = load(base / "BEFORE.json")
        assert sha256(Path(before["asset"]).read_bytes()).hexdigest() == answer["asset_sha256"]
        assert before["geometry"] == load(base / "AFTER.json")["geometry"]
        points, truth = reference(family, before["geometry"])
        cold, warm, proofs = [], [], 0
        for group in sorted(base.glob("round_*")):
            pair = {"A": [], "B": []}
            baseline = None
            for arm in pair:
                path = group / arm
                cell = load(path / "CELL.json")
                assert cell["valid"] and cell["lifecycle"]["valid"] and cell["product_close"]["exit_code"] == 0
                for idx, row in enumerate(cell["rows"]):
                    assert row["label"] == ["cold", "warm"][idx]
                    body = wire(checked(row["rx"]))
                    assert body == row["result"] and body["status"] == "complete"
                    assert body["binding"]["runtime_source_sha256"] == {"A": BASE, "B": CANDIDATE}[arm]
                    assert [o["name"] for o in body["nearest_objects"]] == answer["nearest_all"]
                    assert body["distance_m"] == answer["reported_m"] and body["unit"] == "m"
                    semantic = [body[k] for k in ["distance_m", "nearest_objects", "best_known_evidence"]]
                    if baseline is None:
                        baseline = semantic
                    assert semantic == baseline
                    cov = body["coverage"]
                    assert cov["unresolved"] == 0 and cov["distance_valid"] + cov["strictly_excluded"] == answer["directory_other_objects"]
                    event = observe(path, body)
                    if idx == 0:
                        assert event["task_work"]["kernel_calls"] == cov["distance_valid"]
                        if arm == "B":
                            proofs += verify_proofs(body, event, points, truth)
                    else:
                        assert event["task_work"]["result_cache_hit"] and event["task_work"]["kernel_calls"] == 0
                    pair[arm].append((row["body_decoded_ns"] - row["timing"]["started_ns"]) / 1e6)
            cold.append([pair["A"][0], pair["B"][0]])
            warm.append([pair["A"][1], pair["B"][1]])
        def paired(values):
            return {"A_B_ms": values, "B_faster": sum(b < a for a, b in values),
                    "median_saved_ms": median(a - b for a, b in values),
                    "median_fraction_saved": median(1 - b / a for a, b in values)}
        output[family] = {"cold": paired(cold), "warm": paired(warm), "strict_certificates": proofs}
        if family == "G508":
            first = ROOT / "live/controls_001/actual_edit_and_named/B"
            body = wire(first / "client/004.RX.bin")
            output[family]["prior_to_edit_control_proofs"] = verify_proofs(body, observe(first, body), points, truth)
    return output


def controls():
    root = ROOT / "live/controls_001"
    result = {}
    for arm in ("A", "B"):
        path = root / "actual_edit_and_named" / arm
        rows = load(path / "CELL.json")["rows"]
        bodies = [wire(path / "client" / f"{n:03d}.RX.bin") for n in range(4, 8)]
        first, named, changed, changed_named = bodies
        expected = load(KEY)["cases"]["G508"]["follow_up"]["reported_m"]
        def distance(x):
            return x["facts"]["surface_proximity"]["value"]["distance_m"]
        assert distance(named) == expected and distance(changed_named) != expected
        assert first["binding"]["directory_sha256"] != changed["binding"]["directory_sha256"]
        assert first["distance_m"] != changed["distance_m"]
        analytic = root / "analytic" / arm
        tie, unresolved = [wire(analytic / "client" / f"{n:03d}.RX.bin") for n in (4, 5)]
        assert sorted(x["name"] for x in tie["nearest_objects"]) == ["ControlMinus", "ControlPlus"]
        assert unresolved["status"] == "partial" and unresolved["distance_m"] is None
        result[arm] = {"named_m": distance(named), "after_edit_named_m": distance(changed_named),
                       "named_ms": (rows[1]["body_decoded_ns"] - rows[1]["timing"]["started_ns"]) / 1e6}
    assert result["A"]["after_edit_named_m"] == result["B"]["after_edit_named_m"]
    return result


def consumers():
    root = ROOT / "consumer/attempt_001"
    slots, totals = [], Counter()
    for path in sorted(root.glob("s[0-9][0-9]")):
        commands = load(path / "app_protocol/COMMAND.json")
        assert "features.code_mode_host=false" in commands and "features.code_mode=false" in commands
        assert set(load(path / "VISIBLE_CATALOG.json")) == {"get_scene_info", "get_object_info", "human_eye_scene_observe"}
        cfgs = [r["result"]["config"] for r in lines(path / "app_protocol/RX.jsonl")
                if isinstance(r.get("result"), dict) and "config" in r["result"]]
        assert any(c.get("features", {}).get("code_mode_host") is False for c in cfgs)
        stderr = []
        for line in (path / "app_protocol/STDERR.bin").read_bytes().splitlines():
            try:
                stderr.append(json.loads(line))
            except ValueError:
                pass
        errors = sum(x.get("target") == "codex_core::tools::router"
                     and x.get("fields", {}).get("error") == "code-mode host is disabled" for x in stderr)
        requests = [load(f)["method"] for f in path.glob("scene_link_*/rpc_*/RELAY_TX.bin")]
        assert errors and "tools/list" in requests and "tools/call" not in requests
        assert int((path / "call_counter.txt").read_text()) == 0
        turns = [load(f) for f in sorted(path.glob("turn_*/TURN.json"))]
        assert len(turns) == (2 if path.name in {"s07", "s08"} else 1)
        for n, turn in enumerate(turns, 1):
            assert not turn["tools"] and turn["turn_terminal_ns"] >= turn["final_ns"] > turn["posted_ns"]
            assert (path / f"turn_{n}/FINAL.txt").read_text(encoding="utf8").strip()
        if len(turns) == 2:
            prompts = [load(path / f"turn_{n}/PROMPT.json") for n in (1, 2)]
            assert prompts[0]["threadId"] == prompts[1]["threadId"] and turns[0]["turn_terminal_ns"] < turns[1]["posted_ns"]
            assert "Near_008" not in str(prompts[0]["input"]) and "Near_008" in str(prompts[1]["input"])
        totals.update(turns[-1]["token_usage_notifications"][-1]["tokenUsage"]["total"])
        slots.append({"slot": path.name, "turns": len(turns), "disabled_errors": errors,
                      "actual_scene_calls": requests.count("tools/call"),
                      "seconds_to_finals_excluding_driver_gap": sum(t["final_ns"] - t["posted_ns"] for t in turns) / 1e9})
    assert len(slots) == 8
    pairs = list(zip(slots[::2], slots[1::2]))
    pairs_with_scene_calls = sum(all(slot["actual_scene_calls"] for slot in pair) for pair in pairs)
    assert pairs_with_scene_calls == 0
    frozen_scores = load(ROOT / "evaluator/BLIND_SCORES.json")["scores"]
    assert len(frozen_scores) == len(slots)
    assert not any(turn["text_answer_correct"] or turn["real_geometric_evidence"]
                   for case in frozen_scores for turn in case["turn_scores"])
    return {"slots": slots, "total_usage": dict(totals), "turns": sum(s["turns"] for s in slots),
            "router_errors": sum(s["disabled_errors"] for s in slots), "grounded_pairs": pairs_with_scene_calls}


if __name__ == "__main__":
    print(json.dumps({"integrity": inventory(), "ordinary": ordinary(),
                      "controls": controls(), "consumers": consumers()}, indent=2))
