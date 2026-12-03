"""Cold-open the shipped work and verify actual native, optical and model receipts."""

import base64
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070').resolve()
OLD = ROOT.parent/'M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069'
FIX = OLD/'yunhex/fixture_002'
PRODUCT = '86fc2891a6fd9265e20c7c1763c54a68979a65dc'
MANIFEST = '04dfeacfc1ae65d24a8bba59d41f2200e1c93bee401ec513b4f96266c452d0ea'


def read(p):
    return json.loads(p.read_bytes())


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def provenance():
    manifest=ROOT/'RAW_INVENTORY.json'
    assert sha(manifest)==MANIFEST
    doc=read(manifest)
    seen=set()
    total=0
    for record in doc['files']:
        path=(ROOT/record['relative']).resolve()
        assert path.is_relative_to(ROOT) and path==Path(record['path']).resolve() and path not in seen
        assert path.stat().st_size==record['bytes'] and sha(path)==record['sha256']
        seen.add(path)
        total+=record['bytes']
    assert total==doc['file_bytes'] and len(seen)==doc['entries']
    current=read(ROOT/'candidate_001/PRODUCT.json')['product']
    assert current['commit']==PRODUCT
    tree=subprocess.check_output(['git','ls-tree','--full-tree','-rz',PRODUCT],cwd=HERE)
    blobs={path.decode():header.split()[-1].decode() for header,path in
           (r.split(b'\t',1) for r in tree.rstrip(b'\0').split(b'\0'))}
    for row in current['identity']['source_files']:
        content=(ROOT/'candidate_001/src'/row['path']).read_bytes()
        assert hashlib.sha256(content).hexdigest()==row['sha256']
        assert hashlib.sha1(f'blob {len(content)}\0'.encode()+content).hexdigest()==blobs[row['path']]
    interface=ROOT/'native/user_addon_001/human_eye_local_shading_control.zip'
    with zipfile.ZipFile(interface) as bundle:
        for inside,source in [('__init__.py','local_refine_shading_edit.py'),('local_refine_shading_native.py','local_refine_shading_native.py')]:
            assert bundle.read('human_eye_local_shading_control/'+inside)==(ROOT/'candidate_001/src/human_eye_plugin'/source).read_bytes()
    return {'files':len(seen),'bytes':total,'inventory_sha256':MANIFEST,'product':PRODUCT,
            'identity_records':len(current['identity']['source_files']),'source_sha256':current['identity']['source_sha256'],
            'control_zip_sha256':sha(interface)}


def cold(case):
    at=ROOT/'native'/f'{case}_ordinary_001'
    source=at/'author/continued_edit.blend'
    start=sha(source)
    assert start==read(at/'author/AUTHOR_RESULT.json')['persisted_sha256']
    reg=read(at/'FROZEN_CASE.json')['registration']
    with tempfile.TemporaryDirectory(prefix='m6_read_070_') as temp:
        directory=Path(temp)
        copy=directory/'private.blend'
        shutil.copyfile(source,copy)
        output=directory/'review.json'
        job={'object':reg['subject'],'vertex':reg['next_edit_vertex'],'permitted':reg['patch']['permission']['loops'],
             'zip':str(ROOT/'native/user_addon_001/human_eye_local_shading_control.zip'),'output':str(output)}
        args=directory/'input.json'
        args.write_text(json.dumps(job),encoding='utf8')
        process=subprocess.run(['D:/Tools/blender5.2/blender.exe','-b','--factory-startup','--disable-autoexec','-t','2',
                                str(copy),'--python-exit-code','13','-P',str(HERE/'reopen.py'),'--',str(args)],
                               capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        if process.returncode:
            raise RuntimeError((process.stderr+process.stdout)[-5000:].decode(errors='replace'))
        assert sha(source)==sha(copy)==start
        return {'file':str(source),'sha256':start,**read(output)}


def angle(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=-1),(a*b).sum(axis=-1)))


def rms(x):
    return float(np.sqrt((x*x).mean()))


