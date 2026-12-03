"""Two real Windows command links hosted by the private Blender process."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
from threading import Thread
from time import perf_counter_ns
from uuid import uuid4

import bpy

USER = c.WinDLL("user32", use_last_error=True)
USER.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
USER.GetWindowRect.argtypes = (w.HWND, c.POINTER(w.RECT))
USER.GetDlgItem.argtypes = (w.HWND, c.c_int)
USER.GetDlgItem.restype = w.HWND
USER.PostMessageW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
USER.SendMessageW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
USER.SendMessageW.restype = w.LPARAM
CALLBACK = c.WINFUNCTYPE(c.c_long, w.HWND, w.UINT, w.WPARAM, w.LPARAM, c.c_ssize_t)
TITLE = "Human Eye 047 — 风持眼下方向选择（只读）"
BUTTONS = {1000: ("outward", "表面向外提拉"), 1001: ("observe_only", "只观察／方向未定")}


class Button(c.Structure):
    _pack_ = 1
    _fields_ = [("id", c.c_int), ("text", w.LPCWSTR)]


class Config(c.Structure):
    _pack_ = 1
    _fields_ = [
        ("size", w.UINT), ("parent", w.HWND), ("module", w.HINSTANCE), ("flags", w.UINT),
        ("common", w.UINT), ("title", w.LPCWSTR), ("icon", c.c_void_p),
        ("heading", w.LPCWSTR), ("content", w.LPCWSTR), ("count", w.UINT),
        ("buttons", c.POINTER(Button)), ("default", c.c_int), ("radios", w.UINT),
        ("radio_buttons", c.POINTER(Button)), ("radio_default", c.c_int),
        ("verification", w.LPCWSTR), ("expanded", w.LPCWSTR), ("expanded_control", w.LPCWSTR),
        ("collapsed_control", w.LPCWSTR), ("footer_icon", c.c_void_p), ("footer", w.LPCWSTR),
        ("callback", CALLBACK), ("callback_data", c.c_ssize_t), ("width", w.UINT),
    ]


def put(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def run_dialog(folder, binding, version, until):
    state = {}
    task_dialog = c.WinDLL("comctl32", use_last_error=True).TaskDialogIndirect
    task_dialog.argtypes = (c.POINTER(Config), c.POINTER(c.c_int), c.POINTER(c.c_int), c.POINTER(w.BOOL))
    task_dialog.restype = c.c_long

    @CALLBACK
    def notify(hwnd, event, which, _l, _data):
        if event == 0:  # TDN_CREATED
            owner = w.DWORD()
            thread = USER.GetWindowThreadProcessId(hwnd, c.byref(owner))
            rect = w.RECT()
            USER.GetWindowRect(hwnd, c.byref(rect))
            state["window"] = {"hwnd": int(hwnd), "pid": owner.value, "ui_thread": thread, "title": TITLE,
                               "rect": [rect.left, rect.top, rect.right, rect.bottom], "shown_ns": perf_counter_ns(),
                               "button_options": {key: value[1] for key, value in BUTTONS.items()}}
        elif event == 4:  # TDN_TIMER
            if not state.get("presented") and "window" in state:
                put(folder/"WINDOW_SHOWN.json", state["window"])
                state["presented"] = True
            if perf_counter_ns() >= until:
                USER.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE, never a selection
        elif event == 2 and which in BUTTONS:  # TDN_BUTTON_CLICKED
            if not (folder/"OPERATOR_VERIFIED_VISIBLE.json").is_file():
                return 1  # S_FALSE leaves the dialog open and records no choice.
            choice = BUTTONS[which][0]
            state["click"] = {"id": uuid4().hex, "source": "blender_native_dialog_input",
                              "choice": choice, "at_ns": perf_counter_ns(), "window": None, "version": version,
                              "dialog_hwnd": int(hwnd), "dialog_button_id": int(which),
                              "dialog_button_hwnd": int(USER.GetDlgItem(hwnd, which) or 0)}
        return 0

    items = (Button*len(BUTTONS))(*(Button(key, value[1]) for key, value in BUTTONS.items()))
    config = Config()
    config.size = c.sizeof(Config)
    config.flags = 0x8 | 0x10 | 0x800  # cancel, command links, timer
    config.title = TITLE
    config.heading = "风持 V21 · 眼下主皮肤"
    config.content = ("本次仅登记你对当前皮肤的方向选择，不会提拉、修改或保存模型。\n"
                      f"登记源面 {binding['source_triangle']} · 修前基准 · 轻微档和轻档")
    config.count, config.buttons, config.callback, config.width = len(items), items, notify, 285
    selected = c.c_int()
    outcome = task_dialog(c.byref(config), c.byref(selected), None, None)
    click = state.get("click")
    return {"result": int(outcome), "button": selected.value, "click": click, "closed_ns": perf_counter_ns(),
            "window": state.get("window"), "version": version}


def arm(folder, scope_ref, until):
    folder = Path(folder)
    armed = bpy.app.driver_namespace["_human_eye_direction_readback_047"]
    assert armed["binding"]["scope_ref"] == scope_ref and armed["event"] is None
    version, binding = armed["version"], dict(armed["binding"])
    native = {}

    def worker():
        try:
            native["outcome"] = run_dialog(folder, binding, version, until)
        except Exception as exc:
            native["outcome"] = {"result": None, "click": None, "error": repr(exc)}

    def publish():
        outcome = native.get("outcome")
        if outcome is None:
            return .12
        click = outcome["click"]
        if (click and outcome["result"] == 0 and click["dialog_button_id"] == outcome["button"]
                and outcome["window"]["pid"] == os.getpid()
                and bpy.app.driver_namespace.get("_human_eye_direction_readback_047") is armed
                and armed["binding"] == binding and armed["event"] is None and click["at_ns"] < until):
            click["window"] = armed["window"]
            armed["event"] = click
        put(folder/"DIALOG_NATIVE_RESULT.json", outcome)
        return None

    bpy.app.timers.register(publish, first_interval=.12)
    Thread(target=worker, name="047-native-readonly-task-dialog", daemon=True).start()
