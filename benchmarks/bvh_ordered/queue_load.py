"""Windows CPU samples scoped to the caller's affinity and bounded private contention."""
from contextlib import contextmanager, ExitStack
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
from time import perf_counter, sleep


def affinity(handle=None):
    kernel = ctypes.windll.kernel32
    mask, system = ctypes.c_size_t(), ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(handle or ctypes.c_void_p(-1), ctypes.byref(mask), ctypes.byref(system)):
        raise ctypes.WinError()
    return mask.value


def process_mask(pid):
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise ctypes.WinError()
    try:
        return affinity(ctypes.c_void_p(handle))
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def set_affinity(mask):
    if not ctypes.windll.kernel32.SetProcessAffinityMask(ctypes.c_void_p(-1), ctypes.c_size_t(mask)):
        raise ctypes.WinError()


@contextmanager
def private_affinity(limited):
    original = affinity()
    bits = [1 << i for i in range(original.bit_length()) if original & (1 << i)]
    selected = bits[0] | bits[len(bits) // 2] if limited else original
    try:
        if limited:
            set_affinity(selected)
        yield selected
    finally:
        if limited:
            set_affinity(original)


class ProcessorTimes(ctypes.Structure):
    _fields_ = [(name, ctypes.c_longlong) for name in ('idle', 'kernel', 'user', 'dpc', 'interrupt')] + [
        ('interrupt_count', wintypes.ULONG)]


class Memory(ctypes.Structure):
    _fields_ = [('length', wintypes.DWORD), ('load', wintypes.DWORD)] + [
        (field, ctypes.c_ulonglong) for field in ('total', 'available', 'page', 'freepage', 'virtual', 'freevirtual', 'extended')]


class Capacity:
    """One sampler for all arms, independent of queue arrivals. Supports a single Windows processor group."""
    def __init__(self, mask, physical):
        self.mask = mask
        self.limit = min(mask.bit_count(), physical)
        self.rows = (ProcessorTimes * (os.cpu_count() or 1))()
        self.sample = (0.0, 1, 0, None)
        self.stop = Event()
        self.ready = Event()
        self.thread = Thread(target=self._sample, name='private-read-capacity')
        self.error = None

    def _times(self):
        count = wintypes.ULONG()
        status = ctypes.windll.ntdll.NtQuerySystemInformation(
            8, ctypes.byref(self.rows), ctypes.sizeof(self.rows), ctypes.byref(count))
        if status != 0 or self.mask.bit_length() * ctypes.sizeof(ProcessorTimes) > count.value:
            raise OSError('per-processor CPU counters unavailable')
        selected = [row for i, row in enumerate(self.rows) if self.mask & (1 << i)]
        return sum(row.idle for row in selected), sum(row.kernel + row.user for row in selected)

    def _sample(self):
        try:
            idle, total = self._times()
            memory = Memory()
            memory.length = ctypes.sizeof(memory)
            while not self.stop.wait(0.1):
                next_idle, next_total = self._times()
                if next_total > total and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                    busy = 1 - (next_idle - idle) / (next_total - total)
                    self.sample = (perf_counter(), self.limit, memory.available, min(1.0, max(0.0, busy)))
                    self.ready.set()
                idle, total = next_idle, next_total
        except OSError as error:
            self.error = str(error)
            self.ready.set()

    def current(self):
        stamp, slots, free, busy = self.sample
        return (slots, free, busy) if perf_counter() - stamp < 0.6 else (1, 0, None)

    def __enter__(self):
        self.thread.start()
        self.ready.wait(2)
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()


def load_worker(bit):
    set_affinity(bit)
    closing = Event()
    def wait_for_eof():
        sys.stdin.buffer.read(1)
        closing.set()
    Thread(target=wait_for_eof, daemon=True).start()
    print(os.getpid(), flush=True)
    finish = perf_counter() + 60
    while not closing.is_set() and perf_counter() < finish:
        sum(range(12_000))


@contextmanager
def private_load(mask):
    """Return both owned CPUs to the host on any exit, including controller EOF."""
    bits = [1 << i for i in range(mask.bit_length()) if mask & (1 << i)]
    if len(bits) != 2:
        raise ValueError('contention fixture requires exactly two allowed logical processors')
    pids, processes = [], []
    def finish(proc):
        proc.stdin.close()
        try:
            code = proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        finally:
            proc.stdout.close()
        if code:
            raise RuntimeError('private CPU load did not exit cleanly')
    with ExitStack() as cleanup:
        for bit in bits:
            proc = subprocess.Popen([sys.executable, '-I', '-B', str(Path(__file__).resolve()), str(bit)],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
            cleanup.callback(finish, proc)
            processes.append(proc)
            pid = int(proc.stdout.readline())
            if process_mask(pid) != bit:
                raise RuntimeError('owned CPU affinity mismatch')
            pids.append(pid)
        sleep(0.4)
        yield pids
        if any(proc.poll() is not None for proc in processes):
            raise RuntimeError('private CPU load ended inside the timing window')


if __name__ == '__main__':
    load_worker(int(sys.argv[1]))
