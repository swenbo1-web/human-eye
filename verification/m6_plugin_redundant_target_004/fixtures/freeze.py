"""Freeze archived first requests and native truth for experiment 004."""
from __future__ import annotations

import argparse
from copy import deepcopy
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import subprocess
from types import SimpleNamespace

import numpy as np


HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[2]
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-REDUNDANT-TARGET-004/fixtures"
ENTRY = RUNS / "M6-PLUGIN-NEAREST-ENTRY-002"
R2 = RUNS / "M6-R3-NEAREST-ANSWER-002-R2/runtime/formal_001"
GUIDANCE = RUNS / "M6-PLUGIN-NEAREST-GUIDANCE-003"
FIRST = RUNS / "M6-PLUGIN-FIRST-ANSWER-001"
PARALLEL = RUNS / "M6-R3-PAIR-PARALLEL-001"
CONTRACT = "6f6a26f2dfaf8453f9b879cceb90772c0d2e4969"
SCORE_REV = "81199b6d979b2de3563f4f83e5afd5c2eb7fcdbb"
SCORE_PATH = "verification/m6_r3_nearest_answer_002_plan/FROZEN_SCORE.json"
SCORE_SHA = "38dba7909243e65ffc9b83ce670677e23f6795c66979db07c82018a42e648613"
NEW_SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
NEW_WHEEL = "6a1c971da66c968e160ac034707c2f4e564545c6867b60e9d23ef42d93107a3c"
OBSERVE = "human_eye_scene_observe"
REJECTION = "surface_nearest query accepts only mode and optionally one object selector"


def require(test, description):
    if not test:
        raise ValueError(description)


