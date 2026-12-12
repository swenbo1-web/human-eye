"""Independent audit of M6-102 production stdio and zero-model App packets. No scene or network access."""
import json
import subprocess
from pathlib import Path
from base64 import b64decode
from hashlib import sha256
from functools import lru_cache
from PIL import Image
import numpy as np

ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102')
OLD = ROOT.parent / 'M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101'
B = 'd7d28cba91a62028533f7d145571360552fa2724'
A = '144c8cc57dbdebe6d6ad38fcdd9634f6c7308291'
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


def baseline(d):
    a, b = [read(p/'ARMED.json')['local_refine'] for p in (d,ROOT/'engineering/b_save_001/texture')]
    assert a['skin_appearance']==b['skin_appearance'] and a['input_sha256']==b['input_sha256']
    lines = (d/'production/TX.jsonl').read_bytes().splitlines()
    assert [json.loads(x)['method'] for x in lines]==['initialize']
    assert not (d/'production/RX.jsonl').read_bytes()
    err = (d/'production/STDERR.txt').read_text().strip()
    assert 'local_refine_colour_trusted_scope_required' in err
    scope=a['skin_appearance']['writable_polygons']
    assert scope==plan['permission'] and len(scope)==175 and len(set(scope))==175
    # Check the exact scope guard against the two product Git objects.
    def guard(commit):
        body=subprocess.check_output(['git','show',commit+':human_eye_plugin/local_refine_appearance_config.py'])
        return next(line for line in body.splitlines() if b'len(scope) > 256' in line)
    assert b'i < 100_000' in guard(A) and guard(A).replace(b'100_000',b'300_000')==guard(B)
    refused=[i for i in scope if i>=100000]
    assert len(refused)==15 and all(0<=i<300000 for i in scope)
    assert read(d/'production/CLOSED.json')['exit_code']==2
    return dict(reason=err, rejected_face_ids=refused, calls=0, scope_size=len(scope),
                current_and_registration_same_as_B=True,wall_ns=read(d/'RESULT.json')['wall_ns'])


def dense(v,foreground=False):
    fp=v['footprint']
    scan=fp['dense_scan']
    assert scan['material_faces']==300000 and scan['atlas_dimensions']==[4096,4096]
    assert scan['envelope_faces']==plan['indexed_triangles']==24
    assert scan['clipped_parts']==plan['reopen']['clipped_pieces']==333
    assert scan['candidate_cell_face_tests']==plan['candidate_pairs']==605
    assert all(scan[k]==order[k] for k in ('candidate_sha256','clipped_sha256'))
    denied={tuple(row['target']) for row in plan['reopen']['failed_rays']}
    assert len(denied)==3 and set(map(tuple,order['rejected']))==denied
    if foreground:
        denied.add((2305,1386))
        assert any(p['reason']=='foreground_inside_texel_footprint' and p['texel_top_left']==[2305,1386]
                   for p in fp['retained'])
    pieces={}
    for row in order['pieces']:
        pieces.setdefault(tuple(row['texel_top']),set()).add(row['face'])
    assert len(pieces)==197
    assert {tuple(r['texel_top_left']) for r in fp['retained']}==denied
    assert {tuple(r['texel_top_left']):set(r['native_faces']) for r in fp['proposed']}=={
        k:ids for k,ids in pieces.items() if k not in denied}
    for name,row in fp['visible_whole_footprints'].items():
        for key,cap in [('box_rows',30000000),('exact_pairs',12000),('clip_units',200000)]:
            assert row['work'][key]<=row['work'][key+'_cap']==cap
    return dict(scan=scan,visibility=fp['visible_whole_footprints'],kept=sorted(denied))


def trial_check(d,slot,v):
    before,after = [json.loads(state(d,k).split('=',1)[1]) for k in
                    ['NATIVE_BEFORE','ACTUAL_ACTIVE' if slot!='legacy' else 'NATIVE_ACTIVE_PREVIEW']]
    a,b=[o['meshes']['Registered surface'] for o in (before,after)]
    idx0,idx1=[o.pop('material_indices') for o in (a,b)]
    mat0,mat1=[o.pop('materials') for o in (a,b)]
    assert before==after and mat0==mat1[:len(mat0)] and len(mat1)==len(mat0)+1
    edited=[j for j,(i,k) in enumerate(zip(idx0,idx1,strict=True)) if i!=k]
    assert sorted(v['skin_polygons'])==edited and v['geometry_and_corner_normals_preserved']
    if slot!='lee':
        assert len(idx0)==300000 and set(edited)<=set(plan['permission'])
    cold=read(ROOT/'fixture'/('E_'+slot+'_001')/'COLD_CHECK.json')
    assert checked(cold['actual_ordinary_result'])==d/'RESULT.json'
    checked(cold['cold_geometry_and_pixel_proof'])
    assert cold['native_changed']==len(v['actually_restored']) and cold['unchanged']==197-cold['native_changed']
    assert cold['all_actual_owners_inside'] and cold['same_state_and_active_layer_pixels_exact']
    assert not any(cold['zero_bounce_and_base_only_outside'].values())
    if slot=='shared':
        assert 'Independent UV user' in before['meshes'] and cold['shared']['packed_shared_original_rgb_unchanged']
    return dict(changed_assignment_faces=edited,other_meshes_unchanged=sorted(set(before['meshes'])-{'Registered surface'}),
                cold_status=cold['ordinary_role'],cold_changed=cold['native_changed'],cold_remaining=cold['unchanged'])


