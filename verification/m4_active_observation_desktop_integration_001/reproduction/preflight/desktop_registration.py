"""Rehearse the installed desktop registration solely in this batch's projects."""

import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
import tomllib


BATCH = 'M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
ROOT = Path(__file__).resolve().parent.parent
OLD_SITE = Path('D:/hefe/.human-eye/releases/9.7.2+k049ne002mm006/site-packages')
NEW_VERSION = '9.7.2+m4activeobservationdesktopintegration001'
NEW_SITE = ROOT/'install/.human-eye/releases'/NEW_VERSION/'site-packages'
LIVE = Path('D:/hefe')
REGISTERED = LIVE/'.codex/config.toml'
LIVE_CONNECTOR = LIVE/'.human-eye/live-connector.routing-spatial.json'
REGISTRATION_PINS = {
    REGISTERED: '69d6bf131d3e894398b3c77cdd069a3efb3b77318b97d0dc1d6ecde83e6e7a1b',
    LIVE/'.codex/hooks.json': 'e342c1e22cd229e2f78c420550ba7d461f1bcc917e8c514d14e096bbe6d59b66',
    LIVE_CONNECTOR: '32da45155f4b50cade83dd3c0770ad3eb044450a572a950f98bb31736a7d6c67',
    OLD_SITE.parent/'admin/target_runtime_entry.py': 'ec9da5aca2701d1512f07d2d641682539cc4c61c6438c6e37c59b109fc303a34',
    OLD_SITE.parent/'admin/installed_release.py': 'e92baab5ef2d8ac31f6d1d9a7ce334b4d7b291b2500d2140247f77f905673984',
    OLD_SITE.parent/'admin/RUNTIME_BINDING.json': '3c4c939745ea2567593a91d21375e662d90512847dfaa04d5e18593e15f47c18',
}
PIN_FIELDS = ('base_version','implementation_revision','build_id','source_kind','protocol_version','mode')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(blob):
    return sha256(blob).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    raw = path.read_bytes()
    return {'path': str(path.resolve(strict=True)), 'bytes': len(raw), 'sha256': digest(raw)}


