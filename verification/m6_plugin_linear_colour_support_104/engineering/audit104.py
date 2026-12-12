"""Reconcile publication, preflight intrinsics, real B support and independent sampler controls."""
from argparse import ArgumentParser
from functools import lru_cache
from pathlib import Path
from PIL import Image

from stage104 import ENG, ROOT, PUBLIC, CLOSEST, LAST, A, ensure, read, put, pin
from audit103 import actual, check_files, digest
from stage103 import source_pins, identity
import ordinary103

# The 103 read-only output validator checks containment against its module-level root.
ordinary103.ROOT = ROOT

B = '709826eadde712f6d6e927b5d9ac8aee2675c096'
LINEAR = ('b_save_001', 'b_lee_001', 'b_reduced_001','b_foreground_001','b_shared_001')
REQUIRED = {*LINEAR, 'a_001','a_lee_001','b_bad_native_001','b_bad_ref_001','b_stale_001','b_revert_001',
            'b_closest_001','b_closest_lee_001','b_strict_001'}
CL = {'b_closest_001':'b_save_001', 'b_closest_lee_001':'b_lee_001'}


def recorded_view(root,gen):
    return read(root/'engineering'/gen/'texture/FORECAST.json')['value']


@lru_cache(maxsize=4)
def rgb(path):
    with Image.open(path) as im:
        im.load()
        return im.convert('RGB')


def verify_taps(forecast,source,reference):
    """Reconstruct the top-left pixel neighbourhood from returned UV. No pipeline helper."""
    current, healthy = (rgb(x['colour_source']['current']['image']['path']) for x in (source,reference))
    w,h=current.size
    ensure((w,h)==healthy.size, 'Missing corresponding texture')
    rays = positive = 0
    peak = 0
    for sample in forecast['selection']['native_probe_samples']:
        for why in ('source','alternate'):
            ray=sample[why]
            if not ray or ray['status']!='registered_skin':
                continue
            u,v=ray['uv']
            x=u*w
            y=(1-v)*h
            proposal={}
            for a in range(int(x)-1,int(x)+2):
                for b in range(int(y)-1,int(y)+2):
                    if 0<=a<w and 0<=b<h:
                        tap=max(0,1-abs(x-(a+.5)))*max(0,1-abs(y-(b+.5)))
                        if tap>0:
                            proposal[a,b]=tap
            evidence=ray['linear_taps']
            ensure({tuple(p['texel_top_left']) for p in evidence}==proposal.keys()
                   and len(proposal)==len(evidence),'Contributor set differs')
            for record in evidence:
                addr=tuple(record['texel_top_left'])
                peak=max(peak,abs(record['weight']-proposal[addr]))
                ensure(list(current.getpixel(addr))==record['current_srgb']
                       and list(healthy.getpixel(addr))==record['reference_srgb'],'Unexpected tap RGB8')
            rays+=1
            positive+=len(proposal)
    ensure(peak<1e-11 and rays>0,'Non-reproducible response')
    return dict(rays=rays,positive_taps=positive,max_weight_error=peak)


def unchanged(folder,before,after):
    return read(folder/(before+'.json'))['response']==read(folder/(after+'.json'))['response']


