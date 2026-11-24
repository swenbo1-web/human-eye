"""Build036 P once from the exact b32g wheel; no Blender or geometry requests."""
from __future__ import annotations
import argparse,ast,base64,csv,difflib,hashlib,io,json,os,subprocess,sys,time,traceback,zipfile
from pathlib import Path,PurePosixPath
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
RAW=Path('D:/HumanEye/runs/M6-036-POST032-PROFILE/diagnostic')
BASE=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g')
PYTHON=Path('D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe')
WHEEL=Path('D:/he_m3_bvh032_product_integration_001/build/human_eye_spatial_plugin-9.7.2+b32g-py3-none-any.whl')
PIN='6c93f2375d1073b33e721a168f1fcf610ac6dbdc';VERSION='9.7.2+b36p'
BASE_SHA='0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
def sha(b):return hashlib.sha256(b).hexdigest()
def artifact(p):
    p=Path(p).resolve(strict=True);b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=sha(b))
def put(p,b):
    p=Path(p);assert p.resolve().is_relative_to(RAW.resolve());p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb')as f:f.write(b)
    return artifact(p)
def save(p,v):return put(p,json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')
def git(path):return subprocess.check_output(['git','show',PIN+':'+path],cwd=ROOT)
def change(text,old,new):
    assert text.count(old)==1,old[:100];return text.replace(old,new,1)
HELPER=r'''

# 036 diagnostic-only aggregate boundary clocks. No algorithm/work changes.
import time as _diagnostic_036_clock
from functools import wraps as _diagnostic_036_wraps
from .telemetry import current_trace as _diagnostic_036_trace

def _diagnostic_036_data(trace):
    return trace._data.setdefault('diagnostic_036', {
        'schema': 'm6-036-boundary-phase-diagnostic-v1',
        'timing_scope': 'same-product-clock inclusive boundary intervals; sums/counts per phase, nested phases must not be added',
        'phase_totals': {}, 'pairs': []})

def _diagnostic_036_start():
    trace = _diagnostic_036_trace()
    return None if trace is None else (trace, _diagnostic_036_clock.perf_counter_ns())

def _diagnostic_036_finish(token, name):
    if token is None:
        return
    trace, started = token
    elapsed = _diagnostic_036_clock.perf_counter_ns() - started
    data = _diagnostic_036_data(trace)
    scopes = [data]
    if '_active_pair' in data:
        scopes.append(data['_active_pair'])
    for scope in scopes:
        row = scope['phase_totals'].setdefault(name, {'count': 0, 'ns': 0})
        row['count'] += 1
        row['ns'] += elapsed

def _diagnostic_036_function(name, function):
    @_diagnostic_036_wraps(function)
    def measured(*args, **kwargs):
        token = _diagnostic_036_start()
        if token is None:
            return function(*args, **kwargs)
        try:
            result = function(*args, **kwargs)
        finally:
            _diagnostic_036_finish(token, name)
        if name == 'integer_frame_total':
            data = _diagnostic_036_data(token[0])
            pair = data.get('_active_pair')
            if pair is not None:
                origin, factor, prepared = result
                pair['frame_origin_exact'] = [str(value) for value in origin]
                pair['frame_factor_exponent'] = factor.bit_length() - 1
                pair['prepared_triangles'] = [len(side) for side in prepared]
        return result
    return measured

def _diagnostic_036_surface(function):
    @_diagnostic_036_wraps(function)
    def measured(left, right, *args, **kwargs):
        trace = _diagnostic_036_trace()
        if trace is None:
            return function(left, right, *args, **kwargs)
        data = _diagnostic_036_data(trace)
        previous = data.get('_active_pair')
        pair = {'index': len(data['pairs']), 'left_id': left.object_id, 'right_id': right.object_id,
                'input_vertex_counts': [len(left.vertices), len(right.vertices)],
                'input_face_counts': [len(left.faces), len(right.faces)], 'phase_totals': {}}
        data['pairs'].append(pair)
        data['_active_pair'] = pair
        token = _diagnostic_036_start()
        try:
            return function(left, right, *args, **kwargs)
        finally:
            _diagnostic_036_finish(token, 'surface_total')
            if previous is None:
                data.pop('_active_pair', None)
            else:
                data['_active_pair'] = previous
    return measured

for _diagnostic_036_name, _diagnostic_036_function_name in (
    ('admit_total', '_admit'), ('integer_frame_total', '_integer_frame'),
    ('distance_roots_total', '_distance_roots'), ('nearest_total', '_nearest'),
    ('traversal_tree', '_nearest_tree'), ('traversal_linear', '_nearest_linear'),
    ('rounded_distance', '_rounded_distance'), ('witness_reconstruction', '_witness'),
    ('point_publication', '_publish_points'), ('canonical_source_proof', '_witness_triangle_provenance')):
    globals()[_diagnostic_036_function_name] = _diagnostic_036_function(
        _diagnostic_036_name, globals()[_diagnostic_036_function_name])
measure_surface_proximity = _diagnostic_036_surface(measure_surface_proximity)
'''
def instrument(raw):
    s=raw.decode()
    s=change(s,'    for mesh in meshes:\n        faces, used, incidence',
        '    for _diagnostic_side, mesh in enumerate(meshes):\n        _diagnostic_token = _diagnostic_036_start()\n        faces, used, incidence')
    s=change(s,'        records.append((mesh, faces, sorted(used)))\n',
        "        records.append((mesh, faces, sorted(used)))\n        _diagnostic_036_finish(_diagnostic_token, 'admit_side_' + str(_diagnostic_side))\n")
    s=change(s,'    for mesh, faces, indices in records:\n        coordinates',
        '    for _diagnostic_side, (mesh, faces, indices) in enumerate(records):\n        _diagnostic_token = _diagnostic_036_start()\n        coordinates')
    s=change(s,'        relative.append((faces, coordinates))\n',
        "        relative.append((faces, coordinates))\n        _diagnostic_036_finish(_diagnostic_token, 'frame_coordinates_side_' + str(_diagnostic_side))\n")
    s=change(s,'    for faces, coordinates in relative:\n        integers',
        '    for _diagnostic_side, (faces, coordinates) in enumerate(relative):\n        _diagnostic_token = _diagnostic_036_start()\n        integers')
    s=change(s,'        if retained is not None:\n            retained.append(integers)\n',
        "        if retained is not None:\n            retained.append(integers)\n        _diagnostic_036_finish(_diagnostic_token, 'frame_triangles_side_' + str(_diagnostic_side))\n")
    s=change(s,'    for triangles in prepared:\n        budget.tick(\'tree_build_units\', len(triangles))',
        "    for _diagnostic_side, triangles in enumerate(prepared):\n        _diagnostic_token = _diagnostic_036_start()\n        budget.tick('tree_build_units', len(triangles))")
    s=change(s,'        if retained_bounds is not None:\n            retained_bounds.append(bounds)\n',
        "        if retained_bounds is not None:\n            retained_bounds.append(bounds)\n        _diagnostic_036_finish(_diagnostic_token, 'root_build_side_' + str(_diagnostic_side))\n")
    s+=HELPER;ast.parse(s);return s.encode()
def assignments(raw,values):
    s=raw.decode();tree=ast.parse(s);lines=s.splitlines(keepends=True)
    edits=[]
    for node in tree.body:
        if isinstance(node,ast.Assign)and len(node.targets)==1 and isinstance(node.targets[0],ast.Name)and node.targets[0].id in values:
            name=node.targets[0].id;edits.append((node.lineno-1,node.end_lineno,name+' = '+repr(values.pop(name))+'\n'))
    assert not values,values
    for a,b,t in reversed(edits):lines[a:b]=[t]
    result=''.join(lines).encode();ast.parse(result);return result
def run(label,args,stdin=None):
    env={k:v for k,v in os.environ.items()if not k.upper().startswith(('PYTHON','HUMAN_EYE_'))}
    started=time.perf_counter_ns();p=subprocess.run(list(map(str,args)),input=stdin,capture_output=True,cwd=RAW,env=env,timeout=60)
    out=put(RAW/'metadata'/f'{label}.stdout',p.stdout);err=put(RAW/'metadata'/f'{label}.stderr',p.stderr)
    save(RAW/'metadata'/f'{label}.PROCESS.json',dict(args=list(map(str,args)),returncode=p.returncode,wall_ns=time.perf_counter_ns()-started,stdout=out,stderr=err,
        scope='build or metadata/control only; no observations'))
    assert p.returncode==0,p.stderr.decode(errors='replace');return p.stdout
def build():
    RAW.mkdir(parents=True,exist_ok=False)
    original=artifact(WHEEL);assert original['sha256']=='ec16e12c8f1932928c3ddeee47a00c7ba88d6d7d001a291a3f98f5023e7f7e5e'
    binding=json.loads((BASE/'admin/RUNTIME_BINDING.json').read_bytes());assert binding['identity']['source_sha256']==BASE_SHA and len(binding['source_files'])==143
    source=RAW/'source';raw_sources={}
    with zipfile.ZipFile(WHEEL)as z:
        for row in binding['source_files']:
            name=row['path'];raw=z.read(name);assert sha(raw)==row['sha256'] and raw==(BASE/'site-packages'/name).read_bytes();raw_sources[name]=raw
        for name in ('human_eye_plugin/plugin.json','human_eye_plugin/mcp_config.json'):raw_sources[name]=z.read(name)
    name='human_eye_plugin/surface_proximity.py';baseline=raw_sources[name];raw_sources[name]=instrument(baseline)
    for name,raw in raw_sources.items():put(source/name,raw)
    for name in ('pyproject.toml','README.md','verification/build_candidate_release.py'):put(source/name,git(name))
    diff=''.join(difflib.unified_diff(baseline.decode().splitlines(keepends=True),raw_sources['human_eye_plugin/surface_proximity.py'].decode().splitlines(keepends=True),fromfile='baseline/human_eye_plugin/surface_proximity.py',tofile='diagnostic/human_eye_plugin/surface_proximity.py'))
    patch=put(RAW/'DIAGNOSTIC.patch',diff.encode())
    run('build',[PYTHON,'-I','-B','-X','utf8',source/'verification/build_candidate_release.py','--output',RAW/'build','--version',VERSION])
    built=json.loads((RAW/'build/BUILD.json').read_bytes());new_identity=built['runtime_identity'];new_sha=new_identity['source_sha256'];assert new_sha!=BASE_SHA and len(new_identity['source_files'])==143
    release=RAW/'.human-eye/releases'/VERSION;site=release/'site-packages';site.mkdir(parents=True)
    newwheel=next((RAW/'build').glob('*.whl'))
    with zipfile.ZipFile(newwheel)as z:
        record=next(n for n in z.namelist()if n.endswith('.dist-info/RECORD'))
        for name,digest,size in csv.reader(io.StringIO(z.read(record).decode())):
            rel=PurePosixPath(name);assert not rel.is_absolute()and '..'not in rel.parts
            raw=z.read(name)
            if name!=record:assert digest=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode()and int(size)==len(raw)
            put(site/name,raw)
    identity={**binding['identity'],'source_sha256':new_sha,'build_id':'sha256:'+new_sha,'distribution_version':VERSION}
    entry=release/'admin/target_runtime_entry.py'
    launcher=assignments((BASE/'admin/target_runtime_entry.py').read_bytes(),dict(RELEASE_NAME=VERSION,SOURCE_SHA256=new_sha,IDENTITY=identity))
    entry_ref=put(entry,launcher)
    admin=assignments((BASE/'admin/installed_release.py').read_bytes(),dict(_TARGET_ENTRY_SHA256=entry_ref['sha256']))
    admin_ref=put(entry.with_name('installed_release.py'),admin)
    new_binding={**binding,'target_release':str(release.resolve()),'site_packages':str(site.resolve()),'identity':identity,
        'launcher_sha256':entry_ref['sha256'],'admin_sha256':admin_ref['sha256'],'source_files':new_identity['source_files']}
    binding_ref=save(entry.with_name('RUNTIME_BINDING.json'),new_binding)
    actual=run('identity',[PYTHON,'-I','-B','-X','utf8',entry,'identity']);parsed=json.loads(actual)
    assert parsed['runtime_identity']['source_sha256']==new_sha and parsed['runtime_identity']['source_kind']=='installed_distribution'
    assert parsed['runtime_identity']['distribution_version']==VERSION and len(parsed['runtime_identity']['source_files'])==143
    assert parsed['launcher']['binding_sha256']==binding_ref['sha256']
    expected={k:parsed['runtime_identity'][k]for k in ('base_version','implementation_revision','build_id','source_kind','protocol_version')};expected['mode']='live'
    config=dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(site.resolve()),state_file=str(RAW/'metadata/STATE.json'),
        audit_file=str(RAW/'metadata/AUDIT.jsonl'),request_budget_s=30.,expected_identity=expected,blender=dict(host='127.0.0.1',port=1,timeout_s=.15))
    config_ref=save(RAW/'metadata/CONFIG.json',config)
    messages=[dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='036-P-metadata',version='1'))),
        dict(jsonrpc='2.0',id=2,method='tools/list'),dict(jsonrpc='2.0',id=3,method='ping')]
    tx=b''.join(json.dumps(x).encode()+b'\n'for x in messages);put(RAW/'metadata/stdio.stdin.jsonl',tx)
    rx=run('stdio',[PYTHON,'-I','-B','-X','utf8',entry,'serve','--config',config_ref['path']],stdin=tx)
    replies=[json.loads(l)for l in rx.splitlines()];assert [x['id']for x in replies]==[1,2,3]and all('result'in x and 'error'not in x for x in replies)
    for row in new_identity['source_files']:assert sha((site/row['path']).read_bytes())==row['sha256']
    assert (BASE/'admin/RUNTIME_BINDING.json').read_bytes()==json.dumps(binding,ensure_ascii=False,indent=2).encode()+b'\n' or json.loads((BASE/'admin/RUNTIME_BINDING.json').read_bytes())==binding
    gate=dict(minimum_removable_ns=150_000_000,maximum_absolute_perturbation_ns=50_000_000,maximum_relative_perturbation=.05,
        rule='absolute difference must satisfy both limits per matched observation; original facts/route/cache/work counters equal before timing attribution',source=artifact(HERE/'TASK.md'))
    receipt=dict(schema='m6-036-diagnostic-install-v1',status='pass',role='diagnostic',version=VERSION,source_sha256=new_sha,source_count=143,
        identity=parsed['runtime_identity'],expected_identity=expected,command_prefix=[str(PYTHON.resolve()),'-I','-B',str(entry.resolve())],
        site_packages=str(site.resolve()),launcher=entry_ref,binding=binding_ref,admin=admin_ref,wheel=artifact(newwheel),build=artifact(RAW/'build/BUILD.json'),
        original_wheel=original,patch=patch,source_script=artifact(__file__),configuration_template=config_ref,baseline_installation_changed=False,
        changed_runtime_modules=['human_eye_plugin/surface_proximity.py'],metadata_only=True,product_observations=0,Blender_started=False,
        audit_field="request_trace.trace.diagnostic_036",perturbation_gate=gate,
        phase_scope='aggregate inclusive ns/count; side0=focal Target for D48; coordinate/triangle/root side phases are sequential; wrapper phases contain side phases')
    return save(RAW/'DIAGNOSTIC_INSTALL.json',receipt)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--build',action='store_true');a=p.parse_args()
    if not a.build:print(json.dumps(dict(mode='plan',output=str(RAW),no_build=True)))
    else:
        try:print(json.dumps(build()))
        except BaseException as exc:
            if RAW.exists()and not (RAW/'FAILURE.json').exists():save(RAW/'FAILURE.json',dict(type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc()))
            raise