def ordinary(w):
    d = checked(w['result']).parent
    slot = d.parent.name[2:-4]
    result = read(d/'RESULT.json')
    commit=read(checked(result['product']))['product']['commit']
    assert result['wall_ns']==w['whole_ns'] and not w['native_close']['any_listener']
    if d.parent.name=='a_002':
        assert commit==A and not w['wire']
        return 'A',baseline(d)
    assert commit==B and result['source_unchanged']
    assert read(d/'production/CLOSED.json')['exit_code']==0
    q, v, costs, wire_costs = {}, {}, {}, {}
    for rec,(i,req,val,err,png,text_len,size) in zip(w['wire'],wire(d/'production'),strict=True):
        record = read(checked(rec['wire']))
        key = rec['stage']
        assert record['request']==req and record['rpc_id']==i and record['value']==val and record['is_error']==err,(slot,key)
        assert [(p['sha256'],p['bytes']) for p in record['images']]==png
        clk = read(d/'production'/f'{i:03}_CLOCK.json')
        assert clk['rx_bytes']==size and rec['elapsed_ns']==record['wall_ns'] and key not in v
        assert text_len==rec['text_bytes_utf8'] and rec['inline_png_bytes']==sum(s for _,s in png)
        wire_costs[key]=[round((clk['received_ns']-clk['start_ns'])/1e9,6),clk['tx_bytes'],size]
        costs[key] = [round(record['wall_ns']/1e9,6),text_len,sum(s for _,s in png)]
        q[key],v[key] = req,val
    out = dict(wall_ns=w['whole_ns'],calls=len(v),status=w['status'],stages=costs,wire=wire_costs)
    base = state(d,'NATIVE_BEFORE')
    for name in ('AFTER_ACTUAL_REVERT','AFTER_DECISION','AFTER_REJECTIONS',
                 'NATIVE_AFTER_FORECAST','NATIVE_AFTER_REPEAT',
                 'AFTER_STRICT_LOCK','NATIVE_AFTER_REVERT','AFTER_TICKET_CONTROLS','AFTER_EXTERNAL_TEST'):
        if (d/(name+'.json')).exists():
            assert state(d,name)==base,(slot,name)
    if 'FORECAST' in v:
        a = v['FORECAST']
        if slot in ('missing','uv','width','healthy'):
            assert not a['colour_edit_authorized'] and a['writes']==0 and not a.get('assessment_ref')
            out['reason'] = a['reason']
            assert a['reason']==dict(missing='trusted_reference_not_selected_or_available',
                  uv='local_refine_colour_reference_not_same_ordered_material_surface',
                  width='local_refine_colour_image_pixel_format_unverified',healthy='no_qualified_colour_edit')[slot]
            return slot,out
        out['measured'] = measure(q['FORECAST'],a)
        if slot!='lee':
            out['dense']=dense(a,slot.startswith('fore'))
        else:
            assert out['measured']['texels']==195 and out['measured']['outside']==363
            prior=read(OLD/'engineering/b_pf_001/texture/FORECAST.json')
            assert prior['request']['box']==q['FORECAST']['box']
            assert prior['value']['surround_reference']['views']==a['surround_reference']['views']
            assert prior['value']['footprint']['proposed']==a['footprint']['proposed']
            out['original_lee_views_and_proposal_identical']=True
        if 'FORECAST_REPEAT' in v:
            b = v['FORECAST_REPEAT']
            assert a['images']==b['images']
            assert b['surround_reference']['views']==a['surround_reference']['views']
            assert b['surround_reference']['cache_hit'] and b['surround_reference']['renders_completed']==0
            assert b.get('protection_choice')==a.get('protection_choice')
            out['sample_peak_bytes'] = [read(d/(name+'_MEMORY.json'))['sampled_group_peak_bytes'] for name in ('FORECAST','FORECAST_REPEAT')]
            samples=[read(d/(name+'_MEMORY.json'))['samples'] for name in ('FORECAST','FORECAST_REPEAT')]
            assert [max(x['total_working_set_bytes'] for x in group) for group in samples]==out['sample_peak_bytes']
    if 'PREVIEW' in v:
        out['trial']=trial_check(d,slot,v['PREVIEW'])
    if 'PREVIEW' in v and slot!='legacy':
        assert q['PREVIEW']==b['next_requests']['try_colour'] and costs['DRAFT_ORIGINALS'][2]>0
        accepted(b,v['PREVIEW'],v['DRAFT_ORIGINALS'],v['REVIEW'])
        if 'SAVE' in v:
            verified(v['SAVE'],v['VERIFY'])
        else:
            assert v['REVERT']['exact_baseline_restored']
    if 'STRICT_DECISION' in v:
        assert q['STRICT_DECISION']==b['next_requests']['check_strict']
        no_trial(v['STRICT_DECISION'])
    if slot=='lock':
        for name in list(v)[list(v).index('STRICT_DECISION'):]:
            t=v[name]
            assert not t.get('assessment_ref') and (t.get('strict_photo_constraint') or t['status']=='error')
    elif slot=='ticket':
        assert all(v[k]['status']=='error' for k in ('LEGACY_TICKET','PRIOR_NEUTRAL_TICKET','CURRENT_TICKET_NO_CHOICE',
                    'FAKE_PROTECTION','WRONG_REFERENCE','WRONG_SESSION','OLD_AFTER_LEGACY_REQUERY'))
        for k in ('LEGACY_AFTER_NEUTRAL','LEGACY_FALSE'):
            assert not v[k].get('assessment_ref')
        assert 'try_colour' in v['FRESH_NEUTRAL']['next_requests']
    elif slot=='legacy':
        assert 'protection' not in q['PREVIEW'] and v['REVERT']['exact_baseline_restored']
    elif slot=='stale':
        assert v['CHANGE_INVALIDATES_TRIAL']['status']=='error' and not v['CHANGE_INVALIDATES_PREDICTION'].get('assessment_ref')
        assert base!=state(d,'TRUE_LIGHT_CHANGE')==state(d,'EXTERNAL_CHANGE_KEPT')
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
    dense(rows[1][2])
    positive = len(rows)==7
    assert rows[2][1]==rows[1][2]['next_requests']['try_colour' if positive else 'check_strict']
    missing_after = not (d/'NATIVE_AFTER_APP.json').exists()
    if positive:
        assert len(rows[3][4])==4 and 'commit' in ops and not missing_after
        accepted(*(row[2] for row in rows[1:5]))
        verified(rows[5][2],rows[6][2])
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
                initial_status=r['status'],after_state_checked=not missing_after,measured=stats)