def pin(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def checked(ref):
    actual = pin(ref["path"])
    require(all(actual[k] == ref[k] for k in ("bytes", "sha256")), f"source changed: {ref['path']}")
    return Path(actual["path"])


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return pin(path)


def git_file(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=WORKTREE)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def archived_lines(path):
    offset = 0
    for line_number, raw in enumerate(path.read_bytes().splitlines(keepends=True), 1):
        yield json.loads(raw), {"line_number": line_number, "offset": offset,
                                "bytes": len(raw), "sha256": sha256(raw).hexdigest()}
        offset += len(raw)


def app_first(slot):
    path = slot / "app_protocol/RX.jsonl"
    calls = [(row["method"], row["params"]["item"], ref) for row, ref in archived_lines(path)
             if row.get("method") in {"item/started", "item/completed"}
             and row["params"]["item"].get("type") == "mcpToolCall"]
    method, started, started_ref = calls[0]
    completed, completed_ref = next((item, ref) for method, item, ref in calls
                                   if method == "item/completed" and item["id"] == started["id"])
    require(method == "item/started" and started["server"] == "current_scene" and started["tool"] == OBSERVE
            and completed["arguments"] == started["arguments"] and completed["status"] == "failed",
            "archive's first client scene call is not the stated rejection")
    return started["arguments"], {"stream": pin(path), "started": started_ref, "completed": completed_ref,
                                   "item_id": started["id"], "status": completed["status"],
                                   "arguments": started["arguments"],
                                   "client_error": completed.get("error"), "client_result": completed.get("result")}


def product_error(reply):
    result = reply["result"]
    body = json.loads(result["content"][0]["text"])
    require(result["isError"] is True and body["error"] == REJECTION and body["executed"] is False,
            "archive's first product result is not the expected pre-read rejection")
    return body


def earlier_relay(slot, app):
    rpcs = []
    for file in slot.glob("scene_link_*/rpc_*/RELAY_TX.bin"):
        upstream = read(file)
        if upstream["method"] == "tools/call":
            timing = read(file.with_name("TIMING.json"))
            rpcs.append((timing["monotonic_received_ns"], file, upstream))
    _, file, upstream = min(rpcs, key=lambda item: item[0])
    sent, product, received = [read(file.with_name(name)) for name in
                               ("ORDINARY_TX.bin", "ORDINARY_RX.bin", "RELAY_RX.bin")]
    require(upstream == sent and upstream["params"]["name"] == OBSERVE
            and sent["id"] == product["id"] == received["id"]
            and upstream["params"]["_meta"]["callId"] == app["item_id"]
            and sent["params"]["arguments"] == app["arguments"], "R2 request layers do not match")
    body = product_error(product)
    require(received["result"]["isError"] is True and received["result"] != product["result"],
            "R2 sanitized wire error did not differ from the ordinary reply")
    events = {name.lower(): pin(file.with_name(name)) for name in
              ("RELAY_TX.bin", "RELAY_RX.bin", "ORDINARY_TX.bin", "ORDINARY_RX.bin", "TIMING.json")}
    return {"route": "archived R2 relay, unchanged request with sanitized reply", "wire": events,
            "rpc_id": sent["id"], "wire_call_id": upstream["params"]["_meta"]["callId"],
            "wire_item_id": upstream["params"]["_meta"]["itemId"], "relay_arguments": upstream["params"]["arguments"],
            "ordinary_arguments": sent["params"]["arguments"], "product_error": body,
            "relay_error": received["result"],
            "whole_jsonrpc_request_bytes_equal": file.read_bytes() == file.with_name("ORDINARY_TX.bin").read_bytes()}


def guidance_relay(slot, app):
    candidates = []
    for clock in sorted(slot.glob("relay/relay_*/CLOCKS.jsonl")):
        streams = {direction: [] for direction in ("client_tx", "client_rx", "service_tx", "service_rx")}
        refs = {direction: pin(clock.with_name(direction.upper()+".bin")) for direction in streams}
        contents = {direction: checked(ref).read_bytes() for direction, ref in refs.items()}
        offsets = dict.fromkeys(streams, 0)
        for row, _ in archived_lines(clock):
            direction = row["direction"]
            offset, size = row["offset"], row["nbytes"]
            require(offset == offsets[direction] and size > 0, "003 wire index is not contiguous")
            raw = contents[direction][offset:offset+size]
            offsets[direction] += size
            streams[direction].append((row, raw, json.loads(raw)))
        require(all(n == len(contents[d]) for d, n in offsets.items()), "003 wire has unclocked bytes")
        for row, raw, data in streams["client_tx"]:
            if data.get("method") == "tools/call":
                candidates.append((row["at_ns"], raw, data, streams, refs, clock))
    _, req_bytes, first, streams, refs, clock = min(candidates, key=lambda row: row[0])
    def by_id(direction):
        row, = [x for x in streams[direction] if x[2].get("id") == first["id"]]
        return row
    wire_pins = {"clock": pin(clock), **refs}
    forwarded, downstream, returned = [by_id(direction) for direction in ("service_tx", "service_rx", "client_rx")]
    require(req_bytes == forwarded[1] and downstream[1] == returned[1] and first["params"]["name"] == OBSERVE
            and first["params"]["arguments"] == app["arguments"], "003 changed first business call or reply")
    return {"route": "archived 003 byte-transparent relay", "wire": wire_pins, "rpc_id": first["id"],
            "relay_arguments": first["params"]["arguments"],
            "ordinary_arguments": forwarded[2]["params"]["arguments"],
            "product_error": product_error(downstream[2]),
            "wire_records": [x[0] for x in (forwarded, downstream, returned)]}


def direct_product(slot, app):
    audit = slot / "AUDIT.jsonl"
    first, ref = next((row, ref) for row, ref in archived_lines(audit)
                      if row.get("trace", {}).get("operation") == "mcp.observe")
    trace = first["trace"]
    require(first["identity_check"]["compatible"] and first["identity_check"]["actual"]["source_sha256"] == NEW_SOURCE
            and trace["correlation"]["session_id"] == app["arguments"]["session_id"]
            and trace["annotations"]["delivery"] == "stdio_write_completed"
            and REJECTION in json.dumps(app["client_result"]), "direct 002 client/service attestation changed")
    return {"route": "actual direct production stdio, raw app item and matched service trace",
            "service_audit": pin(audit), "first_service_trace": ref,
            "rpc_id": trace["annotations"]["mcp_request_id"], "trace_id": trace["trace_id"],
            "ordinary_request_frame_archived": False, "replay_arguments_layer": "raw client item"}


def geometry_key(snapshot):
    return {"frame": snapshot["frame"], "subframe": snapshot["subframe"], "scale": snapshot["scale"],
            "geometry": {name: {k: value for k, value in obj.items() if k != "instance"}
                         for name, obj in snapshot["geometry"].items()}}


def match_reopen(live, reopen):
    for key in ("frame", "subframe", "scale"):
        require(live[key] == reopen[key], "native proof and live scene differ in frame or scale")
    require(set(live["geometry"]) == set(reopen["geometry"]), "native proof and live scene directory differ")
    for name, row in reopen["geometry"].items():
        require(all(live["geometry"][name][k] == v for k, v in row.items()),
                f"native geometry does not match original live source: {name}")


def historical_geometry(slot):
    before, after = [read(slot / name) for name in ("BEFORE.json", "AFTER.json")]
    require(geometry_key(before) == geometry_key(after), "archived job changed source geometry")
    copied = Path(before["asset"])
    config = read(copied.with_name("CONFIG.json"))
    approved = pin(config["asset"])
    actual = pin(copied)
    require(Path(config["asset_copy"]).resolve() == copied.resolve()
            and config["asset_sha256"] == actual["sha256"] == approved["sha256"], "historical source byte link missing")
    require((before["frame"], before["subframe"], before["scale"]) == (1, 0, 1), "unexpected native frame or units")
    return {"asset": actual, "approved_asset": approved, "native": pin(slot / "BEFORE.json"),
            "native_after": pin(slot / "AFTER.json"), "native_config": pin(copied.with_name("CONFIG.json")),
            "frame": before["frame"], "subframe": before["subframe"], "scale": before["scale"],
            "geometry": before["geometry"], "scene": before["scene"], "layer": before["layer"]}


def remove_redundant(arguments, focal):
    expected = {"mode": "surface_nearest", "focal_id": focal, "objects": [{"name": focal}]}
    require(arguments.get("query") == expected and "focal_id" not in arguments and arguments["session_id"],
            "historic request is outside the frozen shape")
    revised = deepcopy(arguments)
    del revised["query"]["focal_id"]
    return revised


def g508_meshes(bundle, tasks, snapshot, expected_world_order_difference):
    native = snapshot["geometry"]
    objects = {}
    world_order_difference = set()
    with np.load(checked(bundle["arrays"]), allow_pickle=False) as arrays:
        for task in tasks:
            for side in ("left", "right"):
                ref = task[side]
                name, key = ref["name"], ref["array_key"]
                v = np.asarray(arrays[key+"_vertices"], dtype="<f8")
                f = np.asarray(arrays[key+"_faces"], dtype="<i8")
                raw = native[name]
                world_digest = sha256(v.tobytes()).hexdigest()
                if world_digest != raw["world_sha256"]:
                    world_order_difference.add(name)
                require(world_digest == ref["vertices_f64_sha256"]
                        and sha256(f.tobytes()).hexdigest() == ref["faces_i64_sha256"]
                        and sha256(f.astype("<i4").tobytes()).hexdigest() == raw["triangles_sha256"]
                        and len(v) == ref["vertices_count"] == raw["vertices"]
                        and len(f) == ref["faces_count"] == raw["triangles"] and raw["visible"],
                        f"G508 independent proof world arrays do not match current archive: {name}")
                if name not in objects:
                    objects[name] = v.tolist(), f.tolist()
    require(set(objects) == set(native), "G508 independent proof is missing native candidates")
    require(world_order_difference == set(expected_world_order_difference),
            "unexpected difference between ordinary and QA world-transform arithmetic")
    return objects


def g508_pair_check(oracle, left, right, axis, upper, display):
    """Exhaustively cover faces under an independently verified attained upper."""
    meshes = [SimpleNamespace(vertices=[tuple(map(Fraction, v)) for v in points], faces=faces)
              for points, faces in (left, right)]
    scale = math.lcm(*(v.denominator for mesh in meshes for point in mesh.vertices for v in point))
    boxes = [oracle._boxes(mesh.vertices, mesh.faces, scale) for mesh in meshes]
    triangles = [[tuple(mesh.vertices[i] for i in face) for face in mesh.faces] for mesh in meshes]
    projections = []
    for mesh in meshes:
        points = [int(oracle.dot(p, axis)*scale) for p in mesh.vertices]
        projections.append([(min(points[i] for i in f), max(points[i] for i in f)) for f in mesh.faces])
    aabb_cut = projection_cut = solved = exact_ties = 0
    aabb_rhs = upper.numerator * scale**2
    axis_rhs = aabb_rhs * oracle.dot(axis, axis)
    for i, (first, (a_lo, a_hi), (a_min, a_max)) in enumerate(zip(triangles[0], boxes[0], projections[0])):
        for j, (second, (b_lo, b_hi), (b_min, b_max)) in enumerate(zip(triangles[1], boxes[1], projections[1])):
            box_gap = sum(max(a_lo[k]-b_hi[k], b_lo[k]-a_hi[k], 0)**2 for k in range(3))
            if box_gap * upper.denominator > aabb_rhs:
                aabb_cut += 1
                continue
            projected_gap = max(a_min-b_max, b_min-a_max, 0)
            if projected_gap**2 * upper.denominator > axis_rhs:
                projection_cut += 1
                continue
            squared, _, _ = oracle.triangle_distance(first, second)
            solved += 1
            require(squared >= upper, f"independent {display}: smaller distance at native face rows {i}, {j}")
            exact_ties += squared == upper
    total = len(triangles[0]) * len(triangles[1])
    require(total == aabb_cut + projection_cut + solved, "incomplete exact face-pair audit")
    return {"native_pair_count": total, "aabb_strict_exclusions": aabb_cut,
            "projection_strict_exclusions": projection_cut, "exact_feature_pairs": solved,
            "equal_distance_face_pairs": exact_ties}


def g508_truth(case, score, source_plan, fixture_oracle):
    archived = PARALLEL / "serial/attempt_001/G508"
    p = archived / "diagnostic/CORRELATED_PAIR_BUNDLE.json"
    bundle = read(p)
    full_ref = checked(score["sources"][0])
    checked(score["sources"][1])
    full = read(full_ref)
    ids = {row["task_id"] for row in full["rows"]}
    task_map = {task["task_id"]: task for task in bundle["tasks"] if task["task_id"] in ids}
    tasks = [task_map[row["task_id"]] for row in full["rows"]]
    geometry = read(checked(case["native"]))
    audited = RUNS / "M6-R3-NEAREST-ANSWER-002/candidate/LIVE_CERTIFICATE_AUDIT.json"
    audit = read(audited)["rows"]["G508"]
    previous = checked(audit["archived_native_QA_snapshot"])
    require(previous == (archived / "BEFORE.json").resolve() and geometry_key(geometry) == geometry_key(read(previous))
            == geometry_key(read(checked(audit["snapshot"]))), "G508 live source differs from diagnostic source")
    difference = audit["separately_ordered_world_arithmetic_direct_digest_difference"]
    meshes = g508_meshes(bundle, tasks, geometry, difference)
    require(len(meshes) == 12 and len(tasks) == 11 and all(t["left"]["name"] == "Target" for t in tasks), "G508 bound domain changed")
    cert_path = HERE.parents[1] / "m6_r3_pair_parallel_001/certificate/exact_certificate.py"
    cert = load_module("_m6_004_g508_certificate", cert_path)
    oracle = load_module("_m6_004_g508_oracle", checked(source_plan["independent_oracle"]))
    target = meshes["Target"]
    peer, = [t for t in tasks if t["right"]["name"] == "Peer_000"]
    witness = cert.certify_upper(peer, *target, *meshes["Peer_000"])
    axis = cert.primitive_axis(witness["points"])
    upper = witness["upper"]
    require(upper == Fraction(score["exact_squared_m"]) and axis is not None, "G508 exact seed differs from approved witness")
    known, proof = {}, {}
    for task in tasks:
        name = task["right"]["name"]
        other = meshes[name]
        low_box, _ = cert.independent_bound(*target, *other)
        low_axis, _ = cert.independent_bound(*target, *other, axis=axis)
        rec = {"aabb_lower_squared_m": str(low_box), "projection_lower_squared_m": str(low_axis)}
        if max(low_box, low_axis) > upper:
            rec["result"] = "strict_native_lower_bound"
        else:
            stats = g508_pair_check(oracle, target, other, axis, upper, name)
            rec.update(stats, result="exact_face_pair_coverage_against_attained_upper")
            if stats["equal_distance_face_pairs"]:
                known[name] = upper
        proof[name] = rec
    require(sorted(known) == score["nearest_all"], "independent G508 winners differ from archive")
    answer = fixture_oracle.result(upper, known, proof, len(tasks),
        "All original world arrays match the archived actual read. The original winner's rational native witness is independently checked for membership and provides an attained bound. Every other object is strictly farther by exact root bound or exact conservation of all native face combinations under strict bounds and independent feature checks.")
    return {**answer, "expected_status": "complete", "independent_candidate_checks": proof,
            "ordinary_qa_world_digest_difference_from_audited_arithmetic": difference,
            "attained_world_witness": witness["exact_world_points"], "native_face_rows": witness["native_pair"],
            "oracle_refs": [pin(p), bundle["arrays"], pin(full_ref), pin(previous), pin(audited), pin(cert_path),
                            source_plan["independent_oracle"], *score["sources"][1:]]}


def partial_source(partial):
    root = ENTRY / "qualify/attempt_001/C2/service/candidate/RESULT.json"
    service = read(root)
    row = service["rows"]["nearest_name"]
    valid = read(checked(row["tx"]))["params"]["arguments"]
    answer = json.loads(read(checked(row["rx"]))["result"]["content"][0]["text"])
    require(service["status"] == "pass" and answer["status"] == "partial"
            and valid["query"] == {"mode": "surface_nearest", "objects": [{"name": partial["target"]}]},
            "prior ordinary partial reply did not preserve target and unresolved status")
    return valid, {"route": "existing real ordinary partial control with experimental duplicate inserted",
                   "prior_product_request": row["tx"], "prior_product_response": row["rx"],
                   "prior_product_service": pin(root), "prior_qualification": pin(ENTRY/"qualify/recovery_root_001/RESULT.json")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RAW/"FREEZE.json")
    args = parser.parse_args()
    require(args.out.resolve().is_relative_to(RAW.resolve()) and not args.out.exists(), "freeze must use a new batch-local file")
    contract_bytes = git_file(CONTRACT, "docs/M6_PLUGIN_REDUNDANT_TARGET_004_TASK.md")
    frozen = git_file(SCORE_REV, SCORE_PATH)
    require(sha256(frozen).hexdigest() == SCORE_SHA, "archived score blob changed")
    score = json.loads(frozen)["cases"]
    installs = pin(ENTRY/"candidate/PINS.json")
    base = read(checked(installs))
    require(base["version"] == "9.7.2+k049ne002" and base["source_sha256"] == NEW_SOURCE
            and base["wheel"]["sha256"] == NEW_WHEEL, "incorrect 004 private baseline release")
    for key in ("wheel", "binding", "launcher"):
        checked(base[key])
    last_fixture = read(FIRST / "TRIAL_PLAN_002.json")
    prior = {c["case_id"]: c for c in last_fixture["cases"]}
    prior_freeze = read(checked(last_fixture["fixture_freeze"]))
    original = read(checked(prior_freeze["c1_only_recovery"]["original_freeze"]))
    plan_ref = read(checked(original["native_ready"]))["plan"]
    oracle_plan = read(checked(plan_ref))
    proof_path = checked(prior_freeze["truth_code"])
    fixture_oracle = load_module("_m6_004_fixture_oracle", proof_path)
    for key in ("assembly_original_native", "assembly_source", "independent_oracle"):
        checked(oracle_plan[key])
    specifications = (
        ("G508_Target", "Target", R2 / "s02", earlier_relay, None),
        ("B02_Obj014", "Obj_014", R2 / "s03", earlier_relay, "Y1"),
        ("B02_Obj024", "Obj_024", ENTRY / "consumer/live_001", direct_product, "Y1"),
        ("X3_Asha886", "Asha_886", GUIDANCE / "runtime/formal_001/s06", guidance_relay, "X3"),
    )
    cases = []
    for case_id, focal, slot, route, geometry_case in specifications:
        original_args, app = app_first(slot)
        source = {"historical_slot": str(slot), "app": app, **route(slot, app)}
        valid = remove_redundant(original_args, focal)
        location = historical_geometry(slot)
        if geometry_case is None:
            require(location["asset"]["sha256"] == score["G508"]["asset_sha256"], "G508 approved byte identity was lost")
            proof = g508_truth(location, score["G508"], oracle_plan, fixture_oracle)
        else:
            pair = prior[geometry_case]
            native = read(checked(pair["native"]))
            match_reopen(read(checked(location["native"])), native)
            proof = fixture_oracle.evaluate({**pair, "target": focal}, native, oracle_plan)
            if case_id == "B02_Obj014":
                require(location["asset"]["sha256"] == score["B02"]["asset_sha256"]
                        and proof["exact_squared_m"] == score["B02"]["exact_squared_m"]
                        and proof["nearest_all"] == score["B02"]["nearest_all"], "original B02 scope or proof differs")
            else:
                require(location["asset"]["sha256"] == pair["asset"]["sha256"], "historical replay asset did not match independent reopen")
            proof.update(expected_status="complete", oracle_refs=[pair["native"], pin(proof_path)])
            if geometry_case == "Y1":
                proof["oracle_refs"].extend([oracle_plan["independent_oracle"], oracle_plan["assembly_original_native"]])
        cases.append({"case_id": case_id, "focal": focal, "tool": OBSERVE, "original_arguments": original_args,
                      "valid_arguments": valid, "source": source, **location, "truth": proof})
    case = prior["C2"]
    valid, source = partial_source(case)
    duplicate = deepcopy(valid)
    duplicate["query"]["focal_id"] = case["target"]
    require(remove_redundant(duplicate, case["target"]) == valid, "control changes more than the duplicate")
    c2 = ENTRY / "qualify/attempt_001/C2"
    geometry = historical_geometry(c2)
    native = read(checked(case["native"]))
    match_reopen(read(checked(geometry["native"])), native)
    require(geometry["asset"]["sha256"] == case["asset"]["sha256"], "partial fixture bytes changed")
    proof = fixture_oracle.evaluate(case, native, oracle_plan)
    proof["oracle_refs"] = [case["native"], pin(proof_path)]
    cases.append({"case_id": "C2_partial", "focal": case["target"], "tool": OBSERVE, "original_arguments": duplicate,
                  "valid_arguments": valid, "source": source, **geometry, "truth": proof})
    for case in cases:
        names = set(case["geometry"]) - {case["focal"]}
        require(names == set(case["truth"]["proved_scope_names"]) and len(names) == case["truth"]["coverage_total"],
                "oracle proof is missing candidates")
    print(json.dumps(save(args.out, {"cycle_id": RAW.parent.name, "status": "pass", "base": installs,
        "baseline_identity": {key: base[key] for key in ("version", "source_sha256", "wheel", "binding", "launcher")},
        "contract": {"commit": CONTRACT, "sha256": sha256(contract_bytes).hexdigest()},
        "frozen_score": {"commit": SCORE_REV, "path": SCORE_PATH, "sha256": SCORE_SHA},
        "source_plan": plan_ref, "source_code": pin(__file__), "new_blender_launches": 0, "new_model_turns": 0,
        "cases": cases})))


if __name__ == "__main__":
    main()
