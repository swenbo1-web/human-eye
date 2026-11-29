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
    a,b=common.check_package('BASELINE_INSTALL_CUSTODY.json','11d00968815f93f14285b517adfa6d5c2c2f2336'),common.check_package('INSTALL_CUSTODY.json','8efa185c7931ee0b97212c519acc1ae790c2ab24')
    assert a['wheel_sha256']=='87204b69650b4e98aaf1d41714128968b6fdb7462841f37fc11e35247a2cc0de' and b['wheel_sha256']=='df2077911e5d902c4d1d2ec5fb9bb8396f7825a72ef8bc326b79d299151c11cb'
    g=common.git
    assert g('rev-parse','8efa185c7931ee0b97212c519acc1ae790c2ab24^').decode().strip()=='11d00968815f93f14285b517adfa6d5c2c2f2336'
    assert g('diff','--name-only','11d00968815f93f14285b517adfa6d5c2c2f2336','8efa185c7931ee0b97212c519acc1ae790c2ab24').decode().splitlines()==['human_eye_plugin/observation_focus.py']
    refs=g('-c','http.proxy=','ls-remote','origin','refs/heads/codex/m4-active-observation-dense-scope-product','refs/heads/codex/m4-active-observation-dense-scope-001','refs/heads/main').decode().splitlines()
    assert set(l.split()[0] for l in refs)=={'8efa185c7931ee0b97212c519acc1ae790c2ab24','e17eda92266db8e79e54fc83d6e0992057a8ff8c','d2c054c533ea513ad2e2a03f846d43f7a3d4a73c'}
    raw=ROOT/'sealed/ORIGINAL_RUNTIME.zip';index=common.read(ROOT/'sealed/RAW_INDEX.json')
    d=common.file_sha(raw);assert raw.stat().st_size==index['archive']['bytes'] and d==index['archive']['sha256']=='a7cb179313427656ee668bedbda3c7a44e25fd2c3ac3059f328a4173356738b4'
    with ZipFile(raw) as z:
        names=z.namelist();assert len(names)==len(set(names))==index['member_count']==7268 and set(names)==set(index['members'])
        for n in names:
            assert not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts
            p=(ROOT/n).resolve(strict=True);assert p.is_relative_to(ROOT)
            blob=z.read(n);record=index['members'][n]
            assert sha256(blob).hexdigest()==record['sha256'] and len(blob)==record['bytes'] and blob==p.read_bytes()
    formal=common.file_sha(ROOT/'postflight/FORMAL_AUDIT.json');assert formal=='05755ab9d3a866a63f490e6c122be796fcb565a12dba9b42229b6a92fc10d6a7'
    result=dict(A=a,B=b,refs=refs,formal_audit_sha256=formal,archive=dict(members=len(names),bytes=raw.stat().st_size,sha256=d))
    with (HERE/'CUSTODY.json').open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(b,result['archive'],flush=True)
if __name__=='__main__':verify()
