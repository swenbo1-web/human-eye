"""Independent audit of M6-103 production stdio and zero-model App packets. No scene or network access."""
import json
from pathlib import Path
from base64 import b64decode
from hashlib import sha256
from functools import lru_cache
from PIL import Image
import numpy as np

ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103')
B = '44c9035ea0961526dd1de1f2012d684bcf97afce'
strict = 'original_light_pixels_changed_outside_box'


def read(p):
    return json.loads(Path(p).read_bytes())


def checked(info):
    p = Path(info['path'])
    assert p.stat().st_size == info['bytes'] and sha256(p.read_bytes()).hexdigest() == info['sha256']
    return p


def state(d, key):
    rec = read(d/(key+'.json'))
    assert rec['origin']=='actual_unmodified_addon_TCP_queue'
    return rec['response']['result']['result']


def wire(d, tx='TX', rx='RX', app=False):
    calls = {}
    for line in (d/(tx+'.jsonl')).open('rb'):
        obj = json.loads(line)
        assert obj.get('method') != 'turn/start'
        if obj.get('method') == ('mcpServer/tool/call' if app else 'tools/call'):
            p = obj['params']
            assert p['tool' if app else 'name']=='human_eye_local_refine' and obj['id'] not in calls
            calls[obj['id']] = p['arguments']
        if obj.get('method') == 'thread/start':
            assert obj['params']['sandbox']=='read-only'
    for line in (d/(rx+'.jsonl')).open('rb'):
        obj = json.loads(line)
        i = obj.get('id')
        if i not in calls:
            continue
        result = obj['result']
        blocks = result['content']
        raw = blocks[0]['text']
        png = [b64decode(b['data'],validate=True) for b in blocks[1:]]
        sig = [(sha256(p).hexdigest(),len(p)) for p in png]
        value=json.loads(raw)
        if sig:
            assert [item['sha256'] for item in value['images']]==[digest for digest,_ in sig]
        if value.get("user_delivery"):
            assert raw.index('"user_delivery"') < 2000
        if value.get("protection_choice"):
            assert all(raw.index('"'+k+'"') < 10000 for k in ("protection_choice", "retained_uncertainty", "registered_originals"))
        yield i,calls.pop(i),value,result.get('isError',False),sig,len(raw.encode()),len(line)
    assert not calls


def relay(d):
    return [r for lane in sorted((d/'service_wire').iterdir()) for r in wire(lane,'IN','OUT')]


@lru_cache(None)
def recalc(paths, box):
    # Read each full-size rendered frame. Work on changed pixels only.
    out = {}
    for index, view in enumerate(('front','oblique')):
        src, dst, ref = [np.asarray(Image.open(p).convert('RGB')) for p in paths[index*3:index*3+3]]
        assert src.shape == dst.shape == ref.shape == (1440,1440,3)
        y,x = np.nonzero(np.any(src!=dst,axis=2))
        old = np.abs(src[y,x].astype(int)-ref[y,x])
        new = np.abs(dst[y,x].astype(int)-ref[y,x])
        inc, dec = (new>old).any(1), (new<old).any(1)
        row = dict(changed_pixels=len(y),remaining_off_reference=int(np.count_nonzero(np.any(dst!=ref,axis=2))),closer_only=int((dec&~inc).sum()),
                   farther_only=int((inc&~dec).sum()),mixed_channels=int((inc&dec).sum()),
                   previously_equal_now_different=int((old.max(1)==0).sum()))
        if index==0:
            a,b,c,d = box
            outside = (x<a)|(x>=c)|(y<b)|(y>=d)
            out['outside'] = int(outside.sum())
            out['closer_outside'] = int((outside&dec&~inc).sum())
        out[view] = row
    return out


