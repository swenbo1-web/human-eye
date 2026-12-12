"""Verify ordinary engineering records from logs and public PNGs only. No hidden atlas or scoring data."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from PIL import Image
from stage105 import ENG, ROOT, pin, read, put, ensure, source_pins
from audit103 import actual


def pixels(row):
    f=Path(row['path'])
    ensure(f.stat().st_nlink==1 and pin(f)['sha256']==row['sha256'],'PNG identity')
    with Image.open(f) as image:
        ensure(image.format=='PNG' and image.size==(1440,1440),'Pixel dimensions')
        return np.asarray(image.convert('RGB'))


def full_frames(job):
    source=read(job.with_name('RENDER_RESULT.json'))
    recorded=[]
    for view,data in source['frames'].items():
        states=data if not data.get('path') else {'draft':data}
        for label,row in states.items():
            full=row['source_image']
            ensure(full['path'].endswith('_full.png'),'Missing direct render')
            image=pixels(full)
            ensure(np.array_equal(image,pixels(row)),'Original direct render differs after encoding')
            recorded.append(dict(view=view,stage=label,path=full['path'],bytes=full['bytes'],sha256=full['sha256'],
                                 output_sha256=row['sha256'],rgb=sha256(image.tobytes()).hexdigest(),
                                 render_ns=row['render_ns']))
    return recorded


def measured(body,slot,*,initial=False):
    prediction=body.get('surround_reference') or {}
    if not prediction.get('views'):
        return dict(status=prediction.get('status'),reason=prediction.get('reason'))
    photographs={x['role']:x for x in prediction['originals_delivery']['files']}
    revision=prediction.get('restriction') or {}
    if initial:
        pid=revision['initial_render_process']['pid']
        frame=next(read(p)['frames'] for p in slot.rglob('RENDER_RESULT.json') if read(p)['pid']==pid)
        for view,native in (('front','front'),('oblique','target_angle')):
            for state in ('source','candidate'):
                photographs[view+'_'+state]=frame[native][state]
    proof={}
    for view,doc in (revision['initial_views'] if initial else prediction['views']).items():
        now,proposed,old=[pixels(photographs[view+'_'+k]) for k in ('source','candidate','registered_reference')]
        for image,role in ((now,'source'),(proposed,'candidate'),(old,'registered_reference')):
            ensure(sha256(image.tobytes()).hexdigest()==doc['rgb_sha256'][role],'RGB of comparison differs')
        err=np.abs(now.astype(np.int16)-old)
        corrected=np.abs(proposed.astype(np.int16)-old)
        delta=corrected-err
        farther=(delta>0).any(axis=2)
        mixed=farther&(delta<0).any(axis=2)
        moved=(now!=proposed).any(axis=2)
        known=(err==0).all(axis=2)
        fell=((delta<0).any(axis=2))&~farther
        yy,xx=np.where(farther)
        if doc.get('regressions_xy') is not None:
            ensure(np.column_stack([xx,yy]).tolist()==doc['regressions_xy'],'Regression location differs')
        examples=[]
        for y,x in zip(yy,xx):
            examples.append(dict(x=int(x),y=int(y),original=now[y,x].tolist(),proposal=proposed[y,x].tolist(),
                                 old_photo=old[y,x].tolist(),error_change=delta[y,x].tolist()))
        whole=doc['regions']['whole']
        cells={'changed_pixels':int(moved.sum()),'mixed_channels':int(mixed.sum()),
               'closer_only':int(fell.sum()),'previously_equal_now_different':int((known&moved).sum()),
               'remaining_off_reference':int((corrected!=0).any(axis=2).sum()),
               'max_error_increase_dn':int(delta.max(initial=0))}
        ensure(all(whole[k]==v for k,v in cells.items()),'Unconfirmed rendered comparison')
        cells.update(worsened_pixels=len(examples),worsened_channels=int((delta>0).sum()),
                     original_absolute_error=int(err.sum()),proposal_absolute_error=int(corrected.sum()),
                     regressions=examples)
        if view=='front':
            rect=body['selection']['box']
            x1,y1,x2,y2=[rect[k] for k in ('x1','y1','x2','y2')]
            outside=moved.copy()
            outside[y1:y2,x1:x2]=False
            cells['outside_changed_pixels']=int(outside.sum())
            cells['outside_worsened_pixels']=int((outside&farther).sum())
            ensure(cells['outside_changed_pixels']==doc['regions']['outside_box']['changed_pixels'],
                   'Selection changed')
        proof[view]=cells
    result=dict(views=proof,images=photographs,
                renders=revision['initial_renders'] if initial else prediction.get('renders_completed'),
                renderer=revision['initial_render_process'] if initial else prediction.get('render_process'))
    if not initial and revision:
        final=body['footprint']
        held={tuple(x['texel_top_left']) for x in final['retained'] if x['reason']=='photo_regression_support'}
        remaining={tuple(x['texel_top_left']) for x in final['proposed']}
        ensure(held=={tuple(x) for x in revision['drop_xy']} and not (held & remaining)
               and len(held)+len(remaining)==revision['initial_texels'],'Screening mismatch')
        result.update(removed=revision['drop_xy'],unassigned=revision['unassigned_pixels'],
                      initial=measured(body,slot,initial=True))
    return result


def check_inputs(slot,reg):
    spec=read(slot/'ARMED.json')['local_refine']
    package=read(reg['product']['path'])
    ensure(Path(spec['workspace'])==slot,'Not an isolated slot')
    mode=reg['setup']['variant']
    copies=read(slot/'INDEPENDENT_INPUTS.json')
    expected={str(Path(p['path'])):p['sha256'] for p in source_pins(spec)}
    ensure({x['private_copy']['path']:x['private_copy']['sha256'] for x in copies}==expected,
           'Unrecorded registered file')
    for row in copies:
        p=row['private_copy']
        ensure(row['source']['sha256']==p['sha256'] and Path(p['path']).is_relative_to(slot/'registered'),
               'Different registered input')
    if mode!='complete':
        ensure(not any(k in json.dumps(spec).lower() for k in ('vault','full_reference','owner_blend')),
               'Unapproved inputs')
        ensure(set(Path(x).suffix for x in expected)<=set(('.npz','.json','.png')),'Unexpected file type')
    history=spec['skin_appearance']['reference']
    opened={}
    log=slot/'GUI_OPEN.jsonl'
    for line in log.read_text('utf8').splitlines():
        entry=json.loads(line)
        f=Path(entry['path']).resolve()
        if not f.is_relative_to(slot):
            ensure(f.is_relative_to(Path(package['path']).resolve()) and f.suffix=='.py','External input')
        if entry['mode'] and 'r' in entry['mode']:
            opened[str(f)]=opened.get(str(f),0)+1
    loaded={p:opened.get(p,0) for p in expected}
    workers=[]
    for job in sorted(slot.rglob('RENDER_REQUEST.json')):
        data=read(job)
        process=read(job.with_name('RENDER_PROCESS.json'))
        ensure(process['reaped'] and process['profile_removed'] and Path(data['snapshot_path']).is_relative_to(slot),
               'Unverified render shutdown or wrong source')
        recipes=[row for row in data['config'].values() if isinstance(row,dict) and 'candidate' in row]
        if mode!='complete':
            ensure(all(row.get('reference') is None for row in recipes),
                   'Renderer given a historical atlas')
            ensure(all(Path(row['path']).is_relative_to(slot) for row in source_pins(data['config'])),
                   'Render input outside private slot')
        workers.append(dict(input=pin(job),process=pin(job.with_name('RENDER_PROCESS.json')),
                            deadline_ns=data['deadline_ns'],wall_ns=process['background_wall_ns'],
                            exit=process['exit_code'],reaped=process['reaped'],
                            full_frames=full_frames(job) if process['exit_code']==0 else [],
                            shadow_reference_atlas=bool(any(row.get('reference') for row in recipes))))
    return dict(type=mode,source=reg['physical_input'],private_records=pin(slot/'INDEPENDENT_INPUTS.json'),
                events=pin(log),observed_gui_registered_file_reads=loaded,renderer_inputs=workers,
                historical_atlas_registered=bool(history and 'texture' in history))


def receipt(slot):
    reg=read(slot/'RESULT.json')
    release=reg['owned_close']
    closed=read(slot/'production/CLOSED.json')
    ensure(release['exit_code']==0 and release['process_reaped'] and not release['forced']
           and not release['released_port']['any_listener'] and release['owned_copy_unchanged']
           and release['original_addon_unchanged'] and reg['source_unchanged'] and
           not closed['forced'] and closed['reader_closed'],'Host release or source condition failed')
    result=dict(generation=slot.parent.name,subject=slot.name,wall_ns=reg['wall_ns'],
                state=reg['status'],reason=reg.get('refusal') or reg.get('detail'),source=pin(slot/'RESULT.json'),
                relative=slot.relative_to(ENG).as_posix(),setting=reg['setup']['variant'],
                allowlist=check_inputs(slot,reg),product=read(reg['product']['path'])['product']['commit'],
                closed=closed,listener=release['released_port'],calls={})
    if reg['status']=='production_registration_refused':
        ensure(reg['native_unchanged'] and closed['exit_code']!=0 and
               reg['detail'] in (slot/'production/STDERR.txt').read_text('utf8'),'Registration refusal unverified')
        return result
    if reg['status']=='driver_failure':
        result['failure']=reg.get('exception')
        return result
    ensure(closed['exit_code']==0,'Standard shutdown')
    calls,body=actual(slot)
    result.update(calls=calls,response_bytes=sum(x['rx'] for x in calls.values()),
                  request_bytes=sum(x['tx'] for x in calls.values()),
                  tx=pin(slot/'production/TX.jsonl'),rx=pin(slot/'production/RX.jsonl'),
                  peak_sampled_group_bytes=read(slot/'WINDOW_MEMORY.json')['sampled_group_peak_bytes'])
    gallery=body['GALLERY']
    if 'originals_delivery' in gallery:
        for image in gallery['originals_delivery']['files']:
            pixels(image)
    if 'FORECAST' not in body:
        if 'EXPLICIT_REFERENCE' in body:
            ensure(gallery['reference'] is None and len(calls['GALLERY']['inline_png'])==2 and
                   all(body[n]['reason']=='trusted_reference_not_selected_or_available'
                       and body[n]['coverage']=={'paired':5,'attempted':5} for n in ('BOX_ONLY','EXPLICIT_REFERENCE')),
                   'Missing no-source fallback')
        ensure(reg['native_unchanged'],'Startup control mutated')
        return result
    cur=body['FORECAST']
    ensure(not cur.get('writes') and read(slot/'NATIVE_BEFORE.json')['response']==
           read(slot/'NATIVE_AFTER_FORECAST.json')['response'],'Read-only comparison mutated')
    detail=cur.get('footprint',{})
    result.update(received_originals_match=reg.get('original_receipts_match'),
                  original_photos=reg.get('gallery_receipts'),proof=measured(cur,slot),
                  estimate=cur.get('photo_estimate'),classification=cur.get('classification'),
                  eligibility=reg['eligible'],control=cur.get('protection_choice',{}).get('conditions'),
                  proposed=detail.get('proposed_texels'),held=detail.get('retained'),
                  available=detail.get('estimated_changes'),selection=cur.get('selection',{}).get('box'),
                  evidence=pin(slot/'FORECAST.json'))
    ensure(reg.get('original_receipts_match'),'Not all original photos were delivered')
    if reg['status']=='strict_pretrial_refusal':
        ensure(body['STRICT_DECISION']['trial_unused'] and not body['STRICT_DECISION']['writes'] and
               not body['STRICT_DECISION']['temporary_live_colour_write'] and
               body['GALLERY_AFTER_STRICT']['scope']['trial_unused'] and reg['strict_latched'],
               'Strict choice or preserved credit missing')
    if reg['status']=='external_interpolation_refused':
        ensure('live_state_changed' in body['EXTERNAL_TRIAL_REFUSED']['error'] and
               body['EXTERNAL_READ_REFUSED']['reason']=='local_refine_colour_registered_sampler_mismatch'
               and body['RESTORED_GALLERY']['scope']['trial_unused'],'Stale filter control')
    if reg['status'] in ('trial_saved_verified','trial_reverted'):
        ensure(reg['forecast_actual_candidate_byte_agreement'] and len(reg['review_originals'])==4 and
               reg['tested_filters']==['Linear']*3,'Wrong reviewed file')
        trial=body['PREVIEW']
        checked=trial.get('estimated_adjustments',trial.get('actually_restored'))
        ensure(trial['changed_texels']==len(checked) and checked==detail['proposed']
               and body['REVIEW']['preview_ref']==trial['preview_ref']==body['DRAFT_ORIGINALS']['preview_ref'],
               'A different set was previewed or reviewed')
        yes=read(slot/'NATIVE_BEFORE.json')['response']
        current=read(slot/'ACTUAL_ACTIVE.json')['response']
        ensure(yes!=current,'Active preview must differ from original')
        result['actual_texels']=len(checked)
        for row in reg['review_originals']:
            pixels(row)
        result['proof_of_review']=reg['review_originals']
        if reg['status']=='trial_saved_verified':
            ensure(reg['ordinary_verified'] and pin(reg['delivery']['path'])==reg['delivery'],'Unverified save')
            ensure(body['SAVE']['verification']['verification']['process']['process_reaped']
                   and body['SAVE']['verification']['verified'] and
                   all(body[k]['user_delivery']['links']==reg['direct_user_links'] and
                       body[k]['operation_id']==body['SAVE']['operation_id'] for k in ('SAVE','VERIFY','SAVE_RETRY')),
                   'Wrong save or reopen')
            result['delivery']=reg['direct_user_links']
        else:
            ensure(reg['native_unchanged'] and yes==read(slot/'AFTER_ACTUAL_REVERT.json')['response']
                   and body['REVERT']['status']=='reverted' and
                   'live_state_changed' in body['EDITED_DRAFT_NOT_SAVED']['error'] and
                   not list((slot/'delivery').glob('*.blend')),'Undo failed')
    else:
        ensure(not list((slot/'delivery').glob('*.blend')) and reg.get('native_unchanged'),'Unhandled write')
    return result


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('--extra', action='store_true')
    cli.add_argument('--output',type=Path,default=ENG/'ORDINARY_105.json')
    args=cli.parse_args()
    ensure(args.output.parent.resolve()==ENG and args.output.suffix=='.json','Output not owned')
    paths=sorted([*ENG.glob('*/*/RESULT.json'),*ENG.glob('full_reference/*/*/RESULT.json')])
    paths=[p for p in paths if (p.parent.parent.name=='b_visibility_extra_001')==args.extra]
    ensure(len(paths)==(1 if args.extra else 28),'Unexpected number of records')
    rows=[receipt(f.parent) for f in paths]
    for row in rows:
        print(row['generation'],row['state'],row.get('proposed'),len(row['calls']))
    print(put(args.output,dict(slots=rows,scope='Supplementary read-only visibility control' if args.extra else
                              'Engineering-only, including first preparation runs',
                              sum_durations_ns=sum(r['wall_ns'] for r in rows),
                              sum_business_requests=sum(len(r['calls']) for r in rows))))
