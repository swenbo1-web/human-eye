"""Send the literal archived pair call through real private 002 stdio twice."""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sys
import traceback

import importlib.util
HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    val = importlib.util.module_from_spec(spec)
    sys.modules[name] = val
    spec.loader.exec_module(val)
    return val


display = load("_pair_display_test_relay", HERE / "relay.py")
offline = load("_pair_display_test_offline", HERE / "offline.py")
sys.modules["relay"] = display.tools
client03 = load("_pair_display_old_client", VERIFY/"m6_plugin_nearest_guidance_003/relay/qualify.py")
client03.HERE, client03.ROOT = HERE, display.ROOT
e = client03.e
ROOT, pin, read, require, save = display.ROOT, display.pin, display.read, display.require, display.save
RAW = ROOT/"relay"
PLAN_003 = ROOT.parent/"M6-PLUGIN-NEAREST-GUIDANCE-003/TRIAL_PLAN.json"
OBSERVE = display.OBSERVE
EXPECTED_METRES = 0.31640625
EXPECTED_MM = 316.40625


def qa_truth(case):
    d = read(e.check(case["native"]))
    objects = d["objects"]
    names = (case["focal"], case["pair_other"])
    left, right = [objects[name] for name in names]
    require(left["triangles"] == right["triangles"] == [[0, 1, 2]], "pair is not the frozen native triangles")
    points = [[tuple(Fraction(x) for x in vertex) for vertex in geom["vertices_world"]] for geom in (left, right)]
    common_xy = [{point[:2] for point in obj} for obj in points]
    require(common_xy[0] == common_xy[1] and len(common_xy[0]) == 3, "original exact projected footprints differ")
    a, b, c = common_xy[0]
    require((b[0]-a[0])*(c[1]-a[1]) != (b[1]-a[1])*(c[0]-a[0]), "degenerate source polygon")
    planes = [{point[2] for point in obj} for obj in points]
    require(all(len(plane) == 1 for plane in planes), "source triangle not parallel to XY")
    z_left, z_right = [next(iter(z)) for z in planes]
    distance = abs(z_right-z_left)
    require(float(distance) == EXPECTED_METRES, "native exact distance wrong")
    return {"names": names, "planes": [str(z_left), str(z_right)], "distance_exact_m": str(distance),
            "distance_m": float(distance), "distance_mm": EXPECTED_MM,
            "proof_basis": "equal nondegenerate XY triangles at distinct exact Z heights"}


def verify_wire(client, variant, calls):
    bank = client.archive_dir
    t1, t2, r1, r2 = [
        offline.one_wire(bank, stream.lower(), stream+".bin")
        for stream in ("CLIENT_TX", "SERVICE_TX", "SERVICE_RX", "CLIENT_RX")
    ]
    for (i, a, req), (o, b, prod) in zip(t1, t2, strict=True):
        require(a == b and req == prod and i["id"] == o["id"] and not i["modified"] and not o["modified"]
                and i["at_ns"] <= o["at_ns"], "adapter altered or reordered inbound bytes")
    pair_id = calls["pair"]["id"]
    delivered = {}
    modified = 0
    for (i, a, prod), (o, b, model) in zip(r1, r2, strict=True):
        require(i["id"] == o["id"] and i["at_ns"] <= o["at_ns"] and not i["modified"], "different reply correlation")
        should = variant == "B" and i["id"] == pair_id
        require(o["modified"] is should and (a != b) is should, "response outside selected pair changed")
        if should:
            require(offline.compare_only_mm(a, b, EXPECTED_MM) == 1, "actual candidate display changed facts")
            token = json.dumps(","+json.dumps({"distance_mm": EXPECTED_MM}, separators=(",", ":"))[1:-1])[1:-1].encode("ascii")
            require(b.replace(token, b"", 1) == a, "actual pair visible bytes include other edits")
            modified += 1
        delivered[i["id"]] = {"engine": prod, "visible": model, "return_delta_bytes": len(b)-len(a),
                              "engine_rx_ns": i["at_ns"], "relay_to_client_ns": o["at_ns"]}
        if i["id"] in {x["id"] for x in calls.values()}:
            call, = [x for x in calls.values() if x["id"] == i["id"]]
            require(e.check(call["rx"]).read_bytes() == b, "actual client stream differed from relay wire")
    require(modified == int(variant == "B"), "wrong display activation count")
    changes = e.entries(bank / "DISPLAY_CHANGES.jsonl")
    require(len(changes) == modified and (not changes or changes[0]["id"] == pair_id), "display ledger mismatch")
    catalog_id, = [r["id"] for r, data, req in t1 if r["method"] == "tools/list"]
    cat_raw, = [data for r, data, value in r2 if r["id"] == catalog_id]
    request, = [data for r, data, value in t2 if r["id"] == pair_id]
    response, = [data for r, data, value in r1 if r["id"] == pair_id]
    return {"packet_counts": {"client_tx": len(t1), "service_tx": len(t2), "service_rx": len(r1), "client_rx": len(r2)},
            "pair": delivered[pair_id], "catalog_frame_sha256": sha256(cat_raw).hexdigest(),
            "pair_tx_sha256": sha256(request).hexdigest(),
            "pair_engine_rx_sha256": sha256(response).hexdigest(),
            "bytes": {name: pin(bank / name) for name in ("CLIENT_TX.bin", "SERVICE_TX.bin", "SERVICE_RX.bin",
                         "CLIENT_RX.bin", "CLOCKS.jsonl", "DISPLAY_CHANGES.jsonl", "DISPLAY_SOURCE.json", "RESULT.json")},
            "changed_count": modified, "changes": changes}


