"""Private comparison of every signed output. Never imported by product/Blender."""
from pathlib import Path
from time import perf_counter
from argparse import ArgumentParser
from collections import Counter
import numpy as np
from context108 import ROOT, FIX, LAST, VIEW, SUBJECTS, exact, read, save, rgb, pin, public, delta, folder
from score108 import checked_vault, atlas, photo
from gradient108 import grid, seams
from seal108 import verified
from channel108 import validate, compare
from spawn108 import run

VARS=('first','ordinary','center','uncalibrated','calibrated','final')


def records(rows,h,field='delta_rgb'):
    stamps={}
    vectors=[]
    for row in rows:
        u,v=row['texel_top_left']
        assert type(u) is type(v) is int and 0<=u<h and 0<=v<h
        faces=row['native_faces']
        assert faces and len(faces)==len(set(faces)) and (u,v) not in stamps
        stamps[u,v]=sorted(faces)
        values=row.get(field,row['delta_rgb'])
        assert len(values)==3 and all(type(c) is int and abs(c)<=255 for c in values)
        vectors.append([u,h-1-v,*values])
    return np.asarray(vectors,dtype=np.int32).reshape(-1,5),stamps


def registration(spec):
    registered={}
    for side in VIEW:
        now=spec['views'][side]
        old=spec['colour_source']['reference']['photos'][side]
        assert all(now[key]==old['camera'][key] for key in ('world_camera','scale','full_resolution'))
        pre=pin(exact(now['file']))
        ref=pin(Path(old['file']['path']))
        assert ref['sha256']==old['file']['sha256']
        registered[side]=dict(current=pre,historical=ref)
    return registered


def packet_inputs(case,path):
    manifest,entry,selection=public(case)
    analysis=read(path)
    assert analysis['case']==case and type(analysis['eligible']) is bool
    source=exact(analysis['forecast'])
    assert source.is_relative_to(ROOT/'engineering') and source.name=='FORECAST.json'
    rpc=read(source)
    assert rpc['request']['box']==analysis['box']==selection
    proposal=rpc['value']['footprint']['proposed']
    img=rgb(exact(entry['colour_source']['current']['image']))
    h=img.shape[0]
    assert img.shape[1]==h
    final,authorized=records(proposal,h)
    first,_=records(proposal,h,'full_delta_rgb')
    rows=dict(first=first,ordinary=final)
    for key in VARS[2:]:
        data=analysis['variants'][key]
        trial,binding=records(data,h)
        assert authorized==binding,('support mismatch',key)
        if not analysis['eligible'] and key!='center':
            assert not np.any(trial[:,2:])
        rows[key]=trial
    return (manifest,entry,selection),analysis,rpc,rows,authorized


def old_evidence(case,receipt,score,registry,spec,authorized):
    """No new supervision. Verify the precise 107 physical readback and first prediction."""
    assert case!='unseen'
    stamp=LAST/'RAW_INVENTORY.json'
    assert pin(stamp)['sha256']=='6966cbb3759a19816098a85b0f4a95900019024b55d864405cc976881bc43764'
    index={Path(p['path']):p for p in read(stamp)['files']}
    def check(path):
        link=index[path]
        assert exact(link)==path
        return read(path)
    work=LAST/'fixture'/('B_'+case+'_001')
    meta=check(work/'DIAGNOSTIC.json')
    prior=check(exact(meta['measured']))
    pair=check(LAST/'fixture'/('PAIR_B_'+case+'_001.json'))['evidence']
    first,end=pair[0],pair[-1]
    assert first['stage']=='full' and end['stage']=='final'
    assert prior['source']==spec['blend'] and meta['registered']==registry
    assert meta['actual_case']==case and meta['atlas']['tested_hash']==score['ordinary']['atlas']['tested_hash']
    checked=check(exact(meta['ordinary']['original']))['value']
    _,known=records(checked['footprint']['proposed'],prior['width'])
    assert known==authorized
    terms={}
    for variant,e in [('first',first),('ordinary',end)]:
        metrics=score[variant]
        assert metrics['gradient']['all']==e['gradient']['all']
        assert metrics['atlas']['tested_hash']==e['color']['tested_hash']
        assert metrics['atlas']['after_l1']==e['color']['after_l1']
        old=check(exact(e['observed'])) if Path(e['observed']['path']).is_relative_to(LAST) else read(exact(e['observed']))
        assert old['source']==prior['source']
        if old.get('delivery'):
            exact(old['delivery'])
        validated=validate(registry,spec,old,receipt['value'],variant=='first' and bool(receipt['value']['surround_reference'].get('uniform_half')))
        assert all(e['photo']['measured'][s]['computed']==validated['measured'][s]['computed'] for s in VIEW)
        terms[variant]=dict(measured=e['observed'],old_ordinary_delivery=old.get('delivery'),matching_rgb_and_support=True,photo=validated)
    return dict(inventory=pin(stamp),diagnostic=pin(work/'DIAGNOSTIC.json'),regraded=terms,
                physical_prior_only=True,this_cycle_write=False)


