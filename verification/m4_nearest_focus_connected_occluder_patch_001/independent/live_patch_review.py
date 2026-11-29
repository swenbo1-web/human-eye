"""Check the closed real Blender slots, current source topology, actual image blocks, and second-camera evidence."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from patch_inputs import prior
from patch_certificate import proof
from patch_review import score
from patch_oracle import graph
from frame_custody import check as custody
from live_scope import full_capture,read_pair
from edge_oracle import missing_area

ROOT = HERE.parents[1]
FIX = ROOT / 'preflight/fixture'
read = prior.read


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def closed_chamber(cap, truth):
    origin = np.array(truth['origin'])
    assert np.array_equal(truth['rotation'],np.eye(3))
    sides = np.array([[truth['back_edge'],truth['front_edge']],[-truth['half_width'],truth['half_width']],
                      [truth['bottom'],truth['height']]])
    sides = (sides + origin[:,None]).astype(np.float32).astype(np.float64)
    shown = {v['host_id']:v['visible_get'] for v in cap['display_snapshot']['objects']}
    src = [np.array(m['vertices'])[m['faces']] for m in cap['meshes'] if shown[m['object_id']]]
    target = next(m for m in cap['meshes'] if m['name']==truth['target'])
    xyz = np.array(target['vertices'])[target['faces'][0]]
    assert np.all((xyz>sides[:,0]) & (xyz<sides[:,1]))
    areas = []
    for dim in range(3):
        uv = [j for j in range(3) if j != dim]
        bounds = (*sides[uv[0]],*sides[uv[1]])
        for coord in sides[dim]:
            pieces = [tri[:,uv] for mesh in src for tri in mesh if np.all(tri[:,dim]==coord)]
            uncovered,area = missing_area(pieces,bounds)
            assert uncovered < 1e-12 and area > 0
            areas.append(dict(plane=dim,coordinate=float(coord),area=area,uncovered=uncovered))
    return areas


def shape_pairs(sources, truth):
    out = {}
    for left,right in [('d01','d02'),('d03','d04'),('d05','d06')]:
        pair = []
        for label in (left,right):
            actual, t = sources[label], truth[label]
            held = prior.source(label,HERE)['capture']
            assert t['sealed_source_local_copy']['sha256'] == sha(HERE/'holdout_inputs'/(label+'.json'))
            named = {m['name']:m for m in actual['meshes']}
            shown = {v['host_id']:v['visible_get'] for v in actual['display_snapshot']['objects']}
            result = {}
            for link in t['role_mapping']:
                src = held['meshes'][link['original_ordinal']]
                real = named[link['current_name']]
                assert link['archived_name']==src['name'] and real['faces']==src['faces']
                assert np.max(np.abs(np.array(real['vertices'])-np.array(src['vertices']))) < 1e-6
                result[src['name']] = (real,shown[real['object_id']])
            pair.append(result)
        lm,rm = pair
        digest = sha256()
        assert lm.keys()==rm.keys()
        changed, total = [],0
        for name,(m,vis) in lm.items():
            n,other = rm[name]
            a,b = [np.array(v['vertices'],dtype='<f8')[v['faces']] for v in (m,n)]
            assert np.array_equal(a,b) and vis==other and m.get('color_rgb')==n.get('color_rgb')
            digest.update(a.tobytes())
            total += len(a)
            if m['faces']!=n['faces']:
                ac, _ = graph(m['faces'])
                bc, incidence = graph(n['faces'])
                assert len(ac)>1 and len(bc)==1 and set(incidence)=={2}
                changed.append(dict(role=name,split=ac,welded=bc))
        assert [v['role'] for v in changed]==['J1']
        out[left+'_'+right] = dict(world_triangles=total,world_corner_sha=digest.hexdigest(),
                                   changed=changed,closed_wall_planes=closed_chamber(sources[right],truth[right]) if right=='d06' else [])
    return out


def compare_pair_frames(slot):
    result = {}
    for left,right in [('d01','d02'),('d03','d04'),('d05','d06')]:
        pair = [read(slot/'cases'/k/'PRODUCER.json') for k in (left,right)]
        frames = []
        for a,b in zip(*(p['constructed_frames'] for p in pair),strict=True):
            optical = {}
            with np.load(a['arrays_path'],allow_pickle=False) as na,np.load(b['arrays_path'],allow_pickle=False) as nb:
                for field in ('color','depth','owners','triangle_ids','face_patch_offsets','display_object_mask'):
                    optical[field] = na[field].dtype==nb[field].dtype and na[field].shape==nb[field].shape and na[field].tobytes()==nb[field].tobytes()
            frames.append(dict(same_png=Path(a['image_path']).read_bytes()==Path(b['image_path']).read_bytes(),
                               same_camera=all(a['pose'][field]==b['pose'][field] for field in ('size_px','view_matrix','projection_matrix')),
                               optical=optical))
        assert len(frames)==2 and frames[0]['same_png'] and frames[0]['same_camera'] and all(frames[0]['optical'].values())
        if slot.name=='B':
            assert all(v['same_camera'] and v['same_png'] and all(v['optical'].values()) for v in frames)
        result[left+'_'+right] = frames
    return result


def run(arm):
    slot = ROOT/'slots'/arm
    closed, receipt = read(slot/'closed.json'), read(slot/'RESULT.json')
    assert closed['blender_exit']==receipt['worker_exit']==receipt['model_consumers']==0 and closed['same_before_after_capture'] and receipt['passed']
    assert closed['fixture_sha256_before']==closed['fixture_sha256_after']==sha(FIX/'main.blend')==sha(slot/'input.blend')
    native=read(FIX/'CURRENT_SOURCE.json')['scenarios']
    truth=read(FIX/'TRUTH.json')['cases']
    stock=read(FIX/'STOCK_CAPTURE_INDEX.json')['scenarios']
    names=[q['scenario'] for q in read(slot/'SCOPES.json')['scenarios']]
    assert set(names)==set(native)==set(truth)==set(stock)
    sources,checks={},{}
    for idx,k in enumerate(names):
        d=slot/'scenarios'/k
        b,e=read(d/'before.json'),read(d/'after.json')
        assert b['source']=='blender' and read(d/'BRACKET.json')['same_geometry_identities_display']
        assert {n:v for n,v in b.items() if n not in ('capture_state','revision')}=={n:v for n,v in e.items() if n not in ('capture_state','revision')}
        if idx:
            sw=read(d/'SWITCH.json')['held_native_receipt']
            assert sw['native_pid']==closed['pid'] and sw['scenario']==k
        checks[k]=full_capture(b,native[k])
        raw=stock[k]['raw']; file=Path(raw['path']);assert sha(file)==raw['sha256']
        sc=read(file)
        assert [m['name'] for m in b['meshes']]==[p[0] for p in stock[k]['stock_order']]==[m['name'] for m in sc['meshes']]
        for live,frozen in zip(b['meshes'],sc['meshes'],strict=True):
            assert all(live[n]==frozen[n] for n in ('name','vertices','faces'))
        sources[k]=b
    init,post=read(slot/'initial_capture.json'),read(slot/'post_capture.json')
    assert init==sources[names[0]] and init['meshes']==post['meshes'] and init['display_snapshot']==post['display_snapshot']
    shapes=shape_pairs(sources,truth)
    expected={i['label']:i['arguments'] for i in read(FIX/'REQUESTS.json')}
    rows,catalog,exchanges={},None,0
    for line in (slot/'wire/INDEX.jsonl').read_bytes().splitlines():
        meta=json.loads(line);tx,rx=read_pair(slot,meta);label=meta['label'];exchanges+=1
        if tx['method']=='tools/list':
            catalog=sha256(prior.g.canonical(rx['result']['tools'])).hexdigest()
        if label not in expected:
            continue
        k=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
        area=slot/'cases'/label; w,p,frames=[read(area/file) for file in ('WORK.json','PRODUCER.json','FRAMES.json')]
        assert len(frames)==len(w['raster_calls'])==p['work']['raster_completed']<=2 and all(a['completed'] for a in w['raster_calls'])
        row=score(dict(id=label,capture=sources[k],arguments=expected[label]),truth[k],p,tx,rx)
        blocks=rx['result']['content'];row['frame_files']=custody(slot,sources[k],p,json.loads(blocks[0]['text']),blocks)
        if label.endswith('_WARM'):
            cold=read(slot/'cases'/k/'PRODUCER.json')
            assert p['work']['result_cache_hit'] and not frames and 'focus_view_direction_selection' not in p['stages']
            for field in ('focus_proposal_geometry','focus_occluder_edge','frames','constructed_frames','binding','facts'):
                assert p.get(field)==cold.get(field)
            assert rows[k]['optic']['image_sha']==row['optic']['image_sha']
            row['reused']=k
        else:
            row['certificate']=proof(sources[k],p)
        if label.endswith('_NO_IMAGE'):
            assert not frames and not p['frames'] and len(blocks)==1 and row['witness']==rows[k]['witness']
        row.update(RTT_ms=(meta['received_ns']-meta['sent_ns'])/1e6,service_ms=(w['service_returned_ns']-w['service_started_ns'])/1e6,
                   tx_sha=meta['tx']['sha256'],rx_sha=meta['rx']['sha256'])
        rows[label]=row
    assert list(rows)==list(expected) and len(rows)==10 and catalog and exchanges==12
    out=dict(arm=arm,business=len(rows),rasters=sum(r['rendered'] for r in rows.values()),exchanges=exchanges,shapes=shapes,
             fixture_sha=closed['fixture_sha256_after'],tools_sha=catalog,host_pid=closed['pid'],exit=0,
             slot_ms=receipt['complete_slot_ns']/1e6,models=0,scenarios=checks,cases=rows,paired_frames=compare_pair_frames(slot))
    prior.write(HERE/(arm+'_LIVE.json'),out)
    print(arm,[(k,r['status'],r.get('optic',{}).get('selected')) for k,r in rows.items()])

if __name__ == '__main__':
    sys.path.insert(0,str(ROOT/'install/candidate-site'))
    run(sys.argv[1])