def write(path, obj):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(obj, stream, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def isolated(path):
    resolved = Path(path).resolve()
    require(ROOT.name == BATCH and resolved.is_relative_to(ROOT) and resolved != ROOT,
            'desktop registration is exclusive to the current run')
    return resolved


def verify_live_registration():
    report = []
    for path, expected in REGISTRATION_PINS.items():
        row = pin(path)
        require(row['sha256'] == expected, 'existing desktop registration changed: '+path.name)
        report.append(row)
    return report


def command(argv, cwd, folder, label, *, data=None, success=True, timeout=45):
    folder = isolated(folder)
    folder.mkdir(parents=True, exist_ok=True)
    started = perf_counter_ns()
    cp = subprocess.run(argv, cwd=cwd, input=data, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    elapsed = perf_counter_ns()-started
    files = {}
    for suffix, payload in [('stdout',cp.stdout),('stderr',cp.stderr)]:
        target = folder/f'{label}.{suffix}.bin'
        with target.open('xb') as f:
            f.write(payload)
        files[suffix]=pin(target)
    write(folder/f'{label}.json', {'argv':argv,'cwd':str(cwd), 'returncode':cp.returncode,
                                  'elapsed_ns':elapsed,**files})
    if success:
        require(cp.returncode == 0, label+' failed: '+cp.stderr.decode('utf8',errors='replace')[:1400])
    return cp.stdout, cp.returncode


def baseline():
    proof = verify_live_registration()
    conf = tomllib.loads(REGISTERED.read_text(encoding='utf-8-sig'))['mcp_servers']['human_eye_live']
    entry = Path(conf['args'][2]).resolve(strict=True)
    require(entry == OLD_SITE.parent/'admin/target_runtime_entry.py'
            and conf['args'][:2] == ['-I','-B']
            and conf['args'][3:] == ['serve','--config',str(LIVE_CONNECTOR.resolve(strict=True))],
            'actual registered invocation differs from frozen baseline')
    bind = read(entry.with_name('RUNTIME_BINDING.json'))
    require(bind['dependency_python'] == conf['command'] and len(bind['source_files']) == 145,
            'dependency or installed source manifest differs from frozen baseline')
    return dict(site=OLD_SITE,entry=entry,python=conf['command'],pin=bind['identity'],
                launcher_sha256=bind['launcher_sha256'],protected_inputs=proof)


def runtime(arm):
    if arm == 'A':
        return baseline()
    require(arm == 'B', 'unregistered desktop arm')
    entry = NEW_SITE.parent/'admin/target_runtime_entry.py'
    bind = read(entry.with_name('RUNTIME_BINDING.json'))
    require(bind['launcher_sha256'] == pin(entry)['sha256'], 'candidate bootstrap bytes changed')
    return dict(site=NEW_SITE,entry=entry,python=bind['dependency_python'],pin=bind['identity'],
                launcher_sha256=bind['launcher_sha256'])


def prefix(v):
    return [v['python'], '-I', '-B', str(v['entry'])]


def identity(arm, dest, label):
    v = runtime(arm)
    raw,_ = command([*prefix(v),'identity'],dest.parent,dest,label)
    result = json.loads(raw)
    require(all(result['runtime_identity'][k] == value for k,value in v['pin'].items())
            and path_same(result['launcher']['module_root'],v['site'])
            and result['launcher']['launcher_sha256'] == v['launcher_sha256']
            and result['launcher']['roles'] == {'mcp':'serve','hook':'hook','identity':'identity','admin':'admin'},
            'fixed runtime identity differs from actual launch contract')
    return result['runtime_identity']


def path_same(left,right):
    return Path(left).resolve() == Path(right).resolve()


def author_candidate_launcher():
    old = baseline()
    new = NEW_SITE.resolve(strict=True)
    where = ROOT/'install/launcher_evidence'
    where.mkdir(exist_ok=False)
    validate = """import json,sys
sys.path.insert(0,sys.argv[1])
from human_eye_plugin.runtime_identity import runtime_identity
print(json.dumps(runtime_identity(mode='live'),sort_keys=True))
"""
    raw,_ = command([old['python'],'-I','-B','-c',validate,str(new)],ROOT,where,'installed_import')
    actual = json.loads(raw)
    manifest = actual['source_files']
    require(actual['distribution_version'] == NEW_VERSION and actual['source_kind'] == 'installed_distribution'
            and len(manifest) == 147, 'candidate installation is not the expected identified 147-file wheel')
    constants={key:actual[key] for key in old['pin']}
    entry_text=old['entry'].read_text(encoding='utf8')
    changes={
        f"RELEASE_NAME = {old['pin']['distribution_version']!r}": f"RELEASE_NAME = {NEW_VERSION!r}",
        f"SOURCE_SHA256 = {old['pin']['source_sha256']!r}": f"SOURCE_SHA256 = {constants['source_sha256']!r}",
        f'IDENTITY = {old["pin"]!r}':f'IDENTITY = {constants!r}',
        'if len(manifest) != 145 or': 'if len(manifest) != 147 or',
        'fixed 145-file core': 'fixed 147-file core',
    }
    # The original dict stores the same identity keys in a literal insertion order.
    const_line,=re.findall(r'(?m)^IDENTITY = .+$',entry_text)
    require(ast.literal_eval(const_line.split(' = ',1)[1]) == old['pin'],
            'baseline launcher identity literal disagrees with its receipt')
    changes.pop(f'IDENTITY = {old["pin"]!r}')
    changes[const_line] = f'IDENTITY = {constants!r}'
    for before,after in changes.items():
        require(entry_text.count(before) == 1,'unexpected fixed launcher template')
        entry_text=entry_text.replace(before,after,1)
    entry_blob=entry_text.encode('utf8')
    entry_hash=digest(entry_blob)
    admin_text=old['entry'].with_name('installed_release.py').read_text(encoding='utf8')
    anchor = f"_TARGET_ENTRY_SHA256 = {old['launcher_sha256']!r}"
    require(admin_text.count(anchor)==1,'unexpected deployed administration anchor')
    admin_text=admin_text.replace(anchor,f'_TARGET_ENTRY_SHA256 = {entry_hash!r}',1)
    admin_blob=admin_text.encode('utf8')
    bindings={
        'schema_version':'1.0','kind':'human_eye_fixed_target_runtime','target_release':str(new.parent),
        'site_packages': str(new),'dependency_python': old['python'],'launcher_sha256':entry_hash,
        'admin_sha256':digest(admin_blob),'identity':constants,'source_files':manifest,
    }
    folder=new.parent/'admin'
    folder.mkdir(exist_ok=False)
    for name,value in [('target_runtime_entry.py',entry_blob),('installed_release.py',admin_blob)]:
        with (folder/name).open('xb') as stream:
            stream.write(value)
    write(folder/'RUNTIME_BINDING.json',bindings)
    registered=identity('B',where,'bound_identity')
    require(registered['source_sha256']==actual['source_sha256'],'fixed launcher changed installed source identity')
    write(where/'BINDING_RECEIPT.json',{'passed':True,'immutable_A_templates':old['protected_inputs'],
          'candidate_files':[pin(folder/name) for name in ('target_runtime_entry.py','installed_release.py','RUNTIME_BINDING.json')],
          'changed_launcher_literals': list(changes),'meta_count':len(manifest),'installed_source':actual['source_sha256']})


def activate(project, arm, connector, logdir, phase, *, prior=None):
    selected = runtime(arm)
    argv = [*prefix(selected),'admin','plan','--agent','codex','--project',str(project),
            '--config',str(connector),'--expected-build',selected['pin']['build_id']]
    if prior is not None:
        previous = runtime(prior)
        argv += ['--prior-launcher',str(previous['entry']),previous['launcher_sha256'],previous['pin']['build_id']]
    preview_raw,_ = command(argv,project,logdir,phase+'_PLAN')
    preview = json.loads(preview_raw)
    proof_raw,_ = command([*argv,'--apply','--plan-sha256',preview['plan_sha256']],
                          project,logdir,phase+'_APPLY')
    applied = json.loads(proof_raw)
    require(applied.get('applied') is True and applied.get('plan_sha256') == preview['plan_sha256'],
            'registered installed administration did not apply the exact reviewed plan')
    result = registration(project,arm)
    result['admin_proof'] = applied
    return result


def registration(project,arm):
    project = isolated(project)
    v = runtime(arm)
    path = project/'.codex/config.toml'
    loaded = tomllib.loads(path.read_text(encoding='utf-8-sig'))
    srv = loaded['mcp_servers']['human_eye_live']
    cfg = isolated(project/'.human-eye/live-connector.json')
    expected = [*prefix(v), 'serve','--config', str(cfg)]
    require([srv['command'],*srv['args']] == expected and path_same(srv['cwd'],project)
            and srv['enabled'] is True and set(loaded['mcp_servers']) == {'human_eye_live'},
            'the selected desktop config did not register its actual isolated fixed runtime')
    conf = read(cfg)
    require(path_same(conf['project_root'],v['site'])
            and conf['expected_identity']['build_id']==v['pin']['build_id'],
            'real launcher and isolated connector identity disagree')
    return {'argv':expected,'cwd':str(project),'config':str(cfg),'mcp_config':str(path),
            'state_file':str(isolated(cfg.parent/conf['state_file'])),
            'audit_file':str(isolated(cfg.parent/conf['audit_file'])),
            'site':str(v['site']),'identity':v['pin'],'launcher_sha256':v['launcher_sha256']}


def seed(project,arm,port,*,timeout_s=10):
    project=isolated(project)
    require(type(port) is int and 0 < port < 65536,'only a registered loopback port is supported')
    baseline_instance=runtime('A')
    private=project/'.human-eye'
    private.mkdir(parents=True,exist_ok=False)
    logs=project/'registration'
    logs.mkdir()
    old_identity=identity('A',logs,'A_IDENTITY')
    connector=private/'live-connector.json'
    actual=read(LIVE_CONNECTOR)
    config={key:actual[key] for key in ('schema_version','enabled','observe_on_prompt','quad_size',
                                         'max_sessions','readback_atol_m')}
    config.update(project_root=str(baseline_instance['site']),state_file='state.json',audit_file='audit.jsonl',
                  blender={'host':'127.0.0.1','port':port,'timeout_s':timeout_s},
                  expected_identity={key:old_identity[key] for key in PIN_FIELDS})
    write(connector,config)
    # Initial fresh lab state only. Use the installed serializer with no host
    # capture, and leave all subsequent configuration migrations to admin.
    initialize = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from human_eye_plugin.live_service import LiveSpatialService
service=LiveSpatialService(sys.argv[2], production_mode=True)
assert not service.state_path.exists()
with service._locked() as (state,runtime):
    assert service.state_path.parent==Path(sys.argv[2]).parent
    service._save(state,runtime)
print('fresh_lab_state_only_no_host_capture')
"""
    command([baseline_instance['python'],'-I','-B','-c',initialize,str(baseline_instance['site']),
             str(connector)],project,logs,'FRESH_STATE')
    start=activate(project,'A',connector,logs,'REGISTER_A')
    if arm=='A':
        return start
    identity('B',logs,'B_IDENTITY')
    return activate(project,arm,connector,logs,'SWITCH_TO_B',prior='A')


if __name__ == '__main__':
    args=argparse.ArgumentParser(description=__doc__)
    modes=args.add_subparsers(dest='op',required=True)
    modes.add_parser('bind')
    child=modes.add_parser('seed')
    child.add_argument('project',type=Path)
    child.add_argument('arm',choices=['A','B'])
    child.add_argument('port',type=int)
    run=args.parse_args()
    if run.op=='bind':
        author_candidate_launcher()
    else:
        print(json.dumps(seed(run.project,run.arm,run.port),ensure_ascii=False))

