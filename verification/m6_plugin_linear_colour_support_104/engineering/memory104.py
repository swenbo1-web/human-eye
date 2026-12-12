"""100-ms working set samples. Do not accept a reused parent PID as evidence of ownership."""
import ctypes
from time import perf_counter_ns
import memory100 as prior

get_times = ctypes.WinDLL("kernel32", use_last_error=True).GetProcessTimes
get_times.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_uint64)]*4
get_times.restype = ctypes.c_int


def children():
    h = prior.snapshot(2,0)
    if h == prior.invalid:
        raise ctypes.WinError(ctypes.get_last_error())
    graph = {}
    try:
        entry = prior.Process(size=ctypes.sizeof(prior.Process))
        found = prior.first(h,ctypes.byref(entry))
        while found:
            graph.setdefault(entry.parent,[]).append(entry.pid)
            found = prior.next_process(h,ctypes.byref(entry))
    finally:
        prior.close(h)
    return graph


def age(handle):
    values = [ctypes.c_uint64() for _ in range(4)]
    if not get_times(handle, *map(ctypes.byref,values)):
        return None
    return values[0].value


class Window(prior.Window):
    def __init__(self,*roots):
        super().__init__(*roots)
        self.births = {}
        self.skipped = set()

    def measure(self):
        try:
            while not self.stop.is_set():
                groups = children()
                pending = [(x,None) for x in self.roots]
                current = {}
                while pending:
                    pid,parent = pending.pop()
                    if pid in current:
                        continue
                    h = prior.open_process(0x1000,False,pid)
                    if not h:
                        continue
                    try:
                        born = age(h)
                        if born is None:
                            continue
                        if parent is not None and born < self.births[parent]:
                            self.skipped.add(pid)
                            continue
                        if self.births.setdefault(pid,born)!=born:
                            self.skipped.add(pid)
                            continue
                        mem = prior.Counters(size=ctypes.sizeof(prior.Counters))
                        if prior.query(h,ctypes.byref(mem),mem.size):
                            current[pid] = mem.working
                            self.entries[pid] = max(mem.peak,self.entries.get(pid,0))
                            pending.extend((p,pid) for p in groups.get(pid,[]) if p not in current)
                    finally:
                        prior.close(h)
                self.samples.append(dict(clock_ns=perf_counter_ns(),total_working_set_bytes=sum(current.values()),
                                         pids=sorted(current)))
                self.stop.wait(.1)
        except Exception as exc:
            self.failure=repr(exc)

    def readback(self):
        return {**super().readback(), "reject_older_child": True, "births_100ns":self.births,
                "excluded_stale_pid_count":len(self.skipped)}
