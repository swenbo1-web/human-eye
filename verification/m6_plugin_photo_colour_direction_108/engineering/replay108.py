"""Re-verify actual 107 production receipts and prior isolation controls in place."""
import sys
from pathlib import Path
from hashlib import sha256
import subprocess

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_photo_colour_response_107/engineering'))
import audit107, replay107, audit105
from ordinary107 import ROOT as PRIOR, ENG as PREVIOUS, read, pin, put, ensure
ROOT=PRIOR.with_name('M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108')
ENG=ROOT/'engineering'
A='377e361f6f53bdee4d2bacd7945c8c2c16d6537c'
INPUTS={'b_'+name+'_001/texture':name for name in ('lee','holdout','artec','new','fresh')}
ANCHORS={
 'RAW_INVENTORY.json':'6966cbb3759a19816098a85b0f4a95900019024b55d864405cc976881bc43764',
 'product_B/PRODUCT.json':'7eb83860c7972272d24bbda1f804498851e5f85a3835169745ccd295e257d52f',
 'engineering/ORDINARY_107.json':'272e633b58296fcfe8da897129a247c53a75419e7f73246d6d9319803db45620',
 'engineering/A_REPLAY.json':'301a09309806fb47d0a68c4f96c427ed6381d501ca868e0b6ef98a9e071715f8'}


def product_check():
    source=read(PRIOR/'product_B/PRODUCT.json')['product']
    ensure(source['commit']==A,'Unexpected prior package')
    files=source['identity']['source_files']
    data=subprocess.check_output(['git','-C',str(VERIFY.parent),'cat-file','--batch'],
            input=''.join(A+':'+r['path']+'\n' for r in files).encode())
    offset=0
    for record in files:
        n=data.index(b'\n',offset)
        blob=data[offset:n].split()
        ensure(blob[1]==b'blob',record['path'])
        last=n+1+int(blob[-1])
        ensure(sha256(data[n+1:last]).hexdigest()==record['sha256'],'Prior git file changed')
        offset=last+1
    ensure(offset==len(data),'Unclaimed git data')
    return dict(commit=A,files=len(files),source_sha256=source['identity']['source_sha256'])


def signed_inputs(root):
    return {x['relative'].replace('\\','/'):x for x in read(root/'RAW_INVENTORY.json')['files']}


def check_archived(inventory,path):
    entry=inventory[Path(path).relative_to(PRIOR).as_posix()]
    actual=pin(path)
    ensure(all(entry[k]==actual[k] for k in ('bytes','sha256')),'Edited prior artifact')
    return actual


def earlier_controls():
    old=read(PREVIOUS/'A_REPLAY.json')
    ensure(pin(replay107.INDEX)==old['identity']['index'] and
           pin(replay107.RECEIPT)==old['identity']['receipts'],'106 archive changed')
    files=signed_inputs(replay107.BEFORE)
    identity=replay107.product()
    controls={}
    for r in read(replay107.RECEIPT)['rows']:
        key=r['relative']
        if key not in old['controls']: continue
        actual,_=replay107.replay_control(r,files,identity)
        ensure(actual==old['controls'][key],'106 control replay changed')
        controls[key]=dict(status=actual['status'],reason=actual['reason'],requests=len(actual['calls']),
                           originals=actual['wire'])
    ensure(set(controls)==set(old['controls']),'Missing archived control')
    return controls


def main():
    ENG.mkdir(exist_ok=True,parents=True)
    originals=signed_inputs(PRIOR)
    for rel,digest in ANCHORS.items():
        ensure(pin(PRIOR/rel)['sha256']==digest,'Wrong signed evidence')
    identity=product_check()
    audit105.pixels=audit107.after_cleanup_pixels
    cases={}
    controls={}
    for rec in read(PREVIOUS/'ORDINARY_107.json')['rows']:
        if rec['product']!=A: continue
        name=rec['relative']
        d=PREVIOUS/name
        verify=audit107.receipt(d)
        ensure(verify==rec and verify['source_sha256']==identity['source_sha256'],
               'Raw replay did not reproduce 107')
        items=[check_archived(originals,d/f) for f in ('ARMED.json','FORECAST.json','RESULT.json',
                    'production/TX.jsonl','production/RX.jsonl','production/IDENTITY.json','production/CLOSED.json')]
        for key in verify.get('delivery_pins',{}).values():
            ensure(check_archived(originals,key['path'])==key,'Original link changed')
        evidence=dict(slot=name,status=verify['state'],requests=len(verify['calls']),
                      receipt_sha256=audit107.fingerprint(verify),forecast=items[1],proof=items,
                      live_verified=verify.get('cold'),delivery=verify.get('delivery_pins'),
                      first_counts_rgb=verify['first_counts_rgb'],final_counts_rgb=verify['final_counts_rgb'],
                      first_rgb_hashes=verify['first_rgb_hashes'],final_rgb_hashes=verify['last_rgb_hashes'],
                      original_material_eligible=verify['eligibility'],exit=verify['closed'],port=verify['listener'],
                      forecast_clock=verify['calls']['FORECAST'])
        if name in INPUTS:
            cases[INPUTS[name]]=evidence
        else:
            controls[name]=evidence
        print(name,evidence['status'],evidence['first_counts_rgb'],evidence['final_counts_rgb'])
    ensure(len(cases)==5 and len(controls)==4,'Missing 107 controls')
    for k,v in audit107.RETAINED_DUPLICATES.items():
        ensure(check_archived(originals,v['path'])==v,'Replacement PNG not sealed')
    legacy=earlier_controls()
    record=dict(identity=identity,anchors=ANCHORS,cases=cases,controls=controls,
                prior_exact_duplicates=audit107.RETAINED_DUPLICATES,controls_106=legacy,
                calls_107=sum(c['requests'] for c in [*cases.values(),*controls.values()]),
                calls_106=sum(c['requests'] for c in legacy.values()),new_calls=0)
    print(put(ENG/'A_REPLAY.json',record))


if __name__=='__main__':
    main()
