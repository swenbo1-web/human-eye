"""Bind the unchanged installed candidate and its public plan to this trial."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001'
ROOT=Path(__file__).resolve().parent.parent
PRIOR=ROOT.parent/'M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
PLAN='1ad8653f3563ce19bb02e91877aa50804be11fa7'
PLAN_SHA='e37aef43ab343ecf502be6591c5b3dd4b87ba71ee54c156f1b70a327f068e12b'
CANDIDATE='258dbad995f5d64b9e055c26918262be39829b8b'
VERSION='9.7.2+m4activeobservationdesktopintegration001'
WHEEL_SHA='8f06d9e3c3fbc858f5cd6b1ed1d73805aa7ada353db8c946b90beee9217b4678'
SOURCE='f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775'
ENTRY='6b0a86a0209b626e97d1664a62b626970808e1c3e24808c0859939067c8bd19b'
PREVIOUS_ARCHIVE='738c49c336cf49d18041a37bc6149d522058cb019869e3beae778e0ba1c01138'
PREVIOUS_INDEX='4b37dc7e82fec6e552e0784f36a9bd36ec124cfb630089e0a9fd34560dba526a'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    resolved=Path(path).resolve(strict=True)
    with resolved.open('rb') as raw:
        digest=file_digest(raw,'sha256').hexdigest()
    return {'path':str(resolved),'bytes':resolved.stat().st_size,'sha256':digest}


def write(path, value):
    with Path(path).open('x',encoding='utf8',newline='\n') as stream:
        json.dump(value,stream,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)
        stream.write('\n')


def selected_paths():
    report=read(PRIOR/'preflight/publication/PRODUCT_SNAPSHOT.json')
    actual=read(PRIOR/'preflight/desktop/final/registration/RESULT.json')['protected_registration']
    compare=[]
    for item in actual:
        now=pin(item['path'])
        need(now==item,'the deployed desktop changed since prior review')
        compare.append(now)
    default=Path.home()/'.codex/config.toml'
    if default.is_file():
        compare.append(pin(default))
    return compare


def startup_custody(repo):
    need(ROOT.name==BATCH,'this emitter is scoped to the frozen batch directory')
    sources=ROOT/'preflight/install_custody'
    sources.mkdir(exist_ok=False)
    plan=ROOT/'review/PLAN.md'
    actual_plan=pin(plan)
    plan_path='verification/m4_active_observation_desktop_observe_001/PLAN.md'
    by_git=subprocess.check_output(['git','-C',str(repo),'show',f'{PLAN}:{plan_path}'])
    need(actual_plan['sha256']==PLAN_SHA and by_git==plan.read_bytes(),
         'local plan and fixed Git plan differ')
    publication=read(ROOT/'review/PUBLICATION.json')
    need(publication['sha']==PLAN and publication['remote_ref_verified']
         and publication['remote_bytes_verified'] and publication['files'][plan_path]==PLAN_SHA,
         'published plan could not be bound')
    previous=PRIOR/'sealed'
    archive=pin(previous/'ORIGINAL_RUNTIME.zip')
    index=pin(previous/'RAW_INDEX.json')
    need(archive['sha256']==PREVIOUS_ARCHIVE and index['sha256']==PREVIOUS_INDEX,'prior sealed inputs differ')
    installed=read(PRIOR/'install/INSTALL_CUSTODY.json')
    wheel=pin(installed['wheel']['path'])
    need(wheel['sha256']==WHEEL_SHA and installed['commit']==CANDIDATE
         and installed['runtime_source_sha256']==SOURCE and installed['runtime_files']==147, 'old candidate wheel identity differs')
    site=PRIOR/'install/.human-eye/releases'/VERSION/'site-packages'
    launch=site.parent/'admin'
    binding=read(launch/'RUNTIME_BINDING.json')
    entry=pin(launch/'target_runtime_entry.py')
    admin=pin(launch/'installed_release.py')
    need(entry['sha256']==binding['launcher_sha256']==ENTRY and admin['sha256']==binding['admin_sha256']
         and binding['identity']['source_sha256']==SOURCE and len(binding['source_files'])==147,
         'old fixed installed launcher changed')
    python=pin(binding['dependency_python'])
    with ZipFile(wheel['path']) as whl:
        for row in binding['source_files']:
            disk=(site/row['path']).read_bytes()
            need(disk==whl.read(row['path']) and sha256(disk).hexdigest()==row['sha256'],
                 'Git wheel installed source binding drift: '+row['path'])
    argv=[python['path'],'-I','-B',entry['path'],'identity']
    identity=subprocess.run(argv,cwd=sources,capture_output=True,timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
    (sources/'IDENTITY.stdout.bin').write_bytes(identity.stdout)
    (sources/'IDENTITY.stderr.bin').write_bytes(identity.stderr)
    need(identity.returncode==0, 'actual fixed identity command failed')
    checked=json.loads(identity.stdout)
    need(checked['runtime_identity']['source_sha256']==SOURCE and checked['launcher']['source_file_count']==147
         and checked['launcher']['launcher_sha256']==ENTRY and checked['launcher']['module_root']==str(site),
         'loaded engine differs from admitted prior installed candidate')
    desk=selected_paths()
    record={'passed':True,'batch':BATCH,'git_plan':PLAN,'plan':actual_plan,
            'candidate':CANDIDATE,'runtime_source_sha256':SOURCE,'runtime_sources':147,'wheel':wheel,
            'launcher':entry,'admin':admin,'runtime_binding':pin(launch/'RUNTIME_BINDING.json'),'identity_argv':argv,
            'site_packages':str(site),'identity_returncode':identity.returncode,'identity_stdout':pin(sources/'IDENTITY.stdout.bin'),
            'identity_stderr':pin(sources/'IDENTITY.stderr.bin'),'previous_archive':archive,'previous_index':index,
            'protected_desktop_before':desk,'new_installations':0,'new_builds':0}
    write(sources/'RESULT.json',record)
    print(json.dumps({'passed':True,'source':SOURCE,'candidate':CANDIDATE,'pins':len(desk)}))


if __name__=='__main__':
    startup_custody(Path(sys.argv[1]))

