"""Exercise a private Blender direction panel and preserve the actual ordinary wire."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
from time import sleep
import traceback

import run047 as run

SLOT = "_human_eye_direction_readback_047"
PANEL = "Human Eye 047"
WINDOW_TITLE = "Human Eye 047 — 风持眼下（只读演示）"
TITLE = "风持 V21 · 眼下主皮肤"
LABELS = ["表面向外提拉", "只观察／方向未定", "撤回方向选择"]


def qa(info, tag, code):
    prefix = f"import bpy, json\nfrom time import perf_counter_ns\nrecord = bpy.app.driver_namespace[{SLOT!r}]\n"
    text = run.BASE.gui_qa(info["owner"], tag, prefix + code, info["leaf"])
    receipt = next(row.split("EVIDENCE_047=", 1)[1] for row in text.splitlines() if row.startswith("EVIDENCE_047="))
    return json.loads(receipt)


def native_window(info):
    """Only expose the new QA Blender window, leaving other windows untouched."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    owner_pid = info["owner"].pid
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.SetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPCWSTR)
    user32.SetWindowTextW.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT)
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindow.argtypes = (wintypes.HWND, wintypes.UINT)
    user32.GetWindow.restype = wintypes.HWND
    windows = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user32.EnumWindows.restype = wintypes.BOOL

    @callback_type
    def find(hwnd, _):
        process = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process))
        if process.value == owner_pid:
            title = ctypes.create_unicode_buffer(256)
            kind = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            user32.GetClassNameW(hwnd, kind, 256)
            rect = wintypes.RECT()
            has_rect = user32.GetWindowRect(hwnd, ctypes.byref(rect))
            windows.append({
                "hwnd": int(hwnd), "class": kind.value, "title": title.value,
                "rect": [rect.left, rect.top, rect.right, rect.bottom] if has_rect else None,
                "owner": user32.GetWindow(hwnd, 4),
            })
        return True

    enumerated = bool(user32.EnumWindows(find, 0))
    main_windows = [row for row in windows if row["rect"] and not row["owner"]
                    and row["rect"][2] - row["rect"][0] >= 200
                    and row["rect"][3] - row["rect"][1] >= 120
                    and ("blender" in row["title"].lower() or "ghost_windowclass" in row["class"].lower())]
    run.put(info["leaf"] / "WINDOW_ENUMERATION.json",
            {"pid": owner_pid, "ok": enumerated, "owned": windows, "main": main_windows})
    run.need(enumerated and len(main_windows) == 1,
             "The active Windows desktop lacks one identifiable private Blender window")
    hwnd = main_windows[0]["hwnd"]
    run.need(bool(user32.SetWindowTextW(hwnd, WINDOW_TITLE)), "Could not name the owned Blender window")
    width = min(1250, user32.GetSystemMetrics(0) - 40)
    height = min(820, user32.GetSystemMetrics(1) - 70)
    run.need(width >= 650 and height >= 500 and
             bool(user32.SetWindowPos(hwnd, 0, 16, 24, width, height, 0x0040)),
             "Could not display the owned Blender window")
    box = wintypes.RECT()
    title = ctypes.create_unicode_buffer(256)
    run.need(user32.IsWindowVisible(hwnd) and user32.GetWindowRect(hwnd, ctypes.byref(box))
             and user32.GetWindowTextW(hwnd, title, 256) and title.value == WINDOW_TITLE,
             "The isolated window did not become visible with the correct title")
    return {"pid": owner_pid, "hwnd": int(hwnd), "title": title.value,
            "rect": [box.left, box.top, box.right, box.bottom], "shown_ns": run.now()}