def measure(q,v):
    assert q['compare_surround_reference'] and v['read_only'] and v['writes']==0 and v['trial_unused']
    u = v['surround_reference']
    assert u['status']=='measured' and u['renders_completed']==6
    assert u['material']['live_material_writes']==u['material']['verified_outside_selection_texel_writes_in_candidate']==0
    box = tuple(q['box'][i] for i in ('x1','y1','x2','y2'))
    files = u['originals_delivery']['files']
    assert [x['role'] for x in files]==[k+'_'+j for k in ('front','oblique') for j in ('source','candidate','registered_reference')]
    key = tuple(x['sha256'] for x in files)
    paths = tuple(checked(x) for x in files)
    image_paths.setdefault(key,paths)
    counts = recalc(image_paths[key],box)
    for k in ('front','oblique'):
        whole = u['views'][k]['regions']['whole']
        assert counts[k].items() <= whole.items()
    assert counts['outside']==u['views']['front']['regions']['outside_box']['changed_pixels']
    if q.get('preserve_outside_photo_pixels'):
        assert v['strict_photo_constraint'] and v['reason']==strict and not v.get('assessment_ref')
    else:
        opt = v['protection_choice']
        assert not v['colour_edit_authorized'] and opt['selected'] is None and not opt['trial_started']
        c = opt['conditions']
        assert not c['exact_photo']['met'] and counts['outside']>0
        assert c['material_and_improvement']['met']==all(not (counts[k]['mixed_channels'] or counts[k]['farther_only']) for k in ('front','oblique'))
    return dict(box=box,texels=len(v['footprint']['proposed']),**counts)


def no_trial(v):
    assert v['status']=='colour_preview_refused' and v['reason']==strict and v['strict_photo_constraint']
    assert v['trial_unused'] and not v['temporary_live_colour_write'] and v['writes']==v['persistent_scene_writes']==0


def accepted(forecast,preview,view,review):
    assert preview['status']=='previewed' and preview['protection']=='material_and_improvement'
    assert preview['actually_restored']==forecast['footprint']['proposed'] and preview['geometry_and_corner_normals_preserved']
    assert preview['preview_ref']==review['preview_ref']==view['preview_ref'] and review['status']=='reviewed'
    assert view['rendered_fit']==preview['rendered_fit'] and not view['retention_blocked']
    files = forecast['surround_reference']['originals_delivery']['files']
    assert [i['sha256'] for i in view['images']]==[files[i]['sha256'] for i in (0,1,3,4)]
    for key, frame in view['rendered_fit']['views'].items():
        assert frame['candidate_rgb_sha256']==forecast['surround_reference']['views'][key]['rgb_sha256']['candidate']


def verified(save,verify):
    assert save['verification']['verified'] and verify['verified'] and not verify['save_reapplied']
    assert verify['operation_id']==save['operation_id'] and verify['saved_file_unchanged']
    assert sha256(Path(save['path']).read_bytes()).hexdigest()==save['saved_sha256']



