"""Exercise one photo-reference candidate with explicit reads, outcomes and decisions."""
from functools import partial
from argparse import ArgumentParser
from pathlib import Path
from stage105 import pin, read, put, ensure, old, scene_read, colour
from ordinary105 import launch, gallery, request
from ordinary104 import check_neutral, deliver, stopped, shader_control, stale


def gallery_reads(opened, folder, result):
    config=read(folder/'ARMED.json')['local_refine']['skin_appearance']
    expected=[config['photos'][view]['file'] for view in ('front','oblique')]
    ref=config['reference']
    if 'photos' in ref:
        expected.extend(ref['photos'][view]['file'] for view in ('front','oblique'))
    blocks=opened['images']
    table=[dict(advertised=e['sha256'],received=b['sha256'],size=b['size'])
           for e,b in zip(expected,blocks)]
    result.update(gallery_receipts=table, expected_photos=len(expected), received_photos=len(blocks),
                  original_receipts_match=len(expected)==len(blocks)
                    and all(x['advertised']==x['received'] and x['size']==[1440,1440] for x in table))


def no_edit(owner,folder,name,result,before,status):
    ensure(scene_read(owner,folder,name,'NATIVE_STOPPED')==before and
           not list((folder/'delivery').glob('*.blend')), 'Unexpected trial or delivery')
    result.update(status=status,native_unchanged=True)


def proof_files(reply):
    forecast=reply['value'].get('surround_reference') or {}
    rows=forecast.get('originals_delivery',{}).get('files') or []
    for row in rows:
        file=pin(row['path'])
        ensure(file['sha256']==row['sha256'] and file['bytes']==row['bytes'],'Not a current image')
    return forecast,rows


def external(owner,folder,call,name,result,before,info,box,forecast):
    ticket=forecast['value'].get('next_requests',{}).get('check_strict')
    if ticket:
        return stale(owner,folder,call,name,result,before,colour.action(ticket),info,box)
    # If no ticket was issued, test the real picture binding. Do not invent a write ticket.
    shader_control(owner,folder,name,'EXTERNAL_TO_CLOSEST')
    try:
        changed=scene_read(owner,folder,name,'EXTERNAL_ACTUAL')
        ensure(changed!=before,'External sampler control missing')
        rejected=call('EXTERNAL_READ_REFUSED',colour.ASSESS,values=request(info,box))
        colour.guard(rejected)
        ensure(changed==scene_read(owner,folder,name,'EXTERNAL_HELD'),'Overwrote external change')
        result['refusal']=rejected['value'].get('reason',rejected['value'].get('error'))
    finally:
        shader_control(owner,folder,name,'EXTERNAL_RESTORED',restore=True)
    revived=call('RESTORED_GALLERY',colour.ASSESS)
    ensure(revived['value']['scope']['trial_unused'],'Spent stroke after rejected request')
    no_edit(owner,folder,name,result,before,'previous_picture_stale')


def candidate(owner,client,folder,lane,result,call,box,before,*,action):
    name=lane['source']['object_name']
    opened=gallery(call,folder,result)
    info=opened['value']
    if opened['is_error'] or info.get('status')!='appearance_gallery':
        return stopped(opened,owner,folder,name,result,before,'gallery_refused')
    gallery_reads(opened,folder,result)
    forecast=check_neutral(owner,client,folder,result,call,info,box,'FORECAST')
    data=forecast['value']
    proof,rows=proof_files(forecast)
    result.update(assessment=pin(folder/'FORECAST.json'),actual_box=box,report=proof,forecast_originals=rows,
                  protection_choice=data.get('protection_choice'),eligible=bool(colour.allowed(forecast)),
                  detail=data.get('reason',data.get('error')),action_count=0)
    ensure(scene_read(owner,folder,name,'NATIVE_AFTER_FORECAST')==before,'Neutral assessment changed surface')
    if action=='read':
        return no_edit(owner,folder,name,result,before,'assessment_returned' if not forecast['is_error'] else 'assessment_refused')
    if action=='stale':
        return external(owner,folder,call,name,result,before,info,box,forecast)
    if action=='strict':
        offered=data.get('next_requests',{}).get('check_strict')
        strict=colour.action(offered) if offered else None
        if strict:
            if data['protection_choice']['conditions']['exact_photo']['met']:
                return deliver(owner,folder,call,name,result,before,strict,'revert')
            answer=call('STRICT_DECISION',values=strict)
        else:
            # Explicit client request for pixel identity on the same selection. No
            # preview request can be submitted without a genuine assessment ticket.
            args={**request(info,box),'preserve_outside_photo_pixels':True}
            answer=call('STRICT_DECISION',colour.ASSESS,values=args)
        locked=call('GALLERY_AFTER_STRICT',colour.ASSESS)
        result.update(strict_ticket_issued=bool(offered),strict_decision=pin(folder/'STRICT_DECISION.json'),
                      strict_latched=locked['value']['strict_photo_constraint'])
        ensure(locked['value']['scope']['trial_unused'] and not answer['value'].get('temporary_live_colour_write'),
               'Strict policy mutated the original')
        return stopped(answer,owner,folder,name,result,before,'strict_pretrial_refusal')
    decision=colour.allowed(forecast)
    if not decision:
        return stopped(forecast,owner,folder,name,result,before,'material_pretrial_refusal')
    ensure(result['original_receipts_match'] and len(rows)==6 and
           data['protection_choice']['conditions']['material_and_improvement']['met']
           and data['classification']==('base_colour' if result['setup']['variant']=='complete' else 'base_colour_estimate'),
           'No permission or insufficient evidence for requested trial')
    result.update(action_count=1)
    return deliver(owner,folder,call,name,result,before,colour.action(decision),action)


if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('generation')
    parser.add_argument('branch')
    parser.add_argument('action',choices=['read','strict','stale','save','revert'])
    parser.add_argument('--variant',choices=['photo','no_permission','untrusted','wrong_actor',
                                             'wrong_camera','wrong_photo','missing_view','complete'],default='photo')
    parser.add_argument('--commit',required=True)
    parser.add_argument('--product',default='product_B')
    a=parser.parse_args()
    launch(a.generation,a.branch,a.variant,partial(candidate,action=a.action),a.commit,a.product,a.action)