def sidebar(info, tag):
    return qa(info, tag, """
manager = bpy.context.window_manager
window, = manager.windows
areas = [a for a in window.screen.areas if a.type == 'VIEW_3D']
area = max(areas, key=lambda a:a.width*a.height)
area.spaces.active.show_region_ui = True
region, = [r for r in area.regions if r.type == 'UI']
available = hasattr(region, 'active_panel_category')
if available:
    try:
        region.active_panel_category = 'Human Eye 047'
    except (TypeError, AttributeError, RuntimeError):
        pass
area.tag_redraw()
print('EVIDENCE_047='+json.dumps({'visible_sidebar':area.spaces.active.show_region_ui,
    'area_size':[area.width,area.height], 'viewport_category':getattr(region,'active_panel_category',None),
    'native_window':str(window.as_pointer()),'panel_registered':hasattr(bpy.types,'HUMAN_EYE047_PT_direction'),
    'scope':record['binding'],'options':['outward','observe_only','revoked'],'at_ns':perf_counter_ns()}))
""")


def simulate(info, tag, choice):
    return qa(info, tag, f"""
record["event"]={{"id":"synthetic-{tag}", "source":"synthetic_host_control",
    "choice":{choice!r},"at_ns":perf_counter_ns(),"window":record["window"],"version":record["version"],
    "event_type":None,"event_value":None}}
print('EVIDENCE_047='+json.dumps(record["event"]))
""")