def compare(folder,body,output,reg):
    tag=folder.parent.name
    value=body['FORECAST']
    footprint=value['footprint']
    proposal=footprint['proposed']
    coverage={tuple(r['texel_top_left']):r["native_faces"] for r in proposal}
    held={tuple(r['texel_top_left']):r['reason'] for r in footprint['retained']}
    mode=output['mode']
    arm=read(folder/'ARMED.json')['local_refine']['skin_appearance']
    ensure(value['identity']['texel_interpolation']==mode and not value['writes']
           and value['trial_unused'] and not value['colour_edit_authorized']
           and value['selection']['box']==reg['actual_box']
           and unchanged(folder,'NATIVE_BEFORE','NATIVE_AFTER_FORECAST'), 'Invalid neutral assessment')
    ensure(footprint['coverage_complete'] and len(coverage)==len(proposal)==footprint['proposed_texels']
           and not coverage.keys() & held.keys() and len(coverage)+len(held)==197
           and all(set(row)<=set(arm['writable_polygons']) for row in coverage.values()), 'Incomplete disposition')
    for view in footprint['visible_whole_footprints'].values():
        work=view['work']
        for k,cap in (('box_rows',30000000),('exact_pairs',12000),('clip_units',200000)):
            ensure(work[k]<=work[k+'_cap']==cap,'Original visibility budgets changed')
    proof=value['surround_reference']
    ensure(proof['renders_completed']==6 and not proof['cache_hit'], 'Need original candidate and reference images')
    output.update(proposed=len(proposal), retained=footprint['retained'], ordinary_costs={
        k:footprint[k] for k in ('dense_scan','visible_whole_footprints','candidate_cell_face_tests',
                                  'considered_material_faces','linear_sampling') if k in footprint},
        images=proof['views'], comparison_worker=proof['render_process'],
        witness_proposed_faces=coverage.get((2300,1392)))
    if tag in CL:
        prior=recorded_view(LAST,CL[tag])
        ensure(all(prior['footprint'][k]==footprint[k] for k in ('proposed','retained'))
               and proof['views']==prior['surround_reference']['views'],'Closest regression')
        output['same_offers_retention_and_views_as']=pin(LAST/'engineering'/CL[tag]/'texture/FORECAST.json')
        return
    family='lee' if reg['setup']['branch']=='lee' else 'cases'
    ref=read(PUBLIC)[family]['healthy']
    active=read(reg['physical_input']['path'])[family][folder.name]
    output['box_probes']=verify_taps(value,active,ref)
    taps=footprint['linear_sampling']
    ensure(taps['filter']=='Linear' and taps['ray_hits']==2*sum(map(len,coverage.values())),
           'Wrong count of contribution checks')
    if tag in ('b_reduced_001','b_foreground_001'):
        reference=recorded_view(ROOT,'b_save_001')
        original={tuple(r['texel_top_left']):r['native_faces'] for r in reference['footprint']['proposed']}
        if tag=='b_reduced_001':
            source=read(ENG/'b_save_001/texture/ARMED.json')['local_refine']['skin_appearance']
            ensure({**source,'writable_polygons':[p for p in source['writable_polygons'] if p!=73246]}==arm,
                   'Other registration differences')
            excluded={pt for pt,faces in original.items() if 73246 in faces}
            ensure((2300,1392) in excluded and held.keys()==excluded and
                   set(held.values())=={'shared_with_unpermitted_face'}, 'Boundary defect')
        else:
            ensure(held=={(2300,1392):'foreground_inside_texel_footprint'}
                   and footprint['retained'][0]['face']==73246,'Foreground did not protect the expanded support')
        ensure(coverage=={k:v for k,v in original.items() if k not in held},'Unexpected loss outside control')
    if tag=='b_save_001':
        ensure(73246 in coverage[2300,1392],'Working witness did not use the additional triangle')


def saved(folder,body,report,reg,session):
    save=body['SAVE']
    proof=save['verification']
    files=save['user_delivery']['links']
    expected=dict(report['original_paths'])
    opened=report['public_png']
    expected.update(repaired_front=Path(opened['front_preview']['path']).as_posix(),
                    repaired_oblique=Path(opened['target_angle_preview']['path']).as_posix(),
                    editable_blend=Path(reg['delivery']['path']).as_posix())
    ensure(files==expected and pin(files['editable_blend'])==reg['delivery'] and
           save['colour_delivery']['texel_interpolation']==report['mode'],'Saved colour binding changed')
    check=proof['verification']['readback']
    ensure(check['texel_interpolation']==report['mode'] and all(check['checks'].values())
           and proof['verification']['process']['process_reaped'] and not proof['verification_cache_hit'],
           'Cold sampler not verified')
    for name in ('SAVE','VERIFY','SAVE_RETRY'):
        row=body[name]
        test=row['verification'] if name!='VERIFY' else row
        ensure(row['user_delivery']['status']=='complete' and row['user_delivery']['links']==expected
               and row['operation_id']==save['operation_id'] and test['verified']
               and test['verification_cache_hit']==(name!='SAVE') and not test["save_reapplied"],'Replayed new write')
    ensure(save['colour_photos']['registration']==digest([session[k] for k in
           ('session_id','input_sha256','skin_appearance','visual')])
           and save['colour_photos']['review_sha256']==[x['sha256'] for x in reg['review_originals']]
           and body['REVIEW']['preview_ref']==save['preview_ref'] and body['REVIEW']['review_ref']==save['review_ref'],
           'Wrong preview package')
    report.update(saved=reg['delivery'],delivery=files,reopen=check['checks'],
                  readback_process_ns=proof['verification']['process']['duration_ns'])