def colors(folder,view,box):
    with Image.open(folder/f'{view}.png') as im:
        return np.asarray(im.convert('RGB').crop(box),dtype=float)


def yunhex():
    folders=[FIX/'readback_private/normal',FIX/'readback_private/normal_only',ROOT/'score/final_all_001/yunhex_half',
             ROOT/'score/final_all_001/yunhex_full_070']
    arrays=[np.load(f/'NATIVE.npz') for f in folders]
    healthy,before,half,full=arrays
    select=np.any(before['raw']!=full['raw'],axis=1)
    assert select.sum()==12
    native_damage=np.any(healthy['raw']!=before['raw'],axis=1)
    assert (native_damage & ~select).sum()==263
    for a in (half,full):
        for key in ('local','triangles','loops','edges','uv_0'):
            assert np.array_equal(a[key],before[key])
        assert np.array_equal(a['raw'][~select],before['raw'][~select])
        assert np.array_equal(a['normal'][~select],before['normal'][~select])
    ends=[]
    for start,count,*_ in before['polys']:
        ids=np.arange(start,start+count)
        if select[ids].any():
            adj=np.roll(ids,-1)
            contour=select[ids]^select[adj]
            ends.extend(zip(ids[contour],adj[contour]))
    left,right=np.asarray(ends).T
    assert len({tuple(sorted(pair)) for pair in before['loops'][[left,right]].T})==8 and len(ends)==16
    normals=[a['normal'].astype(float) for a in arrays]
    turn=[angle(n[left],n[right]) for n in normals]
    results={'original_half_full_center_rms_deg':[rms(angle(n[select],normals[0][select])) for n in normals[1:]],
             'original_half_full_in_face_edge_rms_deg':[rms(v-turn[0]) for v in turn[1:]],'unrepaired_damaged_corners':263}
    central=read(ROOT/'native/yunhex_ordinary_001/FROZEN_CASE.json')['registration']['patch']['polygon']
    for view in ('front','oblique'):
        box=read(folders[0]/'RESULT.json')['views'][view]['box']
        rays=[np.load(f/f'{view}_RAYS.npz') for f in folders]
        center=rays[0]['faces']==central
        for s in rays[1:]:
            center &= (s['faces']==rays[0]['faces']) & (abs(s['depths']-rays[0]['depths'])<=2e-6)
        photos=[colors(f,view,box) for f in folders]
        results[view]={'valid_center_pixels':int(center.sum()),
                       'original_half_full_center_rgb_rms_dn':[rms((im-photos[0])[center]) for im in photos[1:]]}
    return results


def wind():
    old=read(OLD/'shape/reopened_001/baseline/NATIVE.json')['verified_current_same_material_rays']
    for name in ('half','full'):
        assert read(ROOT/f'score/wind_section_001/{name}/NATIVE.json')['verified_current_same_material_rays']==old
    offsets=[]
    for side in ('target','reference'):
        z=np.array([[v['outward_depth_mm'] if v and all(v['current_visibility'].values()) else np.nan for v in row] for row in old[side]])
        col=np.linspace(0,1,z.shape[1])
        offsets.append(z[:,[0]]*(1-col)+z[:,[-1]]*col-z)
    d=offsets[0]-offsets[1]
    return {'coverage':int(np.isfinite(d).sum()),'denominator':d.size,'central_intereye_recess_mm':float(d[6,14]),
            'half_full_068_rays_and_world_positions_identical':True}


