"""105 final ordinary traffic and four archived RGB disagreements. No new model, GUI or service."""
from pathlib import Path
from hashlib import sha256
import sys
import subprocess
import json
import numpy as np

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_photo_colour_reference_105/engineering'))
from stage105 import ROOT as PREVIOUS, ENG as FORMER, read, pin, put, ensure
from audit105 import actual, pixels

ROOT = PREVIOUS.with_name('M6-PLUGIN-COHERENT-PHOTO-COLOUR-106')
ENG = ROOT/'engineering'
A = "47467a3e5fae2702d3c175e4c47f76ad36527012"
A_CASES = ('b_artec_002','b_lee_002','b_holdout_001')


def archive():
    path=PREVIOUS/'product_B2/PRODUCT.json'
    product=read(path)['product']
    ensure(product['commit']==A,'Unexpected A')
    sources=product['identity']['source_files']
    request=''.join(A+':'+r['path']+'\n' for r in sources)
    exported=subprocess.check_output(['git','-C',str(VERIFY.parent),'cat-file','--batch'],input=request.encode())
    base=0
    for r in sources:
        line=exported.index(b'\n',base)
        header=exported[base:line].split()
        ensure(len(header)==3 and header[1]==b'blob',str(r))
        end=line+1+int(header[2])
        ensure(sha256(exported[line+1:end]).hexdigest()==r['sha256'],'Git blob bytes differ')
        base=end+1
    ensure(base==len(exported),'Unread bytes')
    return {'commit':A,'source_count':len(sources),'source_sha256':product['identity']['source_sha256'],
            'manifest':pin(path)}


def replay(name,identity):
    folder=FORMER/name/'texture'
    source=read(folder/'ARMED.json')
    result=read(folder/'RESULT.json')
    rpc=folder/'production'
    init=read(rpc/'IDENTITY.json')['_meta']['human_eye']
    launched=read(rpc/'SPAWN.json')
    closed=read(rpc/'CLOSED.json')
    listener=result['owned_close']
    ensure(init['production_mode'] and
           init['source_sha256']==source['expected_identity']['source_sha256']==identity['source_sha256']
           and result['product']==identity['manifest'] and launched['argv'][-3]=='human_eye_plugin.production_server',
           'Production registration mismatch')
    ensure(closed['exit_code']==0 and closed['reader_closed'] and not closed['forced'] and
           closed['pid']==launched['pid'] and listener['process_reaped'] and not listener['forced'] and
           listener['original_addon_unchanged'] and not listener['released_port']['any_listener'],
           'Unconfirmed shutdown')
    calls,body=actual(folder)
    ensure(len(calls['GALLERY']['inline_png'])==4 and result['original_receipts_match'],
           'Same current / historic evidence not delivered')
    response=body['FORECAST']
    selection=response['selection']
    proposal=response['footprint']['proposed']
    prediction=response['surround_reference']
    frames={x['role']:x for x in prediction['originals_delivery']['files']}
    current=source['local_refine']['skin_appearance']
    ensure(selection['box']==result['selection'] and 'texture' not in current['reference'],'Invalid selection')
    guard=prediction['restriction']
    status=result['status']
    outcomes={}
    for view in ('front','oblique'):
        before,after,history=[pixels(frames[view+'_'+k]) for k in ('source','candidate','registered_reference')]
        expected=prediction['views'][view]
        for img,key in ((before,'source'),(after,'candidate'),(history,'registered_reference')):
            ensure(sha256(img.tobytes()).hexdigest()==expected['rgb_sha256'][key],'Raw image bytes changed')
        ensure(frames[view+'_registered_reference']['sha256']==current['reference']['photos'][view]['file']['sha256'],
               'Unbound historical photograph')
        bad=np.abs(after.astype(np.int16)-history)-np.abs(before.astype(np.int16)-history)
        yy,xx=np.where((bad>0).any(2))
        coords=np.column_stack([xx,yy]).tolist()
        ensure(expected['regressions_xy']==coords,'Unexpected measured disagreement')
        first=guard['initial_views'][view]
        early=next(p for p in folder.rglob('RENDER_RESULT.json')
                   if read(p)['pid']==guard['initial_render_process']['pid'])
        rec=read(early)['frames']['front' if view=='front' else 'target_angle']['candidate']['source_image']
        prior=pixels(rec)
        ensure(sha256(prior.tobytes()).hexdigest()==first['rgb_sha256']['candidate'],'Initial raw pixels differ')
        residual=np.abs(prior.astype(np.int16)-history)-np.abs(before.astype(np.int16)-history)
        early_y,early_x=np.where((residual>0).any(2))
        ensure(np.column_stack([early_x,early_y]).tolist()==first['regressions_xy'],'Initial bound wrong')
        detail=[]
        for key in coords:
            x,y=key
            detail.append(dict(pixel=key,before=before[y,x].tolist(),after=after[y,x].tolist(),
                               reference=history[y,x].tolist(),error_delta=bad[y,x].tolist(),
                               initial_error_delta=residual[y,x].tolist(),also_in_initial=key in first['regressions_xy']))
        outcomes[view]=dict(initial=rec,initial_first=first['regressions_xy'][:1],
                            initial_worsened=len(early_x),final_worsened=detail)
    if status=='trial_saved_verified':
        ensure(result['ordinary_verified'] and body['PREVIEW']['estimated_adjustments']==proposal and
               body['SAVE']['verification']['verified'] and body['VERIFY']['verified'] and
               pin(result['delivery']['path'])==result['delivery'],'Unverified saved result')
    else:
        ensure('PREVIEW' not in body and status=='material_pretrial_refusal' and result['native_unchanged']
               and response['reason']=='one_or_more_reference_channels_would_worsen','Unexpected refusal')
    return dict(case=name,original_result=pin(folder/'RESULT.json'),rpc=calls,status=status,
                wire=[pin(rpc/f) for f in ('TX.jsonl','RX.jsonl')],gallery=pin(folder/'GALLERY.json'),
                source=pin(folder/'ARMED.json'),forecast=pin(folder/'FORECAST.json'),box=selection['box'],
                proposed=len(proposal),addresses=proposal,views=outcomes,reason=response['reason'],
                closed=closed,listener=listener['released_port'])


if __name__=='__main__':
    ENG.mkdir(parents=True,exist_ok=True)
    identity=archive()
    cases=[replay(name,identity) for name in A_CASES]
    ensure(sum(len(x['views']['oblique']['final_worsened']) for x in cases)==4,'Missing contrary result')
    print(put(ENG/'A_REPLAY.json',dict(identity=identity,records=cases,
                                      earlier_calls=sum(len(r['rpc']) for r in cases),new_business=0)))
    for row in cases:
        print(row['case'],row['status'],row['proposed'],row['views']['oblique']['final_worsened'])
