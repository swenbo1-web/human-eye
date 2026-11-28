"""Exercise both private catalogs and the installed alias on real Blender."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import sys
import traceback

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
CYCLE = "M6-PLUGIN-FIRST-ANSWER-001"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "relay"
PINS = ROOT.parent / "M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json"
OLD_CLIENT = VERIFY / "m6_r3_nearest_answer_002_r2/relay_check/run.py"


def load(name, path):
    descriptor = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(descriptor)
    sys.modules[name] = value
    descriptor.loader.exec_module(value)
    return value


extension = load("_first_answer_extension", HERE / "relay.py")
controller = load("_first_answer_test_client", OLD_CLIENT)
controller.OLD = HERE  # Only select our relay script for Client.start.
u = extension.upstream
ALIAS, OBSERVE = extension.ALIAS, extension.OBSERVE
save, read, pin, need, now = u.save, u.read, u.pin, u.need, u.NOW


def body(reply):
    result = reply["result"]
    need(not result.get("isError"), "expected tool facts")
    payload, = [item["text"] for item in result["content"] if item["type"] == "text"]
    return json.loads(payload)


def make_observe(query, session=None):
    arguments = {"query": query, "include_image": False, "response_detail": "full"}
    if session is not None:
        arguments["session_id"] = session
    return {"name": OBSERVE, "arguments": arguments}


def nearest(selector):
    return {"mode": "surface_nearest", "objects": [selector]}


def alias(selector):
    return {"name": ALIAS, "arguments": {"target": selector}}


def tool(client, key, request):
    return client.request(key, "tools/call", request)


def failed(reply):
    return reply.get("result", {}).get("isError") is True


def comparable_nearest(reply):
    val = body(reply)
    # trace_id is the per-request observability receipt, not a geometry fact.
    return {k: v for k, v in val.items() if k != "trace_id"}


def connect(client):
    client.request("initialize", "initialize", {"protocolVersion": "2024-11-05",
                   "capabilities": {}, "clientInfo": {"name": "isolated-check", "version": "1"}})
    client.request("initialized", "notifications/initialized", {}, notify=True)
    return client.request("catalog", "tools/list", {})["result"]["tools"]


def business(client, arm, focal, case):
    rows = {}
    if case == "referent":
        rows["native_scene"] = tool(client, "native_scene", {"name": "get_scene_info", "arguments": {}})
        meshes = sorted((float(obj["location"][0]), obj["name"]) for obj in body(rows["native_scene"])["objects"]
                        if obj["type"] == "MESH")
        need(len(meshes) >= 2 and meshes[-1][0] > meshes[-2][0] and meshes[-1][1] == focal,
             "current native X placement did not resolve one rightmost referent")
        focal = meshes[-1][1]
        rows["native_object"] = tool(client, "native_object", {"name": "get_object_info", "arguments": {"name": focal}})
        need(body(rows["native_object"])["name"] == focal, "rightmost referent not verified by native object read")
    rows["directory"] = tool(client, "directory", make_observe({"mode": "directory"}, "requested-directory"))
    target, = [r["object_id"] for r in body(rows["directory"])["objects"] if r["name"] == focal]
    by_name, by_id = {"name": focal}, {"id": target}
    if arm == "B":
        rows["alias_name"] = tool(client, "alias_name", alias(by_name))
    rows["ordinary_name"] = tool(client, "ordinary_name", make_observe(nearest(by_name), "requested-name"))
    if arm == "B":
        rows["alias_id"] = tool(client, "alias_id", alias(by_id))
    rows["ordinary_id"] = tool(client, "ordinary_id", make_observe(nearest(by_id), "requested-id"))
    mixed_selector = {**by_name, **by_id}
    if arm == "B":
        rows["alias_bad_selector"] = tool(client, "alias_bad_selector", alias(mixed_selector))
        rows["alias_extra_arguments"] = tool(client, "alias_extra_arguments",
                                            {"name": ALIAS, "arguments": {"target": by_name, "session_id": "extra"}})
    else:
        rows["alias_absent_A"] = tool(client, "alias_absent_A", alias(by_name))
    rows["ordinary_bad_selector"] = tool(client, "ordinary_bad_selector",
                                         make_observe(nearest(mixed_selector), "requested-malformed"))
    rows["ordinary_bad_session"] = tool(client, "ordinary_bad_session", make_observe(nearest(by_name), False))
    rows["ordinary_missing_session"] = tool(client, "ordinary_missing_session", make_observe(nearest(by_name)))
    if case != "referent":
        rows["native_scene"] = tool(client, "native_scene", {"name": "get_scene_info", "arguments": {}})
        rows["native_object"] = tool(client, "native_object",
                                    {"name": "get_object_info", "arguments": {"name": focal}})
    for name, reply in rows.items():
        if "_bad_" in name or name in {"alias_absent_A", "alias_extra_arguments", "ordinary_missing_session"}:
            need(failed(reply), "malformed or unexposed argument accepted: " + name)
    return rows


def indexed_traces(link):
    audit = [json.loads(line) for line in (link / "AUDIT.jsonl").read_bytes().splitlines()]
    traces = {str(r["trace"]["annotations"]["mcp_request_id"]): r for r in audit
              if r.get("event") == "request_trace" and "mcp_request_id" in r["trace"]["annotations"]}
    work = {r["request_id"]: r.get("task_work", {}) for r in audit if r.get("event") == "observe"}
    return traces, work


def verify_wires(folder, arm, client, host, rows):
    link, = folder.glob("scene_link_*")
    ordinary_config = read(link / "service.json")
    need(ordinary_config["blender"] == {"host": host.host, "port": host.port, "timeout_s": 30.0}
         and ordinary_config["expected_identity"]["source_sha256"] == extension.SOURCE_SHA,
         "ordinary service connection not bound to private Blender")
    identity_path = link / "rpc_001/IDENTITY.json"
    identity = read(identity_path)
    need(identity["source_sha256"] == extension.SOURCE_SHA and identity["production_mode"] is True,
         "unexpected ordinary runtime identity")
    close = read(link / "CLOSE.json")
    need(close["count"] == client.send_count and close["service_exit_code"] == 0 and not close["forced"],
         "ordinary stdio closure")
    traces, work = indexed_traces(link)
    files = {}
    for key, info in client.attempts.items():
        rpc = link / f"rpc_{info['send_index']:03d}"
        request = read(rpc / "RELAY_TX.bin")
        need(request == info["request"], "relay request differs from observed client")
        if "reply" in info:
            need(read(rpc / "RELAY_RX.bin") == info["reply"], "relay response differs from observed client")
        refs = {name: pin(rpc / name) for name in (
            "RELAY_TX.bin", "RELAY_RX.bin", "ORDINARY_TX.bin", "ORDINARY_RX.bin", "BLENDER_TX.bin",
            "BLENDER_RX.bin", "TIMING.json", "ALIAS_VALIDATION.json", "SESSION_BINDING.json")
                if (rpc / name).is_file()}
        files[key] = {"packets": refs}
        if key not in rows:
            continue
        ordinary = "ORDINARY_TX.bin" in refs
        native = "BLENDER_TX.bin" in refs
        if key in {"alias_absent_A", "alias_bad_selector", "alias_extra_arguments"}:
            need(not ordinary and not native, "blocked alias reached the backend")
            if arm == "B":
                need(read(rpc / "ALIAS_VALIDATION.json")["valid"] is False, "no installed validator proof")
        elif key in {"ordinary_bad_selector", "ordinary_bad_session", "ordinary_missing_session"}:
            need(ordinary and read(rpc / "ORDINARY_TX.bin") == request
                 and "SESSION_BINDING.json" not in refs, "malformed ordinary request was repaired")
            need(u.tool_result(read(rpc / "ORDINARY_RX.bin")["result"]) == info["reply"]["result"],
                 "ordinary rejection differs from relay output")
        elif key.startswith("native_"):
            need(native and not ordinary and read(rpc / "BLENDER_RX.bin")["status"] == "success",
                 "native read did not reach Blender")
        else:
            tx = read(rpc / "ORDINARY_TX.bin")
            expected_args = request["params"]["arguments"]
            if key.startswith("alias_"):
                mapped = read(rpc / "ALIAS_VALIDATION.json")
                need(mapped["valid"] is True and mapped["ordinary_tool"] == OBSERVE, "alias mapping proof")
                expected_args = {"query": mapped["query"], "include_image": False}
            expected = {"name": OBSERVE, "arguments": {**expected_args, "session_id": extension.CELL_SESSION}}
            need(tx["id"] == request["id"] and tx["params"] == expected, "ordinary forwarded request differs")
            raw = read(rpc / "ORDINARY_RX.bin")
            need(u.tool_result(raw["result"]) == info["reply"]["result"], "model-visible output differs from ordinary")
            observed = body(raw)
            entry = traces[str(request["id"])]
            trace = entry["trace"]
            need(trace["trace_id"] == observed["trace_id"]
                 and entry["identity_check"]["actual"]["source_sha256"] == extension.SOURCE_SHA
                 and entry["identity_check"]["compatible"] is True, "actual observation not bound to official trace")
            files[key].update(trace_id=trace["trace_id"], product_pid=entry["pid"],
                              task_work=work.get(trace["request_id"], {}))
    pids = {r["product_pid"] for r in files.values() if "product_pid" in r}
    need(len(pids) == 1, "alias and ordinary have different receiver processes")
    if arm == "B":
        need(files["ordinary_name"]["task_work"].get("result_cache_hit") is True,
             "same-session ordinary name did not hit the immediately preceding alias result")
    return {"identity": pin(identity_path), "wire": files, "ordinary_service": pin(link / "service.json"),
            "product_pid": next(iter(pids)), "close": pin(link / "CLOSE.json"),
            "alias_definition": pin(link / "ALIAS_DEFINITION.json") if arm == "B" else None}


def verify_comparison(a, b, case, definition):
    ra, rb = a["rows"], b["rows"]
    ca, cb = {tool["name"]: tool for tool in a["catalog"]}, {tool["name"]: tool for tool in b["catalog"]}
    need(set(ca) == extension.TOOLS and set(cb) == extension.TOOLS | {ALIAS}
         and all(ca[name] == cb[name] for name in ca) and cb[ALIAS] == definition,
         "catalog differences extend beyond exact installed alias")
    for key in ("ordinary_bad_selector", "ordinary_bad_session", "ordinary_missing_session", "native_scene", "native_object"):
        need(ra[key]["result"] == rb[key]["result"], "shared tool response differs: " + key)
    bodies = [comparable_nearest(team[k]) for team, keys in (
        (ra, ("ordinary_name", "ordinary_id")), (rb, ("ordinary_name", "ordinary_id", "alias_name", "alias_id")))
              for k in keys]
    expected = bodies[0]
    need(all(v == expected for v in bodies[1:]), "nearest facts or scene binding differ across name/ID/entry/arm")
    need(expected["unit"] == "m" and expected["execution_authority"] is False, "surface reply scope")
    if case == "tie":
        need(expected["status"] == "complete" and len(expected["nearest_objects"]) >= 2
             and expected["distance_m"] is not None and expected["coverage"]["unresolved"] == 0,
             "saved fixture did not express a complete tie")
    elif case == "partial":
        need(expected["status"] == "partial" and expected["nearest_objects"] is None
             and expected["distance_m"] is None and expected["coverage"]["unresolved"] >= 1
             and expected["best_known_objects"] and expected["unresolved"], "uncertain winner overclaimed")
    else:
        need(expected["status"] == "complete" and expected["nearest_objects"]
             and expected["coverage"]["unresolved"] == 0, "rightmost referent could not be measured")
    return {"common_native_read_then_named_target": case == "referent",
            "common_catalog_is_exact": True, "B_alias_descriptor_is_exact_installed_049": True,
            "content_match_without_per_call_trace_id": True, "geometry_at_same_live_scope": expected,
            "same_session_result_cache_verified": True}


def arm_case(base, name, host, installed, focal, case):
    folder = base / name
    folder.mkdir()
    relay = controller.previous.service_link(folder, host, installed)
    config = read(relay)
    # Save a new path so the upstream setup receipt stays untouched.
    launch = folder / "variant_scene_link.json"
    save(launch, {**config, "variant": name})
    save(folder / "FIRST_PROMPT_MARK.json", {"clock": "perf_counter_ns", "deadline_ns": now() + 600_000_000_000})
    client = controller.Client(folder)
    record = {"arm": name}
    try:
        client.start(launch)
        record["catalog"] = connect(client)
        record["rows"] = business(client, name, focal, case)
    except Exception:
        record["failure"] = traceback.format_exc()
    finally:
        record["job_close"] = client.close()
    if "failure" not in record:
        try:
            need(record["job_close"]["status"] == "pass", "private stdio relay Job did not fully close")
            record["proof"] = verify_wires(folder, name, client, host, record["rows"])
        except Exception:
            record["failure"] = traceback.format_exc()
    record["status"] = "pass" if "failure" not in record else "fail"
    save(folder / "RESULT.json", record)
    return record


def experiment(out, cases):
    prior, gui, service, _, support = controller.previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = service.CYCLE = CYCLE
    gui.ASSET_SHAS = {ref["asset"]["sha256"]: name for name, ref in cases.items()}
    installed = controller.previous.installed(PINS)
    _, definition, definition_sources = extension.installed_schema(installed)
    out.mkdir(parents=True, exist_ok=False)
    save(out / "SCOPE.json", {
        "ordinary_installation": pin(PINS), "source_sha256": extension.SOURCE_SHA,
        "relay": pin(HERE / "relay.py"), "controller": pin(Path(__file__)), "cases": cases,
        "alias_descriptor": definition, "alias_source_files": definition_sources,
        "real_Pro_turn_cap": 0, "stage": "tie, partial and native referent fixtures before model execution",
    })
    results = {}
    for case, ref in cases.items():
        folder = out / case
        folder.mkdir()
        host = None
        record = {"case": case, "asset": ref["asset"]}
        window = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        try:
            host = gui.Owned(folder / "native", ref["asset"], support, window)
            before = prior.loadsnap(host, "BEFORE", folder)
            a = arm_case(folder, "A", host, installed, ref["focal"], case)
            b = arm_case(folder, "B", host, installed, ref["focal"], case)
            need(a["status"] == b["status"] == "pass", "individual arm failed")
            record["comparison"] = verify_comparison(a, b, case, definition)
            after = prior.loadsnap(host, "AFTER", folder)
            need(prior.geokey(before) == prior.geokey(after), "geometry changed under read-only parity test")
            record["native_unchanged"] = True
        except Exception:
            record["failure"] = traceback.format_exc()
        finally:
            if host is not None:
                try:
                    record["host_close"] = host.close()
                    need(record["host_close"]["status"] == "pass" and record["host_close"]["forced"] is None,
                         "private Blender was not cleanly recovered")
                except Exception:
                    record["cleanup_failure"] = traceback.format_exc()
        record["status"] = "pass" if not set(record) & {"failure", "cleanup_failure"} else "fail"
        save(folder / "RESULT.json", record)
        results[case] = {"status": record["status"], "receipt": pin(folder / "RESULT.json")}
    final = {"status": "pass" if all(row["status"] == "pass" for row in results.values()) else "fail",
             "cases": results, "scope": pin(out / "SCOPE.json"), "model_turns": 0}
    save(out / "RESULT.json", final)
    print(json.dumps(pin(out / "RESULT.json")))
    return final["status"] == "pass"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    for case in ("tie", "partial", "referent"):
        p.add_argument("--" + case + "-asset", required=True, type=Path)
        p.add_argument("--" + case + "-focal", required=True)
    args = p.parse_args()
    root = args.output.resolve()
    need(root.is_relative_to(RAW.resolve()), "output outside private relay lane")
    cases = {case: {"asset": pin(getattr(args, case + "_asset")), "focal": getattr(args, case + "_focal")}
             for case in ("tie", "partial", "referent")}
    need(all(Path(ref["asset"]["path"]).is_relative_to(ROOT.resolve()) for ref in cases.values()),
         "parity fixture outside the frozen independent raw scope")
    return experiment(root, cases)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

