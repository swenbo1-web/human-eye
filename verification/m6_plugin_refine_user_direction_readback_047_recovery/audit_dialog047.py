"""Recompute the closed 047 TaskDialog receipt without starting any owned host."""

import argparse
import ast
import json
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_plugin_refine_user_direction_readback_047"))
from audit_readonly047 import actual_host_qa, assert_normal_reads, check, load, original_call, pin, validate_snapshots, verified

TITLE = "风持 V21 · 眼下主皮肤"
BUTTONS = {1000: ("outward", "表面向外提拉"), 1001: ("observe_only", "只观察／方向未定")}


def common_readback(leaf, admission):
    cfg = load(verified(admission["cfg"]))
    check(cfg["local_refine"]["direction_readback"] is True and admission["triangle"] == 50570
          and admission["trial_limits"]["strengths"] == ["subtle", "light"]
          and not list((leaf / "delivery").glob("*.blend*")), "Dialog permissions or delivery state changed")
    snapshots = ["BEFORE", "BOUND"]
    if (leaf / "READBACK_DURING_USER_CHOICE.json").is_file():
        snapshots.append("DURING_USER_CHOICE")
    snapshots.append("USER_OR_PROTOCOL_FINAL")
    native = validate_snapshots(leaf, admission, snapshots)
    connections, tags, began, ended = assert_normal_reads(leaf, admission, candidate=True, expect_archived_refusals=False)
    owner_path = leaf / "OWNER_EXIT.json"
    owner = load(owner_path)
    callback, port, stop = owner["GUI_close_callback"], owner["released_port"], owner["schedule_receipt"]
    check(native["BEFORE"]["sample_after_ns"] <= began <= ended <= native[snapshots[-1]]["sample_after_ns"]
          <= callback["at_ns"] <= port["observed_ns"], "Native before, ordinary service and shutdown clocks disagree")
    check(owner["status"] == "pass" and owner["exit_code"] == 0 and owner["process_reaped"] and not owner["forced"]
          and owner["source_unchanged"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
          and admission["owner_pid"] == owner["pid"] == callback["pid"] == port["expected_pid"] == stop["endpoint"]["pid"]
          and stop["endpoint"]["port"] == port["port"] and callback["stopped"]
          and not port["rows"] and not port["any_listener"] and not port["owned_listener"]
          and load(verified(stop["tx"])) == stop["request"] and load(verified(stop["rx"])) == stop["response"],
          "Shutdown did not close the actual owned native socket and process")
    return {"status": "actual_ordinary_read_only_invariants_pass", "native": native, "ordinary_connections": connections,
            "admission": pin(leaf / "ADMISSION.json"), "raw_matched_control_packets": tags, "owner_exit": pin(owner_path),
            "shape_key_writes": 0, "trial_attempts": 0, "scene_renders": 0, "delivery_files": 0,
            "native_setup_ns": admission["ready_ns"] - admission["began_ns"], "tool_window_ns": ended - began,
            "final_close_ns": owner["elapsed_ns"], "owned_prepare_to_port_release_ns": port["observed_ns"] - admission["began_ns"]}


def check_display(leaf, admission, scope, ready, armed, window):
    native_proof = load(leaf / "NATIVE_DIALOG_START.json")
    source_pin = load(leaf / "DIALOG_ADAPTER_SOURCE.json")
    matched = [ast.literal_eval(node.value) for node in ast.parse(native_proof["request"]["params"]["code"]).body
               if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
               and node.targets[0].id == "code"]
    check(matched == [verified(source_pin).read_text(encoding="utf8")], "Native dialog started with a different adapter")
    check(ready["source"] == "native_windows_task_dialog_in_private_blender" and ready["read_only"]
          and load(leaf / "WINDOW_SHOWN.json") == window and window["pid"] == admission["owner_pid"]
          and window["hwnd"] > 0 and window["ui_thread"] > 0 and "只读" in window["title"]
          and window["button_options"] == {str(key): value[1] for key, value in BUTTONS.items()},
          "Owned dialog presentation differs from the normal bound scope")
    gate = load(leaf / "OPERATOR_VERIFIED_VISIBLE.json")
    pixel = load(leaf / "WINDOW_COMPOSITOR.json")
    uia = load(leaf / "DIALOG_UI_AUTOMATION.json")
    png = pin(leaf / "WINDOW_COMPOSITOR.png")
    check(all(record["hwnd"] == window["hwnd"] and record["pid"] == window["pid"] for record in (gate, pixel, uia))
          and pixel["ui_thread"] == window["ui_thread"] and pixel["source"] == "Windows.Graphics.Capture exact HWND"
          and gate["response_to_WM_NULL"] and gate["ordinary_state"] == "undecided" and gate["scope"] == scope
          and gate["scope_ref"] == scope["scope_ref"] and gate["screenshot_sha256"] == png["sha256"]
          and gate["visual_check"] == [TITLE, *(value[1] for value in BUTTONS.values())]
          and uia["read_only"] and window["shown_ns"] <= pixel["at_ns"] <= gate["at_ns"] < ready["accept_until_ns"],
          "Pixel evidence or UI inspection is detached from the real native dialog")
    controls = {row["automationId"]: row for row in uia["controls"]}
    check(len(controls) == len(uia["controls"]) and controls["MainInstruction"]["name"] == TITLE
          and "不会提拉、修改或保存模型" in controls["ContentText"]["name"]
          and f"登记源面 {scope['source_triangle']}" in controls["ContentText"]["name"]
          and "修前基准 · 轻微档和轻档" in controls["ContentText"]["name"], "Dialog text changed scope or read-only notice")
    with Image.open(verified(png)) as image:
        check(image.format == "PNG" and image.size == (pixel["width"], pixel["height"])
              and pixel["stride"] >= image.width * 4, "Compositor frame dimensions changed")
        luminance = image.convert("L")
        links = {}
        left, top, right, bottom = window["rect"]
        for key, (_choice, caption) in BUTTONS.items():
            control = controls[f"CommandLink_{key}"]
            x0, y0, x1, y1 = control["rect"]
            check(control["name"] == caption and control["enabled"] and not control["offscreen"]
                  and control["owner"] == window["pid"] and left <= x0 < x1 <= right and top <= y0 < y1 <= bottom,
                  "A registered choice was not actually enabled inside the captured window")
            crop = luminance.crop((x0-left, y0-top, min(x1-left, image.width), min(y1-top, image.height)))
            histogram = crop.histogram()
            check(sum(histogram[:128]) > 20 and sum(histogram[220:]) > 100, "Choice region is blank or not in the compositor frame")
            links[str(key)] = {"caption": caption, "dark_pixels": sum(histogram[:128]), "rect": control["rect"]}
    return {"native_start": armed["receipt"], "adapter": source_pin, "ready": pin(leaf / "READY_FOR_USER.json"),
            "window": pin(leaf / "WINDOW_SHOWN.json"), "pixels": png, "capture": pin(leaf / "WINDOW_COMPOSITOR.json"),
            "accessibility": pin(leaf / "DIALOG_UI_AUTOMATION.json"), "onsite_pixel_review": pin(leaf / "OPERATOR_VERIFIED_VISIBLE.json"),
            "buttons": links, "presentation_verified_ns": gate["at_ns"]}


def audit_dialog(leaf):
    admission = load(leaf / "ADMISSION.json")
    report = common_readback(leaf, admission)
    tags = report["raw_matched_control_packets"]
    window_ready = load(leaf / "READY_FOR_USER.json")
    window = window_ready["window"]
    initial = original_call(tags, "NO_CHOICE_BEFORE", "undecided")
    ready = original_call(tags, "ORDINARY_READY_FOR_SELECTION", "undecided")
    scope = ready["binding"]
    arm = actual_host_qa(leaf, "NATIVE_DIALOG_START", admission["owner_pid"])
    armed = arm["original_value"]
    bound = load(leaf / "READBACK_BOUND.json")["scope"]
    check(initial["event"] is None and ready["event"] is None and ready == window_ready["ordinary_ready"]
          and scope == initial["binding"] == armed["scope"] and ready["ui"]["version"] == armed["version"]
          and scope["scope_ref"] == bound["scope_ref"] and scope["preview_ref"] is None
          and scope["session_id"] == admission["session"] and scope["object"] == admission["object"]
          and scope["source_triangle"] == admission["triangle"] and scope["frame"][1:3] == admission["frame"]
          and scope["base_geometry_sha256"] == scope["current_geometry_sha256"]
          and initial["read_at_ns"] <= armed["at_ns"] <= window["shown_ns"] <= ready["read_at_ns"],
          "Normal scope, native dialog, or scene source differs")
    display = check_display(leaf, admission, scope, window_ready, arm, window)
    poll = sorted((row for tag, row in tags.items() if tag.startswith("READ_USER_POLL_")),
                  key=lambda row: row["clock_value"]["start_ns"])
    check(bool(poll) and all(not row["is_error"] and row["args"]["scope_ref"] == scope["scope_ref"]
                             and row["args"]["session_id"] == scope["session_id"] for row in poll), "Ordinary poll scope drifted")
    native_path = leaf / "DIALOG_NATIVE_RESULT.json"
    native = load(native_path)
    aggregate = load(leaf / "RESULT.json")
    check(native == aggregate["native_dialog"] and native["window"] == window and native["version"] == armed["version"]
          and native["result"] == 0, "The native return differs from the shown TaskDialog")
    event = native["click"]
    user = {"status": "no_native_selection_received", "native_choices": 0, "ordinary_polls": len(poll),
            "native_dialog_result": pin(native_path), "human_source": "requires_separate_planning_correlation"}
    if event is None:
        check(aggregate["status"] == "no_actual_choice" and native["button"] not in BUTTONS
              and all(row["body"]["event"] is None for row in poll)
              and not any(tag.startswith("REUSE_") for tag in tags), "No-choice slot contained a usable native choice")
    else:
        verify_selected(user, poll, tags, native, display, window_ready, report["native"], aggregate)
    report.update(dialog_display=display, dialog_readback=user, user_selection_status=user["status"])
    return report


def verify_selected(user, poll, tags, native, display, ready, snapshots, aggregate):
    event = native["click"]
    choice, _ = BUTTONS[native["button"]]
    window, initial = ready["window"], ready["ordinary_ready"]
    received, = [row for row in poll if row["body"]["event"] is not None]
    response = received["body"]
    check(received is poll[-1] and received["synthetic_metadata"] is None and response["event"] == event
          and response["binding"] == initial["binding"] and response["state"] == event["choice"] == choice
          and response["direction"] == ("surface_outward" if choice == "outward" else None)
          and response["operation"] == ("lift_dent" if choice == "outward" else None)
          and event["source"] == "blender_native_dialog_input" and len(event["id"]) == 32
          and event["version"] == native["version"] == response["ui"]["version"]
          and event["dialog_hwnd"] == window["hwnd"] and event["dialog_button_hwnd"] > 0
          and event["window"] == initial["ui"]["window"] == response["ui"]["window"]
          and event["dialog_button_id"] == native["button"] and response["allowed_strengths"] == ["subtle", "light"]
          and display["presentation_verified_ns"] <= event["at_ns"] < ready["accept_until_ns"]
          and event["at_ns"] <= native["closed_ns"] <= response["read_at_ns"] <= received["clock_value"]["received_ns"]
          and aggregate["first_selection"] == response and not aggregate["human_action_verified"],
          "Native button callback, ordinary first response, or source provenance did not pair")
    same = {}
    for strength in ("subtle", "light"):
        tag = f"REUSE_{strength.upper()}"
        current = original_call(tags, tag, choice)
        check(current["event"] == event and current["binding"] == response["binding"]
              and current["requested_strength"] == strength and current["read_at_ns"] >= response["read_at_ns"],
              "Same valid native choice did not persist across a legal read-only strength change")
        same[strength] = tags[tag]["rxmark"]
    check(received["clock_value"]["received_ns"] <= snapshots["DURING_USER_CHOICE"]["sample_after_ns"]
          <= tags["REUSE_SUBTLE"]["clock_value"]["start_ns"] and not tags["MEASURE_STILL_AVAILABLE"]["is_error"],
          "Native intermediate state or subsequent lawful measure not independently shown")
    user.update(status="native_choice_verified_awaits_human_corroboration", native_choices=1, selected=choice,
                event=event, first_ordinary_read=received["rxmark"], same_choice_strength_reads=same,
                first_ordinary_latency_ns=received["clock_value"]["received_ns"] - event["at_ns"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("leaf", type=Path)
    args = cli.parse_args()
    report = audit_dialog(args.leaf)
    with (args.leaf / "INDEPENDENT_AUDIT.json").open("x", encoding="utf8", newline="\n") as target:
        json.dump(report, target, ensure_ascii=False, allow_nan=False, indent=2)
        target.write("\n")
