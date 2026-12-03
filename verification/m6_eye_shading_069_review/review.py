"""Independent read-only checks from actual model traffic, Blender arrays, image pixels and pinned sources."""

import base64
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069').resolve()
FIXTURE = ROOT/'yunhex/fixture_002'
INVENTORY = 'f583bd90475826bf0a5f1dd3ff19c854dd355971885a7162bb49b5b354d9f0ad'
PRODUCT = '0c474b1e6998a6faf0f21193706a19c806147b0d'


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def provenance():
    inventory = ROOT/'RAW_INVENTORY.json'
    doc = read(inventory)
    assert sha(inventory) == INVENTORY
    seen = set()
    byte_count = 0
    for row in doc['files']:
        path = (ROOT/row['relative']).resolve()
        assert path.is_relative_to(ROOT) and path == Path(row['path']).resolve() and path not in seen
        assert path.stat().st_size == row['bytes'] and sha(path) == row['sha256']
        seen.add(path)
        byte_count += row['bytes']
    assert byte_count == doc['file_bytes'] and len(seen) == doc['entries']
    info = read(ROOT/'candidate_002/PRODUCT.json')['product']
    assert info['commit'] == PRODUCT
    entries = subprocess.check_output(['git', 'ls-tree', '--full-tree', '-rz', PRODUCT], cwd=HERE)
    tracked = {path.decode(): head.split()[-1].decode() for head,path in
               (line.split(b'\t',1) for line in entries.rstrip(b'\0').split(b'\0'))}
    sources = info['identity']['source_files']
    for row in sources:
        content = (ROOT/'candidate_002/src'/row['path']).read_bytes()
        assert hashlib.sha256(content).hexdigest() == row['sha256']
        assert hashlib.sha1(f'blob {len(content)}\0'.encode() + content).hexdigest() == tracked[row['path']]
    return {'inventory_sha256':INVENTORY, 'verified_artifacts':len(seen), 'bytes':byte_count,
            'product':PRODUCT, 'identity_entries_matching_git':len(sources),
            'runtime_source_sha256':info['identity']['source_sha256']}


def wind_shape():
    name = 'verified_current_same_material_rays'
    grids = [read(ROOT/f'shape/reopened_001/{label}/NATIVE.json')[name] for label in ('baseline','candidate')]
    assert grids[0] == grids[1]
    residual = []
    for side in ('target','reference'):
        surface = np.array([[sample['outward_depth_mm'] if sample and all(sample['current_visibility'].values()) else np.nan
                             for sample in row] for row in grids[0][side]])
        fraction = np.linspace(0, 1, surface.shape[1])
        chord = (1 - fraction) * surface[:,[0]] + fraction * surface[:,[-1]]
        residual.append(chord - surface)
    paired = residual[0] - residual[1]
    assert paired.shape == (13,29) and np.isfinite(paired).sum() == 251
    return {'all_coordinates_and_visibility_identical':True,'paired':251,'positions':377,
            'center_excess_recess_relative_to_other_eye_mm':float(paired[6,14])}


def angles(first, second):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(first,second),axis=1),(first*second).sum(axis=1)))


def rms(values):
    return float(np.sqrt(np.mean(values**2)))