def photos(d,g,a,view):
    config=read(d/('ARMED_APP.json' if (d/'ARMED_APP.json').is_file() else 'ARMED.json'))['local_refine']
    assert Path(config['output_root'])==d/'delivery'
    src=config['skin_appearance']['photos']
    gallery=g['originals_delivery']['files']
    assert g['read_only'] and g['writes']==0 and not a['geometry_edit_authorized']
    assert a['registered_originals']==g['registered_originals']
    assert sum(a['retained_uncertainty'].values())+len(a['footprint']['proposed'])==197
    projected=a['surround_reference']['originals_delivery']['files']
    proof=read(d/'USER_CHANGE_BEFORE_REQUERY.json') if (d/'USER_CHANGE_BEFORE_REQUERY.json').exists() else None
    roles=['front','oblique']
    for pair,rec in zip(roles,gallery,strict=True):
        source=src[pair]['file']
        p=Path(source['path'])
        assert sha256(p.read_bytes()).hexdigest()==source['sha256']==g['photos'][pair]['sha256']==rec['sha256']
        assert rec['role']==pair and g['registered_originals']['links']['registered_'+pair]==rec['path']
        assert p.stat().st_ino!=Path(projected[0]['path']).stat().st_ino
    draft=[]
    if view:
        draft=view['originals_delivery']['files']
        assert g['registered_originals']==view['registered_originals']
        assert [x['role'] for x in draft]==['front_before','front_preview','target_angle_before','target_angle_preview']
        assert [x['sha256'] for x in draft]==[projected[i]['sha256'] for i in (0,1,3,4)]
    dirs=set()
    for group in (gallery,projected,draft):
        if not group:
            continue
        folder,={Path(file['path']).parent for file in group}
        assert folder.is_relative_to(d/'delivery') and folder not in dirs
        dirs.add(folder)
        for file in group:
            p=Path(file['path'])
            if proof and p==Path(proof['prior']['path']):
                assert proof['prior']['sha256']==file['sha256']
                change=checked(read(d/'USER_CHANGE_VERIFIED.json')['after'])
                if change==p:
                    assert file['role']=='front' and change.read_bytes()!=Path(src['front']['file']['path']).read_bytes()
                else:
                    assert not p.exists() and file['role']=='target_angle_preview'
                    assert change.read_bytes()==checked(projected[4]).read_bytes()
                    p=change
            else:
                checked(file)
            st=p.stat()
            assert st.st_nlink==1 and (st.st_dev,st.st_ino) not in identities
            identities.add((st.st_dev,st.st_ino))
    for j,k in enumerate(roles):
        s=Path(src[k]['file']['path'])
        p=Path(projected[3*j]['path'])
        assert not s.samefile(Path(gallery[j]['path'])) and s.read_bytes()!=p.read_bytes()
        assert Image.open(s).convert('RGB').tobytes()==Image.open(p).convert('RGB').tobytes()==Image.open(gallery[j]['path']).convert('RGB').tobytes()
    return dict(png_files=sum(map(len,(gallery,projected,draft))),separate_folders=len(dirs),
                registration_equal_rgb_to_render_different_bytes=True,retained=a['retained_uncertainty'])


def delivery(save,verify,g,view):
    verified(save,verify)
    v=verify['verification']
    p=v['process']
    r=read(v['readback_record'])
    assert r==v['readback'] and p['pid']==r['pid']!=save['saved_host_pid']
    assert not p['forced'] and p['exit_code']==0 and all(r['checks'].values())
    assert Path(r['path'])==Path(save['path']) and r['texture_hash_by_switch']['0']!=r['texture_hash_by_switch']['1']
    files=view['originals_delivery']['files']
    expected=dict(**g['registered_originals']['links'],repaired_front=files[1]['path'],repaired_oblique=files[3]['path'])
    for item in [save,verify]:
        u=item['user_delivery']
        assert u['status']=='complete' and Path(u['links']['editable_blend'])==Path(save['path'])
        assert {k:v for k,v in u['links'].items() if k!='editable_blend'}==expected
    return dict(verified_pid=p['pid'],cold_ns=p['duration_ns'],saved_sha=save['saved_sha256'],photos_and_blend_bound=True)


