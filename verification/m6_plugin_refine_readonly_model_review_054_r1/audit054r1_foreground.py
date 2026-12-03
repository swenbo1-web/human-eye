"""Check the foreground answer's separate registered observation and failed view."""
from pathlib import Path

from audit054r1 import ROOT, direct, frames, pin, read, require, wire, write


def submitted_body(leaf, anchor):
    receipt = anchor["relay"]
    candidates = list((leaf / "service_wire").glob("*/OUT.jsonl"))
    product, = [doc for doc in candidates if read(doc.with_name("SPAWN.json"))["wrapper"] == receipt["wrapper_pid"]]
    marked, row = next((mark, row) for mark, row in direct.wire(product)
                       if str(row.get("id")) == str(receipt["request_id"]))
    require(marked["sha256"] == receipt["reply_sha256"], "read differs from closed actual provider wire")
    original = wire._packet_body(row["result"])
    origin = anchor["request_origin"]
    for clock, event in frames(leaf / "app_protocol"):
        metadata = event.get("params") or {}
        item = metadata.get("item") or {}
        if ((metadata.get("threadId"), metadata.get("turnId"), item.get("call_id"))
                != (origin["thread_id"], origin["turn_id"], origin["model_call_id"])
                or event.get("method") != "rawResponseItem/completed"
                or item.get("type") not in {"custom_tool_call_output", "function_call_output"}):
            continue
        output = item.get("output", [])
        text = output if isinstance(output, str) else "\n".join(part.get("text", "") for part in output)
        require(original in wire._objects(text), "entire structured product report not found in exact model input")
        return original, {"app_raw_input": clock, "model_call": origin["model_call_id"],
                          "provider_file": pin(product), "provider_frame": marked}
    raise ValueError("No same-turn App receipt for the genuine provider response")


if __name__ == "__main__":
    directory = ROOT / "audit"
    source = directory / "S03_ASSOCIATED_001.json"
    note = read(source)
    case = ROOT / "formal" / "formal_001" / "s03"
    calls = note["actual_calls"]
    view, = [row for row in calls if row["op"] == "view_preview"]
    view_body, view_bytes = submitted_body(case, view)
    measure, = [row for row in calls if row["args"].get("profile_detail") == "opposite_eye"]
    response, world_bytes = submitted_body(case, measure)
    live = response["opposite_eye_comparison"]
    require(view_body["error"] == "ValueError: local_refine_visual_independent_renderer_failed"
            and not view_body["executed"] and not view_body["connector_state_write_committed"], "unproved preview failure")
    worker, = list((case / "delivery").glob(".local_refine_views/**/RENDER_PROCESS.json"))
    worker_log = worker.with_name("RENDER.log")
    ended = read(worker)
    require(ended["exit_code"] == 21 and ended["reaped"] and ended["profile_removed"] and not ended["timed_out"]
            and ended["snapshot_sha256"] == note["scene"]["source_pair"]["comparison"]["sha256"]
            and "ValueError: local_refine_visual_independent_state_not_verified" in worker_log.read_text("utf-8"),
            "cannot prove actual background render fail-closed")
    first = live["section"]["reference"]
    target = live["section"]["target"]
    native = read(Path(note["scene"]["physical_foreground"]["current"]["path"]))
    require(first["reason"] == "foreign_first_layer" and first["foremost_owner"].rstrip("#") == native["foregound"]
            and first["source_triangle"] == native["with_foreground"]["reference"]["face"] == 0
            and live["binding"]["file_sha256"] == note["scene"]["source_pair"]["selected"]["sha256"]
            and live["binding"]["reference_ref"] == measure["args"]["reference_ref"] and live["writes"] == 0,
            "independent obstruction evidence does not bind to actual source or native layer")
    patch = live["patch"]
    held = live["registration"]["held_out_lower_rim_residuals_px"]
    require(round(target["center_sag_mm"], 3) == .057 and round(target["lowest_relative_height_mm"], 3) == -.232
            and round(target["lowest_offset_toward_temple_mm"], 3) == .565
            and round(target["nasal_crest"]["offset_from_center_mm"], 2) == -1.12
            and round(target["nasal_crest"]["outward_above_own_chord_mm"], 3) == .141
            and (patch["valid"], patch["total"], round(100*patch["coverage"], 1)) == (248, 377, 65.8)
            and all(row[1] == 0 for row in patch["paired_valid_rows"] if row[0] >= 1)
            and [round(v, 2) for v in (min(held), max(held))] == [1.63, 2.21], "reported standalone measurements differ from live intake")
    write(directory / "S03_SEPARATE_SCOPE_001.json", {"status": "pass", "formal_association": pin(source),
          "registered_read": {**world_bytes, "provider_sequence": measure["relay"]["sequence"], "actual_intake_body": response,
                              "claim_scope": "Foreground is first at a registered reference-line interval, with independently observed current-side sagittal measurements and current bilateral sample coverage. This does not establish paired changes or locate an anatomical injury."},
          "failed_preview": {**view_bytes, "actual_intake_body": view_body, "worker": pin(worker), "log": pin(worker_log),
                             "request": pin(worker.with_name("RENDER_REQUEST.json")), "actual_background_workers": 1,
                             "successfully_rendered_pngs": 0, "pngs_received_by_model": note["actual_model_png_count"],
                             "exit_code": ended["exit_code"], "worker_wall_ns": ended["background_wall_ns"],
                             "worker_reason": "local_refine_visual_independent_state_not_verified",
                             "cause_granularity": "Worker guard combines geometry, appearance and archive identity. The receipt does not identify which specific term failed."}})
