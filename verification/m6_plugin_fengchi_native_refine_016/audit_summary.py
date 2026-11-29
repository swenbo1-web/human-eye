"""Summarize clocks and technical outcomes without exposing any appearance judgement."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_capture import ROOT, pin, read, save
from audit_versions import Snapshot, checked, compare_target, domain


def summary(attempt, interaction, fixture):
    leaf = read(attempt)
    raw = read(interaction) if interaction else None
    initial = leaf.get("audit_initial")
    terminal = leaf.get("audit_final")
    versions = None
    if initial and terminal and initial["status"] == terminal["status"] == "captured":
        a, b = (Snapshot(checked(stage["receipt"])) for stage in (initial, terminal))
        target = read(checked(fixture["survey"]))["survey"]["object"]
        mask = domain(checked(fixture["protected_domain"]["data"]), "near_target_eye", a.meshes[target]["mesh"]["vertices"])
        versions = compare_target(a, b, target, mask)
    start = raw["posted_ns"] if raw else None
    calls = raw["calls"] if raw else []
    user_visible = next((c for c in calls if c["app_direct_image_blocks"]), None)
    native_actions = [c for c in calls if c.get("raw") and c["server"] == "blender_native"]
    observations = [c for c in calls if c.get("raw") and c["server"] == "human_eye_observe"]
    duration_native = sum(c["raw"]["native_rx_ns"] - c["raw"]["request_ns"] for c in native_actions)
    observe_cost = [read(checked(c["raw"]["observer_clock"])) for c in observations if c["raw"].get("observer_clock")]
    usage = raw["token_usage"][-1]["tokenUsage"]["total"] if raw and raw["token_usage"] else None
    usage_summary = None
    if usage:
        usage_summary = {"input": usage["inputTokens"], "cached_input": usage["cachedInputTokens"],
                         "uncached_input": usage["inputTokens"]-usage["cachedInputTokens"],
                         "output": usage["outputTokens"], "is_observed_terminal_usage": bool(raw["terminal_ns"])}
    app_end = leaf.get("app_close") or {}
    technical = {"handoff_artifact_seen": leaf.get("delivery"), "app_exit_code": app_end.get("exit_code"),
                 "application_failure": leaf.get("app_cleanup_failure"), "source_changes_at_terminal": versions,
                 "connector_failure": leaf.get("connector_receipt_failure"),
                 "owned_gui_reaped": (leaf.get("blender_close") or {}).get("process_reaped")}
    if raw:
        audited_rows = raw.get("versions", {}).get("rows", [])
        shadow_wall = sum(row.get("own_capture_wall_ns", 0) for row in audited_rows)
        shadow_cpu = sum(row.get("snapshot_blender_cpu_ns") or 0 for row in audited_rows)
    else:
        shadow_wall = shadow_cpu = None
    posted = leaf.get("observed_turn_submissions")
    return {"attempt": pin(attempt), "slot": leaf["slot"], "as_run_status": leaf["status"], "model_submissions": posted,
            "interpretation": "technical only; no aesthetic vote or arm mapping",
            "interaction": pin(interaction) if interaction else None, "usage": usage_summary,
            "wall_ns_including_startup_and_actual_cleanup": leaf["end_ns"] - leaf["began_ns"],
            "public_turn_elapsed_ns": (raw["terminal_ns"]-start if start is not None and raw["terminal_ns"] else None),
            "first_actual_typed_tool_image_delivery_ns": user_visible["app_received_ns"]-start if start is not None and user_visible else None,
            "drawn_clarity_not_inferred_from_image_format": True, "ordinary_tool_reply_wall_ns_sum": duration_native,
            "observer_actual_loopback_wall_ns_sum": sum(clock["end_ns"]-clock["begin_ns"] for clock in observe_cost),
            "audit_after_execute_tcp_wall_ns_sum": shadow_wall, "audit_after_execute_blender_cpu_ns_sum": shadow_cpu,
            "images_emitted_count": sum(len(call.get("images", [])) for call in calls),
            "unique_image_sha_count": len({im["native_png_or_jpeg"]["sha256"] for call in calls for im in call.get("images", [])}),
            "image_bytes": sum(im["native_png_or_jpeg"]["bytes"] for call in calls for im in call.get("images", [])),
            "native_text_bytes": sum(call.get("native_content_text_bytes", 0) for call in calls),
            "actual_app_projection_bytes": sum(call["app_projection_bytes"] for call in calls),
            "actual_tool_text_or_protocol_errors": sum(bool(call.get("actual_error")) for call in calls),
            "provider_fee_disclosed": None, "technical": technical}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--interaction", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    fixture = ROOT / "fixtures/private/BASELINE.json"
    measurement = summary(args.attempt, args.interaction, read(fixture))
    save(args.out, {"source": pin(__file__), "source_fixture": pin(fixture), **measurement})
    print(pin(args.out))


if __name__ == "__main__":
    main()