def all_grades(case,rows,authorized,entry):
    current,truth,private=checked_vault(case)
    permitted=set(entry['writable_faces'])-set(entry['protected_faces'])
    required={f for faces in authorized.values() for f in faces}
    assert required<=permitted
    details={}
    support={}
    for name in VARS:
        vectors=rows[name]
        target,clamp=delta(current,vectors)
        a=atlas(current,truth,target,vectors)
        h=current.shape[0]
        active={(int(u),int(h-1-v)) for u,v,*change in vectors if any(change)}
        assert active<=authorized.keys()
        assigned=sorted({f for point in active for f in authorized[point]})
        g=grid(current,truth,target)
        seam=seams(exact(entry['native']),current,truth,target,assigned)
        correction=target.astype(np.int16)-current.astype(np.int16)
        edited_y,edited_x=np.nonzero(np.any(correction!=0,axis=-1))
        assert {(int(x),int(y)) for x,y in zip(edited_x,edited_y)}==active
        del correction
        peak=int(abs(vectors[:,2:]).max(initial=0))
        details[name]=dict(variants=name,requested_code_peak=peak,clamped_by_scorer=clamp,
                           authorized_faces=assigned,modified=len(active),held_on_authorized_support=len(authorized)-len(active),
                           atlas=a,gradient=g,material_seams=seam)
        support[name]=dict(before=a['before_l1'],after=a['after_l1'],gradient_before=g['all']['before'],
                           gradient_after=g['all']['after'],actually_changed=a['actually_changed'],
                           untouched_damage=a['damaged_left_untouched'],normal_changed=a['normal_changed'],
                           opposite_sign_channels=a['opposed_channels'],grew=a['worse_channels'],
                           exact=a['fully_restored'],increase_count=g['all']['increased'],increase_peak=g['all']['max_l1_growth'])
    return details,support,private


def render(work,case,entry,box,variants,est):
    simple={k:entry[k] for k in ('blend','native','material_slot','object_name','uv_map','views','writable_faces',
                                'protected_faces','texel_interpolation','units_m','frame')}
    simple['colour_source']={'current':entry['colour_source']['current']}
    scheduled=est['variants']['final']
    job=dict(entry=simple,subject=case,box=box,selected_view="front",predictions=variants['final'].tolist(),
             requested=[{k:r[k] for k in ('texel_top_left','native_faces','delta_rgb')} for r in scheduled])
    save(work/'JOB.json',job)
    run(work,work/'JOB.json')


def reread(work,spec,registry,box,score,authorized):
    source=work/'OUTPUT/MEASURED.json'
    evidence=read(source)
    assert evidence['source']==spec['blend'] and all('vault' not in Path(row['path']).parts for row in evidence['inputs'])
    assert evidence['role']=='offline_observation_no_save_no_trial'
    assert evidence['geometry_keys_and_other_users_unchanged'] and evidence['on_off_on_verified'] and not evidence['delivery']
    assert evidence['new_rgb_top_sha256']==score['final']['atlas']['tested_hash']
    assert evidence['old_rgb_top_sha256']==score['final']['atlas']['current_hash']
    native=read(exact(evidence['native_support']))
    coverage={(x,evidence['width']-1-y):row['faces'] for row in native['authority'] for x,y in [row['xy_bottom']] if not row['issues']}
    assert coverage==authorized
    frame=evidence['images']
    results={}
    for side in VIEW:
        inspection=compare(side,registry[side],frame,spec,native)
        probes={g:0 for g in ('base_only','zero_bounce','both','neither','support_aabb_guard','beyond_guard')}
        distances=[]
        for row in inspection['computed']['all_failures']:
            p,q=(row[m]['changed'] for m in ('base_only','zero_bounce'))
            probes['both' if p and q else 'base_only' if p else 'zero_bounce' if q else 'neither']+=1
            dist=row['min_chebyshev_gap_from_projected_fragments_plus_two_px']
            probes['support_aabb_guard' if dist==0 else 'beyond_guard']+=1
            if dist>0:
                distances.append(dist)
        recorded={}
        for key,prefix in (('original',''),('zero_bounce','zero_bounce_'),('base_only','base_only_')):
            paths={tag:frame[prefix+tag][side]['file'] for tag in ('on','off')}
            before,after=(rgb(exact(paths[tag])) for tag in ('off','on'))
            target=rgb(exact(registry[side]['historical'])) if not prefix else before
            comparison=photo(before,after,target,box if side=='front' else None)
            recorded[key]=dict(originals=paths,readback=comparison)
        results[side]=dict(**inspection,photo=recorded,regression_locations=probes,
            distance_outside_guard_range=[min(distances),max(distances)] if distances else None)
    outside={key:p['readback']['outside']['changed'] for key,p in results['front']['photo'].items()}
    visible=all(x['computed']['worse_channels']==0 and x['computed']['prior_exact_now_off']==0
                and x['computed']['closer_only']>0 for x in results.values())
    direct=outside['base_only']==outside['zero_bounce']==0
    return dict(worker=pin(work/'PROCESS.json'),record=pin(source),role=evidence['role'],pictures=results,
                full_surface_assignment_only_in_memory=True,authorized=evidence['authorized'],coverage_pass=True,
                direct_zero_outside_unchanged=direct,front_outside_changed=outside,original_strict_unchanged=outside['original']==0,
                both_views_improve_every_channel_non_regressing=visible)


