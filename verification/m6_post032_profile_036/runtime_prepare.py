"""Read-only verification and commands for the exact installed b32g baseline."""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import time
import zipfile

RAW = Path('D:/HumanEye/runs/M6-036-POST032-PROFILE')
COMMIT = '6c93f2375d1073b33e721a168f1fcf610ac6dbdc'
RELEASE = Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g')
PYTHON = Path('D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe')
ENTRY = RELEASE/'admin/target_runtime_entry.py'
BINDING = ENTRY.with_name('RUNTIME_BINDING.json')
WHEEL = Path('D:/he_m3_bvh032_product_integration_001/build/human_eye_spatial_plugin-9.7.2+b32g-py3-none-any.whl')
WHEEL_SHA = 'ec16e12c8f1932928c3ddeee47a00c7ba88d6d7d001a291a3f98f5023e7f7e5e'
ENTRY_SHA = '9d1c899abaaf199f4bc19e231d5232853baf7d353f3ff681080a7c20c4768cf6'
BINDING_SHA = '3052b9d6fe6d91f0b44834c00383aac23a0e25f16779c9770ce9a07c7204d77b'
SOURCE_SHA = '0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
VERSION = '9.7.2+b32g'


def artifact(path):
    path = Path(path).resolve(strict=True)
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path':str(path),'bytes':path.stat().st_size,'sha256':sha}


def save(path, value):
    path = Path(path).resolve()
    assert path.is_relative_to(RAW.resolve())
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8',newline='\n') as stream:
        json.dump(value,stream,indent=2,ensure_ascii=False,allow_nan=False);stream.write('\n')
    return artifact(path)


def prefix():
    return [str(PYTHON.resolve(strict=True)),'-I','-B',str(ENTRY.resolve(strict=True))]


def command(config, *, scoped=False):
    config = Path(config).resolve(strict=True)
    assert config.is_relative_to(RAW.resolve())
    return [*prefix(),'serve','--config',str(config),*(['--source-region-measurement'] if scoped else [])]


def expected_identity():
    return {'base_version':'9.7.2','implementation_revision':'v26-surface-scan-pair-cache-20261112',
            'build_id':'sha256:'+SOURCE_SHA,'source_kind':'installed_distribution',
            'protocol_version':'2025-03-26','mode':'live'}


