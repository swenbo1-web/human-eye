"""Read native QPC ticks directly on the Windows host and in every spawn."""
import ctypes as C
from ctypes import wintypes

kernel=C.WinDLL("kernel32",use_last_error=True)
counter=kernel.QueryPerformanceCounter
frequency=kernel.QueryPerformanceFrequency
for api in (counter,frequency):
    api.argtypes=(C.POINTER(C.c_longlong),)
    api.restype=wintypes.BOOL


def sample(api):
    result=C.c_longlong()
    if not api(C.byref(result)):
        raise C.WinError(C.get_last_error())
    return result.value


QPF=sample(frequency)


def qpc():
    return sample(counter)
