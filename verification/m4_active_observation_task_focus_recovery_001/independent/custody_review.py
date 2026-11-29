from pathlib import Path, PurePosixPath
from hashlib import sha256,file_digest
from zipfile import ZipFile
import json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=Path(r'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/review/admin')
sys.path.insert(0,str(OLD))
from run_task_only import read,save,digest
import verify_custody as cust
cust.ROOT=ROOT
a=cust.package('BASELINE_INSTALL_CUSTODY.json','b3639c44e02a72eb13c1d82261a1e478313b545d',147,'10a4182abcfb7ddbf2f30d0e556ff9fac532e5a969acd06f1f32b6e2975eed95','2f708c060edae154194136047fffd874a543f8aded92898f5027f0b10b3a5fa9')
b=cust.package('INSTALL_CUSTODY.json','bd6f9066877cbb8a40cece4343ae0be0e6fbffec',147,'960856b6e659547ff9f8ae733afa4839f643e3595b94bb955e9ce4040585f7ba','e015af2f9b40730391001d69b85cae0f6d512d27bb414b8094f6bc1bc944bdec')
assert cust.git('rev-parse','bd6f9066877cbb8a40cece4343ae0be0e6fbffec^').decode().strip()=='b3639c44e02a72eb13c1d82261a1e478313b545d'
assert cust.git('diff','--name-only','b3639c44e02a72eb13c1d82261a1e478313b545d','bd6f9066877cbb8a40cece4343ae0be0e6fbffec').decode().splitlines()==['human_eye_plugin/task_focus.py']
remote=cust.git('-c','http.proxy=','ls-remote','origin','refs/heads/main','refs/heads/codex/m4-active-observation-task-focus-recovery-product','refs/heads/codex/m4-active-observation-task-focus-recovery-001','refs/heads/codex/m4-active-observation-task-focus-recovery-plan').decode().splitlines()
assert {l.split()[0] for l in remote}=={'bd6f9066877cbb8a40cece4343ae0be0e6fbffec','6ff44af1e19b1f08c53f21508460aae8d91570f0','d2c054c533ea513ad2e2a03f846d43f7a3d4a73c','f126652b510e54913f855af04428d69250221057'}
p=ROOT/'sealed'; ip=p/'RAW_INDEX.json'; zp=p/'ORIGINAL_RUNTIME.zip'
assert cust.sha(ip)=='897a25f779a63dfaa640682a4644d04f8576ace347bc0818e65e51097aa3013f' and cust.sha(ROOT/'postflight/FORMAL_AUDIT.json')=='2ccee3c9080c40a04a6c65f592f79431d9fac565134c8cdee20a3d9220aaf660'
index=read(ip)
assert cust.sha(zp)==index['archive']['sha256']=='99cdd1f2a8c81eca2a9dec71458e1a00bd9ea25b2c791bb7ea46b5a4dc81d901' and zp.stat().st_size==index['archive']['bytes']
with ZipFile(zp) as archive:
    names=archive.namelist()
    assert set(names)==set(index['members']) and len(names)==len(set(names))==index['member_count']==6758
    for name in names:
        rel=PurePosixPath(name);assert not rel.is_absolute() and '..' not in rel.parts
        path=(ROOT/name).resolve(strict=True);assert path.is_relative_to(ROOT) and path.is_file()
        blob=archive.read(name);row=index['members'][name]
        assert len(blob)==row['bytes'] and sha256(blob).hexdigest()==row['sha256'] and blob==path.read_bytes()
save(HERE/'CUSTODY.json',dict(A=a,B=b,official_sha256='2ccee3c9080c40a04a6c65f592f79431d9fac565134c8cdee20a3d9220aaf660',zip_sha256='99cdd1f2a8c81eca2a9dec71458e1a00bd9ea25b2c791bb7ea46b5a4dc81d901',members=len(names),bytes=zp.stat().st_size,ref_check=remote))
print('accepted',len(names),zp.stat().st_size)
