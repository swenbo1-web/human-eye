"""Rebuild the public registration from a pinned PLY, camera pair and texture. No write to the sources."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import types
import os
import numpy as np

HERE = Path(__file__).resolve().parent
PLAN = "a2fcc65b8cd81d639a759a651850b043c786b65e"
RAW = Path('D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102/source')
BLENDER = Path('D:/Tools/blender5.2/blender.exe')
LEGACY = HERE.parents[1] / "m6_plugin_skin_appearance_layer_094/fixture/prepare094.py"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path):
    with path.open("rb") as fh:
        return dict(path=str(path.resolve()), bytes=path.stat().st_size, sha256=hashlib.file_digest(fh, "sha256").hexdigest())


def dump(path, obj):
    with path.open("x",encoding="utf-8") as fh:
        json.dump(obj,fh,indent=2,ensure_ascii=False,allow_nan=False)
    return pin(path)


def read_plan(name):
    return subprocess.check_output(["git","show", PLAN + ":verification/m6_dense_skin_colour_102/" + name], cwd=HERE)


def issue():
    start=time.perf_counter_ns()
    data=RAW/"origin"
    data.mkdir(parents=True,exist_ok=False)
    src=read_plan('source.py')
    source=types.ModuleType('artec_source')
    source.__file__=str(data/'source.py')
    exec(compile(src,source.__file__,'exec'),vars(source))
    brief,jpg,world,faces,uv,mapping,owner,cameras=source.load()
    seams=source.seam_check(jpg,uv,owner)
    assert seams["top_origin"]["mean_seam_mae"]<seams["bottom_origin"]["mean_seam_mae"]
    uvs=uv[mapping]
    uvs[:,:,1]=1.-uvs[:,:,1]
    assert uvs.min()>=0 and uvs.max()<=1
    cfg=read_plan('QUALIFICATION.json')
    writable=json.loads(cfg)['permission']
    assert len(set(writable))==len(writable)==175
    cam=cameras['front']
    pose=np.asarray(cam['world_camera'])
    pixels=720+((world-pose[:3,3])@pose[:3,:3])[:,:2]*[1,-1]*1440/cam['scale']
    region=np.linalg.norm(pixels[faces].mean(1)-[1001,569],axis=1)<=27
    assert np.flatnonzero(region).tolist()==writable
    rings=np.isin(faces, np.unique(faces[region])).any(1)
    protected=np.flatnonzero(rings & ~region).tolist()
    original=data/'face.jpg'
    with original.open("xb") as fh: fh.write(jpg)
    with (data/'surface.npz').open("xb") as fh:
        np.savez(fh, faces=faces,uv=uvs,world=world)
    record=dict(contract=PLAN, checked_script_sha=sha(src), qualification_sha=sha(cfg),
                scene=pin(source.HISTORY/'HISTORICAL.blend'), points=pin(data/'surface.npz'),
                public_texture=pin(original), source_ply=pin(source.ASSET/'artec_face.ply'),
                license=pin(source.ASSET/'artec_source_license.txt'),
                calibration=brief,seams=seams,world_mm_per_unit=1000,
                views={name:dict(val,crop=None) for name,val in cameras.items()},
                box=dict(x1=970,y1=538,x2=1032,y2=601),permission=writable,protected_ring=protected,
                immutable_others=len(faces)-len(writable),previous_helpers=pin(LEGACY),
                elapsed_ns=time.perf_counter_ns()-start)
    print(dump(data/'REGISTRATION.json',record))


def execute(label, mode, *extra):
    target=RAW/label
    assert target.parent==RAW and label not in ('origin','..')
    target.mkdir(exist_ok=True)
    local=target/(mode+'_process')
    local.mkdir()
    command=[str(BLENDER),'-b','--factory-startup','--disable-autoexec','-t','8','--python-exit-code','13',
             '-P',str(HERE/'scene102.py'),'--',str(target),mode,*extra]
    dump(local/'SPAWN.json',dict(command=command,inputs=[pin(HERE/'scene102.py'),pin(LEGACY),pin(RAW/'origin/REGISTRATION.json')]))
    stamp=time.perf_counter_ns()
    with (local/'CONSOLE.log').open("xb") as output:
        p=subprocess.Popen(command, stdout=output,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,
                           env=dict(os.environ,BLENDER_USER_CONFIG=str(local/'config'),TEMP=str(local),TMP=str(local)))
        try:
            code=p.wait(320)
        except subprocess.TimeoutExpired:
            p.kill()
            code=p.wait()
    print(dump(local/'EXIT.json',dict(pid=p.pid,exit=code,elapsed_ns=time.perf_counter_ns()-stamp)))
    if code: print((local/'CONSOLE.log').read_text(errors='replace')[-1400:])
    raise SystemExit(code)


if __name__=='__main__':
    if sys.argv[1]=='issue': issue()
    else: execute(*sys.argv[1:])
