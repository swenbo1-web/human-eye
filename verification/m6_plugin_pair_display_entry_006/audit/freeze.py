"""Freeze eight 005 production and model-visible frames from their original wires."""
from __future__ import annotations

import argparse
from base64 import b64encode
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import file_digest
from pathlib import Path
import json


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PAIR-DISPLAY-ENTRY-006")
HISTORY = ROOT.parent / "M6-PLUGIN-PAIR-DISPLAY-005"
STAGE = HISTORY/"runtime/formal_001"
EXPECTED = ("X1_pair", "X1_pair", "B02_pair", "B02_pair", "G508_pair", "G508_pair", "X3_pair", "X3_pair")
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as file:
        sha = file_digest(file, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha}


def check(ref):
    p = Path(ref["path"])
    value = pin(p)
    require(all(value[k] == ref[k] for k in ("bytes", "sha256")), "frozen bytes changed: "+str(p))
    return p


def save(path, document):
    path = path.resolve()
    require(path.is_relative_to(ROOT.resolve()), "evidence path outside batch")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(document, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return pin(path)


def wire(folder):
    payloads = {name: (folder/(name.upper()+".bin")).read_bytes()
                for name in ("client_tx", "service_tx", "service_rx", "client_rx")}
    windows = {name: [] for name in payloads}
    totals = dict.fromkeys(payloads, 0)
    for line in (folder/"CLOCKS.jsonl").read_bytes().splitlines():
        clock = json.loads(line)
        name = clock["direction"]
        a, size = clock["offset"], clock["nbytes"]
        require(a == totals[name] and size > 0 and clock["sequence"] == len(windows[name])+1,
                "original wire clocks do not cover bytes")
        b = a+size
        frame = payloads[name][a:b]
        windows[name].append((clock, frame, json.loads(frame)))
        totals[name] = b
    require(all(totals[k] == len(data) for k, data in payloads.items()), "original wire bytes not all indexed")
    require(payloads["client_tx"] == payloads["service_tx"], "wrong original request forwarding")
    return windows


def numerics(truth):
    q = Fraction(truth["distance_squared_m"])
    with localcontext() as ctx:
        ctx.prec = 128
        m = (Decimal(q.numerator) / Decimal(q.denominator)).sqrt()
    value = float(m)
    require(value == truth["distance_m"], "geometry distance differs from exact rational root")
    return {"exact_distance_squared_m": str(q), "distance_m": value, "distance_mm": value*1000,
            "distance_binary64": value.hex()}


def collect(inv, slot, assignment, truth):
    path = check(slot)
    receipt = read(path)
    require(receipt["slot"] == assignment["slot"] and receipt["arm"] == assignment["arm"]
            and receipt["case_id"] == assignment["case_id"], "archived slot disagrees with frozen assignment")
    found = []
    for folder in sorted((path.parent/"relay").glob("relay_*")):
        streams = wire(folder)
        for tx, raw, request in streams["service_tx"]:
            if request.get("method") != "tools/call":
                continue
            oid = request["id"]
            raw_rx, = [r for r in streams["service_rx"] if r[2].get("id") == oid]
            delivered, = [r for r in streams["client_rx"] if r[2].get("id") == oid]
            found.append((folder, tx, raw, request, raw_rx, delivered))
    (folder, tx, raw, request, raw_rx, delivered), = found
    clock, reply_bytes, reply = raw_rx
    vis_clock, visible_bytes, visible = delivered
    block, = reply["result"]["content"]
    body = json.loads(block["text"])
    require(request["params"]["name"] == "human_eye_scene_observe" and reply["result"]["isError"] is False
            and body["binding"]["runtime_source_sha256"] == SOURCE and body["unit"] == "m"
            and body["execution_authority"] is False, "requires original scoped successful pair")
    binding, root_case = body["binding"], assignment["case_id"]
    names_from_request = [row["name"] for row in request["params"]["arguments"]["query"]["objects"]]
    names_from_reply = [row["name"] for row in binding["objects"]]
    require(names_from_request == names_from_reply, "real original pair target differs")
    records = [json.loads(raw_line) for raw_line in (path.parent/"AUDIT.jsonl").read_bytes().splitlines()]
    actual_trace, = [item for item in records if item.get("event") == "request_trace"
                     and item["trace"]["trace_id"] == body["trace_id"]
                     and item["trace"]["annotations"].get("mcp_request_id") == request["id"]]
    require(actual_trace["identity_check"]["actual"]["source_sha256"] == SOURCE
            and actual_trace["identity_check"]["compatible"], "original tool trace identity unbound")
    n = numerics(truth)
    fact = body["facts"]["surface_proximity"]
    actual_distance = fact["value"]["distance_m"]
    require(fact["status"] == "measured" and actual_distance.hex() == n["distance_binary64"], "original measured value differs from oracle")
    visible_value = json.loads(visible["result"]["content"][0]["text"])["facts"]["surface_proximity"]["value"]
    if assignment["arm"] == "A":
        require(visible_bytes == reply_bytes and not vis_clock["modified"], "old A was not transparent")
    else:
        require(visible_value["distance_mm"] == n["distance_mm"] and vis_clock["modified"], "old B lacks frozen display")
    refs = {file: inventory_pin(folder/file, inv) for file in
            ("CLIENT_TX.bin", "SERVICE_TX.bin", "SERVICE_RX.bin", "CLIENT_RX.bin", "CLOCKS.jsonl")}
    return {**assignment, "slot_receipt": inventory_pin(path, inv), "native_audit": inventory_pin(path.parent/"NATIVE_AUDIT.json", inv),
            "fixture_before": inventory_pin(path.parent/"BEFORE.json", inv), "raw_files": refs,
            "production_audit": inventory_pin(path.parent/"AUDIT.jsonl", inv),
            "frames": {"request_b64": b64encode(raw).decode("ascii"), "service_b64": b64encode(reply_bytes).decode("ascii"),
                       "prior_visible_b64": b64encode(visible_bytes).decode("ascii")},
            "packet_ranges": {"request": tx, "service": clock, "prior_visible": vis_clock},
            "production_trace_id": body["trace_id"], "source": SOURCE, "case_id": root_case, **n}


def inventory_pin(path, inv):
    actual = pin(path)
    rel = path.resolve().relative_to(HISTORY.resolve()).as_posix()
    row = inv[rel]
    require(all(actual[k] == row[k] for k in ("bytes", "sha256")), "historical inventory mismatch: "+rel)
    return actual


def run(output):
    listed = read(HISTORY/"RAW_INVENTORY.json")
    inv = {row["relative_path"]: row for row in listed["files"]}
    seal_path, plan_path = STAGE/"SEALED_ANSWERS.json", HISTORY/"TRIAL_PLAN.json"
    seal, plan = read(seal_path), read(plan_path)
    require(seal["status"] == "complete" and seal["science_invocations"] == seal["planned_slots"] == len(seal["slots"]) == 8
            and tuple(row["case_id"] for row in plan["slots"]) == EXPECTED, "wrong original denominator")
    truth_path = HISTORY/"private_score/TRUTH.json"
    require(inventory_pin(truth_path, inv)["sha256"] == plan["truth_sha256"], "different independent geometry truth")
    t = {case["case_id"]: case for case in read(truth_path)["cases"]}
    by_case = {c["case_id"]: c for c in plan["cases"]}
    rows = [collect(inv, ref, spec, t[spec["case_id"]]) for spec, ref in zip(plan["slots"], seal["slots"], strict=True)]
    return save(output, {"status": "frozen", "archived_seal": inventory_pin(seal_path, inv),
        "archive_inventory": pin(HISTORY/"RAW_INVENTORY.json"), "archive_trial_plan": inventory_pin(plan_path, inv),
        "archive_offline_validation": inventory_pin(HISTORY/"relay/OFFLINE.json", inv),
        "archive_verdict_with_failed_answer": inventory_pin(HISTORY/"audit/VERDICT.json", inv),
        "truth": inventory_pin(truth_path, inv), "cases": by_case, "rows": rows,
        "baseline_source": SOURCE, "model_turns_in_this_replay": 0,
        "threshold_fixture_helper": pin(HERE.parents[1]/"m4_surface_scan_001/tests/test_surface_scan.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"audit/FREEZE.json")
    args = parser.parse_args()
    print(json.dumps(run(args.out)))

