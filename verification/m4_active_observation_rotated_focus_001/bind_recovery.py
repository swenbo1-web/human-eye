"""Make an immutable read-only reference to the already saved and reopened recovery asset."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

PLAN='f424718cb19de15654912e44a4d4b11ed8733e6027ff896f5edbeff1d3bf7da9'
OLD='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
BINDING_SHA='60d43df574a1cf14620d5a7438cab4cc5cac6faeb72cf8b388c35b6b807b10b1'
READABLE='3f8a466f90e95e953b0294509134e93d4a2b957573f2dccb817ff15f732b1c52'

def verified(pin):
    actual=stock.pin(pin['path'])
    assert actual==pin
    return Path(actual['path'])


def bind(root):
    p=root/'preflight/recovery'
    p.mkdir(parents=True,exist_ok=True)
    previous=root.parent/OLD/'preflight'
    plan=stock.pinned(root/'review/PLAN.md',PLAN)
    admission=stock.pin(root/'review/ADMISSION.json')
    admin=stock.read(verified(admission))
    assert admin['plan_sha256']==PLAN and admin['old_qualification_slots_started']==0
    sealed=stock.pinned(previous/'fixture/ASSET_BINDING.json',BINDING_SHA)
    old=stock.read(verified(sealed))
    assert old['asset']['sha256']==admin['native_fixture_sha256']
    assert old['ordinary_rail_asset']['sha256']==admin['ordinary_rail_sha256']
    calibration=stock.pinned(previous/'native_calibration/RESULT.json',READABLE)
    code_archive=p/'archived_source'
    code_archive.mkdir()
    retained={}
    for key,item in old.items():
        if not isinstance(item,dict) or 'path' not in item:
            continue
        if key in ('builder','builder_dependency'):
            name=Path(item['path']).name
            object_spec='9b07f803d:verification/m4_active_observation_reachable_views_001/'+name
            raw=subprocess.check_output(['git','-C','D:/he_focus_e','show',object_spec])
            assert len(raw)==item['bytes'] and sha256(raw).hexdigest()==item['sha256']
            copy=code_archive/name
            with copy.open('xb') as out:
                out.write(raw)
            retained[key]=stock.pin(copy)
        else:
            verified(item)
    binding=p/'ASSET_BINDING.json'
    with binding.open('xb') as out:
        out.write(verified(sealed).read_bytes())
    receipt=p/'FIXTURE_REUSE.json'
    stock.save(receipt,{'passed':True,'authoring_saves':0,'authoring_processes':0,
                        'plan':plan,'admission':admission,'old_original_binding':sealed,
                        'reused_binding':stock.pin(binding),'old_exact_calibration':calibration,
                        'retained_previous_scripts':retained})
    print(stock.pin(receipt))


if __name__=='__main__':
    bind(Path(sys.argv[1]).resolve(strict=True))
