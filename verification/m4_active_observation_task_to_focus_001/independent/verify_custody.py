"""Check the original zip, installed source manifest, and remote tips using full hashes."""
from pathlib import Path, PurePosixPath
from hashlib import sha1,sha256,file_digest
from zipfile import ZipFile
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REPO=Path('D:/he_focus_e')
BASE='31b0fc03b2bba7d57ce3c506124fd52f78040e39'
PRODUCT='b3639c44e02a72eb13c1d82261a1e478313b545d'
EVIDENCE='0043f3bccda6543f4e886bca2429a1f395423630'
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return file_digest(f,'sha256').hexdigest()
def git(*args):return subprocess.run(['git','-C',str(REPO),*args],capture_output=True,check=True,timeout=75).stdout
def package(filename,commit,count,src_hash,wheel_hash):
    data=read(ROOT/'preflight'/filename);assert data['candidate_commit']==commit and data['runtime_sources']==len(data['source_manifest'])==count
    assert data['source_sha256']==src_hash
    site=Path(data['installation']['path']).resolve(strict=True);wheel=Path(data['wheel']['path']).resolve(strict=True)
    assert sha(wheel)==data['wheel']['sha256']==wheel_hash
    entries={line.split('\t')[1]:line.split('\t')[0].split()[-1] for line in git('ls-tree','-r',commit,'--',*sorted({r['path'].split('/')[0] for r in data['source_manifest']})).decode().splitlines()}
    with ZipFile(wheel) as archive:
        assert archive.testzip() is None
        for row in data['source_manifest']:
            file=row['path'];raw=archive.read(file)
            assert (site/file).read_bytes()==raw and sha256(raw).hexdigest()==row['sha256']
            assert sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==entries[file]
    return dict(commit=commit,wheel_sha256=wheel_hash,source_sha256=src_hash,runtime_files=count)

def main():
    a=package('BASELINE_INSTALL_CUSTODY.json',BASE,146,'f75fa11a0639060920aee74b46daf77107bb966c0b3f8ecf4cb4cee671f8770e','a84d8db15d3cced40e5e791b7c07c644d7ac8874a85ecf98b3fd5f67b585c7df')
    b=package('INSTALL_CUSTODY.json',PRODUCT,147,'10a4182abcfb7ddbf2f30d0e556ff9fac532e5a969acd06f1f32b6e2975eed95','2f708c060edae154194136047fffd874a543f8aded92898f5027f0b10b3a5fa9')
    assert git('rev-parse',PRODUCT+'^').decode().strip()==BASE
    assert git('diff','--name-only',BASE,PRODUCT).decode().splitlines()==['human_eye_plugin/'+f for f in ('live_service.py','live_spatial_mcp.py','observation_focus.py','task_focus.py')]
    refs=git('-c','http.proxy=','ls-remote','origin','refs/heads/main','refs/heads/codex/m4-active-observation-task-to-focus-product','refs/heads/codex/m4-active-observation-task-to-focus-001').decode().splitlines()
    assert {l.split()[0] for l in refs}=={PRODUCT,EVIDENCE,'d2c054c533ea513ad2e2a03f846d43f7a3d4a73c'}
    p=ROOT/'sealed';archive=p/'ORIGINAL_RUNTIME.zip';index=p/'RAW_INDEX.json'
    assert sha(index)=='6b12e95156f967699790e0cc4a49b4890ef96a4f73b10d7f9f0d6a830f05080a'
    entries=read(index); ds=sha(archive);assert ds==entries['archive']['sha256']=='65f073a9149d4ef064c3563584055a067b84b2e886bc7a7e6365e6dca8329e3a'
    assert archive.stat().st_size==entries['archive']['bytes']
    with ZipFile(archive) as sealed:
        files=sealed.namelist();assert len(files)==len(set(files))==entries['member_count']==6824 and set(files)==set(entries['members'])
        for name in files:
            rel=PurePosixPath(name);assert not rel.is_absolute() and '..' not in rel.parts
            path=(ROOT/name).resolve(strict=True);assert path.is_relative_to(ROOT)
            data=sealed.read(name);record=entries['members'][name]
            assert sha256(data).hexdigest()==record['sha256'] and len(data)==record['bytes'] and data==path.read_bytes()
    formal=sha(ROOT/'postflight/FORMAL_AUDIT.json');assert formal=='9495f983fd017e6a0624e0caf2f852fac8c6acedbbdba08b1e33ce75b610d0d9'
    result=dict(A=a,B=b,refs=refs,archive=dict(members=len(files),sha256=ds,bytes=archive.stat().st_size),index_sha256=sha(index),formal_audit_sha256=formal)
    with (HERE/'CUSTODY.json').open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(result['archive'],flush=True)
if __name__=='__main__':main()
