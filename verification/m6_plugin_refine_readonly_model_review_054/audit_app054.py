"""Qualify a closed no-model App route against its actual production MCP wire."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path

from readonly_relay054 import TOOLS, command, read_only


COMMIT = "31328f50b13f30ff464726351d26d045155843db"
MODEL = "gpt-5.6-sol"
SERVER = "human_eye"
LOCAL = "human_eye_local_refine"


def check(condition, error):
    if not condition:
        raise ValueError(error)


def load(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as stream:
        return {"path": str(path.resolve()), "sha256": file_digest(stream, "sha256").hexdigest(), "bytes": path.stat().st_size}


def verified(stamp):
    path = Path(stamp["path"])
    check(pin(path) == stamp, "Pinned input changed")
    return path


def wire(path):
    offset = 0
    for raw in path.read_bytes().splitlines(keepends=True):
        check(raw.endswith(b"\n"), "A raw JSON frame was truncated")
        yield {"offset": offset, "bytes": len(raw), "sha256": sha256(raw).hexdigest()}, json.loads(raw)
        offset += len(raw)


def pairs(folder, received="RX.jsonl", sent="TX.jsonl"):
    outgoing = list(wire(folder / sent))
    incoming = list(wire(folder / received))
    answers = {row["id"]: (mark, row) for mark, row in incoming if "id" in row and "method" not in row}
    check(len(answers) == sum("id" in row and "method" not in row for _, row in incoming), "Wire response ID repeated")
    return outgoing, incoming, answers


def one(rows, method):
    record, = [(mark, row) for mark, row in rows if row.get("method") == method]
    return record


def audited_source(folder, expected_sha):
    requests, _, answers = pairs(folder, "OUT.jsonl", "IN.jsonl")
    _, init = one(requests, "initialize")
    identity = answers[init["id"]][1]["result"]["_meta"]["human_eye"]
    check(identity["production_mode"] and identity["identity_check"]["compatible"]
          and identity["source_sha256"] == expected_sha, "Actual native MCP provider was a different source")
    offers = [answers[call["id"]][1]["result"]["tools"] for _, call in requests if call.get("method") == "tools/list"]
    required = {row["name"]: row for row in offers[0]} if offers else None
    if required is not None:
        check(len(required) == len(offers[0]) == len(TOOLS) and set(required) == set(TOOLS)
              and all({row["name"]: row for row in offer} == required for offer in offers), "Provider did not advertise the seven genuine tools")
    business = [(mark, call, answers[call["id"]]) for mark, call in requests if call.get("method") == "tools/call"]
    return {"folder": folder, "catalog": required, "business": business, "spawn": load(folder / "SPAWN.json")}


def compare_catalog(visible, ordinary):
    check(set(visible) == set(ordinary) == set(TOOLS), "Actual App catalog is incomplete")
    for name, product in ordinary.items():
        check(all(key in visible[name] and visible[name][key] == value for key, value in product.items()),
              f"Original provider metadata changed at {name}")
    return {name: sorted(visible[name].keys() - ordinary[name].keys()) for name in TOOLS if visible[name].keys() - ordinary[name].keys()}


def prove_call(saved, frames, answers, times, sources, thread, budget):
    params = {"threadId": thread, "server": saved["server"], "tool": saved["tool"], "arguments": saved["arguments"]}
    (app_in, app_request), = [(mark, frame) for mark, frame in frames
                              if frame.get("method") == "mcpServer/tool/call" and frame["params"] == params]
    app_out, api_response = answers[app_request["id"]]
    check(api_response["result"] == saved["reply"], "Direct App reply does not match its saved envelope")
    (provider, raw_in, request, (raw_out, response)), = [
        (source, mark, row, answer) for source in sources for mark, row, answer in source["business"]
        if row["params"]["name"] == saved["tool"] and row["params"]["arguments"] == saved["arguments"]
        and row["params"].get("_meta", {}).get("threadId") == thread]
    check(response["result"] == api_response["result"] and read_only(request["params"]), "App and ordinary provider replies differ")
    event, = [event for event in budget["requests"] if event["sha256"] == raw_in["sha256"]
              and event["wrapper_pid"] == provider["spawn"]["wrapper"]]
    stamp = times[app_out["offset"]]["at_ns"]
    check(saved["begin_ns"] <= event["wire_sent_ns"] <= event["wire_returned_ns"] <= saved["end_ns"]
          and event["wire_sent_ns"] <= stamp <= saved["end_ns"], "Client and production clocks do not bind the same call")
    return {"app_request": app_in, "app_response": app_out, "app_receipt_ns": stamp,
            "provider_request": raw_in, "provider_response": raw_out, "provider_process": provider["spawn"],
            "provider_in": pin(provider["folder"] / "IN.jsonl"), "provider_out": pin(provider["folder"] / "OUT.jsonl"),
            "business_wall_ns": saved["end_ns"] - saved["begin_ns"]}


def gate(leaf):
    result = load(leaf / "RESULT.json")
    binding = load(leaf / "LAUNCH_BINDING.json")
    config = load(verified(binding["config"]))["local_refine"]
    check(result["models_allowed"] == result["observed_turn_submissions"] == 0 and result["native_unchanged"]
          and not result["private_render_artifacts"] and binding["ordinary"]["commit"] == COMMIT,
          "Preflight used inference, altered the saved scene, rendered, or changed source")
    app_close, owner = result["app_close"], load(leaf / "OWNER_EXIT.json")
    check(not app_close["forced"] and not app_close["pids"] and app_close["exit_code"] == 0 and app_close["readers_joined"]
          and owner["status"] == "pass" and owner["process_reaped"] and owner["exit_code"] == 0
          and not owner["released_port"]["any_listener"], "Owned App or Blender did not close cleanly")
    app = leaf / "app_protocol"
    frames, incoming, answers = pairs(app)
    reqs = [row for _, row in frames if "method" in row]
    check(not any(row["method"] in {"turn/start", "turn/steer"} for row in reqs), "A model prompt crossed the preflight route")
    clock_rows = [row for _, row in wire(app / "RX_TIMES.jsonl")]
    check(len(clock_rows) == len(incoming) and all(clock["offset"] == mark["offset"] and clock["bytes"] == mark["bytes"]
          for clock, (mark, _) in zip(clock_rows, incoming, strict=True))
          and all(first["at_ns"] <= second["at_ns"] for first, second in zip(clock_rows, clock_rows[1:])), "App raw and timing receipts differ")
    times = {row["offset"]: row for row in clock_rows}
    config_reads = [answers[request["id"]][1]["result"]["config"] for request in reqs if request["method"] == "config/read"]
    route = binding["routes"][SERVER]
    expected = command(Path(route["cwd"]), Path(route["args"][-1]), Path(route["command"]))
    check(route == expected and config_reads and all(
          all(effective["mcp_servers"][SERVER][key] == value for key, value in route.items())
          and effective["approval_policy"] == "never" and effective["sandbox_mode"] == "read-only"
          and effective["model"] == MODEL and effective["model_reasoning_effort"] == "medium"
          for effective in config_reads), "Effective App route or permissions drifted")
    _, start = one(frames, "thread/start")
    thread = answers[start["id"]][1]["result"]["thread"]["id"]
    check(start["params"]["ephemeral"] and not answers[start["id"]][1]["result"]["thread"]["turns"], "Preflight reused a thread")
    _, catalog_req = one(frames, "mcpServerStatus/list")
    catalog = answers[catalog_req["id"]][1]["result"]
    active = {item["name"]: item["tools"] for item in catalog["data"] if item["tools"]}
    check(catalog_req["params"]["threadId"] == thread and catalog["nextCursor"] is None and set(active) == {SERVER}
          and active == load(leaf / "VISIBLE_CATALOG.json"), "Tool directory is from a different App thread")
    sources = [audited_source(path.parent, binding["ordinary"]["identity"]["source_sha256"])
               for path in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    catalogs = [source["catalog"] for source in sources if source["catalog"] is not None]
    check(catalogs and all(book == catalogs[0] for book in catalogs), "Provider returned inconsistent tool directories")
    app_only_fields = compare_catalog(active[SERVER], catalogs[0])
    budget = load(leaf / "BUDGET.json")
    check(budget["gate"]["cap"] == 12 and len(budget["requests"]) == budget["admitted"] == budget["forwarded"] == budget["returned"] == 2,
          "Preflight request denominator or admission differs")
    calls = [load(leaf / ("CLIENT_ACTION_%02d.json" % i)) for i in (1, 2)]
    proofs = [prove_call(call, frames, answers, times, sources, thread, budget) for call in calls]
    check(proofs[0]["provider_process"] == proofs[1]["provider_process"] and all(call["tool"] == LOCAL for call in calls),
          "Valid and mismatched references did not use the same production provider")
    media = [call["reply"]["content"] for call in calls]
    check(all(len(content) == 1 and content[0]["type"] == "text" for content in media), "This preflight unexpectedly delivered media")
    good, bad = (json.loads(content[0]["text"]) for content in media)
    good_args, bad_args = (call["arguments"] for call in calls)
    schema = active[SERVER][LOCAL]["inputSchema"]["properties"]
    comparison = good["bilateral_change"]
    native_binding = comparison["binding"]
    check(not calls[0]["reply"]["isError"] and good["status"] == "reviewed" and good["read_only"] and good["writes"] == 0
          and comparison["status"] == "sampled" and comparison["patch"]["denominator"] == 377
          and native_binding["before_file_sha256"] == config["review_file"]["sha256"]
          and native_binding["current_file_sha256"] == config["input_sha256"]
          and native_binding["session_id"] == good_args["session_id"] == schema["session_id"]["const"]
          and native_binding["reference_ref"] == good_args["reference_ref"] == schema["reference_ref"]["const"],
          "Valid App result lacks the paired native references or measured evidence")
    check(good_args["reference_ref"] != bad_args["reference_ref"] and {**bad_args, "reference_ref": good_args["reference_ref"]} == good_args
          and calls[1]["reply"]["isError"] and bad["status"] == "unknown" and bad["read_only"] and bad["writes"] == 0
          and bad["bilateral_change"] == {"status": "unknown", "reason": "opposite_eye_reference_mismatch_or_expired", "writes": 0},
          "Genuine wrong-reference reply did not reject comparison evidence")
    return {"status": "pass", "models": 0, "product": COMMIT, "thread_id": thread, "tools": list(TOOLS),
            "app_only_catalog_fields": app_only_fields, "effective_policy": route["tools"], "readback": proofs,
            "admitted": 2, "valid_comparison": {"current": native_binding["current_file_sha256"],
            "before": native_binding["before_file_sha256"], "reference_ref": native_binding["reference_ref"]},
            "invalid_reference": {"status": bad["status"], "reason": bad["bilateral_change"]["reason"]},
            "source_receipts": {name: pin(leaf / name) for name in ("RESULT.json", "LAUNCH_BINDING.json", "VISIBLE_CATALOG.json",
                                 "APP_CATALOG.json", "BUDGET.json", "OWNER_EXIT.json", "CLIENT_ACTION_01.json", "CLIENT_ACTION_02.json")},
            "app_wire": {name: pin(app / name) for name in ("TX.jsonl", "RX.jsonl", "RX_TIMES.jsonl")}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("leaf", type=Path)
    args = cli.parse_args()
    proof = gate(args.leaf)
    path = args.leaf / "GATE.json"
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(proof, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    print(json.dumps(pin(path)))
