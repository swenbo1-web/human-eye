"""Seal actual closed cold-slot sources independently for each formal phase."""
import argparse
from hashlib import file_digest,sha256
import json
from pathlib import Path
from time import perf_counter_ns
from zipfile import ZIP_DEFLATED,ZipFile
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import emit,read,require

SCOPES={'recovery':('A','B','RECOVERY_FORMAL_AUDIT.json'),
        'rotation':('B','C','ROTATION_FORMAL_AUDIT.json')}


def seal(root,phase):
    begun=perf_counter_ns()
    folder=root/phase
    arm_a,arm_b,audit_file=SCOPES[phase]
    audit=root/'postflight'/audit_file
    current=root/'preflight'/phase
    files=[audit,current/'FROZEN_BASELINE.json',current/'FROZEN_CANDIDATE.json']
    require(read(audit)['passed'] is True and
            read(current/'FROZEN_CANDIDATE.json')['phase']==phase,'formal_stage_audit_not_bound')
    for arm in (arm_a,arm_b):
        slot=folder/'slots'/arm
        require(read(slot/'RESULT.json')['passed'] and read(slot/'HOST_EXIT.json')['returncode']==0,
                'owned_slot_missing_or_open/'+arm)
        for path in sorted(slot.rglob('*')):
            if path.is_file() and not path.is_symlink():
                require(path.resolve().is_relative_to(slot.resolve()),'formal_slot_path_escape')
                files.append(path)
    destination=folder/'sealed'
    destination.mkdir()
    bundle=destination/'ORIGINAL_RUNTIME.zip'
    rows={}
    with ZipFile(bundle,'x',compression=ZIP_DEFLATED,compresslevel=6) as archive:
        for path in files:
            key=path.relative_to(root).as_posix()
            raw=path.read_bytes()
            require(key not in rows,'duplicate_phase_member')
            rows[key]={'bytes':len(raw),'sha256':sha256(raw).hexdigest()}
            archive.writestr(key,raw)
    with ZipFile(bundle) as archive:
        require(set(archive.namelist())==set(rows) and archive.testzip() is None,'phase_original_archive_invalid')
        for name,proof in rows.items():
            raw=archive.read(name)
            require(raw==(root/name).read_bytes() and len(raw)==proof['bytes'] and sha256(raw).hexdigest()==proof['sha256'],
                    'phase_sealed_original_bytes_changed/'+name)
    with bundle.open('rb') as stream:
        digest=file_digest(stream,'sha256').hexdigest()
    result={'phase':phase,'passed':True,'actual_native_slots':2,'models':0,'member_count':len(rows),
            'archive':{'sha256':digest,'bytes':bundle.stat().st_size},'members':rows,
            'complete_seal_ns':perf_counter_ns()-begun}
    emit(destination/'RAW_INDEX.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='members'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=tuple(SCOPES))
    args=parser.parse_args()
    seal(args.root,args.phase)