def audit(slot,seen):
    gen=slot.parent.name
    reg=read(slot/'RESULT.json')
    baseline=gen.startswith('a_')
    owner=reg['owned_close']
    closed=read(slot/'production/CLOSED.json')
    armed=read(slot/'ARMED.json')
    monitor=read(slot/'WINDOW_MEMORY.json')
    ensure(reg['source_unchanged'] and owner['exit_code']==0 and owner['process_reaped']
           and not owner["released_port"]["any_listener"] and owner['original_addon_unchanged']
           and closed['reader_closed'] and closed['exit_code']==0 and not closed['forced']
           and armed['request_budget_s']==110 and armed['blender']['timeout_s']==105,
           'Exit failure or original limits changed')
    ensure(read(reg['product']['path'])['product']['commit']==(A if baseline else B),'Product identity')
    rpc,body=actual(slot)
    role=reg['setup']['expected']
    result=dict(generation=gen,case=slot.name,mode=role,status=reg['status'],scope=reg['setup'],
                result=pin(slot/'RESULT.json'),owner_release=owner["released_port"],stdio=closed,
                wire=[pin(slot/'production'/file) for file in ('TX.jsonl','RX.jsonl')],calls=rpc,
                wall_ns=reg['wall_ns'],host_ready_ns=reg['host_ready_ns'],client_ready_ns=reg['client_ready_ns'],
                peak_group_working_set_bytes=monitor['sampled_group_peak_bytes'] if not monitor['failure'] else None,
                max_number_of_processes=max((len(m['pids']) for m in monitor['samples']),default=0),
                business_request_bytes=sum(r['tx'] for r in rpc.values()),
                business_response_bytes=sum(r['rx'] for r in rpc.values()),
                physical_input=reg['physical_input'],rss_record=reg['all_memory'])
    if baseline or gen=='b_bad_native_001':
        reason='local_refine_colour_sampler_footprint_unverified' if baseline else 'local_refine_colour_registered_sampler_mismatch'
        ensure(len(rpc)==1 and body['GALLERY']['reason']==reason and not body['GALLERY']['writes']
               and reg['native_unchanged'], 'Not the expected first refusal')
        return result
    if reg['status']=='driver_failure':
        result['error']=reg['exception']
        return result
    initial=body['GALLERY']
    gallery=check_files(slot,'gallery',initial,seen,{})
    result['public_png']={r['role']:r for r in gallery}
    result['original_paths']=initial['registered_originals']['links']
    session=armed['local_refine']
    ensure(initial["texel_interpolation"]==role and all(
        session['skin_appearance']['photos'][r['role']]['file']['sha256']==r['sha256'] for r in gallery),
        'Wrong registration or image')
    if 'footprint' not in body.get('FORECAST',{}):
        result['stop']=reg.get('refusal')
        return result
    compare(slot,body,result,reg)
    prediction=check_files(slot,'forecast',body['FORECAST']['surround_reference'],seen,{})
    result['public_png'].update({r['role']:r for r in prediction})
    if reg['status']=='strict_pretrial_refusal':
        ensure(body['STRICT_DECISION']['trial_unused'] and not body['STRICT_DECISION']['temporary_live_colour_write']
               and body['GALLERY_AFTER_STRICT']['scope']['trial_unused'] and body['OLD_TICKET']['status']=='error'
               and body['STRICT_DECISION']['reason']=='original_light_pixels_changed_outside_box'
               and reg['native_unchanged'], 'Strict or expired ticket')
    if reg['status']=='external_interpolation_refused':
        ensure(unchanged(slot,'EXTERNAL_ACTUAL','EXTERNAL_HELD') and not unchanged(slot,'NATIVE_BEFORE','EXTERNAL_ACTUAL')
               and unchanged(slot,'NATIVE_BEFORE','NATIVE_RESTORED') and body['RESTORED_GALLERY']['scope']['trial_unused'],
               'Original not preserved on altered filter')
    if reg['status'] not in ('trial_reverted','trial_saved_verified'):
        return result
    trial=body['PREVIEW']
    photos=check_files(slot,'draft',body['DRAFT_ORIGINALS'],seen,{})
    result['public_png'].update({r['role']:r for r in photos})
    ensure(reg['forecast_actual_candidate_byte_agreement'] and len(photos)==4 and
           trial['actually_restored']==body['FORECAST']['footprint']['proposed']
           and reg['tested_filters']==[role]*3 and trial['texel_interpolation']==role,
           'Draft does not match the authorization')
    for view,report in trial['rendered_fit']['views'].items():
        expected=result['images'][view]
        whole=expected['regions']['whole']
        ensure(report['candidate_rgb_sha256']==expected['rgb_sha256']['candidate']
               and report['registered_same_state_difference']['different_pixels']==0
               and whole['closer_only']==whole['changed_pixels']>0 and whole['max_error_increase_dn']==0
               and whole['previously_equal_now_different']==0, 'Visible channel regression')
    if reg['status']=='trial_saved_verified':
        saved(slot,body,result,reg,session)
    else:
        ensure(reg['native_unchanged'] and unchanged(slot,'NATIVE_BEFORE','AFTER_ACTUAL_REVERT')
               and not list((slot/'delivery').glob('*.blend')),'Withdrawal failed')
        if gen=='b_revert_001':
            ensure(unchanged(slot,'ACTIVE_EDITED','ACTIVE_EDIT_HELD') and
                   unchanged(slot,'ACTUAL_ACTIVE','ACTIVE_FILTER_RESTORED') and
                   not unchanged(slot,'ACTUAL_ACTIVE','ACTIVE_EDITED') and
                   body['EDITED_DRAFT_NOT_SAVED']['status']=='error','Reviewed edit protection changed')
    return result


