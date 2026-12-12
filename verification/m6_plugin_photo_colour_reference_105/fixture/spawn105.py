"""Run one private, background Blender readback and record measured lifetime and resource peaks."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
from time import perf_counter
import os
import subprocess
import tempfile

from context105 import FIX, HERE, save, pin

BLENDER=Path("D:/Tools/blender5.2/blender.exe")
NT=C.WinDLL("kernel32.dll",use_last_error=True)


class Counters(C.Structure):
    _fields_=[("cb",W.DWORD),("page_faults",W.DWORD)]+[(name,C.c_size_t) for name in (
        "peak_working_set","working_set","quota_peak_page_pool","quota_page_pool","quota_peak_nonpaged_pool",
        "quota_nonpaged_pool","pagefile_usage","peak_pagefile_usage","private_usage")]


NT.K32GetProcessMemoryInfo.argtypes=[W.HANDLE,C.POINTER(Counters),W.DWORD]
NT.K32GetProcessMemoryInfo.restype=W.BOOL
NT.GetProcessTimes.argtypes=[W.HANDLE]+[C.POINTER(W.FILETIME)]*4
NT.GetProcessTimes.restype=W.BOOL


def observe(proc):
    memory=Counters()
    memory.cb=C.sizeof(memory)
    times=[W.FILETIME() for _ in range(4)]
    handle=W.HANDLE(int(proc._handle))
    values={}
    if NT.K32GetProcessMemoryInfo(handle,C.byref(memory),memory.cb):
        values.update(peak_working_set_bytes=memory.peak_working_set,
                      peak_pagefile_bytes=memory.peak_pagefile_usage,observed_private_bytes=memory.private_usage)
    if NT.GetProcessTimes(handle,*[C.byref(t) for t in times]):
        values["worker_cpu_ns"]=sum((t.dwHighDateTime<<32)+t.dwLowDateTime for t in times[2:])*100
    return values


def run(folder,job,script_name="cold105.py"):
    assert folder.resolve().parent==FIX
    with tempfile.TemporaryDirectory(dir=folder,prefix="profile_") as profile:
        env={**os.environ,**{k:profile for k in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS",
             "BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS","TEMP","TMP")}}
        assert script_name in ("cold105.py","plate105.py")
        script=HERE/script_name
        threads="3" if folder.name=="D_artec_001" else "2"
        cmd=[str(BLENDER),"-b","--factory-startup","--disable-autoexec","--threads",threads,
             "--python-exit-code","7","-P",str(script),"--",str(job),str(folder/"OUTPUT")]
        started=perf_counter()
        peak={}
        count=0
        killed=False
        with (folder/"COLD.log").open("xb") as stdout:
            child=subprocess.Popen(cmd,stdout=stdout,stderr=subprocess.STDOUT,env=env,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                while True:
                    values=observe(child)
                    count+=int(bool(values))
                    for k,v in values.items():
                        peak[k]=max(peak.get(k,0),v)
                    if child.poll() is not None:
                        break
                    if perf_counter()-started>260:
                        killed=True
                        child.kill()
                    try:
                        child.wait(0.125)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if child.poll() is None:
                    killed=True
                    child.kill()
                code=child.wait(timeout=20)
        elapsed=perf_counter()-started
    receipt=dict(owned_renderer_pid=child.pid,argv=cmd,wall_s=elapsed,exit_code=code,
                 background_profile_removed=not Path(profile).exists(),reaped=child.poll() is not None,
                 terminated=killed,peaks=peak,observations=count,sample_interval_target_s=0.125,
                 scope="owned Blender process only from launch through exit, private bytes sampled",
                 script=pin(script),log=pin(folder/"COLD.log"))
    save(folder/"PROCESS.json",receipt)
    print("Cold",child.pid,code,elapsed,peak,flush=True)
    assert code==0 and receipt["reaped"] and receipt["background_profile_removed"] and not killed
