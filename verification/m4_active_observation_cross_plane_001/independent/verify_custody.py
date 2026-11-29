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
    a,b=common.check_package('BASELINE_INSTALL_CUSTODY.json','6250d1dc29bdc890f40d3e248f8bbd088da3168c'),common.check_package('INSTALL_CUSTODY.json','11d00968815f93f14285b517adfa6d5c2c2f2336')
    assert a['wheel_sha256']=='e944c271ee8f4a9987ae73971c0d0f1e4dd73802d9e06daf7da334de736d75f6' and b['wheel_sha256']=='87204b69650b4e98aaf1d41714128968b6fdb7462841f37fc11e35247a2cc0de'
    g=common.git
    assert g('rev-parse','11d00968815f93f14285b517adfa6d5c2c2f2336^').decode().strip()=='6250d1dc29bdc890f40d3e248f8bbd088da3168c'
    assert g('diff','--name-only','6250d1dc29bdc890f40d3e248f8bbd088da3168c','11d00968815f93f14285b517adfa6d5c2c2f2336').decode().splitlines()==['human_eye_plugin/observation_focus.py']
    refs=g('-c','http.proxy=','ls-remote','origin','refs/heads/codex/m4-active-observation-cross-plane-product','refs/heads/codex/m4-active-observation-cross-plane-001','refs/heads/main').decode().splitlines()
    assert set(l.split()[0] for l in refs)=={'11d00968815f93f14285b517adfa6d5c2c2f2336','7a4a8283cdb7e861894d35544df7b735d19c34b6','d2c054c533ea513ad2e2a03f846d43f7a3d4a73c'}
    raw=ROOT/'sealed/ORIGINAL_RUNTIME.zip';index=common.read(ROOT/'sealed/RAW_INDEX.json')
    d=common.file_sha(raw);assert raw.stat().st_size==index['archive']['bytes'] and d==index['archive']['sha256']=='3d29bd3f427f71a8a2ba230547ab010bf266d9554918ce5ed67bf7ba94bf9171'
    with ZipFile(raw) as z:
        names=z.namelist();assert len(names)==len(set(names))==index['member_count']==5292 and set(names)==set(index['members'])
        for n in names:
            assert not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts
            p=(ROOT/n).resolve(strict=True);assert p.is_relative_to(ROOT)
            blob=z.read(n);record=index['members'][n]
            assert sha256(blob).hexdigest()==record['sha256'] and len(blob)==record['bytes'] and blob==p.read_bytes()
    formal=common.file_sha(ROOT/'postflight/FORMAL_AUDIT.json');assert formal=='a311c7c934ad59de0f5e2a1f841796693a5cc460a6440420cc85a85d6c795909'
    result=dict(A=a,B=b,refs=refs,formal_audit_sha256=formal,archive=dict(members=len(names),bytes=raw.stat().st_size,sha256=d))
    with (HERE/'CUSTODY.json').open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(b,result['archive'],flush=True)
if __name__=='__main__':verify()