def evaluate(case,approved,label,estimate=None,release="SCORING_LOCK.json",grade_only=False):
    started=perf_counter()
    lock=verified(approved,release)
    path=(ROOT/(estimate or 'estimates/'+case+'.json')).resolve(strict=True)
    assert path.is_relative_to(ROOT/'estimates')
    stamp=pin(path)
    (manifest,spec,box),est,rpc,rows,authorized=packet_inputs(case,path)
    registry=registration(spec)
    if grade_only:
        work=(FIX/label).resolve(strict=True)
        assert work.parent==FIX and read(work/'BACKING.json')['estimate']==stamp
    else:
        work=folder(label)
        save(work/'BACKING.json',dict(script=pin(Path(__file__)),score_lock=lock,estimate=stamp,
                                      ordinary=est['forecast'],official=pin(manifest),signed_inputs=registry,
                                      released=[pin(ROOT/k) for k in ('B_LOCK.json','TEST_LOCK.json') if (ROOT/k).is_file()]))
        if est['eligible']:
            assert len(rows['final'])>0
            render(work,case,spec,box,rows,est)
    grade_clock=perf_counter()
    assert exact(stamp)==path
    detail,table,vault=all_grades(case,rows,authorized,spec)
    old=None if case=='unseen' else old_evidence(case,rpc,detail,registry,spec,authorized)
    reviewed=reread(work,spec,registry,box,detail,authorized) if est['eligible'] else None
    grade=detail['final']
    metrics=grade['atlas']
    trigger=est['eligible'] and all(metrics['after_l1']<detail[k]['atlas']['after_l1'] for k in ('center','ordinary'))
    research=trigger and grade['gradient']['passes'] and metrics['normal_changed']==0
    texture_gate=metrics['numeric_gate_only'] and grade['gradient']['passes'] and metrics['normal_changed']==0 and grade['clamped_by_scorer']==0
    image_gate=bool(reviewed and reviewed['direct_zero_outside_unchanged'] and reviewed['both_views_improve_every_channel_non_regressing'])
    report=dict(case=case,assessment=stamp,score_lock=lock,support=len(authorized),eligible=est['eligible'],
                official_registry=pin(manifest),ordinary=est['forecast'],private_scoring=vault,box=box,registration=registry,
                table=table,variants=detail,verified_prior=old,isolated_readback=reviewed,
                research_relative_success=bool(research),passes_texture_only=bool(texture_gate),
                passes_image_only=image_gate,direction_strength_and_budget="independent implementation report",
                trial_or_authorization_granted=False,delivery=False,elapsed_s=perf_counter()-started,grade_s=perf_counter()-grade_clock)
    save(work/'DIAGNOSTIC.json',report)
    print(case,label,'L1 and gradient',[(k,v['after'],v['gradient_after']) for k,v in table.items()],
          'eligible/research/texture/image',est['eligible'],research,texture_gate,image_gate,flush=True)


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('case',choices=tuple(SUBJECTS))
    cli.add_argument('approved')
    cli.add_argument('label')
    cli.add_argument('--estimate')
    cli.add_argument('--release',default='SCORING_LOCK.json')
    cli.add_argument('--grade-only',action='store_true')
    evaluate(**vars(cli.parse_args()))
