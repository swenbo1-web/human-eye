"""Verify the pinned 068 inventory, open both real drafts, remeasure their surface and actual pictures."""

import base64
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from appearance import LAB, ROOT, HERE, read


PRODUCT = 'a33684d35e23e98a1eb1854ad710593ee0e9dd91'
INVENTORY = '933c789248e008c34c371cd6b1098935bc7e3d926f1943c6fa1099e6c5e4be2a'
WIND = ROOT/'presentation/wind_001'
FACE = ROOT/'face/private_score_001'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def integrity():
    p = ROOT/'RAW_INVENTORY.json'
    assert sha(p)==INVENTORY
    seen = set()
    size = 0
    for rec in read(p)['files']:
        f = (ROOT/rec['relative']).resolve()
        assert f.is_relative_to(ROOT) and f not in seen and f == Path(rec['path']).resolve()
        assert f.stat().st_size == rec['bytes'] and sha(f)==rec['sha256']
        seen.add(f)
        size += rec['bytes']
    prod = read(ROOT/'candidate_001/PRODUCT.json')['product']
    assert prod['commit']==PRODUCT
    tree = subprocess.check_output(['git','ls-tree','--full-tree','-rz',PRODUCT],cwd=HERE)
    tracked = {path.decode():head.split()[-1].decode() for head,path in
               (row.split(b'\t',1) for row in tree.rstrip(b'\0').split(b'\0'))}
    entries = prod['identity']['source_files']
    for rec in entries:
        raw = (ROOT/'candidate_001/src'/rec['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == rec['sha256']
        assert hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==tracked[rec['path']]
    return {'inventory_sha256':INVENTORY,'files':len(seen),'bytes':size,'product':PRODUCT,
            'git_matched_identity_entries':len(entries),'reported_module_count':prod['module_count'],
            'runtime_source_sha256':prod['identity']['source_sha256']}


def reopen(lane):
    normal = lane=='wind'
    case = ROOT/'ordinary/physical_002'/lane
    info = read(case/'RESULT.json')
    deliver = WIND/'open_images/open/01.blend' if normal else Path(info['delivery']['path'])
    before = sha(deliver)
    assert before==info['delivery']['sha256']==sha(Path(info['save']['path']))
    truth = read(FACE/'FROZEN_PRIVATE.json')
    expected = case/'native_evaluation/NATIVE.npz' if normal else FACE/'candidate_tight_001/independent_reopen/NATIVE.npz'
    baseline = WIND/'independent_input_native/NATIVE.npz' if normal else Path(truth['before_tight']['path'])
    with tempfile.TemporaryDirectory(prefix='m6_068_review_') as tmp:
        t = Path(tmp)
        copy = t/'draft.blend'
        shutil.copyfile(deliver,copy)
        args = {'object':info['save']['object'], 'key':info['save']['layer'],'expected':str(expected),
                'baseline':str(baseline),'output':str(t/'read.json')}
        if normal:
            recipe = read(LAB/'FROZEN.json')['recipe']
            args['pilot'] = {k:recipe[k] for k in ['transition_ids','contralateral_ids','lid_ids','skin_slots']}
            args['pilot']['prior_native'] = str(LAB/'read_v22/NATIVE.npz')
        job = t/'job.json'
        job.write_text(json.dumps(args),encoding='utf8')
        proc = subprocess.run(['D:/Tools/blender5.2/blender.exe','-b','--factory-startup','--disable-autoexec',str(copy),
                               '--python-exit-code','2','-P',str(HERE/'reopen.py'),'--',str(job)],
                              capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:
            raise RuntimeError((proc.stderr+proc.stdout)[-5000:].decode('utf8',errors='replace'))
        result = read(t/'read.json')
        assert sha(copy)==sha(deliver)==before
        return {'asset':str(deliver),'sha256':before,'fresh_read':result}


def pictures(lane):
    common = ROOT/'ordinary/physical_002'/lane
    save = read(common/'RESULT.json')
    folders = ([WIND/f'open_images/frames_{i:02}' for i in [0,2]] if lane=='wind' else
               [FACE/'candidate_tight_images_001'/s for s in ['before','after']])
    checked = []
    for line in (common/'production/RX.jsonl').open('rb'):
        frame = json.loads(line)
        if frame['id'] not in [11,12]:
            continue
        content = frame['result']['content']
        meta = json.loads(content[0]['text'])
        assert meta['preview_ref']==save['save']['preview_ref']
        for image in meta['images']:
            raw = base64.b64decode(content[image['content_index']]['data'],validate=True)
            assert hashlib.sha256(raw).hexdigest()==image['sha256']
            file = folders[image['state']=='preview']/(image['view']+'.png')
            with Image.open(file) as left, Image.open(io.BytesIO(raw)) as right:
                assert np.array_equal(np.asarray(left.convert('RGB')),np.asarray(right.convert('RGB')))
            checked.append(image['role'])
    assert len(checked)==len(set(checked))==8
    return checked


def measure_face():
    spec = read(FACE/'FROZEN_PRIVATE.json')
    initial, healthy, amended = [np.load(x) for x in
          [spec['before_tight']['path'],spec['healthy_answer']['path'],FACE/'candidate_tight_001/independent_reopen/NATIVE.npz']]
    reg = read(Path(read(ROOT/'intake/frozen_001/INPUTS.json')['lanes']['face_tight']['registration']['path']))
    assert reg['units_m']==1 and np.array_equal(reg['view_direction_outward'], [0,0,1])
    marks = read(ROOT/'face/frozen_001/GUIDE_SHARED.json')['guide_points']
    topo = initial['faces']
    ref, prev, after = [a['world']*1000. for a in [healthy,initial,amended]]
    eligible = np.isin(np.arange(len(ref)),reg['transition_vertices'])
    near = np.linalg.norm((prev-np.asarray(reg['point_world'])*1000)[:,:2],axis=1)<=reg['max_radius_m']*1000.
    exclude_vertices = np.unique(topo[[m['triangle'] for m in marks]])
    mask = (eligible&near)[topo].all(axis=1) & ~np.isin(topo,exclude_vertices).any(axis=1)
    mask &= initial['material']==initial['material'][reg['source_triangle']]
    off,dist = [np.linalg.norm(arr,axis=1) for arr in [prev-ref,after-prev]]
    domains = {'scope':mask,'damaged':mask & (off[topo]>.006).any(axis=1),
               'healthy':mask & (off[topo]<=.001).all(axis=1)}
    output = {}
    for key,take in domains.items():
        idx = topo[take]
        pts = ref[idx]
        area = np.linalg.norm(np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0]),axis=1)/2
        result = {}
        for label, xyz in [('before',prev),('after',after)]:
            values = (xyz[:,2]-ref[:,2])[idx]
            squares = (values.sum(axis=1)**2+(values**2).sum(axis=1))/12.
            # Fraction of each triangle where inward residual exceeds the frozen 0.15 mm.
            low,mid,high = np.sort(-values,axis=1).T
            limit = .15
            exceeds = (low>=limit).astype(float)
            upper = (mid<limit)&(limit<high)
            lower = (low<limit)&(limit<=mid)
            exceeds[upper] = (high[upper]-limit)**2/((high[upper]-low[upper])*(high[upper]-mid[upper]))
            exceeds[lower] = 1-(limit-low[lower])**2/((mid[lower]-low[lower])*(high[lower]-low[lower]))
            result[label] = {'rms_mm':float(np.sqrt(area@squares/area.sum())),
                             'area_inward_over_015_mm2':float(area@exceeds),'max_abs_mm':float(abs(values).max())}
        output[key] = {'faces':len(idx),'area_mm2':float(area.sum()),**result}
    originally_healthy = (off<=.001)&eligible
    output['initially_healthy_moved_above_repeat'] = int(((dist>.003)&originally_healthy).sum())
    output['max_motion_originally_healthy_mm'] = float(dist[originally_healthy].max())
    assert not np.any(dist[~eligible])
    return output


def measure_wind():
    reg = read(Path(read(ROOT/'intake/frozen_001/INPUTS.json')['lanes']['wind']['registration']['path']))
    base,older,current = [np.load(p) for p in [WIND/'independent_input_native/NATIVE.npz',
                  WIND/'independent_052_native/NATIVE.npz',ROOT/'ordinary/physical_002/wind/native_evaluation/NATIVE.npz']]
    anchor = base['faces'][reg['source_triangle']]
    result = {}
    for tag, state, slot in [('before',base,0),('052',older,1),('068',current,2)]:
        diff = (state['world']-base['world'])*1000.
        moved = np.linalg.norm(diff,axis=1)
        assert not moved[np.isin(np.arange(len(moved)),reg['transition_vertices'],invert=True)].any()
        for protected in reg['hard_regions'].values():
            assert not moved[protected].any()
        sample = read(WIND/f'open_images/bilateral_{slot:02}/NATIVE.json')['verified_current_same_material_rays']
        depths = {}
        masks = []
        for side,rows in sample.items():
            raw = np.asarray([[r['outward_depth_mm'] if r and all(r['current_visibility'].values()) else np.nan
                               for r in row] for row in rows])
            chord = (raw[:,0,None]*(1-np.linspace(0,1,raw.shape[1])) + raw[:,-1,None]*np.linspace(0,1,raw.shape[1]))
            depths[side] = raw-chord
            masks.append(np.isfinite(depths[side]))
            if side=='target':
                target_depths = list(map(float,raw[6,[0,14,28]]))
        bilateral = depths['reference']-depths['target']
        rms = np.sqrt(np.nanmean(bilateral[8]**2))
        result[tag] = {'actual_center_out_mm':float(np.asarray(reg['barycentric'])@diff[anchor]@np.asarray(reg['view_direction_outward'])),
                       'total_motion_mm':float(moved.sum()),'moving_points':int(np.count_nonzero(moved)),
                       'target_left_endpoint_center_right_endpoint_depths_mm':target_depths,
                       'paired_cells':int(np.logical_and.reduce(masks).sum()),'central_gap_mm':float(bilateral[6,14]),
                       'heldout_plus_05_rms_mm':float(rms),'heldout_plus_05_count':int(np.isfinite(bilateral[8]).sum())}
    return result


def controls():
    checks = {}
    for case in ['face_normal','face_light','face_foreground']:
        d = ROOT/'ordinary/physical_001'/case
        def snapshot(path):
            response = read(path)['response']
            assert response['status']=='success' and response['result']['executed']
            return json.loads(response['result']['result'].removeprefix('QA021='))
        before = snapshot(d/'NATIVE_BEFORE.json')
        assert before==snapshot(next(d.glob('NO_WRITE_AFTER*.json')))
        assert not before['keys']
        checks[case] = {'result':read(d/'RESULT.json')['status'],'unchanged_mesh_sha256':before['evaluated']}
    assert checks['face_light']['unchanged_mesh_sha256']==checks['face_normal']['unchanged_mesh_sha256']
    return checks


if __name__=='__main__':
    result = {'integrity':integrity(),'face':measure_face(),'wind':measure_wind(),'controls':controls()}
    for lane in ['wind','face_tight']:
        result[lane+'_file'] = reopen(lane)
        result[lane+'_file']['actual_client_images_matched'] = pictures(lane)
    (HERE/'RESULTS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
