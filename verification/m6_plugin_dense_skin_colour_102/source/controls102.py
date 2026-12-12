"""Launch the isolated negative controls once in the directory named by the operator."""
from prepare102 import BLENDER, RAW, HERE, LEGACY, pin, dump
import sys, subprocess, os, time


if __name__=='__main__':
    _,name,base,*chosen=sys.argv
    target=RAW/name
    origin=RAW/base
    assert target.parent==origin.parent==RAW and chosen and set(chosen)<={'wrong_uv','foreground','shared'}
    target.mkdir()
    folder=target/'process'
    folder.mkdir()
    cmd=[str(BLENDER),'-b','--factory-startup','--disable-autoexec','-t','8','--python-exit-code','13',
         '-P',str(HERE/'control102.py'),'--',str(target),str(origin),*chosen]
    dump(folder/'SPAWN.json',dict(command=cmd,inputs=[pin(f) for f in (
        HERE/'control102.py',HERE/'scene102.py',LEGACY,RAW/'origin/REGISTRATION.json',origin/'PUBLIC.json')]))
    start=time.perf_counter_ns()
    with (folder/'CONSOLE.log').open("xb") as out:
        p=subprocess.Popen(cmd,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,
                           env=dict(os.environ,BLENDER_USER_CONFIG=str(folder/'config'),TEMP=str(folder),TMP=str(folder)))
        try:
            code=p.wait(300)
        except subprocess.TimeoutExpired:
            p.kill()
            code=p.wait()
    print(dump(folder/'EXIT.json',dict(pid=p.pid,exit=code,elapsed_ns=time.perf_counter_ns()-start)))
    if code: print((folder/'CONSOLE.log').read_text(errors='replace')[-1550:])
    raise SystemExit(code)
