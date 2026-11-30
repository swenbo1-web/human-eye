"""Sign the two closed-scope native phase admissions without touching prior inputs."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import desktop_registration as reg

ROOT=reg.ROOT
PRE=ROOT/'preflight'


def freeze(arm):
    plan=ROOT/'review/PLAN.md'
    admission=ROOT/'review/ADMISSION.json'
    p=reg.read(admission)
    reg.require(reg.pin(plan)['sha256']==p['plan_sha256'] and p['batch']==reg.BATCH,
                'fixed planning inputs differ')
    fixtures=PRE/'fixture/ASSET_BINDING.json'
    asset=reg.read(fixtures)
    installed=ROOT/'install/INSTALL_CUSTODY.json'
    user_pins=reg.verify_live_registration()
    inputs=[plan,admission,fixtures,installed,Path(__file__),PRE/'desktop_registration.py',
            PRE/'desktop_rehearsal.py', PRE/'replay_history.py',PRE/'product/PROVENANCE.json',
            PRE/'portable/DIFFERENTIAL.json',PRE/'history/RESULT.json',
            PRE/'desktop/final/registration/RESULT.json',
            ROOT/'install/launcher_evidence/BINDING_RECEIPT.json']
    inputs.extend(PRE/'native_runner'/name for name in ('real_mcp.py','owned_blender_peer.py','replay_peer.py','capture_contract.py'))
    inputs.extend(Path(value['path']) for value in asset.values() if isinstance(value,dict) and 'path' in value)
    inputs.extend(Path(value['path']) for value in asset['raw_captures'].values())
    for label in 'AB':
        for stage in ('real_entry_probe','native_peer_bootstrap','production_replay_qualification_revision'):
            ready=PRE/stage/label/'RESULT.json'
            gate=reg.read(ready)
            reg.require(gate['passed'] is True and gate.get('blender_started',False) is False,
                        'required actual offline production admission failed')
            inputs.append(ready)
    replay=reg.read(PRE/'history/RESULT.json')
    reg.require(replay['passed'] and replay['cases_passed']==replay['raw_closed_inputs']==194,
                'the installed candidate did not preserve all frozen 194 replays')
    desktop=reg.read(PRE/'desktop/final/registration/RESULT.json')
    reg.require(desktop['passed'] and all(desktop[key]['app_server_invoked_actual_MCP'] and desktop[key]['tool_count']==6
                for key in ('A_actual_client','B_actual_client','restored_actual_client'))
                and all(entry['same_values'] for entry in desktop['rollback_managed_files']),
                'the desktop does not load and restore both exact identities')
    portable=reg.read(PRE/'portable/DIFFERENTIAL.json')
    reg.require(portable['passed'] and portable['candidate_regressions_in_full_suite_after_attribution']==0,
                'the full portable suites disclose an unexplained integration failure')
    if arm=='B':
        left=ROOT/'slots/A'
        result=reg.read(left/'RESULT.json')
        reg.require(result['passed'] and result['blender_started'] and not result['model'],
                    'A must be successfully closed before candidate reservation')
        for name in ('RESULT.json','HOST_CLOSED.json','HOST_EXIT.json','WIRE_INDEX.json','AUDIT_PINS.json',
                     'IMAGE_REOPEN.json', 'ordinary/CLOSED.json','dedicated/CLOSED.json'):
            inputs.append(left/name)
        inputs.append(PRE/'FROZEN_BASELINE.json')
    a=PRE/'DESKTOP_NATIVE_A.json'
    b=PRE/'DESKTOP_NATIVE_B.json'
    inputs.extend((a,b))
    pinned=[reg.pin(path) for path in sorted(set(x.resolve(strict=True) for x in inputs),key=str)]
    output={'batch':reg.BATCH,'phase':'baseline' if arm=='A' else 'candidate',
            'baseline_installation':reg.pin(a), 'candidate_installation':reg.pin(b),
            'protected_desktop_inputs':user_pins,'inputs':pinned,
            'run_contract':{'same_host_order':['A','B'],'real_own_blender_slots_max':2,
                            'models':0,'extra_assets':0,'retries':0,
                            'quality':'standard directory and nearest named/id, 0.5m/500mm, M4 same-frame visual and terminal closure'}}
    name='FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'
    reg.write(PRE/name,output)
    print(json.dumps(reg.pin(PRE/name)))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('arm',choices=('A','B'))
    freeze(ap.parse_args().arm)