def yunhex_transition():
    healthy, damaged, corrected = [np.load(path,allow_pickle=False) for path in
                                  [FIXTURE/'readback_private/normal/NATIVE.npz', FIXTURE/'readback_private/normal_only/NATIVE.npz',
                                   FIXTURE/'ordinary_readback/ENABLED.npz']]
    for field in ('local','polys','loops','triangles','edges','uv_0'):
        assert np.array_equal(damaged[field],corrected[field]) and np.array_equal(healthy[field],damaged[field])
    changed = np.any(damaged['raw'] != corrected['raw'],axis=1)
    injury = np.any(damaged['raw'] != healthy['raw'],axis=1)
    assert changed.sum() == 12 and injury.sum() == 275 and np.all(injury[changed])
    np.testing.assert_array_equal(corrected['normal'][~changed],damaged['normal'][~changed])
    # Each pair is a side of one native polygon with one corrected corner. Shared mesh
    # edges occur in both incident polygons. This tests interpolation inside a face.
    first, last = [], []
    for start, count, *_ in healthy['polys']:
        nodes = np.arange(start,start+count)
        if changed[nodes].any():
            next_nodes = np.roll(nodes,-1)
            take = changed[nodes] ^ changed[next_nodes]
            first.extend(nodes[take])
            last.extend(next_nodes[take])
    vertices = healthy['loops']
    distinct_edges = set(tuple(sorted((int(vertices[i]),int(vertices[j])))) for i,j in zip(first,last))
    rows = [data['normal'].astype(float) for data in (healthy,damaged,corrected)]
    ideal, original, repaired = [angles(normals[first],normals[last]) for normals in rows]
    ideal_before, ideal_after = abs(original-ideal), abs(repaired-ideal)
    # Half of the rotation between each pair of unit directions. This is an explanatory
    # replay of the existing case. It neither writes normals nor renders a new draft.
    half = rows[1].copy()
    unit = []
    for normals in rows[1:]:
        selected = normals[changed]
        unit.append(selected / np.linalg.norm(selected,axis=1)[:,None])
    middle = unit[0]+unit[1]
    assert np.all(np.linalg.norm(middle,axis=1)>1e-8)
    half[changed] = middle / np.linalg.norm(middle,axis=1)[:,None]
    predicted_error = angles(half[first],half[last])-ideal
    return {'native_boundary_edge_occurrences':len(first),'distinct_native_edges':len(distinct_edges),
            'repaired_corners':int(changed.sum()),'unrepaired_damaged_corners':int((injury & ~changed).sum()),
            'error_at_repaired_corners_max_deg':[float(angles(normals[changed],rows[0][changed]).max()) for normals in rows[1:]],
            'per_polygon_edge_angular_turn_mean_deg':dict(zip(('healthy','before','after'),map(lambda a:float(a.mean()),(ideal,original,repaired)))),
            'rms_error_in_same_face_edge_turn_deg':[rms(ideal_before),rms(ideal_after)],
            'absolute_turn_error_grew_by_over_one_degree':int((ideal_after>ideal_before+1).sum()),
            'absolute_turn_error_fell_by_over_one_degree':int((ideal_before>ideal_after+1).sum()),
            'offline_half_angle_same_corners_only':{
                'target_rms_degrees_before_half_full':[rms(angles(n[changed],rows[0][changed])) for n in (rows[1],half,rows[2])],
                'rms_error_in_same_face_edge_turn_deg':rms(predicted_error),'rendered':False}}


def yunhex_optics():
    paths = [FIXTURE/f'readback_private/{label}' for label in ('normal','repeat_normal','normal_only')] + [FIXTURE/'ordinary_readback']
    scope = read(FIXTURE/'VISIBILITY_AND_CUSTODY.json')['scope_polygons']
    result = {}
    for view in ('front','oblique'):
        box = read(paths[0]/'RESULT.json')['views'][view]['box']
        rays = [np.load(path/f'{view}_RAYS.npz') for path in paths]
        hit = rays[0]['faces']
        valid = hit >= 0
        for ray in rays[1:]:
            valid &= (hit==ray['faces']) & (abs(ray['depths']-rays[0]['depths'])<=2e-6)
        inside = valid & np.isin(hit,scope)
        rgb = []
        for directory in paths:
            with Image.open(directory/f'{view}.png') as img:
                rgb.append(np.array(img.convert('RGB').crop(box),dtype=float))
        error = [rms((i-rgb[0])[inside]) for i in rgb[1:]]
        result[view] = {'paired_pixels':int(inside.sum()),'repeat_rms':error[0],
                        'rgb_rms_to_healthy_before_after':error[1:]}
    return result