image_paths={}
plan=read(Path(__file__).resolve().parent.parent/'m6_dense_skin_colour_102/QUALIFICATION.json')
order=read(ROOT/'fixture/ORDER_001/TRUTH.json')
table=read(ROOT/'engineering/ORDINARY_102.json')
ordinary_rows = dict(ordinary(w) for w in table['actual_ordinary_windows'])
assert len(ordinary_rows)==16 and sum(w['calls'] for w in ordinary_rows.values())==90
assert sum(w['wall_ns'] for w in ordinary_rows.values())==table['summed_concurrent_window_ns']
assert ordinary_rows['save']['measured']==ordinary_rows['revert']['measured']==ordinary_rows['strict']['measured']
assert ordinary_rows['save']['dense']['visibility']==plan['reopen']['visibility']
apps = {p.parent.relative_to(ROOT/'consumer').as_posix():app(p.parent) for p in sorted((ROOT/'consumer').glob('p*/*/RESULT.json'))}
assert len(apps)==3 and sum(x['calls'] for x in apps.values())==13
assert {x['commit'] for x in apps.values() if x['choice']=='exact_photo'}=={True,False}
summary = dict(baseline=A,product=B,ordinary_calls=90,ordinary_windows_ns=sum(w['wall_ns'] for w in ordinary_rows.values()),
               ordinary_windows_note='Sum includes concurrent windows. A emitted no business request.',
               app_qualified_calls=13,app=apps,ordinary=ordinary_rows,
               stage_units=['caller_wall_seconds','text_bytes','inline_png_bytes'],
               wire_units=['transport_wall_seconds','request_bytes','response_bytes'])
Path(__file__).with_name('ENGINEERING.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8',newline='\n')
print(summary['ordinary_windows_ns'])
