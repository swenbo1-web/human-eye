"""Recheck the original engineering wire and native readbacks without rerunning an edit."""
from __future__ import annotations

from pathlib import Path
import sys

import engineering as e

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare import checked, pin, read, require, save


def compare_content(record, trace, resident, source):
    payload = e.normalize(record)
    if "content" not in payload:
        return payload
    body = payload["content"][0]["text"]
    raw = e.body(record)
    if "trace_id" in raw:
        require(trace is not None and raw["trace_id"] == trace["trace_id"], "unbound native request ID")
    if "binding" in raw and "runtime_source_sha256" in raw["binding"]:
        require(raw["binding"]["runtime_source_sha256"] == source, "unbound response source")
    if "capture_state" in body:
        state = body["capture_state"]
        generation = {k: state[k] for k in ("instance_id", "epoch", "revision")}
        require(generation in resident, "directory generation missing in native readback")
        state.pop("instance_id")
    if "request_trace" in body:
        stamp = body["request_trace"]
        require(all(stamp[k] == trace[k] for k in ("trace_id", "request_id")), "unbound status request ID")
        for k in ("trace_id", "request_id"):
            stamp.pop(k)
    if "runtime_identity" in body:
        identity = body["runtime_identity"]["identity_check"]
        require(identity["compatible"]
                and identity["actual"].pop("build_id") == "sha256:" + source
                and identity["actual"].pop("source_sha256") == identity["expected"].pop("source_sha256") == source,
                "unbound status source")
    if "context" in body and "runtime_source_sha256" in body["context"]:
        require(body["context"].pop("runtime_source_sha256") == source, "unbound relations source")
    return payload


def lane(reference, files, resident, source):
    file = checked(reference)
    result = read(file)
    pid = result["identity"]["service_pid"]
    require(result["status"] == "pass" and result["identity"]["handshake"]["source_sha256"] == source
            and read(checked(result["close"]))["clean"], "original lane identity or cleanup failed")
    audit = file.parent / "AUDIT.jsonl"
    files.append(pin(audit))
    traces = {}
    for row in e.entries(audit):
        if row["event"] == "request_trace":
            trace = row["trace"]
            key = trace["annotations"].get("mcp_request_id")
            if key is not None:
                require(key not in traces and row["pid"] == trace["pid"] == pid
                        and row["identity_check"]["compatible"]
                        and row["identity_check"]["actual"]["source_sha256"] == source, "wrong audit identity")
                traces[key] = trace
    packets, business = {}, 0
    for receipt in result["attempted"]:
        request, response = [read(checked(receipt[k])) for k in ("tx", "rx")]
        require(request["id"] == response["id"] == receipt["id"]
                and response == receipt["reply"] and receipt["read_ns"] > receipt["write_ns"], "wire mismatch")
        if request["method"] == "tools/call":
            business += 1
            require(request["params"]["name"] not in {"human_eye_transform", "human_eye_clearance_segment"},
                    "engineering attempted a write-capable tool")
        packets[receipt["id"]] = receipt
    for rec in result["rows"].values():
        require(rec == packets[rec["id"]], "row differs from originally archived wire")
    for name, proof in result["session_proof"].items():
        trace = traces[result["rows"][name]["id"]]
        require(proof["pid"] == pid and proof["session"] == trace["correlation"]["session_id"]
                and proof["trace_id"] == trace["trace_id"], "session proof does not bind live service")
    normalized = {k: compare_content(rec, traces.get(rec["id"]), resident, source)
                  for k, rec in result["rows"].items()}
    return result, normalized, business