def lane(folder, host, install, arm, request):
    client = client03.Client(folder, host, install, arm)
    result = {"status": "fail", "arm": arm, "began_ns": e.now()}
    try:
        catalog, identity = client.open()
        require({tool["name"] for tool in catalog} == e.ORDINARY | {client03.SHORT}
                and len(catalog) == 6, "wrong ordinary six-tool inventory")
        expected = request["params"]
        pair = client.tool("pair", expected["name"], expected["arguments"])
        invalid = client.tool("out_of_scope_invalid", OBSERVE, {
            "session_id": "display-005-invalid-control", "include_image": False,
            "query": {"mode": "surface_nearest", "focal_id": "Jin_421"}})
        ping = client.rpc("ping", "ping")
        e.ok(pair)
        e.reject(invalid)
        require(e.decoded(ping) == {}, "ping after malformed control failed")
        trace, observations = client.traces()
        pair_trace = trace[pair["id"]]
        ref = observations[pair_trace["request_id"]]
        require(pair_trace["trace_id"] == e.body(pair)["trace_id"]
                and ref["task_work"]["surface_pair_count"] == 1 and not ref["task_work"]["result_cache_hit"],
                "one exact cold production pair read not authenticated")
        capture = [span for span in pair_trace["spans"] if span["name"] == "host.capture"]
        require(len(capture) == 1 and len(observations) == 1
                and not any(span["name"] == "host.capture" for span in trace[invalid["id"]]["spans"]),
                "unexpected extra acquisition or malformed input reached Blender")
        session, explicit = ref["session_id"], expected["arguments"].get("session_id")
        require(pair_trace["correlation"]["session_id"] == session
                and (session == explicit if explicit is not None else session.startswith("mcp-"))
                and ref["pid"] == identity["server_constructor"]["pid"], "live production session identity mismatch")
        result.update(status="pass", catalog=catalog, identity=identity, calls={"pair": pair, "invalid": invalid, "ping": ping},
                      business_capture_count=len(capture), actual_surface_pair_count=ref["task_work"]["surface_pair_count"],
                      complete_pair_wall_ns=pair["read_ns"]-pair["write_ns"], task_trace=pair_trace,
                      actual_observation=ref, native_service_pid=ref["pid"], audit=pin(client.audit),
                      explicit_session_on_wire=explicit, production_session=session)
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["close"] = client.close()
            require(result["close"]["clean"], "held app/relay/launcher/runtime did not close")
            if result["status"] == "pass":
                require(read(client.archive_dir/"RESULT.json")["clean"], "relay did not cleanly close on EOF")
                result["wire"] = verify_wire(client, arm, result["calls"])
        except Exception:
            result.update(status="fail", closure_or_protocol_failure=traceback.format_exc())
        result["ended_ns"] = e.now()
        result["full_slot_wall_ns"] = result["ended_ns"]-result["began_ns"]
        save(folder/"RESULT.json", result)
    return result