def ordinary(w):
    d=checked(w['reason']).parent
    slot=w['generation'].split('_')[1]
    r=read(d/'RESULT.json')
    assert read(checked(r['product']))['product']['commit']==B and r['source_unchanged']
    assert read(d/'production/CLOSED.json')['exit_code']==0
    events=read(d/'FILE_EVENTS.json')
    costs={}
    vs={}
    qs={}
    sizes={json.loads(t).get('id'):len(t) for t in (d/'production/TX.jsonl').open('rb')}
    for key,raw in zip(w['calls'],wire(d/'production'),strict=True):
        i,q,v,err,png,txt,rx=raw
        rec=read(d/(key+'.json'))
        c=read(d/'production'/f'{i:03}_CLOCK.json')
        assert qs.get(key) is None and rec['request']==q and rec['rpc_id']==i
        assert sizes[i]==c['tx_bytes'] and c['rx_bytes']==rx and events[key]['transport']==c
        assert c['client_response_deliberately_discarded']==(key=='DISCARDED_SAVE')
        if key!='DISCARDED_SAVE':
            assert rec['value']==v and rec['is_error']==err
        stat=w['calls'][key]
        ns=c['received_ns']-c['start_ns']
        assert (ns,sizes[i],rx)==(stat['transport_ns'],stat['tx'],stat['rx'])
        costs[key]=[ns,sizes[i],rx,txt,sum(x[1] for x in png)]
        qs[key],vs[key]=q,v
    assert w['wall_ns']==r['wall_ns']
    out=dict(duration_ns=r['wall_ns'],stages=costs,family=w['family'],business=len(costs))
    assert state(d,'NATIVE_AFTER_FORECAST')==state(d,'NATIVE_BEFORE')
    a=vs['FORECAST']
    out['measurement']=measure(qs['FORECAST'],a)
    out.update(photos(d,vs['GALLERY'],a,vs.get('DRAFT_ORIGINALS')))
    if slot=='strict':
        assert qs['PRIOR_TICKET']==a['next_requests']['try_colour'] and vs['PRIOR_TICKET']['status']=='error'
        assert qs['STRICT_DECISION']==vs['FORECAST_REPEAT']['next_requests']['check_strict']
        no_trial(vs['STRICT_DECISION'])
        assert state(d,'AFTER_DECISION')==state(d,'NATIVE_BEFORE')
        assert vs['GALLERY_POST_STRICT']['scope']['trial_unused']
        out['prior_ticket']=vs['PRIOR_TICKET']['error']
        out['strict']=vs['STRICT_DECISION']['reason']
        return slot,out
    assert qs['PREVIEW']==a['next_requests']['try_colour']
    v=vs['PREVIEW']
    accepted(a,v,vs['DRAFT_ORIGINALS'],vs['REVIEW'])
    old,new=[json.loads(state(d,k).split('=',1)[1]) for k in ('NATIVE_BEFORE','ACTUAL_ACTIVE')]
    a0,a1=[k['meshes']['Registered surface'] for k in (old,new)]
    idx0,idx1=[k.pop('material_indices') for k in (a0,a1)]
    mat0,mat1=[k.pop('materials') for k in (a0,a1)]
    assert old==new and mat0==mat1[:-1]
    changed=[i for i,(x,y) in enumerate(zip(idx0,idx1,strict=True)) if x!=y]
    assert sorted(v['skin_polygons'])==changed and set(changed)<=set(read(d/'ARMED.json')['local_refine']['skin_appearance']['writable_polygons'])
    out['reassigned_permitted_faces']=len(changed)
    if slot=='revert':
        errors={k:x['error'] for k,x in vs.items() if k.startswith(('FOREIGN_','WRONG_SESSION_'))}
        assert len(errors)==6 and vs['REVERT']['exact_baseline_restored']
        assert state(d,'ACTUAL_ACTIVE')==state(d,'AFTER_WRONG_CLAIMS')
        assert state(d,'AFTER_ACTUAL_REVERT')==state(d,'NATIVE_BEFORE')
        out['denials']=errors
        return slot,out
    k0='DISCARDED_SAVE' if slot=='discard' else 'SAVE'
    s=vs[k0]
    out.update(delivery(s,vs['VERIFY'],vs['GALLERY'],vs['DRAFT_ORIGINALS']))
    assert qs[k0]==qs['SAVE_RETRY'] and vs['SAVE_RETRY']['user_delivery']['links']==s['user_delivery']['links']
    assert vs['SAVE_RETRY']['verification']['verification_cache_hit']
    assert vs['SAVE_RETRY']['saved_sha256']==s['saved_sha256']
    for k in ['SAVE_RETRY','VERIFY','VERIFY_AFTER_USER_CHANGE','COMMIT_AFTER_USER_CHANGE']:
        if k not in vs:
            continue
        disk=events[k]['disk_delta']
        if k=='VERIFY_AFTER_USER_CHANGE':
            proof=read(d/'USER_CHANGE_BEFORE_REQUERY.json')
            edited=Path(proof['prior']['path']).relative_to(d/'delivery').as_posix()
            assert list(disk['changed'])==([edited] if slot=='overwrite' else [])
            assert disk['removed']==([edited] if slot=='missing' else []) and not disk['created']
            assert len(proof['untouched'])==55
            for item in proof['untouched'].values():
                checked(item)
            checked(proof['original_copy'])
            checked(proof['actual_edit' if slot=='overwrite' else 'moved'])
            out['other_files_intact']=55
        else:
            assert not any(disk[f] for f in ['created','removed','changed'])
        if k.endswith('AFTER_USER_CHANGE'):
            assert qs[k]==qs[k0 if k.startswith('COMMIT') else 'VERIFY']
            u=vs[k]['user_delivery']
            assert u['status']=='incomplete' and not u['links']
            out[k]=[vs[k]['status'],u['status'],u['reason']]
    out['retries_disk_delta']=0
    return slot,out

