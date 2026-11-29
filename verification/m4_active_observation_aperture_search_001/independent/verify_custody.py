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
    a,b=common.check_package('BASELINE_INSTALL_CUSTODY.json','9b53cf1366cbb1eb9466b7598569ded7597f74f1'),common.check_package('INSTALL_CUSTODY.json','31b0fc03b2bba7d57ce3c506124fd52f78040e39')
    assert a['wheel_sha256']=='a1856d3317ecbd6a50e0c48b12517c2312e79f80ecab1ccdd8c90f062631d27c' and b['wheel_sha256']=='a84d8db15d3cced40e5e791b7c07c644d7ac8874a85ecf98b3fd5f67b585c7df'
    g=common.git
    assert g('rev-parse','31b0fc03b2bba7d57ce3c506124fd52f78040e39^').decode().strip()=='9b53cf1366cbb1eb9466b7598569ded7597f74f1'
    assert g('diff','--name-only','9b53cf1366cbb1eb9466b7598569ded7597f74f1','31b0fc03b2bba7d57ce3c506124fd52f78040e39').decode().splitlines()==['human_eye_plugin/observation_focus.py']
    refs=g('-c','http.proxy=','ls-remote','origin','refs/heads/codex/m4-active-observation-aperture-search-product','refs/heads/codex/m4-active-observation-aperture-search-001','refs/heads/main').decode().splitlines()
    assert set(l.split()[0] for l in refs)=={'31b0fc03b2bba7d57ce3c506124fd52f78040e39','3c9f71ef418d9ea89cce01fce4801d71325d5c0c','d2c054c533ea513ad2e2a03f846d43f7a3d4a73c'}
    raw=ROOT/'sealed/ORIGINAL_RUNTIME.zip';index=common.read(ROOT/'sealed/RAW_INDEX.json')
    d=common.file_sha(raw);assert raw.stat().st_size==index['archive']['bytes'] and d==index['archive']['sha256']=='bfe1f43c943d50c6fdd6172269cf6148e1ab61f5b262844a9ade3998fc7c82bc'
    with ZipFile(raw) as z:
        names=z.namelist();assert len(names)==len(set(names))==index['member_count']==6836 and set(names)==set(index['members'])
        for n in names:
            assert not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts
            p=(ROOT/n).resolve(strict=True);assert p.is_relative_to(ROOT)
            blob=z.read(n);record=index['members'][n]
            assert sha256(blob).hexdigest()==record['sha256'] and len(blob)==record['bytes'] and blob==p.read_bytes()
    formal=common.file_sha(ROOT/'postflight/FORMAL_AUDIT.json');assert formal=='f1fdacb7429ccdaf184430d20bf04cf8e4f036cc3ced34641ae76313b3e29bdc'
    result=dict(A=a,B=b,refs=refs,formal_audit_sha256=formal,archive=dict(members=len(names),bytes=raw.stat().st_size,sha256=d))
    with (HERE/'CUSTODY.json').open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    print(b,result['archive'],flush=True)
if __name__=='__main__':verify()