def run(stage):
    require(stage.resolve().is_relative_to(RAW.resolve()), "qualification artifact location must be private")
    stage.mkdir(exist_ok=False, parents=True)
    offline_ref = pin(RAW/"OFFLINE.json")
    prior = read(Path(offline_ref["path"]))
    require(prior["status"] == "pass" and prior["adapter_source"]["sha256"] == pin(HERE/"relay.py")["sha256"],
            "actual run must use offline-qualified relay bytes")
    setup = read(PLAN_003)
    case, = [row for row in setup["cases"] if row["case_id"] == "X1_pair"]
    independent = qa_truth(case)
    asset = pin(e.check(case["asset"]))
    data = offline.archived("s09")
    historical, actual_sample = data[3], data[-1]
    old_fact, _ = offline.pair_fact(actual_sample)
    install = e.install(display.PINS)
    require(install["source_sha256"] == display.SOURCE, "not the fixed 002 backend")
    gui, _ = e.prior.api()
    gui.PRIVATE, gui.CYCLE, gui.ASSET_SHAS = RAW, ROOT.name, {asset["sha256"]: "X1"}
    support = {k: pin(e.check(v)) for k,v in read(e.SUPPORT)["support"].items()}
    spec = {"fixture": {"asset": asset, "native": case["native"], "source_plan": pin(PLAN_003)},
            "traced_archive": prior["historical_real_replies"]["s09"], "expected": independent,
            "relay_source": pin(HERE/"relay.py"), "qualification_source": pin(Path(__file__)),
            "offline": offline_ref, "installed": pin(display.PINS), "engine_source": display.SOURCE,
            "model_turns": 0}
    result = {"status": "fail", **spec, "scope": save(stage/"SCOPE.json", spec), "lanes": {}}
    owner = None
    try:
        access = {"cycle_id": ROOT.name, "status": "available", "token": secrets.token_hex(16)}
        owner = gui.Owned(stage/"native", asset, support, access)
        before = e.snapshot(owner, "BEFORE", stage, case)
        qualified = {}
        for variant in ("A", "B"):
            cell = lane(stage/variant, owner, install, variant, historical)
            result["lanes"][variant] = pin(stage/variant/"RESULT.json")
            require(cell["status"] == "pass", "failed actual lane: "+variant)
            qualified[variant] = cell
        a, b = qualified["A"], qualified["B"]
        require(a["catalog"] == b["catalog"] and a["wire"]["catalog_frame_sha256"] == b["wire"]["catalog_frame_sha256"]
                and a["wire"]["pair_tx_sha256"] == b["wire"]["pair_tx_sha256"], "raw catalog or primary request diverged")
        for label in ("invalid", "ping"):
            e.same(a["calls"][label], b["calls"][label], label)
        bodies = []
        for cell in (a, b):
            base = cell["wire"]["pair"]["engine"]
            fact, body = offline.pair_fact(base)
            require(fact == old_fact and body["binding"]["runtime_source_sha256"] == display.SOURCE
                    and body["unit"] == "m" and fact["value"]["distance_m"] == independent["distance_m"],
                    "live metre or world geometry differs from the frozen raw receipt")
            body.pop("trace_id")
            bodies.append(body)
        require(bodies[0] == bodies[1], "production data or scope changed")
        after = e.snapshot(owner, "AFTER", stage, case)
        require({k: v for k,v in before.items() if k != "resident"} == {k: v for k,v in after.items() if k != "resident"},
                "native scene changed during deterministic read")
        result.update(status="pass", native_scene_unchanged=True, ordinary_catalog_byte_identical=True,
                      primary_requests_byte_identical=True, production_facts_identical_except_live_trace_id=True,
                      production_scene_reads_by_arm={"A": a["business_capture_count"], "B": b["business_capture_count"]},
                      production_surface_pairs_by_arm={"A": a["actual_surface_pair_count"], "B": b["actual_surface_pair_count"]},
                      extra_scene_reads=0, original_engine_result_and_model_visible_body_verified=True,
                      actual_added_display_bytes=b["wire"]["pair"]["return_delta_bytes"])
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        if owner:
            try:
                result["GUI_close"] = owner.close()
                receipt = result["GUI_close"]
                require(receipt["status"] == "pass" and receipt["process_reaped"]
                        and receipt["released_port"]["any_listener"] is False and receipt["forced"] is None
                        and receipt["source_unchanged"] and receipt["owned_copy_unchanged"], "private scene close unsuccessful")
            except Exception:
                result.update(status="fail", native_cleanup_failure=traceback.format_exc())
        save(stage/"RESULT.json", result)
    print(json.dumps(pin(stage/"RESULT.json")))
    return result["status"] == "pass"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=RAW/"qualification_001")
    opts = p.parse_args()
    raise SystemExit(0 if run(opts.out) else 1)

