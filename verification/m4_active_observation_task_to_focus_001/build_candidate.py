"""Build and install one wheel from the committed task-focus candidate only."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys
import tomllib
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hashlib import sha256
import json

PRODUCT = '31b0fc03b2bba7d57ce3c506124fd52f78040e39'
BLENDER = '284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb'
SOURCE = 'f75fa11a0639060920aee74b46daf77107bb966c0b3f8ecf4cb4cee671f8770e'
BATCH = 'M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
BASELINE_CUSTODY = 'd8b0ef6c9b0b9d9d4626dc0c898b5d0df1be3ced795addc67db6f2e12f965f9a'


def sha(raw):
    return sha256(raw).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {'path': str(path), 'bytes': len(raw), 'sha256': sha(raw)}


def confirm(record):
    p = Path(record['path']).resolve(strict=True)
    need(pin(p) == record, 'bytes_outside_frozen_install')
    return p


def save(path, body):
    with Path(path).open('x',encoding='utf8',newline='\n') as out:
        json.dump(body,out,indent=2,ensure_ascii=False)
        out.write('\n')


def git(checkout, *args):
    return subprocess.check_output(['git', '-C', str(checkout), *args])


def install(root, checkout, candidate, baseline_path):
    plan = pin(root / 'preflight/ADMIN_PLAN.md')
    need(root.name == BATCH and plan['sha256']=='cfc30b2dd9f40ae347970a19e8c47c3a3e2714f4c4e1cd17219112dd53b1ac9e',
         'wrong_single_candidate_admin_plan')
    need(pin(baseline_path)['sha256'] == BASELINE_CUSTODY, 'baseline_custody_changed')
    baseline = read(baseline_path)
    need(baseline['passed'] and baseline['candidate_commit'] == PRODUCT
         and baseline['source_sha256'] == SOURCE
         and baseline['runtime_sources'] == 146, 'baseline_install_not_fixed')
    for name in ('python', 'blender', 'build', 'wheel'):
        confirm(baseline[name])
    need(sys.flags.isolated and sys.dont_write_bytecode
         and pin(sys.executable) == baseline['python']
         and baseline['blender']['sha256'] == BLENDER, 'wrong_install_interpreter')
    commit, parent = git(checkout, 'rev-list', '--parents', '-n', '1', candidate).decode().split()
    base_commit='d2c054c5'
    relative=list(map(int,git(checkout,'rev-list','--left-right','--count',base_commit+'...'+commit).decode().split()))
    need(relative==[0,32], 'candidate_must_extend_the_known_main_without_merges_or_experiment_branches')
    need(parent == PRODUCT and commit != PRODUCT and len(commit) == 40, 'candidate_not_direct_child')
    original_manifest = {row['path']: row['sha256'] for row in baseline['source_manifest']}
    changed = set(git(checkout, 'diff', '--name-only', '-z', parent, commit).decode().rstrip('\0').split('\0'))
    new_source='human_eye_plugin/task_focus.py'
    allowed={'human_eye_plugin/observation_focus.py','human_eye_plugin/live_service.py',
             'human_eye_plugin/live_spatial_mcp.py',new_source}
    need(changed==allowed and changed-original_manifest.keys()=={new_source},
         'role_candidate_contains_unregistered_source_changes')
    runtime_sources=set(original_manifest)|{new_source}
    build_tool = Path(__file__).resolve().parents[1] / 'build_candidate_release.py'
    need(build_tool.read_bytes() == git(checkout, 'show', PRODUCT + ':verification/build_candidate_release.py'),
         'wheel_builder_has_drift')
    spec = importlib.util.spec_from_file_location('fixed_wheel_builder', build_tool)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    install_root = root / 'install'
    install_root.mkdir(exist_ok=False)
    staged = install_root / 'git_source'
    staged.mkdir()
    site = install_root / 'candidate-site'
    manifest = []
    for path in sorted(runtime_sources):
        builder.safe_name(path)
        raw = git(checkout, 'show', commit + ':' + path)
        digest = sha(raw)
        if path not in changed:
            need(digest == original_manifest[path], 'unlisted_source_modified/' + path)
        dst = staged / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
        manifest.append({'path': path, 'sha256': digest})
    for relative in ('pyproject.toml', 'human_eye_plugin/plugin.json', 'human_eye_plugin/mcp_config.json'):
        raw = git(checkout, 'show', commit + ':' + relative)
        need(raw == git(checkout, 'show', PRODUCT + ':' + relative), 'unlisted_packaging_change')
        (staged / relative).write_bytes(raw)
    project = tomllib.loads((staged / 'pyproject.toml').read_text(encoding='utf8'))['project']
    artifact, wheel_bytes = builder.wheel_bytes(staged, manifest, project, '9.7.2+m4activeobservationtasktofocus001')
    wheel_check = builder.verify_wheel(wheel_bytes)
    wheel = install_root / artifact
    wheel.write_bytes(wheel_bytes)
    args = [sys.executable, '-IB', '-m', 'pip', '--isolated', '--disable-pip-version-check',
            'install', '--no-index', '--no-deps', '--no-compile', '--target', str(site), str(wheel)]
    result = subprocess.run(args, capture_output=True, check=False)
    (install_root / 'pip.stdout').write_bytes(result.stdout)
    (install_root / 'pip.stderr').write_bytes(result.stderr)
    result.check_returncode()
    with ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.endswith('.dist-info/RECORD'):
                continue
            need((site / name).read_bytes() == archive.read(name), 'installed_wheel_member_mismatch/' + name)
    sys.path.insert(0, str(site))
    from human_eye_plugin import blender_process, live_spatial_mcp
    from human_eye_plugin import runtime_identity

    ident = runtime_identity.runtime_identity()
    need(ident['source_kind'] == 'installed_distribution' and ident['source_files'] == manifest
         and all(Path(m.__file__).resolve().is_relative_to(site)
                 for m in (runtime_identity, blender_process, live_spatial_mcp)), 'candidate_runtime_mismatch')
    for dep in baseline['dependencies'].values():
        confirm(dep['module'])
    build = install_root / 'BUILD.json'
    save(build, {'candidate_commit': commit, 'parent_commit': parent, 'baseline_main': base_commit,
                 'main_lineage_left_right': relative, 'changed': sorted(changed),
                 'runtime_identity': ident, 'wheel': pin(wheel), 'wheel_builder': pin(build_tool),
                  'wheel_verification': wheel_check, 'admin_plan': plan, 'builds': 1, 'installs': 1, 'Blender_launches': 0})
    save(root / 'preflight/BASELINE_INSTALL_CUSTODY.json', baseline)
    proof = dict(baseline, candidate_commit=commit, source_sha256=ident['source_sha256'],
                 runtime_sources=len(manifest), installation={'path': str(site)},
                 wheel=pin(wheel), build=pin(build), source_manifest=manifest, candidate_installs=1)
    save(root / 'preflight/INSTALL_CUSTODY.json', proof)
    print(f'Installed {commit} with {len(manifest)} verified runtime sources ({ident["source_sha256"]})')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=lambda x: Path(x).resolve(strict=True))
    parser.add_argument('checkout', type=lambda x: Path(x).resolve(strict=True))
    parser.add_argument('candidate')
    parser.add_argument('baseline_custody', type=lambda x: Path(x).resolve(strict=True))
    options = parser.parse_args()
    install(options.root, options.checkout, options.candidate, options.baseline_custody)