def app(d):
    r = read(d/'RESULT.json')
    plan, = read(d/'OWNED_INPUT.json')['cases'].values()
    ops = read(d/'SERVICE_WIRE.json')['read_only_operations']
    assert sorted(plan['operations'])==sorted(ops) and plan['editable'] and plan['new_strokes']==1 and plan['cap']==18
    assert read(checked(plan['product']))['product']['commit']==B
    assert read(d/'THREAD_START.json')['sandbox']['type']=='readOnly' and r['count_actual_turns']==0
    rows = list(wire(d/'app_protocol',app=True))
    client_ns = []
    for j,(up,down) in enumerate(zip(rows,relay(d),strict=True),1):
        assert up[1:6]==down[1:6] and up[1]['op'] in ops,(d,j)
        step = read(d/f'CLIENT_ACTION_{j:02}.json')
        assert step['arguments']==up[1] and not up[3]
        client_ns.append(step['end_ns']-step['begin_ns'])
    assert len(rows) in (3,7) and len(rows[0][4])==2 and len(rows[1][4])==3
    assert rows[0][2]['scope']['trial_unused']
    stats = measure(rows[1][1],rows[1][2])
    evidence = photos(d,rows[0][2],rows[1][2],rows[3][2] if len(rows)==7 else None)
    positive = len(rows)==7
    assert rows[2][1]==rows[1][2]['next_requests']['try_colour' if positive else 'check_strict']
    missing_after = not (d/'NATIVE_AFTER_APP.json').exists()
    if positive:
        assert len(rows[3][4])==4 and 'commit' in ops and not missing_after
        accepted(*(row[2] for row in rows[1:5]))
        evidence.update(delivery(rows[5][2], rows[6][2], rows[0][2], rows[3][2]))
        for field in ('TEXTURE','NATIVE'):
            old,new = [json.loads(state(d,field+'_'+t+'_APP').split('=',1)[1]) for t in ('BEFORE','AFTER')]
            if field=='TEXTURE':
                for x in (old,new):
                    obj = x['meshes']['Registered surface']
                    del obj['material_indices'],obj['materials']
            else:
                for x in (old,new):
                    del x['static_sha256'],x['state_sha256']
            assert old==new
    else:
        no_trial(rows[2][2])
        assert not missing_after
        for field in ('TEXTURE','NATIVE'):
            assert state(d,field+'_BEFORE_APP')==state(d,field+'_AFTER_APP')
    return dict(calls=len(rows),wall_ns=r['wall_ns'],call_ns=client_ns,images=[len(j[4]) for j in rows],
                commit='commit' in ops,choice=rows[2][1]['protection'],status=rows[-1][2]['status'],
                initial_status=r['status'],after_state_checked=not missing_after,measured=stats,evidence=evidence,request_scope=ops)



