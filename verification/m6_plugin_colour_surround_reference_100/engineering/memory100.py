"""Sample working sets of this slot's two owned processes and their render children."""
import ctypes as C
from ctypes import wintypes as W
from threading import Event, Thread
from time import perf_counter_ns


kernel = C.WinDLL("kernel32", use_last_error=True)
psapi = C.WinDLL("psapi", use_last_error=True)
invalid = C.c_void_p(-1).value


def bind(lib, name, result, *args):
    method = getattr(lib, name)
    method.restype, method.argtypes = result, args
    return method


class Process(C.Structure):
    _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD),
                ("heap", C.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                ("parent", W.DWORD), ("priority", W.LONG), ("flags", W.DWORD),
                ("exe", W.WCHAR * 260)]


class Counters(C.Structure):
    _fields_ = [("size", W.DWORD), ("faults", W.DWORD), ("peak", C.c_size_t),
                ("working", C.c_size_t), ("other", C.c_size_t * 6)]


snapshot = bind(kernel, "CreateToolhelp32Snapshot", W.HANDLE, W.DWORD, W.DWORD)
first = bind(kernel, "Process32FirstW", W.BOOL, W.HANDLE, C.POINTER(Process))
next_process = bind(kernel, "Process32NextW", W.BOOL, W.HANDLE, C.POINTER(Process))
open_process = bind(kernel, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
close = bind(kernel, "CloseHandle", W.BOOL, W.HANDLE)
query = bind(psapi, "GetProcessMemoryInfo", W.BOOL, W.HANDLE, C.POINTER(Counters), W.DWORD)


def descendants(roots):
    handle = snapshot(2, 0)
    if handle == invalid:
        raise C.WinError(C.get_last_error())
    children = {}
    try:
        row = Process(size=C.sizeof(Process))
        ok = first(handle, C.byref(row))
        while ok:
            children.setdefault(row.parent, []).append(row.pid)
            ok = next_process(handle, C.byref(row))
    finally:
        close(handle)
    found = set(roots)
    pending = list(roots)
    while pending:
        new = set(children.get(pending.pop(), ())) - found
        found.update(new)
        pending.extend(new)
    return found


class Window:
    def __init__(self, *roots):
        self.roots = roots
        self.stop = Event()
        self.thread = Thread(target=self.measure, daemon=True)
        self.entries = {}
        self.samples = []
        self.failure = None

    def measure(self):
        try:
            while not self.stop.is_set():
                current = {}
                for pid in descendants(self.roots):
                    proc = open_process(0x1000, False, pid)
                    if not proc:
                        continue
                    try:
                        data = Counters(size=C.sizeof(Counters))
                        if query(proc, C.byref(data), data.size):
                            self.entries[pid] = max(self.entries.get(pid, 0), data.peak)
                            current[pid] = data.working
                    finally:
                        close(proc)
                self.samples.append({"clock_ns": perf_counter_ns(), "total_working_set_bytes": sum(current.values()),
                                     "pids": sorted(current)})
                self.stop.wait(.1)
        except OSError as exc:
            self.failure = str(exc)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(2)
        if self.thread.is_alive():
            self.failure = "Sampling thread did not close within bound"

    def readback(self):
        return {"method": "Windows OS working set, sampled every 100 ms, owned GUI/stdio and descendants",
                "roots": list(self.roots), "process_peaks_bytes": self.entries, "samples": self.samples,
                "sampled_group_peak_bytes": max((row["total_working_set_bytes"] for row in self.samples), default=None),
                "failure": self.failure}
