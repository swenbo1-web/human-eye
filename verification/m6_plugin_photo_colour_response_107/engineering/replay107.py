"""Replay the 106 A frames, production receipts and isolation controls. No live trial."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import numpy as np

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_coherent_photo_colour_106/engineering'))
from ordinary106 import ROOT as BEFORE, ENG as PREVIOUS, read, pin, put, ensure
from audit105 import actual,pixels

ROOT=BEFORE.with_name('M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107')
ENG=ROOT/'engineering'
A='99a6eac3de58e32eda8897adfa9a5ee0b6ef3341'
PAIRS={'artec':'b_artec_002','lee':'b_lee_002','holdout':'b_holdout_002','new':'b_new_001'}
INDEX=BEFORE/'RAW_INVENTORY.json'
RECEIPT=PREVIOUS/'ORDINARY_106.json'


def product():
    base=BEFORE/'product_B2/PRODUCT.json'
    record=read(base)['product']
    ensure(record['commit']==A,'Archived product is not A')
    files=record['identity']['source_files']
    requests=''.join(A+':'+r['path']+'\n' for r in files)
    contents=subprocess.check_output(['git','-C',str(VERIFY.parent),'cat-file','--batch'],input=requests.encode())
    offset=0
    for file in files:
        edge=contents.index(b'\n',offset)
        header=contents[offset:edge].split()
        ensure(len(header)==3 and header[1]==b'blob',file['path'])
        end=edge+1+int(header[2])
        ensure(sha256(contents[edge+1:end]).hexdigest()==file['sha256'],'Source mismatch')
        offset=end+1
    ensure(len(contents)==offset,'Unexpected git data')
    return dict(commit=A,sources=len(files),source_sha256=record['identity']['source_sha256'],manifest=pin(base))


def archived(inventory,path):
    ref=pin(path)
    item=inventory[Path(path).relative_to(BEFORE).as_posix()]
    ensure(all(ref[k]==item[k] for k in ('bytes','sha256')),'Unsealed '+str(path))
    return ref


def rgb_delta(before,current,target):
    error=np.abs(current.astype(np.int16)-target)-np.abs(before.astype(np.int16)-target)
    y,x=np.where((error>0).any(axis=2))
    return {'regression_counts_rgb':np.count_nonzero(error>0,axis=(0,1)).tolist(),
            'regressions_xy':np.column_stack((x,y)).tolist(),
            'regressions':[dict(x=int(i),y=int(j),before=before[j,i].tolist(),now=current[j,i].tolist(),
                                target=target[j,i].tolist(),signed_error_change=error[j,i].tolist())
                           for j,i in zip(y,x)],
            'rgb_sha256':{label:sha256(img.tobytes()).hexdigest() for label,img in
                          [('source',before),('candidate',current),('registered_reference',target)]}}


def both_steps(folder,prediction,inventory):
    photos={x['role']:x for x in prediction['originals_delivery']['files']}
    seed=prediction['uniform_half']
    tests={}
    for phase,pid,views in (('first',seed['initial_render_process']['pid'],seed['initial_views']),
                             ('retry',prediction['render_process']['pid'],prediction['views'])):
        result,= [f for f in folder.rglob('RENDER_RESULT.json') if read(f)['pid']==pid]
        archived(inventory,result)
        frames=read(result)['frames']
        tests[phase]={}
        for view,label in (('front','front'),('oblique','target_angle')):
            refs=[frames[label][role]['source_image'] for role in ('source','candidate')]
            refs.append(photos[view+'_registered_reference'])
            observed=rgb_delta(*(pixels(row) for row in refs))
            expected=views[view]
            ensure(observed['regressions_xy']==expected['regressions_xy'] and
                   observed['rgb_sha256']==expected['rgb_sha256'],'Rendered RGB or adverse pixels differ')
            observed['source_files']=[archived(inventory,x['path']) for x in refs]
            tests[phase][view]=observed
    return tests


def replay_control(row,inventory,identity):
    directory=PREVIOUS/row['relative']
    result=read(directory/'RESULT.json')
    service=directory/'production'
    names=['ARMED.json','RESULT.json','production/CLOSED.json','production/SPAWN.json',
           'production/TX.jsonl','production/RX.jsonl']
    evidence=[archived(inventory,directory/name) for name in names]
    launched=read(service/'SPAWN.json')
    done=read(service/'CLOSED.json')
    closed=result['owned_close']
    ensure(row['product']==A and result['product']==identity['manifest'] and
           launched['argv'][-3]=='human_eye_plugin.production_server' and
           closed['process_reaped'] and not closed['forced'] and closed['original_addon_unchanged'] and
           not closed['released_port']['any_listener'] and result['source_unchanged'] and
           done['pid']==launched['pid'] and done['reader_closed'] and not done['forced'],'Unverified service')
    if row['state']=='production_registration_refused':
        ensure(done['exit_code'] and result['detail'] in (service/'STDERR.txt').read_text('utf8'),
               'Registration did not stop')
        calls={}; body={}
    else:
        identity_actual=read(service/'IDENTITY.json')['_meta']['human_eye']
        ensure(done['exit_code']==0 and identity_actual['production_mode'] and
               identity_actual['source_sha256']==read(directory/'ARMED.json')['expected_identity']['source_sha256']
               ==identity['source_sha256'],'Wrong runtime identity')
        evidence.append(archived(inventory,service/'IDENTITY.json'))
        calls,body=actual(directory)
        ensure(calls==row['calls'],'Wire differs from first receipt')
    return dict(slot=row['relative'],status=row['state'],reason=row['reason'],wire=evidence,
                calls=calls,closed=done,released=closed['released_port']),body


def main():
    ENG.mkdir(parents=True,exist_ok=True)
    ensure(pin(INDEX)['sha256']=='7f61b05c85db44de89d923e2100fd1e59d07e31fd7424261b4910a338c30a356'
           and pin(RECEIPT)['sha256']=='980076c63791b2b1e53e5ed3b18b129d187543cc4bf027cacb3da6f5e5b519d0',
           'Historical pins changed')
    inventory={f['relative'].replace('\\','/'):f for f in read(INDEX)['files']}
    identity=product()
    identity['index']=pin(INDEX)
    identity['receipts']=archived(inventory,RECEIPT)
    archived(inventory,identity['manifest']['path'])
    primary={}; controls={}
    for row in read(RECEIPT)['rows']:
        if row['product']!=A: continue
        original,body=replay_control(row,inventory,identity)
        if row['relative'] not in {p+'/texture' for p in PAIRS.values()}:
            controls[row['relative']]=original
            continue
        case=next(tag for tag,name in PAIRS.items() if name==row['generation'])
        directory=PREVIOUS/row['relative']
        forecast=body['FORECAST']
        footprint=forecast['footprint']
        ensure(row['received_originals_match'] and len(original['calls']['GALLERY']['inline_png'])==4,
               'No registered pair')
        measured=both_steps(directory,forecast['surround_reference'],inventory)
        proposal=footprint['proposed']
        original.update(steps=measured,forecast=archived(inventory,directory/'FORECAST.json'),
                        box=forecast['selection']['box'],counts=row['path_counts'],proposed=proposal,
                        estimate=forecast['photo_estimate']['correction_sha256'],ready=row['eligibility'])
        if row['state']=='trial_saved_verified':
            ensure(body['PREVIEW']['estimated_adjustments']==proposal and body['SAVE']['verification']['verified']
                   and body['VERIFY']['verified'],'Saved state not observed')
            original['delivery']={k:archived(inventory,v) for k,v in row['delivery'].items()}
        else:
            ensure(row['state']=='material_pretrial_refusal' and 'PREVIEW' not in body
                   and read(directory/'RESULT.json')['native_unchanged'],'Unexpected unsaved state')
        primary[case]=original
        print(case,original['status'],[[v['regression_counts_rgb'] for v in w.values()] for w in measured.values()])
    ensure(set(primary)==set(PAIRS),'Pair endpoints absent')
    print(put(ENG/'A_REPLAY.json',dict(identity=identity,records=primary,controls=controls,
             paired_prior_calls=sum(len(r['calls']) for r in primary.values()),
             control_prior_calls=sum(len(r['calls']) for r in controls.values()),new_calls=0)))


if __name__=='__main__':
    main()