identities=set()
image_paths={}
ledger=read(ROOT/'engineering/ORDINARY_103_FINAL.json')
production=dict(ordinary(w) for w in ledger['windows'])
calls=[c for w in production.values() for c in w['stages'].values()]
totals=[sum(col) for col in zip(*calls)]
assert len(calls)==62 and totals[1:3]==[ledger['request_bytes'],ledger['response_bytes']]
qualification=read(ROOT/'consumer/QUALIFICATION.json')
apps={checked(x).parent.name:app(checked(x).parent) for x in qualification['verified']}
fault=read(ROOT/'intake/FAULTS_001.json')
assert all(v['status']=='incomplete' and not v['links'] for v in fault['replays'].values())
assert all(v['unchanged'] and v['rejected'] for v in fault['disposable'].values())
failure=fault['real_pin_failure']
assert failure['saved'] and not failure['verified'] and failure['reason']=='delivery_blender_binary_changed'
assert fault['original']['links']==fault['recovered']['links']==read(ROOT/'engineering/b_lee_001/texture/SAVE.json')['value']['user_delivery']['links']
def history():
    import re
    by_slot={}
    for entry in read(ROOT/'history/history_002/SUMMARY.json')['cases']:
        case=read(checked(entry['raw_receipt']))
        slot=case['slot']
        d=checked(case['app']['attachments'][0]).parent.parent
        final=(d/'turn_1/FINAL.txt').read_text(encoding='utf-8')
        files={Path(x) for x in re.findall(r'\]\(([^)]+)\)',final)}
        assert files=={checked(v['file']) for v in case['links']}
        required={}
        aliases={}
        photos=read(d/'ARMED_APP.json')['local_refine']['skin_appearance']['photos']
        for role,attachment in zip(('front','oblique'),case['app']['attachments'],strict=True):
            p=checked(case['offered'][role])
            assert p.samefile(photos[role]['file']['path']) and p.read_bytes()==checked(attachment).read_bytes()
            aliases[role]=p.stat().st_nlink
            required[role]=p
        for role in ['front_preview','target_angle_preview']:
            required[role]=checked(case['offered'][role])
        required['saved']=checked(case['verification']['file'])
        missing=[k for k,p in required.items() if p not in files]
        assert missing==entry['missing']
        scratch=read(checked(entry['simulation_receipt']))
        assert scratch['public_changed_source_and_second_publication']
        by_slot[slot]=dict(literal_paths=len(files),registered_and_repaired_and_saved=5-len(missing),
                           missing=missing,original_same_file_as_gallery_nlink=aliases)
    assert [v['registered_and_repaired_and_saved'] for v in by_slot.values()]==[3,5,3]
    return by_slot


out=dict(product=B,historical_actual=history(),business=len(calls),stage_units=['ns','tx_bytes','rx_bytes','body_utf8','png'],wire_totals=totals,
         ordinary=production,app=apps,distinct_unshared_published_png=len(identities),
         app_calls=sum(t['calls'] for t in apps.values()),recorded_faults=dict(type=fault['type'],
         replay={k:i['reason'] for k,i in fault['replays'].items()},temporary={k:i['rejected'] for k,i in fault['disposable'].items()},
         saved_but_not_verified=failure['reason']),limitations=[
             'Read existing raw traffic, saved process records and PNGs. No new Blender or App launches.',
             'Fault injector outcomes checked against retained receipts only. No additional scene calls.',
             'Window times come from harness records. Transport durations calculated from paired raw clocks.',
             'Overwrite-window RSS not established. No UI click inferred from disk access.'])
Path(__file__).with_name('ENGINEERING.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(len(calls),totals,len(identities),out['app_calls'])
