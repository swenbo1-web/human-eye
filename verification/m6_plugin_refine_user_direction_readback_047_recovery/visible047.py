"""Run the original 047 controller with a normally visible private Blender."""
import ctypes
from ctypes import wintypes
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "m6_plugin_refine_user_direction_readback_047"
GUI = HERE.parent / "m6_post032_profile_036"
sys.path.insert(0, str(ORIGINAL))
import panel047 as panel
import run047 as run

COMMIT = "ddad16a285f65f2af081fd311d04ee3e56d3ffa4"


def substitute(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Frozen launcher anchor missing: " + old)
    return source.replace(old, new)


def load_visible(folder):
    worker = (GUI / "gui_worker.py").read_text(encoding="utf8")
    worker = substitute(worker, "        hidden = hide_windows()", "        hidden = []")
    start = worker.index("        def hide_after_event_loop():")
    end = worker.index("    except BaseException as error:", start)
    worker = worker[:start] + worker[end:]
    launcher = (GUI / "gui.py").read_text(encoding="utf8")
    for old, new in (
        ("artifact(HERE/'gui_worker.py')", "artifact(Path(__file__).with_name('visible_worker.py'))"),
        ("'0', '0', '320', '240'", "'18', '28', '1250', '820'"),
        ("startup.wShowWindow = 0", "startup.wShowWindow = 1"),
        ("creationflags=subprocess.CREATE_NO_WINDOW)", "creationflags=0)"),
        ("'startupinfo_SW_HIDE': True", "'startupinfo_SW_HIDE': False"),
        ("                _hide_owned_windows(self.pid)\n", ""),
        ("            hidden = _hide_owned_windows(self.pid)\n", "            hidden = []\n"),
    ):
        launcher = substitute(launcher, old, new)
    support = folder / "visible_start"
    support.mkdir(parents=True, exist_ok=False)
    for name, body in (("visible_worker.py", worker), ("visible_launcher.py", launcher)):
        with (support/name).open("x", encoding="utf8", newline="\n") as stream:
            stream.write(body)
    spec = spec_from_file_location("refine047_visible_owned_gui", support/"visible_launcher.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HERE = GUI
    module.PRIVATE, module.CYCLE = run.ROOT, run.ROOT.name
    return module


def native_visible_window(info):
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = (callback, wintypes.LPARAM)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    user.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user.SetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPCWSTR)
    pid = info["owner"].pid
    windows = []

    @callback
    def inspect(hwnd, _):
        owner = wintypes.DWORD()
        thread = user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            kind, title, rect = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(512), wintypes.RECT()
            user.GetClassNameW(hwnd, kind, 256)
            user.GetWindowTextW(hwnd, title, 512)
            run.need(user.GetWindowRect(hwnd, ctypes.byref(rect)), "Owned window rectangle unavailable")
            windows.append(dict(hwnd=int(hwnd), **{"class": kind.value}, title=title.value,
                                rect=[rect.left, rect.top, rect.right, rect.bottom], ui_thread=thread,
                                visible=bool(user.IsWindowVisible(hwnd))))
        return True

    ok = bool(user.EnumWindows(inspect, 0))
    main = [row for row in windows if row["class"] == "GHOST_WindowClass" and row["visible"]]
    run.put(info["leaf"] / "WINDOW_ENUMERATION.json", {"pid": pid, "ok": ok, "owned": windows, "main": main})
    run.need(ok and len(main) == 1, "Normally started Blender has no unique visible owned window")
    row = main[0]
    run.need(user.SetWindowTextW(row["hwnd"], panel.WINDOW_TITLE), "Could not identify the owned window by title")
    return {**row, "pid": pid, "title": panel.WINDOW_TITLE, "shown_ns": run.now(), "shown_from_start": True}


if __name__ == "__main__":
    run.need(len(sys.argv) == 2 and sys.argv[1] == "human_006", "The one replacement GUI generation is human_006")
    generation = sys.argv[1]
    folder = run.valid_generation(generation + "_support")
    module = load_visible(folder)
    run.BASE.load_owner = lambda: module
    panel.native_window = native_visible_window
    panel.run_mode("human", generation, COMMIT, 420)
