"""Verify the two installed runtimes, source ancestry, and every archived original against its loose copy."""
import hashlib
import json
from pathlib import Path,PurePosixPath
import subprocess
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REPO=Path(r'D:/he_focus_e')
BASE='357d1f7302a6e3e88a899d592c3d8e45c13913fe'
CANDIDATE='6250d1dc29bdc890f40d3e248f8bbd088da3168c'
MAIN='d2c054c533ea513ad2e2a03f846d43f7a3d4a73c'
EVIDENCE='f25dae38f880d1e61623d2e63ba0885330dfc58f'
def read(path):return json.loads(path.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(*args,data=None):
    return subprocess.run(['git','-C',str(REPO),*args],input=data,capture_output=True,check=True).stdout
def check_package(receipt,commit):
    j=read(ROOT/'preflight'/receipt);target=Path(j['installation']['path']).resolve(strict=True)
    assert j['candidate_commit']==commit and j['runtime_sources']==len(j['source_manifest'])==146
    wheel=Path(j['wheel']['path']);assert file_sha(wheel)==j['wheel']['sha256']
    with ZipFile(wheel) as z:
        assert z.testzip() is None
        for row in j['source_manifest']:
            name=row['path']
            assert (target/name).read_bytes()==z.read(name)
            git_blob=git('rev-parse',commit+':'+name).decode().strip()
            data=z.read(name)
            assert sha(data)==row['sha256'] and hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()==git_blob
    return dict(commit=commit,source_sha256=j['source_sha256'],runtime_files=j['runtime_sources'],wheel_sha256=j['wheel']['sha256'])
def archive():
    j=read(ROOT/'sealed/RAW_INDEX.json')
    zpath=ROOT/'sealed/ORIGINAL_RUNTIME.zip'
    assert file_sha(zpath)==j['archive']['sha256']=='14faee9e3dc188d80e9bd12b991cc10530a7a7af2d2b21dd219400211c03946a'
    assert zpath.stat().st_size==j['archive']['bytes']
    with ZipFile(zpath) as z:
        names=[n.filename for n in z.infolist()]
        assert len(names)==len(set(names))==j['member_count']==5647 and set(names)==set(j['members'])
        for n in names:
            assert not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts
            p=(ROOT/n).resolve(strict=True);assert p.is_relative_to(ROOT)
            b=z.read(n);assert len(b)==j['members'][n]['bytes'] and sha(b)==j['members'][n]['sha256'] and b==p.read_bytes()
    return dict(sha256=j['archive']['sha256'],archive_bytes=zpath.stat().st_size,member_count=len(names))
def main():
    assert git('rev-parse',CANDIDATE+'^').decode().strip()==BASE
    assert git('merge-base',MAIN,CANDIDATE).decode().strip()==MAIN
    assert git('diff','--name-only',BASE,CANDIDATE).decode().splitlines()==['human_eye_plugin/observation_focus.py']
    refs=git('-c','http.proxy=','ls-remote','origin','refs/heads/main','refs/heads/codex/m4-active-observation-usability-product','refs/heads/codex/m4-active-observation-usability-001').decode()
    assert set(v.split()[0] for v in refs.splitlines())=={MAIN,CANDIDATE,EVIDENCE}
    assert file_sha(ROOT/'postflight/FORMAL_AUDIT.json')=='5859a8080373af407dcddb93b74d4c22be8cbed19ecc2d882a64ccdaeb9e3be8'
    # The public reports and launchers are compared against the immutable Git bytes.
    prefix='verification/m4_active_observation_usability_001/'
    for name in ('REPORT.md','REMAINING_GAPS.md','INSTALL_AND_USE.md','RESULT.json','grade.py','grade_recovery.py','real_mcp_recovery.py','public_flow_audit.py'):
        assert git('show',EVIDENCE+':'+prefix+name)==(REPO/prefix/name).read_bytes()
    result=dict(A=check_package('BASELINE_INSTALL_CUSTODY.json',BASE),B=check_package('INSTALL_CUSTODY.json',CANDIDATE),
                raw_archive=archive(),original_evidence=EVIDENCE,verified_remote_refs=refs.splitlines(),main=MAIN)
    with (HERE/'PACKAGE_AND_ARCHIVE.json').open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(result['raw_archive'],flush=True)
if __name__=='__main__':main()
