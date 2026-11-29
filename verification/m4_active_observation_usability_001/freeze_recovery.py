"""Publish the cause-specific recovery gate without touching the original failing slot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

FAILED={
    'RESULT.json':'9f9035c592c63efa2a7dcc46188a815058bb0e833516df6314284c1a41e5a417',
    'BLENDER_LOG.bin':'960de5cf0c2ced04059487f202b18a0567adef27f439552cd11881f0eb998622',
    'HOST_EXIT.json':'d90c286e0bbfa268771b7d1d41a584c195a6c0e462731e89f2d7a809bbdf56ca',
}
FIRST_FREEZE='0c8e5632b6b01ae0331063dada2c0074bda767e980fe96c19f7dc976563ff50d'
CHANGED=frozenset(('report.py',))


def sha(content):
    return sha256(content).hexdigest()


def pin(path):
    p=Path(path).resolve(strict=True)
    v=p.read_bytes()
    return {'path':str(p),'bytes':len(v),'sha256':sha(v)}


def read(path):
    return json.loads(Path(path).read_bytes())


def emit(path,body):
    data=(json.dumps(body,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n').encode()
    with path.open('xb') as f:
        f.write(data)
    assert path.read_bytes()==data and read(path)==body
    result=pin(path)
    print(json.dumps(result))
    return result


def verify(row):
    assert pin(row['path'])==row, row['path']


def initial(root, here):
    pre=root/'preflight'
    failed=root/'slots/A'
    first={k:pin(failed/k) for k in FAILED}
    assert all(first[k]['sha256']==v for k,v in FAILED.items())
    result=read(failed/'RESULT.json')
    assert not result['passed'] and result['blender_started'] and result['actual_business_calls']==result['public_wire_calls']==0
    assert read(failed/'HOST_EXIT.json')['returncode']==1 and not (failed/'HOST_READY.json').exists()
    assert b"ModuleNotFoundError: No module named 'PIL'" in (failed/'BLENDER_LOG.bin').read_bytes()
    old=pin(pre/'FROZEN_BASELINE.json')
    assert old['sha256']==FIRST_FREEZE
    gate=read(old['path'])
    paths=root/'postflight/frozen_sources'
    originals=read(paths/'INDEX.json')
    remap={}
    for head in gate['inputs']:
        p=Path(head['path'])
        if p.parent==here and p.name in CHANGED:
            known,=(paths/k for k,v in originals.items() if v==head)
            archived=pin(known)
            assert archived['sha256']==head['sha256'] and archived['bytes']==head['bytes']
            remap[str(p)]=archived
        else:
            verify(head)
    assert set(Path(k).name for k in remap)==CHANGED
    for row in (*gate['fixture'].values(),gate['baseline_installation'],gate['candidate_installation']):
        verify(row)
    return gate,old,first,remap


def baseline(root,here,bootstrap,probe,qual):
    assert not (root/'slots_recovery').exists()
    pre=root/'preflight'
    gate,old,first,remap=initial(root,here)
    boot=read(bootstrap)
    assert boot['passed']
    assert boot['reproduced_without_pil'] and boot['actual_blender_runs']==0
    for row in boot['receipts'].values():
        verify(row)
    new=[pin(bootstrap), *boot['receipts'].values(), pin(here/'grade_recovery.py'),
         pin(here/'real_mcp_recovery.py'), pin(here/'owned_blender_peer_recovery.py'),
         pin(here/'verify_native_peer_bootstrap.py'), pin(here/'report.py'), pin(__file__)]
    assert all(row['sha256']!=remap[row['path']]['sha256'] for row in new if row['path'] in remap)
    for arm in 'AB':
        stub=read(probe/arm/'RESULT.json')
        tr=read(qual/arm/'RESULT.json')
        assert stub['passed'] and not stub['blender_started'] and stub['model']==0
        assert tr['passed'] and tr['replay_only'] and not tr['blender_started'] and tr['model']==0
        assert tr['actual_business_calls']==21 and tr['public_wire_calls']==25 and tr['originals_reopened']==6
        new.extend(pin(probe/arm/f) for f in ('RESULT.json','AT_APPOINTMENT.json','WIRE_INDEX.json'))
        new.extend(pin(qual/arm/f) for f in ('RESULT.json','WIRE_INDEX.json','DISCOVERY_BINDINGS.json','IMAGE_REOPEN.json','HOST_EXIT.json'))
    fixed=[remap.get(row['path'],row) for row in gate['inputs']]
    inputs=[*fixed,old,*first.values(),*new]
    assert len(inputs)==len({r['path'] for r in inputs})
    data={**gate,'stage':'baseline','recovery':True,'original_baseline':old,'initial_failed_A':first,
          'initial_blender_started':1,'initial_completed_slots':0,'recovery_allowed_once':True,
          'namespace':'slots_recovery','inputs':inputs}
    snapshots=root/'postflight/recovery_frozen_sources'
    snapshots.mkdir()
    for path in (here/'real_mcp_recovery.py',here/'owned_blender_peer_recovery.py',here/'report.py',
                 here/'grade_recovery.py',here/'verify_native_peer_bootstrap.py',Path(__file__)):
        (snapshots/path.name).write_bytes(path.read_bytes())
        assert sha((snapshots/path.name).read_bytes())==pin(path)['sha256']
    receipt=emit(pre/'REHEARSED_RECOVERY.json',data)
    assert read(receipt['path'])==data
    for row in inputs:
        verify(row)
    emit(pre/'FROZEN_BASELINE_RECOVERY.json',{**data,'inputs':[*inputs,receipt]})


def candidate(root,here):
    pre=root/'preflight'
    a=pin(pre/'FROZEN_BASELINE_RECOVERY.json')
    data=read(a['path'])
    assert data['recovery'] and (root/'slots_recovery/A').is_dir() and not (root/'slots_recovery/B').exists()
    for row in data['inputs']:
        verify(row)
    signed=pin(pre/'A_BASELINE_AUDIT_RECOVERY.json')
    proof=read(signed['path'])
    assert proof['passed'] and proof['arm']=='A' and proof['formal_Blender']==1 and proof['model_calls']==0
    emit(pre/'FROZEN_CANDIDATE_RECOVERY.json',{**data,'stage':'candidate','baseline_freeze':a,'baseline_audit':signed,
        'software_qualification':data['candidate_qualification'],'inputs':[*data['inputs'],a,signed]})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('here',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('phase',choices=('baseline','candidate'))
    p.add_argument('--bootstrap',type=Path)
    p.add_argument('--probe',type=Path)
    p.add_argument('--qualification',type=Path)
    o=p.parse_args()
    assert o.root.name=='M4-ACTIVE-OBSERVATION-USABILITY-001'
    if o.phase=='baseline':
        baseline(o.root,o.here,o.bootstrap,o.probe,o.qualification)
    else:
        candidate(o.root,o.here)

