"""Seal independent review inputs, return bytes and geometry proofs; duplicate interpreters and installed libraries stay outside the archive."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
import json
ROOT=Path(__file__).resolve().parent.parents[1];HERE=ROOT/'review/admin'
def run():
    files=[ROOT/'review'/n for n in ('PLAN.md','ADMISSION.json','PLAN_PUBLICATION.json','TASK_MATRIX.json')]
    for f in HERE.rglob('*'):
        rel=f.relative_to(HERE)
        if not f.is_file() or '__pycache__' in rel.parts or rel.parts[:2]==('clean_console','venv'):continue
        files.append(f)
    assert len(files)==len(set(files)) and (HERE/'INDEPENDENT_RESULT.json') in files and (HERE/'NATIVE_REVIEW.json') in files
    dest=ROOT/'sealed/INDEPENDENT_RUNTIME.zip';index={}
    with ZipFile(dest,'x',ZIP_DEFLATED,compresslevel=5) as z:
        for f in sorted(files):
            raw=f.read_bytes();name=f.relative_to(ROOT).as_posix();z.writestr(name,raw);index[name]=dict(bytes=len(raw),sha256=sha256(raw).hexdigest())
    with ZipFile(dest) as z:
        assert len(z.infolist())==len(index)
        for name,item in index.items():
            b=z.read(name);assert len(b)==item['bytes'] and sha256(b).hexdigest()==item['sha256'] and b==(ROOT/name).read_bytes()
    result=dict(archive=dest.name,bytes=dest.stat().st_size,sha256=sha256(dest.read_bytes()).hexdigest(),member_count=len(files),members=index)
    with (dest.parent/'INDEPENDENT_INDEX.json').open('x',encoding='utf8',newline='\n') as out:json.dump(result,out,ensure_ascii=False,indent=2);out.write('\n')
    print({k:v for k,v in result.items() if k!='members'})
if __name__=='__main__':run()