def model_input(slot):
    path = ROOT/'consumer/app_formal_001'/slot
    posted = read(path/'turn_1/TURN.json')
    with (path/'app_protocol/TX.jsonl').open('rb') as stream:
        assert sum(json.loads(line).get('method') == 'turn/start' for line in stream) == 1
    service_png = Counter()
    calls = []
    for file in sorted((path/'service_wire').glob('*/IN.jsonl')):
        with file.open('rb') as stream:
            for line in stream:
                msg = json.loads(line)
                if msg.get('method') == 'tools/call':
                    v = msg['params']
                    calls.append([v['name'],v.get('arguments',{}).get('op')])
        with file.with_name('OUT.jsonl').open('rb') as stream:
            for line in stream:
                parts = json.loads(line).get('result',{}).get('content',[])
                for block in parts:
                    if block.get('type') == 'image':
                        service_png[hashlib.sha256(base64.b64decode(block['data'],validate=True)).hexdigest()] += 1
    media = []
    evidence = None
    usage = None
    final = None
    with (path/'app_protocol/RX.jsonl').open('rb') as source,(path/'app_protocol/RX_TIMES.jsonl').open('rb') as clock:
        for tick in clock:
            timing = json.loads(tick)
            assert source.tell() == timing['offset']
            e = json.loads(source.readline())
            p = e.get('params',{})
            if p.get('turnId') != posted['turn_id']:
                continue
            method = e.get('method')
            seconds = (timing['at_ns']-posted['posted_ns'])*1e-9
            if method == 'thread/tokenUsage/updated':
                usage = p['tokenUsage']['total']
            if method != 'rawResponseItem/completed':
                continue
            item = p['item']
            if item.get('type') == 'message' and item.get('role') == 'assistant' and item.get('phase') == 'final_answer':
                final = ''.join(b.get('text','') for b in item['content']).strip()
            if item.get('type') not in ('custom_tool_call_output','function_call_output'):
                continue
            for block in item.get('output',[]):
                if not isinstance(block,dict):
                    continue
                if block.get('type') == 'input_image':
                    url = block['image_url']
                    assert url.startswith('data:image/png;base64,')
                    raw = base64.b64decode(url.split(',',1)[1],validate=True)
                    checksum = hashlib.sha256(raw).hexdigest()
                    assert service_png[checksum] > 0
                    service_png[checksum] -= 1
                    with Image.open(io.BytesIO(raw)) as img:
                        img.load()
                        media.append({'sha256':checksum,'size':img.size,'receipt_s':round(seconds,3)})
                elif evidence is None and block.get('type') == 'input_text':
                    try:
                        fact = json.loads(block['text'])
                    except (ValueError,TypeError):
                        continue
                    if isinstance(fact,dict) and fact.get('status') in ('assessed','kept') and 'shape' in fact:
                        shape = fact['shape']
                        left,center,right = [sample['outward_mm'] for sample in shape['samples']]
                        recess = (left+right)/2-center
                        assert abs(recess-shape['center_recess_mm'])<1e-9 and shape['target_depth_mm'] is None
                        evidence = {'receipt_s':round(seconds,3),'status':fact['status'],'outward_relative_to_chord_mm':-recess,
                                    'target_depth_mm':None,'shading_angle_error_max_deg':fact['shading']['angular_error_max_deg']}
        assert not source.readline()
    saved_text = (path/'turn_1/FINAL.txt').read_text(encoding='utf8').strip()
    assert final == saved_text and evidence and usage and len(media)==6 and len(calls) in (4,7)
    assert ('内收' in final or '内凹' in final) and '0.252' in final
    assert read(path/'NATIVE_ORIGINAL.json')['response'] == read(path/'NATIVE_AFTER.json')['response']
    return {'actual_calls':calls,'evidence':evidence,'verified_raw_model_images':media,
            'misread_outward_as_recess':True,'final_text_path':str(path/'turn_1/FINAL.txt'),
            'native_state_restored':True,'tokens':usage}


if __name__=='__main__':
    result = {'provenance':provenance(),'wind_shape':wind_shape(),'yunhex_optics':yunhex_optics(),
              'yunhex_transition':yunhex_transition(),'model':{s:model_input(s) for s in ('s01','s02')}}
    (HERE/'REVIEW.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
