"""Index real 096 tool receipts and exits without reopening a formal slot."""
from ordinary096 import ROOT, ensure, pin, put, read


def summarize(path):
    leaf = path.parent
    info = read(path)
    owner = info["owned_close"]
    closed = read(leaf / "production/CLOSED.json")
    ensure(owner["process_reaped"] and not owner["released_port"]["any_listener"]
           and info["asset_unchanged"] and closed["reader_closed"], "Unreaped or changed ordinary source")
    calls = []
    for result in sorted(leaf.glob("*.json")):
        row = read(result)
        if not isinstance(row, dict) or not {
                "tool", "request", "wall_ns", "is_error", "value", "images", "rpc_id"} <= row.keys():
            continue
        body = row["value"]
        calls.append({"rpc_id": row["rpc_id"], "op": row["request"]["op"], "elapsed_ns": row["wall_ns"],
                      "status": body.get("status"), "reason": body.get("reason", body.get("error")),
                      "images": len(row["images"]), "error": row["is_error"], "wire": pin(result)})
    record = {"result": pin(path), "status": info["status"], "whole_slot_ns": info["wall_ns"],
              "tool_calls": sorted(calls, key=lambda item: item["rpc_id"]), "case": info["case"],
              "blender_exit": owner["exit_code"], "released": owner["released_port"],
              "actual_stdio_close": pin(leaf / "production/CLOSED.json")}
    if info.get("exception"):
        record["first_failure"] = info["exception"]
        record["stdio_stderr"] = pin(leaf / "production/STDERR.txt")
    if info["status"] == "trial_preview_refused":
        sharp = info["preview"]["value"]
        prepared = info["prepare"]["value"]
        authority = read(leaf / "TRIAL_AUTHORITY_WITHHELD.json")
        previewed = read(leaf / "TRIAL_PREVIEW.json")
        ensure(prepared["next_request"] == previewed["request"] and authority["is_error"]
               and not authority["value"]["host_mutation_started"] and previewed["request"]["authorize"] is True,
               "Tool-confirmed authority sequence differs from actual production calls")
        record.update(requested_total_mm=prepared["sum_max_mm"], requested_peak_mm=prepared["vertex_max_mm"],
                      candidate_scope_vertices=len(prepared["licensed_native_vertices"]),
                      observed_crossing_vertices_in_scope=prepared["crossing_vertices_within_license"],
                      sampled_before_fit=len(sharp["baseline_samples"]), repair_phase=sharp["stopped_phase"],
                      real_layer_temporarily_created=sharp["layer_created_temporarily"],
                      actual_saved=sharp["saved"], native_restored_exact=info["restored"],
                      native_preview_ns=sharp["native_wall_ns"], public_preview_ns=previewed["wall_ns"])
    return record


if __name__ == "__main__":
    summaries = [summarize(path) for path in sorted((ROOT / "engineering").glob("*/*/RESULT.json"))]
    print(put(ROOT / "engineering/ORDINARY_096.json", {"cycle": ROOT.name, "slots": summaries,
              "actual_scene_requests_total": sum(len(row["tool_calls"]) for row in summaries)}))