def run(path):
    ensure(path.parent.resolve()==ENG,'Invalid receipt root')
    checked={}
    for store in (PUBLIC,CLOSEST):
        for key in ('cases','lee'):
            for sample in read(store)[key].values():
                for source in source_pins(sample):
                    snap=identity(source['path'])
                    ensure(pin(source['path'])==source,'Copied evidence changed')
                    checked[(snap['device'],snap['inode'])]=source['path']
    rows=[audit(p.parent,checked) for p in sorted(ENG.glob('*/*/RESULT.json'))]
    ensure(REQUIRED<={row['generation'] for row in rows},'Missing engineering result')
    for row in rows:
        print(row['generation'],row['status'],row.get('proposed'),len(row['calls']),round(row['wall_ns']/1e9,3))
    return put(path,dict(cycle=ROOT.name,baseline=A,candidate=B,slots=rows,
                         first_scope_exclusions=pin(ENG/'b_reduced_001/texture/ARMED.json'),
                         total_requests=sum(len(r['calls']) for r in rows),
                         overlap_window_sum_ns=sum(r['wall_ns'] for r in rows),
                         request_bytes=sum(r['business_request_bytes'] for r in rows),
                         response_bytes=sum(r['business_response_bytes'] for r in rows)))


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('--output',type=Path,default=ENG/'ORDINARY_104.json')
    print(run(cli.parse_args().output))
