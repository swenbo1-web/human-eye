"""035 exact A/034-B0 plus a single connector validation-failure repair."""
from __future__ import annotations
import argparse,ast,difflib,hashlib,importlib.util,io,json,subprocess,tarfile,time
from pathlib import Path,PurePosixPath
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE='ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6'
OLD='42c4a6b0aa6f841ad5b3c3e44e0dcf971d1a9d53'

def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def artifact(path):
    p=Path(path).resolve(strict=True);raw=p.read_bytes()
    return dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def once(path,raw):
    p=Path(path).resolve();assert p.is_relative_to(HERE)
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():assert p.read_bytes()==raw
    else:
        with p.open('xb') as s:s.write(raw)
    return artifact(p)
def save(path,value):return once(path,json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')
def support():
    folder=HERE/'private/source';refs={}
    for name in ('build.py','B.patch'):
        raw=git('show',OLD+':verification/m6_same_frame_scoped_batch_034/'+name)
        refs[name]=once(folder/('034_'+name),raw)
    spec=importlib.util.spec_from_file_location('_035_strict_034_patch',refs['build.py']['path'])
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module,refs
def repaired(sources):
    name='human_eye_plugin/blender_mcp_host.py';raw=sources[name].decode()
    old="""            validate_batch_capture(capture, target, reference, world_boxes_m, self._readonly_host_source_sha256, check)
            return capture
"""
    new="""            try:
                validate_batch_capture(capture, target, reference, world_boxes_m, self._readonly_host_source_sha256, check)
            except (ValueError, TypeError, KeyError, UnicodeError, RecursionError) as error:
                self._fail('Invalid private source-region batch response: ' + str(error))
            return capture
"""
    assert raw.count(old)==1
    result=dict(sources);result[name]=raw.replace(old,new,1).encode();ast.parse(result[name])
    return result
def build(arm):
    assert arm in ('A','B0','B');directory=HERE/'private/runtime'/arm;repo=directory/'repo'
    marker=directory/'BUILD.json'
    if marker.exists():
        value=json.loads(marker.read_bytes())
        for ref in value['files']:assert artifact(ref['path'])=={k:ref[k] for k in ('path','bytes','sha256')}
        return value
    assert not repo.exists(),'partial attempt retained'
    if arm=='B':
        receipt=HERE/'private/controls/attempt_001_reproduce/REPRODUCED.json'
        r=json.loads(receipt.read_bytes());assert r['status']=='PASS' and r['original_B_defect_reproduced']
    helper,refs=support();names=git('ls-tree','--name-only',BASE).decode().splitlines()
    roots=['human_eye_plugin','human_eye_module1_operators',*[n for n in names if n.endswith('.py') or n in ('pyproject.toml','README.md')]]
    baseline={}
    with tarfile.open(fileobj=io.BytesIO(git('archive','--format=tar',BASE,'--',*roots)),mode='r:') as archive:
        for item in archive:
            path=PurePosixPath(item.name)
            assert not path.is_absolute() and '..' not in path.parts and not item.issym() and not item.islnk()
            if item.isfile():baseline[item.name]=archive.extractfile(item).read()
    sources=dict(baseline);patches=[]
    if arm!='A':
        sources=helper.apply_generated(sources,Path(refs['B.patch']['path']).read_bytes());patches.append(refs['B.patch'])
    if arm=='B':
        updated=repaired(sources)
        name='human_eye_plugin/blender_mcp_host.py'
        patch=''.join(difflib.unified_diff(sources[name].decode().splitlines(keepends=True),updated[name].decode().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name)).encode()
        assert helper.apply_generated(sources,patch)==updated
        patches.append(once(HERE/'repair.patch',patch));sources=updated
    repo.mkdir(parents=True,exist_ok=False);files=[]
    for name,raw in sorted(sources.items()):
        once(repo/name,raw)
        files.append(dict(artifact(repo/name),relative_path=name,baseline_blob=None if name not in baseline else blob(baseline[name]),actual_blob=blob(raw)))
    source=Path(__file__).read_bytes();snap=once(HERE/'private/build_sources'/(hashlib.sha256(source).hexdigest()+'.py'),source)
    value=dict(schema='m6-035-runtime-v1',status='built',arm=arm,baseline_commit=BASE,old_candidate_commit=OLD,
        repo=str(repo.resolve()),files=files,patches=patches,builder_snapshot=snap,
        changed_modules=[n for n in sources if sources[n]!=baseline.get(n)],
        repair_scope='only received batch-body validation failure follows original _fail/retained-clear; no pre-send admission change' if arm=='B' else None,
        opt_in='--source-region-measurement',candidate_mode='source_region_measurement_batch' if arm!='A' else None,
        Blender_started=False,Git_mutations=0,installation='isolated source-only checkout',built_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()))
    save(marker,value);return value
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--arms',nargs='+',choices=('A','B0','B'),default=['A','B0']);args=parser.parse_args()
    for arm in args.arms:
        r=build(arm);print(json.dumps(dict(arm=arm,repo=r['repo'],files=len(r['files']),build=artifact(Path(r['repo']).parent/'BUILD.json'))),flush=True)