def invalid_controls(info, client, ref, allowed, event):
    wrong_ref = dict()
    old_scope_state = run.read(run.ROOT.with_name("M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
                               / "runtime/formal_001/s02/POST_SLOT.json")
    old_preview = next(iter(old_scope_state["drafts"]))
    invalid = {
        "OLD_SCOPE": {"scope_ref": "local-refine-scope:independent-historical-fixture"},
        "OLD_DRAFT": {"scope_ref": ref, "preview_ref": old_preview},
        "OUTSIDE_ALLOWED_LEVEL": {"scope_ref": ref, "strength": "moderate"},
    }
    for tag, args in invalid.items():
        body, refused = client.call(tag, run.TOOL, {"op": run.READ_DIRECTION, "session_id": run.SESSION, **args})
        run.need(not refused and body["state"] == "undecided" and body["event"] is None
                 and body["direction"] is None and not body["execution_authority"], "Invalid request read a direction")
        wrong_ref[tag] = body["reason"]
    body, refused = client.call("OTHER_SESSION", run.TOOL, {"op": run.READ_DIRECTION,
                                "session_id": "local-refine-foreign", "scope_ref": ref})
    run.need(refused and body["status"] == "error", "A different ordinary session read the choice")
    wrong_ref["OTHER_SESSION"] = body["error"]
    same = run.direction(client, ref, "ORIGINAL_STILL_VALID", state="outward")
    run.need(same["event"] == event and same["allowed_strengths"] == allowed, "Invalid callers changed the real scope")
    return wrong_ref


def test_protocol(info, client, region, bound):
    scope = bound["scope_ref"]
    initial = run.direction(client, scope, "SYNTHETIC_START_NO_CHOICE", state="undecided")
    execute = qa(info, "EXEC_DEFAULT_NO_CHOICE", """
r=bpy.ops.human_eye047.direction_choice('EXEC_DEFAULT',choice='outward',version=record['version'])
print('EVIDENCE_047='+json.dumps({'operator_return':sorted(r),'event':record['event']}))
""")
    run.need(execute == {"operator_return": ["CANCELLED"], "event": None}, "Programmatic execution activated choice")
    event = simulate(info, "OUTWARD_FIXTURE", "outward")
    for strength in initial["allowed_strengths"]:
        body = run.direction(client, scope, "REUSE_FIXTURE_" + strength.upper(), state="outward", strength=strength)
        run.need(body["event"] == event and body["binding"] == initial["binding"] and not body["execution_authority"],
                 "A simulated read lost its source or changed scope")
    invalid = invalid_controls(info, client, scope, initial["allowed_strengths"], event)
    other_region, error = client.call("OBSERVE_OTHER_FACE", "human_eye_scene_observe", {
        "session_id": run.SESSION, "response_detail": "full", "include_image": False,
        "query": {"mode": "source_region", "region": {"object": {"name": info["registration"]["object_name"]},
             "source_triangle_indices": [info["registration"]["source_triangle"]+1]},
             "reference": {"name": info["registration"]["object_name"]}, "requested_facts": ["surface_proximity"]}})
    run.need(not error and other_region["region_ref"]["source_triangle_indices"] != region["source_triangle_indices"],
             "No actual different native region")
    wrong = run.BASE.scope_request(other_region["region_ref"], info["registration"])
    bad, error = client.call("BIND_WRONG_ACTUAL_FACE", run.TOOL, {"op":"bind", "session_id":run.SESSION,
                                                           **wrong, "goal":"lift_dent"})
    run.need(error and bad["status"] == "error", "Another actual face replaced the registered region")
    for choice in ("observe_only", "revoked"):
        simulate(info, choice.upper()+"_FIXTURE", choice)
        visit = run.direction(client, scope, "READ_"+choice.upper(), state=choice)
        run.need(visit["direction"] is None, "A no-edit choice enabled a direction")
    simulate(info, "OUTWARD_BEFORE_EXTERNAL_FRAME", "outward")
    frame, fraction = info["registration"]["frame"]
    mid = qa(info, "ACTUAL_FOREIGN_FRAME", f"""
bpy.context.scene.frame_set({frame+1}, subframe={fraction!r})
print('EVIDENCE_047='+json.dumps({{"frame":bpy.context.scene.frame_current,"at_ns":perf_counter_ns()}}))
""")
    try:
        expired = run.direction(client, scope, "READ_DURING_FOREIGN_FRAME", state="invalidated")
        run.need(expired["event"] is None, "External frame preserved a selected direction")
    finally:
        qa(info, "RESTORE_TEST_FRAME", f"""
bpy.context.scene.frame_set({frame}, subframe={fraction!r})
print('EVIDENCE_047='+json.dumps({{"frame":bpy.context.scene.frame_current,"at_ns":perf_counter_ns()}}))
""")
    after = run.direction(client, scope, "READ_AFTER_FRAME_RESTORE", state="invalidated")
    run.need(after["event"] is None and after["reason"] == expired["reason"], "Restoring pose reactivated old selection")
    fresh_region = run.observe(client, info, "READ_FRESH_REGION_AFTER_EXTERNAL_TEST")
    fresh = run.bind(client, info, fresh_region, "NEW_ACTUAL_SCOPE")
    unchosen = run.direction(client, fresh["scope_ref"], "FRESH_SCOPE_NEEDS_CHOICE", state="undecided")
    run.need(fresh["scope_ref"] != scope and unchosen["event"] is None, "Choice leaked into a fresh scope")
    return {"status": "pass_protocol_only", "positive_source": event["source"], "invalid": invalid,
            "native_ordinary_execute_refused": execute, "wrong_actual_face_error": bad["error"],
            "external_frame_proof": mid, "latched_after_restore": after["reason"], "human_choices": 0}


def run_mode(mode, generation, commit, wait_seconds):
    folder = run.valid_generation(generation)
    started = run.now()
    result = {"status":"fail","models":0,"trial_attempts":0,"human_action_verified":False}
    try:
        with run.slot(folder, "B", commit, configure_local=run.configure_candidate) as info:
            with run.ordinary(info) as (client, _):
                region = run.observe(client, info, "OBSERVE_ACTUAL")
                run.measure(client, region, "MEASURE_ACTUAL")
                bound = run.bind(client, info, region)
                before = run.bound_invariant(info, bound)
                scope = bound["scope_ref"]
                first = run.direction(client, scope, "NO_CHOICE_BEFORE", state="undecided")
                run.need(first["event"] is None, "A choice existed before the actual operation")
                if mode == "protocol":
                    result.update(test_protocol(info, client, region, bound))
                    result["human_choices"] = 0
                else:
                    ui = sidebar(info, "PREPARE_VISIBLE_SIDEBAR")
                    window = native_window(info)
                    run.put(folder/"WINDOW_SHOWN.json", window)
                    sleep(.5)
                    ui_post = sidebar(info, "VISIBLE_SIDEBAR_READBACK")
                    ready = run.direction(client, scope, "ORDINARY_READY_FOR_SELECTION", state="undecided")
                    run.need(ui_post["panel_registered"] and ui_post["viewport_category"] == PANEL
                             and ui_post["native_window"] == ready["ui"]["window"]
                             and type(ready["ui"]["first_draw_ns"]) is int,
                             "The visible window does not contain the native direction panel")
                    result["presentation"] = {"title": TITLE, "options": LABELS, "window": window,
                                              "native_sidebar": ui_post, "before_show_sidebar": ui,
                                              "ordinary_ready": ready, "read_only": True}
                    until = run.now() + wait_seconds * 10**9
                    run.put(folder/"READY_FOR_USER.json", {**result["presentation"],"accept_until_ns":until})
                    print(f"READY {folder}", flush=True)
                    seen = None
                    tick = 0
                    while run.now() < until:
                        tick += 1
                        sleep(2)
                        seen = run.direction(client, scope, f"READ_USER_POLL_{tick:03d}")
                        if seen["event"] is not None or seen["state"] == "invalidated":
                            break
                    if seen and seen["event"] is not None:
                        during = run.snapshot(info, "during_user_choice")
                        run.assert_same(before, during)
                        result["during"] = during
                        event = seen["event"]
                        drawn = seen["ui"]["first_draw_ns"]
                        run.need(event["source"] == "blender_panel_input" and type(drawn) is int and
                                 drawn <= event["at_ns"] <= seen["read_at_ns"] and event["version"] == seen["ui"]["version"],
                                 "The actual input is not a paired same-window Blender panel event")
                        repeats = [run.direction(client, scope, "REUSE_"+strength.upper(), state=seen["state"], strength=strength)
                                   for strength in seen["allowed_strengths"]]
                        run.need(all(record["event"] == event and record["binding"] == seen["binding"] for record in repeats),
                                 "Same-scope read could not reuse the input")
                        run.measure(client, region, "MEASURE_STILL_AVAILABLE")
                        result.update(status="panel_event_readback_awaiting_external_user_correlation",
                                      first_selection=seen, reuse=repeats, ordinary_interactions=1)
                    else:
                        result.update(status="no_actual_choice", selected=None, ordinary_interactions=0)
                after = run.snapshot(info, "user_or_protocol_final")
                # A new synthetic binding may expire the old scope but not the physical mesh.
                if mode == "protocol":
                    run.need(after["probe"] == before["probe"] and
                             run.archive.native_equal(run.checked(after["arrays"]), run.checked(before["arrays"]))
                             and after["scope"]["ordinary_attempts"] == 0 and not after["delivery_files"],
                             "Synthetic invalidation controls changed the actual shape or trial budget")
                else:
                    run.assert_same(before, after)
                result.update(before=before, after=after, full_native_scene_unchanged=True)
            result["wire"] = run.ordinary_wire(folder)
    except Exception:
        result["status"] = "fail"
        result["traceback"] = traceback.format_exc()
        print(result["traceback"], flush=True)
    finally:
        result["wall_ns"] = run.now()-started
        folder.mkdir(parents=True,exist_ok=True)
        if (folder/"OWNER_EXIT.json").is_file():
            result["owner_exit"] = run.pin(folder/"OWNER_EXIT.json")
        run.put(folder/"RESULT.json", result)
        print(result["status"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("protocol", "human"))
    cli.add_argument("--generation", required=True)
    cli.add_argument("--commit", required=True)
    cli.add_argument("--wait-seconds", type=int, default=180)
    args = cli.parse_args()
    run.need(0 < args.wait_seconds <= 420, "One bounded human window required")
    run_mode(args.mode, args.generation, args.commit,args.wait_seconds)