def compare_case(key, item, installs):
    report_file = checked(item["receipt"])
    report = read(report_file)
    close = report["GUI_close"]
    require(close["status"] == "pass" and close["process_reaped"] and close["source_unchanged"]
            and close["owned_copy_unchanged"] and close["released_port"]["any_listener"] is False,
            "unclean private Blender lifecycle")
    initial = report_file.parent / "BEFORE.json"
    latest = report_file.parent / ("AFTER_EDIT.json" if key == "X3" else "AFTER.json")
    a, b = read(initial), read(latest)
    native_before, native_after = a.pop("resident"), b.pop("resident")
    residents = [entry["resource_generation"] for entry in (*native_before, *native_after)]
    if key == "C2":
        require(a == b, "native scene changed beyond ordinary read residency")
    files = [pin(initial), pin(latest), pin(report_file)]
    replies = {}
    for label, ref in report["services"].items():
        arm = label.partition("_dedicated")[0]
        replies[label] = lane(ref, files, residents, installs[arm]["source_sha256"])
        files.append(ref)
    old, new = [replies[x][0]["catalog"] for x in ("original", "candidate")]
    require(new[:-1] == old and len(old) == 5 and new[-1]["name"] == e.NEAREST, "original catalog changed")
    for old_label, new_label in (("original", "candidate"), ("original_dedicated", "candidate_dedicated")):
        if old_label not in replies:
            continue
        left, right = replies[old_label][1], replies[new_label][1]
        require(all(left[x] == right[x] for x in set(left) & set(right)), "existing tool success or error changed")
    if key == "X3":
        original_dedicated, candidate_dedicated = [replies[x][0]["catalog"]
                                                   for x in ("original_dedicated", "candidate_dedicated")]
        require(original_dedicated == candidate_dedicated and len(original_dedicated) == 2
                and new[-1] == next(tool for tool in original_dedicated if tool["name"] == e.NEAREST),
                "dedicated catalog or original alias description changed")
    candidate_result, candidate_body, _ = replies["candidate"]
    for label, legacy in (("alias_name", "nearest_name"), ("alias_id", "nearest_id")):
        require(candidate_body[label] == candidate_body[legacy], "candidate alias differs from actual ordinary call")
    scene_change = candidate_result["edit"]
    proof = candidate_result["session_proof"]
    explicit = [v["session"] for name, v in proof.items() if name.startswith(("nearest_", "ordinary_"))]
    alias = [v["session"] for name, v in proof.items() if name.startswith("alias_")]
    require(set(explicit) == {e.EXPLICIT} and len(set(alias)) == 1 and alias[0] != e.EXPLICIT,
            "default or explicit session assignment changed")
    if key == "X3":
        for label in ("pre", "post", "rpc"):
            checked(scene_change[label])
        require(scene_change["one_object_translation_confirmed"]
                and proof["alias_repeated_before_edit"]["task_work"]["result_cache_hit"]
                and not proof["alias_first_after_edit"]["task_work"]["result_cache_hit"]
                and proof["alias_first_after_edit"]["task_work"]["kernel_calls"] > 0
                and candidate_body["alias_first_after_edit"] == candidate_body["ordinary_after_edit"],
                "single edit provenance or refresh incorrect")
    return {"status": "pass", "receipt": pin(report_file), "artifact_checks": files,
            "direct_stdio_lanes": len(replies), "tool_requests": sum(x[2] for x in replies.values()),
            "native_resident_before_after": [len(native_before), len(native_after)],
            "sessions": proof, "edit": scene_change}


def main():
    original = e.RAW / "attempt_001" / "RESULT.json"
    data = read(original)
    scope_file = checked(data["scope"])
    scope = read(scope_file)
    require(data["status"] == "fail" and data["model_turns"] == 0 and scope["direct_production_stdio"],
            "wrong original engineering attempt")
    failure_labels = {key: read(checked(item["receipt"]))["failure"].splitlines()[-1]
                      for key, item in data["cases"].items()}
    require(failure_labels == {"X3": "ValueError: public parity failed: old read or error: directory",
                              "C2": "ValueError: partial fixture changed during read-only checks"},
            "different original failure requires investigation")
    cases = {key: compare_case(key, item, scope["installs"]) for key, item in data["cases"].items()}
    return save(e.RAW / "recovery_root_001" / "RESULT.json", {
        "status": "pass", "model_turns": 0, "scope": pin(scope_file), "cases": cases,
        "original_failed_aggregate": pin(original), "original_failure_labels": failure_labels,
        "direct_calls_repeated": 0, "native_edit_repeated": 0, "source": pin(__file__),
    })


if __name__ == "__main__":
    print(main())
