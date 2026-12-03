"""Open each sealed study file in a new noninteractive Blender and try continuing to edit a private copy."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069')


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def run(case):
    r=json.loads((ROOT/'ordinary/physical_002'/case/'RESULT.json').read_bytes())
    source=Path(r['delivery']['path'])
    expected=r['delivery']['sha256']
    assert sha(source)==expected
    with tempfile.TemporaryDirectory(prefix='m6_review_069_') as temp:
        t=Path(temp)
        draft=t/'review.blend'
        shutil.copyfile(source,draft)
        output=t/'output.json'
        job={'lane':case,'object':r['save']['object'],'expected_corners':r['assessed']['authorized_shading_corners'],
             'triangle':r['assessed']['source_triangle'],'output':str(output)}
        config=t/'job.json'
        config.write_text(json.dumps(job),encoding='utf8')
        process=subprocess.run(['D:/Tools/blender5.2/blender.exe','--background','--factory-startup','--disable-autoexec','-t','2',
                                str(draft),'--python-exit-code','2','--python',str(HERE/'reopen_next_edit.py'),'--',str(config)],
                               timeout=95,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if process.returncode:
            raise RuntimeError((process.stderr+process.stdout)[-3500:].decode(errors='replace'))
        assert sha(source)==sha(draft)==expected
        return {'source':str(source),'sha256':expected,'measurements':json.loads(output.read_bytes())}


if __name__=='__main__':
    results={k:run(k) for k in ['wind','yunhex_normal_only']}
    (HERE/'NEXT_EDIT.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8',newline='\n')
