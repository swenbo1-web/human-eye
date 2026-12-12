"""Independent audit of M6-101 production stdio and zero-model App packets. No scene or network access."""
import json
from pathlib import Path
from base64 import b64decode
from hashlib import sha256
from functools import lru_cache
from PIL import Image
import numpy as np

ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101')
OLD = ROOT.parent / 'M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100'
B = '144c8cc57dbdebe6d6ad38fcdd9634f6c7308291'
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
        yield i,calls.pop(i),json.loads(raw),result.get('isError',False),sig,len(raw.encode()),len(line)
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
        row = dict(changed_pixels=len(y),closer_only=int((dec&~inc).sum()),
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
    if key not in image_paths:
        image_paths[key] = tuple(checked(x) for x in files)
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


def ordinary(w):
    d = checked(w['result']).parent
    slot = d.parent.name[2:-4]
    result = read(d/'RESULT.json')
    assert read(checked(result['product']))['product']['commit']==B and result['source_unchanged']
    assert result['wall_ns']==w['whole_ns'] and read(d/'production/CLOSED.json')['exit_code']==0
    q, v, costs = {}, {}, {}
    for rec,(i,req,val,err,png,text_len,size) in zip(w['wire'],wire(d/'production'),strict=True):
        record = read(checked(rec['wire']))
        key = rec['stage']
        assert record['request']==req and record['rpc_id']==i and record['value']==val and record['is_error']==err,(slot,key)
        assert [(p['sha256'],p['bytes']) for p in record['images']]==png
        clk = read(d/'production'/f'{i:03}_CLOCK.json')
        assert clk['rx_bytes']==size and rec['elapsed_ns']==record['wall_ns'] and key not in v
        costs[key] = [round(record['wall_ns']/1e9,6),text_len,sum(s for _,s in png)]
        q[key],v[key] = req,val
    out = dict(wall_ns=w['whole_ns'],calls=len(v),status=w['status'],stages=costs)
    base = state(d,'BEFORE_LOOSE_LIVE_DRAFT' if slot=='active' else 'NATIVE_BEFORE')
    for name in ('AFTER_CONFLICT','AFTER_ACTUAL_REVERT','AFTER_DECISION','RESTORED_AFTER_OLD_DRAFT',
                 'NATIVE_AFTER_FORECAST','NATIVE_AFTER_REPEAT','STRICT_NO_TRIAL_NATIVE','AFTER_UPGRADE',
                 'AFTER_STRICT_LOCK','NATIVE_AFTER_REVERT','AFTER_TICKET_CONTROLS','AFTER_EXTERNAL_TEST'):
        if (d/(name+'.json')).exists():
            assert state(d,name)==base,(slot,name)
    if 'FORECAST' in v:
        a = v['FORECAST']
        out['measured'] = measure(q['FORECAST'],a)
        forecasts[slot] = (q['FORECAST'],a)
        if 'FORECAST_REPEAT' in v:
            b = v['FORECAST_REPEAT']
            assert b['surround_reference']['views']==a['surround_reference']['views']
            assert b['surround_reference']['cache_hit'] and b['surround_reference']['renders_completed']==0
            assert b.get('protection_choice')==a.get('protection_choice')
            out['sample_peak_bytes'] = [read(d/(name+'_MEMORY.json'))['sampled_group_peak_bytes'] for name in ('FORECAST','FORECAST_REPEAT')]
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
    if slot.startswith('preset') or slot in ('lock','tighten'):
        start = 'FORECAST' if slot.startswith('preset') else ('STRICT_DEFAULT' if slot=='lock' else 'STRICT_WITHOUT_REPREDICTION')
        for name in list(v)[list(v).index(start):]:
            t = v[name]
            assert not t.get('assessment_ref') and (t.get('strict_photo_constraint') or t['status']=='error')
    elif slot=='active':
        assert v['ACTUAL_OLD_DRAFT_REVIEW']['status']=='reviewed' and v['NEW_STRICT_WHILE_OLD_DRAFT_EXISTS']['strict_photo_constraint']
        for k in ('VALID_OLD_REVIEWED_COMMIT_REFUSED','OLD_REVIEW_AFTER_STRICT','OLD_COMMIT_REPLAY_AFTER_STRICT'):
            assert v[k]['status']=='error' and strict in v[k]['error']
        assert v['EXPLICIT_AFTER_STRICT_ARM_REVERT']['exact_baseline_restored']
    elif slot=='ticket':
        assert all(v[k]['status']=='error' for k in ('LEGACY_TICKET','PRIOR_NEUTRAL_TICKET','CURRENT_TICKET_NO_CHOICE',
                    'FAKE_PROTECTION','WRONG_REFERENCE','WRONG_SESSION','OLD_AFTER_LEGACY_REQUERY'))
        for k in ('LEGACY_AFTER_NEUTRAL','LEGACY_FALSE'):
            assert not v[k].get('assessment_ref')
        assert 'try_colour' in v['FRESH_NEUTRAL']['next_requests']
    elif slot=='legacy':
        assert 'protection' not in q['PREVIEW'] and v['REVERT']['exact_baseline_restored']
    elif slot=='conflict':
        t = v['CONFLICT_PREVIEW']
        assert t['temporary_live_colour_write'] and t['temporary_colour_layer_restored_exactly']
        assert not v['GALLERY_AFTER_CONFLICT']['scope']['trial_unused'] and t['persistent_scene_writes']==0
    elif slot=='half':
        assert 'try_colour' not in b['next_requests'] and v['MIXED_REJECT']['trial_unused']
        assert b['protection_choice']['both_whole_views']['oblique']['mixed_channels']>0
    elif slot in ('camera','light'):
        assert v['CHANGE_INVALIDATES_TRIAL']['status']=='error' and not v['CHANGE_INVALIDATES_PREDICTION'].get('assessment_ref')
        if slot=='camera':
            assert state(d,'CAMERA_INITIAL')!=state(d,'CAMERA_SHIFT')==state(d,'CAMERA_KEPT')
        else:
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
        if missing_after:
            assert d.parent.name=='p001' and '24856' in r['failure']
        else:
            for field in ('TEXTURE','NATIVE'):
                assert state(d,field+'_BEFORE_APP')==state(d,field+'_AFTER_APP')
    return dict(calls=len(rows),wall_ns=r['wall_ns'],call_ns=client_ns,images=[len(j[4]) for j in rows],
                commit='commit' in ops,choice=rows[2][1]['protection'],status=rows[-1][2]['status'],
                initial_status=r['status'],after_state_checked=not missing_after,measured=stats)


def prior():
    for label,slots in [('s01',('p1','s1','preset1')),('s02',('e2','p2','preset2')),('engineering',('pf','sf','presetf'))]:
        if label!='engineering':
            (_,_,_,_,_,_,_),(_,req,a,err,_,_,_) = relay(OLD/'consumer/formal005'/label)
            assert req['preserve_outside_photo_pixels'] and req['compare_surround_reference'] and not err
            assert a['reason']==strict and a['strict_photo_constraint']
        else:
            row = read(OLD/'engineering/b_f_005/texture/FORECAST.json')
            req,a = row['request'],row['value']
        for slot in slots:
            q,b = forecasts[slot]
            assert q['box']==req['box'] and a['footprint']['proposed']==b['footprint']['proposed']
            assert bool(q.get('preserve_outside_photo_pixels'))==slot.startswith('preset')
            for k in ('front','oblique'):
                u,v = [x['surround_reference']['views'][k] for x in (a,b)]
                assert u['regions']==v['regions'] and u['rgb_sha256']==v['rgb_sha256']



image_paths,forecasts = {},{}
table = read(ROOT/'engineering/ORDINARY_101.json')
ordinary_rows = dict(ordinary(w) for w in table['actual_ordinary_windows'])
assert len(ordinary_rows)==20 and sum(w['calls'] for w in ordinary_rows.values())==149

prior()
apps = {p.parent.relative_to(ROOT/'consumer').as_posix():app(p.parent) for p in sorted((ROOT/'consumer').glob('p*/*/RESULT.json'))}
assert len(apps)==4 and sum(x['calls'] for x in apps.values())==16
assert {x['commit'] for x in apps.values() if x['choice']=='exact_photo' and x['after_state_checked']}=={True,False}
summary = dict(product=B,ordinary_calls=149,ordinary_windows_ns=sum(w['wall_ns'] for w in ordinary_rows.values()),
               prior_100_boxes_equal=3,app_zero_model_calls_including_first_failure=16,app_qualified_calls=13,
               note="p001/061283f9 passed on the same packets after excluding material assignment from geometry. "
                    "p001/3f180c07 ended before final native snapshots, so only the p002 runs count as the two strict controls.",
               app=apps,ordinary=ordinary_rows,stage_units=['wall_seconds','text_bytes','inline_png_bytes'])
Path(__file__).with_name('ENGINEERING.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8',newline='\n')
print(summary['ordinary_windows_ns'])
