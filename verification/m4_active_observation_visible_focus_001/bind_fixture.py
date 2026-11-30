"""Bind the unchanged prior native asset, ordinary requests and historical proofs."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

PLAN='ad9845bdbb04dfa84463fb443327e9ef6403530d38170f365ad593e792cdb400'
BASELINE_CUSTODY='efa52819e88fdb9bc419d8e2f4da1bdc9c2500107109f3ae8133fb4afa6383ba'
OLD='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
ROTATED='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
BOUNDED='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
OLD_BINDING='60d43df574a1cf14620d5a7438cab4cc5cac6faeb72cf8b388c35b6b807b10b1'
ORDINARY_TX='d7a205256bf29d64b74a06b4a47047b2bcb6fdfa831c9eebbf5e39c4978463d7'


def verified(record):
    p=Path(record['path']).resolve(strict=True)
    assert stock.pin(p)==record
    return p


def main(root):
    pre=root/'preflight'
    out=pre/'fixture'
    out.mkdir(exist_ok=True)
    plan=stock.pinned(root/'review/PLAN.md',PLAN)
    admin_pin=stock.pin(root/'review/ADMISSION.json')
    admin=stock.read(verified(admin_pin))
    assert admin['plan_sha256']==PLAN and admin['cold_same_host_arms']==2 and admin['new_blind_rotations']==0
    bounded=root.parent/BOUNDED
    old=root.parent/OLD
    rotated=root.parent/ROTATED
    baseline=stock.pinned(bounded/'preflight/INSTALL_CUSTODY.json',BASELINE_CUSTODY)
    assert stock.read(verified(baseline))['candidate_commit']==admin['base']['commit']
    archive=stock.pinned(old/'preflight/fixture/ASSET_BINDING.json',OLD_BINDING)
    old_asset=stock.read(verified(archive))
    assert old_asset['asset']['sha256']==admin['native_h13_h14_fixture']
    assert old_asset['ordinary_rail_asset']['sha256']==admin['ordinary_rail']
    assert old_asset['save_count']==1 and old_asset['reopened_source_exact']
    retained={}
    scripts=out/'archived_source'
    scripts.mkdir(exist_ok=True)
    for key,row in old_asset.items():
        if not isinstance(row,dict) or 'path' not in row:
            continue
        if key in ('builder','builder_dependency'):
            n=Path(row['path']).name
            data=subprocess.check_output(['git','-C','D:/he_focus_e','show',
                    '9b07f803d:verification/m4_active_observation_reachable_views_001/'+n])
            assert len(data)==row['bytes'] and sha256(data).hexdigest()==row['sha256']
            path=scripts/n
            if path.exists():
                assert path.read_bytes()==data
            else:
                with path.open('xb') as f:
                    f.write(data)
            retained[key]=stock.pin(path)
        else:
            verified(row)
    r=bounded/'review/admin'
    ordinary=stock.pinned(r/'ORDINARY_PATH.json',admin['original_receipts']['ORDINARY_PATH.json'])
    official=stock.read(verified(ordinary))
    old_close=stock.pin(rotated/'recovery/slots/B/HOST_CLOSED.json')
    old_end=stock.read(verified(old_close))
    assert old_end['raw_host_geometry_unchanged'] and old_end['restored_scope']=='RAIL'
    proof=stock.read(verified(old_asset['proof']))
    task_history={}
    for k in ('h13','h14'):
        base=r/'ordinary'/k
        one_close=stock.pin(base/'PROCESS_CLOSE.json')
        historical={n:stock.pin(base/'task'/n) for n in ('TX.bin','RX.bin','PRODUCER.json')}
        assert historical['TX.bin']['sha256']==ORDINARY_TX
        assert historical['RX.bin']['sha256']==official[k]['raw_reference_only_sha']
        task_history[k]={'close':one_close,**historical}
    a={k:stock.read(verified(w['TX.bin']))['params']['arguments'] for k,w in task_history.items()}
    assert a['h13']==a['h14'] and set(a['h13'])=={'query','task_instruction'} and a['h13']['query']=={'mode':'active_observation'}
    mapping=proof['archive_object_role_map']['h13']
    rail=stock.read(verified(old_asset['requests']))['arguments']['RAIL_NATURAL']
    a['RAIL_NATURAL']={k:rail[k] for k in ('query','task_instruction')}
    req=out/'REQUESTS.json'
    stock.save(req,{'arguments':a,'actual_previous_ordinary':task_history,'historic_rail_arguments':old_asset['requests'],
                    'explicit_h13_current_roles':{'target':mapping['Component A'],'reference':mapping['Component B']}})
    reuse=out/'FIXTURE_REUSE.json'
    stock.save(reuse,{'passed':True,'new_authoring_processes':0,'new_authoring_saves':0,
                    'new_assets':0,'prior_binding':archive,'baseline':baseline,
                    'retained_previous_scripts':retained,'previous_real_native_close':old_close,
                    'previous_ordinary_contract':ordinary})
    binding=out/'ASSET_BINDING.json'
    keys=('asset','ordinary_rail_asset','stock','scopes','proof','authoring','prior_formal_source')
    stock.save(binding,{'passed':True,'save_count':0,'source_authoring_saves':0,'rasters':0,'reopened_source_exact':True,
                **{k:old_asset[k] for k in keys},'plan':plan,'admission':admin_pin,
                'requests':stock.pin(req),'reuse':stock.pin(reuse),
                'builder':stock.pin(__file__),'builder_dependency':stock.pin(HERE/'capture_contract.py')})
    print(stock.pin(binding))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
