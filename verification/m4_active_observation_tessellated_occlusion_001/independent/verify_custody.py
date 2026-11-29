"""Verify isolated runtime identity, remote ancestry, and all official original bytes."""
from pathlib import Path, PurePosixPath
from hashlib import sha256
from zipfile import ZipFile
import json,sys,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001'
sys.path.insert(0,str(PREVIOUS/'review/admin'))
import package_and_archive as common
common.ROOT=ROOT
def verify():
    a,b=common.check_package('BASELINE_INSTALL_CUSTODY.json','8efa185c7931ee0b97212c519acc1ae790c2ab24'),common.check_package('INSTALL_CUSTODY.json','9b53cf1366cbb1eb9466b7598569ded7597f74f1')
    assert a['wheel_sha256']=='df2077911e5d902c4d1d2ec5fb9bb8396f7825a72ef8bc326b79d299151c11cb' and b['wheel_sha256']=='a1856d3317ecbd6a50e0c48b12517c2312e79f80ecab1ccdd8c90f062631d27c'
    g=common.git
    assert g('rev-parse','9b53cf1366cbb1eb9466b7598569ded7597f74f1^').decode().strip()=='8efa185c7931ee0b97212c519acc1ae790c2ab24'
    assert g('diff','--name-only','8efa185c7931ee0b97212c519acc1ae790c2ab24','9b53cf1366cbb1eb9466b7598569ded7597f74f1').decode().splitlines()==['human_eye_plugin/observation_focus.py']
    refs=g('-c','http.proxy=','ls-remote','origin','refs/heads/codex/m4-active-observation-tessellated-occlusion-product','refs/heads/codex/m4-active-observation-tessellated-occlusion-001','refs/heads/main').decode().splitlines()
    assert set(l.split()[0] for l in refs)=={'9b53cf1366cbb1eb9466b7598569ded7597f74f1','32e6c5c735b1d72a44d4c4b945edb94dc6a55e9f','d2c054c533ea513ad2e2a03f846d43f7a3d4a73c'}
    raw=ROOT/'sealed/ORIGINAL_RUNTIME.zip';index=common.read(ROOT/'sealed/RAW_INDEX.json')
    d=common.file_sha(raw);assert raw.stat().st_size==index['archive']['bytes'] and d==index['archive']['sha256']=='30c88aadd85a7f4aa2e8dba98e0f18f41d61ae83d0a4367ab8b117cd4de38f22'
    with ZipFile(raw) as z:
        names=z.namelist();assert len(names)==len(set(names))==index['member_count']==7324 and set(names)==set(index['members'])
        for n in names:
            assert not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts
            p=(ROOT/n).resolve(strict=True);assert p.is_relative_to(ROOT)
            blob=z.read(n);record=index['members'][n]
            assert sha256(blob).hexdigest()==record['sha256'] and len(blob)==record['bytes'] and blob==p.read_bytes()
    formal=common.file_sha(ROOT/'postflight/FORMAL_AUDIT.json');assert formal=='44b0c65c8e7f183d2e686476021d86b4641a7c8000fc1af61deb4b1c5b9408cc'
    result=dict(A=a,B=b,refs=refs,formal_audit_sha256=formal,archive=dict(members=len(names),bytes=raw.stat().st_size,sha256=d))
    with (HERE/'CUSTODY.json').open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(b,result['archive'],flush=True)
if __name__=='__main__':verify()