def verify_installation():
    references = {key:artifact(value) for key,value in {
        'wheel':WHEEL,'launcher':ENTRY,'binding':BINDING,'admin':ENTRY.with_name('installed_release.py'),
        'python':PYTHON,'venv_config':PYTHON.parents[1]/'pyvenv.cfg',
        'wheel_build':WHEEL.with_name('BUILD.json')}.items()}
    assert references['wheel']['sha256']==WHEEL_SHA
    assert references['launcher']['sha256']==ENTRY_SHA and references['binding']['sha256']==BINDING_SHA
    binding=json.loads(BINDING.read_bytes())
    identity=binding['identity']
    assert identity['source_sha256']==SOURCE_SHA and identity['distribution_version']==VERSION
    assert binding['launcher_sha256']==ENTRY_SHA and binding['admin_sha256']==references['admin']['sha256']
    assert Path(binding['site_packages']).resolve()==(RELEASE/'site-packages').resolve()
    assert Path(binding['dependency_python']).resolve()==PYTHON.resolve()
    assert len(binding['source_files'])==143
    site=RELEASE/'site-packages'
    sources=[]
    with zipfile.ZipFile(WHEEL) as archive:
        names=set(archive.namelist())
        for name in names:
            relative=PurePosixPath(name)
            assert not relative.is_absolute() and '..' not in relative.parts
        record_name=next(name for name in names if name.endswith('.dist-info/RECORD'))
        records=list(csv.reader(io.StringIO(archive.read(record_name).decode())))
        assert len(records)==len(names)
        for name,digest,size in records:
            raw=archive.read(name)
            if name==record_name:
                assert digest==size==''
            else:
                assert digest=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode()
                assert len(raw)==int(size)
        for row in binding['source_files']:
            name=row['path'];path=(site/name).resolve(strict=True)
            assert path.is_relative_to(site.resolve())
            raw=path.read_bytes()
            assert hashlib.sha256(raw).hexdigest()==row['sha256']
            assert name in names and archive.read(name)==raw
            sources.append({'relative_path':name,**artifact(path)})
        metadata_name=record_name.removesuffix('RECORD')+'METADATA'
        assert b'Name: human-eye-spatial-plugin\n' in archive.read(metadata_name)
        assert ('Version: '+VERSION+'\n').encode() in archive.read(metadata_name)
        assert (site/metadata_name).read_bytes()==archive.read(metadata_name)
        wheel_metadata=artifact(site/metadata_name)
    manifest=[{'path':row['relative_path'],'sha256':row['sha256']} for row in sources]
    calculated=hashlib.sha256(json.dumps({'base_version':identity['base_version'],
        'implementation_revision':identity['implementation_revision'],'files':manifest},
        sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    assert calculated==SOURCE_SHA
    dependencies={}
    dependency_site=PYTHON.parents[1]/'Lib/site-packages'
    for name in ('numpy','pillow'):
        paths=list(dependency_site.glob(name+'-*.dist-info/METADATA'))
        assert len(paths)==1,(name,paths)
        metadata=paths[0].read_text(encoding='utf8')
        version=next(line.removeprefix('Version: ') for line in metadata.splitlines() if line.startswith('Version: '))
        dependencies[name]={'version':version,'metadata':artifact(paths[0])}
    return {'status':'pass','baseline_commit':COMMIT,'identity':identity,'source_count':143,
        'source_sha256':calculated,'refs':references,'installed_sources':sources,'installed_metadata':wheel_metadata,
        'wheel_records_checked':len(records),'wheel_sources_equal_installation':True,'dependencies':dependencies,
        'invocation_prefix':prefix(),'expected_connector_identity':expected_identity(),
        'installed_sources_modified':False}


def prepare(output=None):
    output=Path(output or RAW/'install/baseline_identity').resolve()
    assert output.is_relative_to(RAW.resolve())
    marker=output/'RESULT.json'
    if marker.exists():
        result=json.loads(marker.read_bytes())
        for ref in [*result['installation']['refs'].values(),*result['installation']['installed_sources']]:
            now=artifact(ref['path']);assert all(now[k]==ref[k] for k in ('bytes','sha256'))
        return artifact(marker)
    output.mkdir(parents=True,exist_ok=False)
    started,cpu=time.perf_counter_ns(),time.process_time_ns()
    installation=verify_installation()
    save(output/'STATIC_INSTALLATION.json',installation)
    args=[*prefix(),'identity']
    env={key:value for key,value in os.environ.items() if not key.upper().startswith(('PYTHON','HUMAN_EYE_'))}
    launch=time.perf_counter_ns()
    with (output/'IDENTITY.stdout.json').open('xb') as stdout,(output/'IDENTITY.stderr.txt').open('xb') as stderr:
        process=subprocess.Popen(args,cwd=output,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:code=process.wait(timeout=45)
        except BaseException:
            if process.poll() is None:process.kill();process.wait(timeout=10)
            raise
    closed=time.perf_counter_ns()
    assert code==0,(output/'IDENTITY.stderr.txt').read_text(encoding='utf8')
    actual=json.loads((output/'IDENTITY.stdout.json').read_bytes())
    identity=actual['runtime_identity']
    assert identity['source_kind']=='installed_distribution' and identity['distribution_version']==VERSION
    assert identity['source_sha256']==SOURCE_SHA and len(identity['source_files'])==143
    assert Path(actual['python']).resolve()==PYTHON.resolve()
    assert Path(actual['launcher']['entry']).resolve()==ENTRY.resolve()
    assert actual['launcher']['launcher_sha256']==ENTRY_SHA
    assert actual['launcher']['binding_sha256']==BINDING_SHA
    assert all(Path(path).resolve().is_relative_to((RELEASE/'site-packages').resolve()) for path in actual['module_origins'].values())
    # Recheck immutable inputs after execution; no current identity is inferred
    # solely from a historical manifest or adjacent installation receipt.
    for ref in installation['refs'].values():assert artifact(ref['path'])==ref
    return save(marker,{'status':'pass','cycle_id':'M6-036-POST032-PROFILE','installation':installation,
        'actual_identity':artifact(output/'IDENTITY.stdout.json'),'stderr':artifact(output/'IDENTITY.stderr.txt'),
        'command':args,'pid':process.pid,'exit_code':code,'identity_process_wall_ns':closed-launch,
        'wall_ns':time.perf_counter_ns()-started,'parent_CPU_ns':time.process_time_ns()-cpu,
        'source':artifact(__file__),'Blender_started':False,'product_observations':0,'installation_modified':False})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    print(json.dumps(prepare(args.output)))