def model(slot):
    p=ROOT/'consumer/app_formal_001'/slot
    turn=read(p/'turn_1/TURN.json')
    start=turn['posted_ns']
    with (p/'app_protocol/TX.jsonl').open('rb') as stream:
        assert sum(json.loads(line).get('method')=='turn/start' for line in stream)==1
    all_images=Counter()
    for f in (p/'service_wire').glob('*/OUT.jsonl'):
        for line in f.read_bytes().splitlines():
            for block in json.loads(line).get('result',{}).get('content',[]):
                if block.get('type')=='image':
                    all_images[hashlib.sha256(base64.b64decode(block['data'],validate=True)).hexdigest()]+=1
    actions=[]
    pictures=[]
    assessment=None
    final=None
    usage=None
    with (p/'app_protocol/RX.jsonl').open('rb') as raw, (p/'app_protocol/RX_TIMES.jsonl').open('rb') as times:
        for tick in times:
            record=json.loads(tick)
            assert raw.tell()==record['offset']
            msg=json.loads(raw.readline())
            params=msg.get('params',{})
            if params.get('turnId')!=turn['turn_id']:
                continue
            timestamp=round((record['at_ns']-start)/1e9,3)
            method=msg.get('method')
            item=params.get('item',{})
            if method=='thread/tokenUsage/updated':
                usage=params['tokenUsage']['total']
            if method=='item/completed' and item.get('type')=='mcpToolCall':
                actions.append([item['id'],item['arguments'].get('op',item['tool']),item['status']])
            if method!='rawResponseItem/completed':
                continue
            if item.get('role')=='assistant' and item.get('phase')=='final_answer':
                final=''.join(b.get('text','') for b in item['content']).strip()
            if item.get('type') not in ('custom_tool_call_output','function_call_output'):
                continue
            for b in item.get('output',[]):
                if not isinstance(b,dict):
                    continue
                if b.get('type')=='input_image':
                    uri=b['image_url']
                    assert uri.startswith('data:image/png;base64,')
                    data=base64.b64decode(uri.split(',',1)[1],validate=True)
                    checksum=hashlib.sha256(data).hexdigest()
                    assert all_images[checksum]>0
                    all_images[checksum]-=1
                    with Image.open(io.BytesIO(data)) as im:
                        im.load()
                        pictures.append({'sha256':checksum,'size':im.size,'seconds':timestamp})
                elif assessment is None and b.get('type')=='input_text':
                    try:
                        fact=json.loads(b['text'])
                    except ValueError:
                        continue
                    if isinstance(fact,dict) and 'chord_comparison' in fact.get('shape',{}):
                        shape=fact['shape']
                        if shape['status']!='measured':
                            continue
                        l,c,r=[v['outward_mm'] for v in shape['samples']]
                        signed=c-(l+r)/2
                        assert signed>0 and abs(signed-shape['chord_comparison']['magnitude_mm'])<1e-9
                        assert shape['chord_comparison']['direction']=='outward'
                        assessment={'seconds':timestamp,'outward_mm':signed,'desired_depth':shape['target_depth_mm']}
    assert final==(p/'turn_1/FINAL.txt').read_text(encoding='utf8').strip() and '向外' in final and '0.252' in final
    assert assessment and len(pictures)==6 and usage
    assert len({r[0] for r in actions})==5 and sum(r[-1]=='completed' for r in actions)==4
    def native(name):
        payload=read(p/(name+'.json'))['response']['result']['result']
        return json.loads(payload.split('M6_PROOF=',1)[1])
    before=native('NATIVE_BEFORE_TRIAL')
    during=native('NATIVE_AFTER_MODEL_BEFORE_CLEANUP')
    assert before['geometry']==during['geometry'] and before==native('NATIVE_AFTER_CLEANUP')
    if slot=='s01':
        assert during==native('NATIVE_PREPARED_TRIAL') and before['shading']!=during['shading']
    else:
        assert during==before
    return {'operations':actions,'first_received_measurement':assessment,'actual_images':pictures,
            'saved_by_model':len(list((p/'delivery').glob('*.blend'))),'prepared_trial_retained_at_model_end':before!=during,
            'user_expression_mm':native('ADD_NATIVE_EXPRESSION')['world_mm'],
            'final_seconds':round((turn['final_ns']-start)/1e9,3),'tokens':usage}


if __name__=='__main__':
    result={'source':provenance(),'cold':{a:cold(a) for a in ('wind','yunhex')},
            'yunhex':yunhex(),'wind':wind(),'model':{s:model(s) for s in ('s01','s02')}}
    (HERE/'RESULTS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
