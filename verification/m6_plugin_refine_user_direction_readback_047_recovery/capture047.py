"""Capture only the owned HWND using Windows Graphics Capture."""
import ctypes
from ctypes import wintypes
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
import threading
from time import perf_counter_ns

from PIL import Image


def capture(folder, native, label):
    shown = json.loads((folder/"WINDOW_SHOWN.json").read_bytes())
    ready = json.loads((folder/"READY_FOR_USER.json").read_bytes())
    window = shown["hwnd"]
    pid = shown["pid"]
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    owner = wintypes.DWORD()
    thread = user.GetWindowThreadProcessId(window, ctypes.byref(owner))
    if not (thread and owner.value == pid and user.IsWindowVisible(window)
            and ready["window"]["hwnd"] == window and ready["ordinary_ready"]["state"] == "undecided"):
        raise ValueError("The owned native window and undecided ordinary service are required")
    spec = spec_from_file_location("windows_capture", native)
    wgc = module_from_spec(spec)
    spec.loader.exec_module(wgc)
    done = threading.Event()
    frame = {}

    def on_frame(mapped, length, width, height, stop_list, timestamp):
        stride = int(mapped.bytes_per_row)
        if length != stride*height or min(width, height) <= 0:
            return
        frame.update(pixels=bytes(mapped.buffer_view()), width=width, height=height, stride=stride, frame_time=timestamp)
        done.set()

    driver = wgc.NativeWindowsCapture(on_frame, done.set, False, None, False, None, None, None, None, window)
    control = driver.start_free_threaded()
    try:
        if not done.wait(10) or not frame:
            raise RuntimeError("No compositor frame for exactly the owned HWND")
    finally:
        control.stop()
    if user.GetWindowThreadProcessId(window, ctypes.byref(owner)) != thread or owner.value != pid:
        raise ValueError("The captured native window changed during the read")
    picture = Image.frombytes("RGBA", (frame["width"], frame["height"]), frame.pop("pixels"), "raw",
                              "BGRA", frame["stride"], 1).convert("RGB")
    with (folder/(label+".png")).open("xb") as stream:
        picture.save(stream, format="PNG")
    with native.open("rb") as stream:
        binary_sha256 = file_digest(stream,"sha256").hexdigest()
    with (folder/(label+".json")).open("x", encoding="utf8") as stream:
        json.dump(dict(**frame, hwnd=window, pid=pid, ui_thread=thread, at_ns=perf_counter_ns(),
                       source="Windows.Graphics.Capture exact HWND", library_binary_sha256=binary_sha256), stream, indent=2)


if __name__ == "__main__":
    capture(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv)>3 else "WINDOW_COMPOSITOR")
