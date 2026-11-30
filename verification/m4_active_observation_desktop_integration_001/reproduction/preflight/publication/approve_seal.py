"""Pin precisely the closed files authorized for this experiment's local seal."""
import json
from pathlib import Path
import sys
import tomllib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent))
import desktop_registration as reg


def check(name,equals):
    value=reg.read(ROOT/name)
    for field,want in equals.items():
        actual=value
        for key in field.split('.'):
            actual=actual[key]
        reg.require(type(actual) is type(want) and actual==want,'terminal receipt did not pass '+name+'/'+field)
    return {'path':name,'sha256':reg.pin(ROOT/name)['sha256'],'equals':equals}


def approval():
    groups=[]
    def add(name,root,*checks,kind='tree'):
        groups.append({'name':name,'root':root,'kind':kind,'checks':list(checks)})
    a=check('slots/A/RESULT.json',{'passed':True,'blender_started':True,'model':0,'actual_business_calls':16})
    b=check('slots/B/RESULT.json',{'passed':True,'blender_started':True,'model':0,'actual_business_calls':16})
    independent=check('postflight/INDEPENDENT_IMPLEMENTATION_REVIEW.json',{'passed':True})
    product=check('preflight/product/PROVENANCE.json',{'conflict_count':0,'parsed_and_compiled':True})
    offline=check('preflight/history/RESULT.json',{'passed':True,'cases_passed':194,'Blender':0,'models':0})
    desktop=check('preflight/desktop/final/registration/RESULT.json',{'passed':True,'native_launches':0,'models':0,
                  'A_actual_client.app_server_invoked_actual_MCP':True,'B_actual_client.app_server_invoked_actual_MCP':True,
                  'restored_actual_client.app_server_invoked_actual_MCP':True})
    portable=check('preflight/portable/DIFFERENTIAL.json',{'passed':True,
                          'candidate_regressions_in_full_suite_after_attribution':0})
    install=check('install/INSTALL_CUSTODY.json',{'formal_builds':1,'formal_installs':1,'runtime_files':147})
    fixtures=check('preflight/fixture/ASSET_BINDING.json',{'passed':True,'save_count':0})
    add('installation','install',install)
    add('source-custody','preflight/product',product)
    add('fixture','preflight/fixture',fixtures)
    add('history','preflight/history',offline)
    add('portable','preflight/portable',portable)
    add('desktop-registered','preflight/desktop/final',desktop)
    for name,label in [('rehearsal','first'),('verified','second')]:
        path=f'preflight/desktop/{name}/registration/FAILED_REHEARSAL.json'
        add(f'desktop-preflight-{label}',path,check(path,{'passed':False}),kind='file')
    for arm,receipt in (('A',a),('B',b)):
        prefix=f'slots/{arm}'
        add(f'live-{arm.lower()}',prefix,receipt,
            check(prefix+'/HOST_CLOSED.json',{'raw_host_geometry_unchanged':True,'failure':None}),
            check(prefix+'/HOST_EXIT.json',{'returncode':0}),
            *[check(prefix+'/'+kind+'/CLOSED.json',{'closed_from_public_eof':True,'process_exit':0,'trailing_bytes':0})
              for kind in ('ordinary','dedicated')])
        old='preflight/production_replay_qualification/'+arm
        selected='preflight/production_replay_qualification_selected/'+arm
        revision='preflight/production_replay_qualification_revision/'+arm
        probe='preflight/real_entry_probe/'+arm
        bind='preflight/native_peer_bootstrap/'+arm
        for base,version,ok in [(old,'closed-original',False),(selected,'selected-original',False),
                                (revision,'full-replay',True),(probe,'entry-probe',True),(bind,'bootstrap',True)]:
            x=check(base+'/RESULT.json',{'passed':ok})
            add(f'preflight-{arm.lower()}-{version}',base,x)
    add('postflight-grade','postflight/INDEPENDENT_IMPLEMENTATION_REVIEW.json',independent,kind='file')
    add('postflight-checker','postflight/independent_implementation_check.py',independent,kind='file')
    for filename in ('FROZEN_BASELINE.json','FROZEN_CANDIDATE.json','DESKTOP_NATIVE_A.json','DESKTOP_NATIVE_B.json',
                     'desktop_registration.py','desktop_rehearsal.py','replay_history.py','freeze.py'):
        path='preflight/'+filename
        add('source-'+filename.lower().replace('.','-').replace('_','-'),path,desktop,kind='file')
    for filename in ('real_mcp.py','owned_blender_peer.py','replay_peer.py','capture_contract.py'):
        path='preflight/native_runner/'+filename
        add('actual-'+filename.replace('.','-').replace('_','-'),path,b,kind='file')
    add('publication','preflight/publication',check('preflight/publication/PRODUCT_SNAPSHOT.json',{'checkout_clean':True}))
    isolated={}
    for rel in ('preflight/desktop/final','slots/A/ordinary','slots/A/dedicated','slots/B/ordinary','slots/B/dedicated'):
        for suffix in ('.codex/config.toml','.codex/hooks.json'):
            path=f'{rel}/{suffix}'
            isolated[path]=reg.pin(ROOT/path)['sha256']
    dest=HERE/'SEAL_APPROVAL.json'
    reg.write(dest,{'schema':'human-eye-desktop-batch-seal-v1','batch':reg.BATCH,'status':'closed_artifacts_approved',
                    'groups':groups,'isolated_registrations':isolated})
    print(json.dumps(reg.pin(dest)))


if __name__=='__main__':
    approval()

