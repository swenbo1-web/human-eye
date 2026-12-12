"""104 ordinary application. Send only the original seven-tool protocol to production."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path
from baseline104 import gallery, ordinary, request, actual_filter, scene_read
from stage104 import old, host, colour, ensure, read, put, pin, legacy, LAST
from memory104 import Window


def shader_control(owner,folder,subject,tag,*,active=False,restore=False):
    node = ("material.node_tree.nodes['Human Eye - Local Colour'].inputs[2].links[0].from_node"
            if active else "next(n for n in material.node_tree.nodes if n.type=='TEX_IMAGE')")
    previous, target = ('Closest','Linear') if restore else ('Linear','Closest')
    slot = -1 if active else 0
    return host.host.base.gui_qa(owner,tag,f"""
import bpy
subject=bpy.data.objects[{subject!r}]
material=subject.material_slots[{slot}].material
tex={node}
assert tex.type=='TEX_IMAGE' and tex.interpolation=={previous!r}
tex.interpolation={target!r}
bpy.context.view_layer.update()
print((subject.name,material.name,tex.name,tex.interpolation))
""",folder)


def check_neutral(owner,client,folder,result,call,body,box,tag):
    meter=Window(owner.pid,client.process.pid)
    try:
        with meter:
            seen=call(tag,colour.ASSESS,values=request(body,box))
    finally:
        result['forecast_memory' if tag=='FORECAST' else 'repeated_memory']=put(folder/(tag+'_MEMORY.json'),meter.readback())
    ensure(not seen['value'].get('writes'), 'Read-only comparison wrote')
    return seen


def stopped(trial, owner, folder, name, result, before, status):
    colour.guard(trial)
    ensure(scene_read(owner,folder,name,'NATIVE_STOPPED')==before and
           not list((folder/'delivery').glob('*.blend')), 'Inactive path changed a file or live material')
    result.update(status=status,native_unchanged=True,refusal=trial['value'].get('reason',trial['value'].get('error')))


def stale(owner,folder,call,name,result,before,offered,info,box):
    shader_control(owner,folder,name,'EXTERNAL_TO_CLOSEST')
    try:
        changed=scene_read(owner,folder,name,'EXTERNAL_ACTUAL')
        actual_filter(changed,name,'Closest')
        preview=call('EXTERNAL_TRIAL_REFUSED',values=offered)
        colour.guard(preview)
        renewed=call('EXTERNAL_READ_REFUSED',colour.ASSESS,values=request(info,box))
        colour.guard(renewed)
        ensure(changed==scene_read(owner,folder,name,'EXTERNAL_HELD') and
               not list((folder/'delivery').glob('*.blend')), 'Changed external interpolation')
    finally:
        shader_control(owner,folder,name,'EXTERNAL_RESTORED',restore=True)
    fresh=call('RESTORED_GALLERY',colour.ASSESS)
    ensure(fresh['value']['scope']['trial_unused'] and scene_read(owner,folder,name,'NATIVE_RESTORED')==before,
           'Spent credit on stale request or failed to restore private change')
    result.update(status='external_interpolation_refused',native_unchanged=True)


def verify_reviewed_external(owner,folder,call,name,active,select):
    shader_control(owner,folder,name,'EDIT_ACTIVE_AFTER_REVIEW',active=True)
    try:
        modified=scene_read(owner,folder,name,'ACTIVE_EDITED')
        ensure(modified!=active,"Control not applied")
        rejected=call("EDITED_DRAFT_NOT_SAVED",values=select)
        colour.guard(rejected)
        ensure(modified==scene_read(owner,folder,name,'ACTIVE_EDIT_HELD') and
               not list((folder/'delivery').glob('*.blend')), 'Edited draft saved or overwritten')
    finally:
        shader_control(owner,folder,name,'RESTORE_ACTIVE_FILTER',active=True,restore=True)
    ensure(active==scene_read(owner,folder,name,'ACTIVE_FILTER_RESTORED'),'Test could not restore draft')


def deliver(owner,folder,call,name,result,before,proposal,action):
    trial=call('PREVIEW',values=proposal)
    result["preview"]=pin(folder/'PREVIEW.json')
    body=trial['value']
    if trial['is_error'] or body.get('status')!='previewed':
        return stopped(trial,owner,folder,name,result,before,'preview_refused')
    ref=body['preview_ref']
    active=scene_read(owner,folder,name,'ACTUAL_ACTIVE')
    result['tested_filters']=actual_filter(active,name,result['setup']['expected'])
    ensure(colour.without_appearance(active)==colour.without_appearance(before) and
           all(active['meshes'][k]==row for k,row in before['meshes'].items() if k!=name) and
           active['meshes'][name]['materials']!=before['meshes'][name]['materials'],
           'Trial changed non-appearance or other objects')
    shown=call('DRAFT_ORIGINALS','view_preview',values={'preview_ref':ref,'view_set':'decision'})
    ensure(not shown['is_error'] and shown['value']['preview_ref']==ref,'Incorrect draft')
    result['view']=pin(folder/'DRAFT_ORIGINALS.json')
    result['review_originals']=old.old.photos_checked(shown)
    forecast={r['role']:r['sha256'] for r in result['forecast_originals']}
    seen={r['role']:r['sha256'] for r in result['review_originals']}
    result['forecast_actual_candidate_byte_agreement']=(
        forecast['front_candidate']==seen['front_preview'] and forecast['oblique_candidate']==seen['target_angle_preview'])
    review=call('REVIEW','review',values={'preview_ref':ref})
    ensure(not review['is_error'] and review['value']['preview_ref']==ref,'Review or identity failed')
    result['review']=pin(folder/'REVIEW.json')
    selected=colour.action(review['value']['next_requests']['save'])
    if action=='revert':
        if result['setup']['expected']=='Linear':
            verify_reviewed_external(owner,folder,call,name,active,selected)
        result["active_clone"]=old.old.qa_owned_readback(folder,owner,name,ref)
        undone=call('REVERT','revert',values={'preview_ref':ref})
        ensure(not undone['is_error'] and undone['value']['status']=='reverted'
               and before==scene_read(owner,folder,name,'AFTER_ACTUAL_REVERT')
               and not list((folder/'delivery').glob('*.blend')), 'Undo did not restore')
        result.update(status='trial_reverted',revert=pin(folder/'REVERT.json'),native_unchanged=True)
        return
    saved=call("SAVE",values=selected)
    result['save']=pin(folder/'SAVE.json')
    files=list((folder/'delivery').glob('*.blend'))
    if saved['is_error'] or len(files)!=1:
        result.update(status='save_refused',refusal=saved['value'].get('error',saved['value'].get('reason')))
        return
    result['delivery']=pin(files[0])
    verified=call('VERIFY','verify_delivery',values={'operation_id':selected['operation_id']})
    again=call('SAVE_RETRY',values=selected)
    result.update(verification=pin(folder/'VERIFY.json'),repeated_commit=pin(folder/'SAVE_RETRY.json'))
    ensure(list((folder/'delivery').glob('*.blend'))==files and pin(files[0])==result['delivery'],
           'Changed saved file on requery')
    bundles=[r['value'].get('user_delivery',{}) for r in (saved,verified,again)]
    success=(not verified['is_error'] and not again['is_error'] and verified['value'].get('verified') and
             all(b.get('status')=='complete' and b['links']==bundles[0]['links'] and len(b['links'])==5 for b in bundles))
    result.update(status='trial_saved_verified' if success else 'trial_saved_unverified',
                  ordinary_verified=bool(success),direct_user_links=bundles[0].get('links',{}))


def routine(owner,client,folder,lane,result,call,box,*,action):
    old.old.catalogue(folder,client,result)
    name=lane['source']['object_name']
    before=scene_read(owner,folder,name,'NATIVE_BEFORE')
    result['initial_filters']=actual_filter(before,name,result['setup']['expected'])
    initial=gallery(call,folder,result)
    info=initial['value']
    if initial['is_error'] or info.get('status')!='appearance_gallery':
        return stopped(initial,owner,folder,name,result,before,'gallery_refused')
    forecast=check_neutral(owner,client,folder,result,call,info,box,'FORECAST')
    result.update(assessment=pin(folder/'FORECAST.json'),actual_box=box)
    proof,sources=old.prediction_originals(forecast)
    result.update(forecast_originals=sources,report=proof or forecast['value'].get('surround_reference'))
    ensure(scene_read(owner,folder,name,'NATIVE_AFTER_FORECAST')==before,'Read-only assessment changed scene')
    if not proof or forecast['is_error'] or 'protection_choice' not in forecast['value']:
        return stopped(forecast,owner,folder,name,result,before,'forecast_refused')
    choice=legacy.checked_neutral(forecast)
    result['protection_choice']=choice
    if action=='read':
        result.update(status='readonly_forecast_qualified',native_unchanged=True)
        return
    permitted=colour.allowed(forecast)
    strict=colour.action(forecast["value"]["next_requests"]["check_strict"])
    if action=='strict':
        replay=check_neutral(owner,client,folder,result,call,info,box,'FORECAST_REPEAT')
        result['repeat']=pin(folder/'FORECAST_REPEAT.json')
        evidence,_=old.prediction_originals(replay,repeated=True)
        ensure(legacy.checked_neutral(replay)==choice and evidence['views']==proof['views'] and evidence['cache_hit']
               and not evidence['renders_completed'], 'Different decision on same request')
        obsolete=call('OLD_TICKET',values=colour.action(permitted) if permitted else strict)
        colour.guard(obsolete)
        exact=colour.action(replay['value']['next_requests']['check_strict'])
        if choice['conditions']['exact_photo']['met']:
            result['strict_compatible']=True
            return deliver(owner,folder,call,name,result,before,exact,'revert')
        refusal=call('STRICT_DECISION',values=exact)
        result['strict_decision']=pin(folder/'STRICT_DECISION.json')
        colour.guard(refusal)
        current=call('GALLERY_AFTER_STRICT',colour.ASSESS)
        ensure(current['value']['strict_photo_constraint'] and current['value']['scope']['trial_unused']
               and not refusal['value'].get('temporary_live_colour_write'), 'Strict refusal unavailable or spent stroke')
        return stopped(refusal,owner,folder,name,result,before,'strict_pretrial_refusal')
    if not permitted:
        # Deliberate request under material protection tests the product veto.
        denied=call("MATERIAL_DECISION",values={**strict,"protection":"material_and_improvement"})
        ensure(denied['value']['trial_unused'] and not denied['value']['temporary_live_colour_write'],
               'No positive proposal, request must not spend the trial')
        return stopped(denied,owner,folder,name,result,before,'material_pretrial_refusal')
    offer=colour.action(permitted)
    if action=='stale':
        return stale(owner,folder,call,name,result,before,offer,info,box)
    deliver(owner,folder,call,name,result,before,offer,action)


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('generation')
    cli.add_argument('action',choices=['save','read','stale','strict','revert'])
    cli.add_argument('--branch',choices=['artec','lee','reduced','shared','foreground',
                                         'wrong_registration','wrong_reference'],default='artec')
    cli.add_argument('--closest',action='store_true')
    cli.add_argument('--product',default='product_B')
    cli.add_argument('--commit',required=True)
    args=cli.parse_args()
    record=ordinary(args.generation,args.branch,partial(routine,action=args.action),
                    args.commit,args.product,closest=args.closest,action=args.action)
    print(record.get("refusal",''))
    if record.get("exception"):
        print(record["exception"][-900:])
        raise SystemExit(1)
