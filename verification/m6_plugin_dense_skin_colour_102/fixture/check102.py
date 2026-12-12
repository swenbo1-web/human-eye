"""Own one private Blender worker and preserve its log and result."""
import json
from hashlib import sha256
from pathlib import Path
import os
import sys
import subprocess
import tempfile
import time

ROOT=Path('D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102')
FIX=ROOT/'fixture'
HERE=Path(__file__).resolve().parent
BLENDER=Path('D:/Tools/blender5.2/blender.exe')
HIST=Path('D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input')


def save(out,record):
    with out.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(record,stream,indent=2)


def run(folder,script,arguments,timeout=260):
    with tempfile.TemporaryDirectory(dir=folder,prefix='profile_') as profile:
        env={**os.environ, **{n:profile for n in ('BLENDER_USER_CONFIG','BLENDER_USER_SCRIPTS','BLENDER_USER_EXTENSIONS',
                                                 'BLENDER_USER_DATAFILES','TEMP','TMP')}}
        cmd=[str(BLENDER),'-b','--factory-startup','--disable-autoexec','--threads','3',
             '--python-exit-code','7','-P',str(script),'--',*map(str,arguments)]
        began=time.perf_counter()
        with (folder/'COLD.log').open('xb') as output:
            worker=subprocess.Popen(cmd,stdout=output,stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW,env=env)
            try:
                code=worker.wait(timeout)
            except subprocess.TimeoutExpired:
                worker.kill()
                code=worker.wait(15)
        elapsed=time.perf_counter()-began
    receipt={'owned_renderer_pid':worker.pid,'argv':cmd,'wall_s':elapsed,'exit_code':code,
             'background_profile_removed':not Path(profile).exists(),'reaped':worker.poll() is not None}
    save(folder/'PROCESS.json',receipt)
    print(receipt)
    assert code==0 and receipt['reaped'] and receipt['background_profile_removed']


if __name__=='__main__':
    label,kind=sys.argv[1:]
    folder=(FIX/label).resolve()
    assert folder.parent==FIX
    folder.mkdir(parents=True)
    top=ROOT/'source/primary_001/PUBLIC.json'
    native=json.loads(top.read_bytes())['cases']['texture']
    blend=HIST/'HISTORICAL.blend' if kind=='history' else Path(native['blend']['path'])
    task=folder/'JOB.json'
    save(task,dict(source=str(blend),check=True,sha256=sha256(blend.read_bytes()).hexdigest(),
                   manifest=str(top),manifest_sha256=sha256(top.read_bytes()).hexdigest()))
    run(folder,HERE/'footprint102.py',[task])
