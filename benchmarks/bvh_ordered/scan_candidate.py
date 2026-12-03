"""Prepare an offline private 060 install and an independently generated Blender control."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_study import write
from field import monitored
from run_bvh_live_051 import check, installed, service_slot, sha


def read(path):
    return json.loads(path.read_bytes())


def holdout(root, plan, baseline):
    case = root/'holdout'
    case.mkdir()
    output = case/'Panels.blend'
    blender = Path(plan['blender'])
    helper = Path(plan['helper'])
    check(sha(blender) == plan['blender_sha256'] and sha(helper) == plan['helper_sha256'], 'Blender and helper')
    spec = importlib.util.spec_from_file_location('native060', helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with monitored(root, case):
        with (case/'generate.log').open('xb') as log:
            subprocess.run([str(blender),'--background','--factory-startup','--python-exit-code','1','--python',
                            str(HERE/'scan_panels.py'),'--',str(output)], check=True, stdout=log,
                           stderr=subprocess.STDOUT, timeout=90)
        scene = dict(name='Panels', asset=str(output), asset_sha256=sha(output), focal='Target', scan=True)
        host = module.NativeSession.start(blender=blender, asset=output, workspace=case/'native', condition='P',
            deadline_ns=perf_counter_ns()+120_000_000_000, max_calls=12, expected_asset_sha256=scene['asset_sha256'])
        try:
            service_slot(baseline, host, case/'base', scene, False)
        finally:
            closed = host.close()
            check(closed['process_reaped'] and closed['exit_code'] == 0 and not closed['error']
                  and closed['source_file_unchanged'] and closed['protected_files_unchanged'], 'holdout close')
    write(case/'scene.json', scene)
    write(root/'HOLDOUT_INDEX.json', {p.relative_to(case).as_posix():sha(p) for p in sorted(case.rglob('*'))
                                      if p.is_file()})


def candidate(root, version, baseline):
    sys.path.append(str(HERE.parents[1]))
    from verification.build_candidate_release import verify_wheel
    dest = root/'install'
    release = dest/'.human-eye'/'releases'/version
    site = release/'site-packages'
    admin = release/'admin'
    if site.exists() or (admin/'RUNTIME_BINDING.json').exists():
        raise FileExistsError(release)
    admin.mkdir(parents=True, exist_ok=True)
    entry, old = installed(baseline)
    python = old['dependency_python']
    build = dest/'build'
    if not (build/'BUILD.json').is_file():
        with (dest/'build.log').open('ab') as log:
            subprocess.run([python,'-I','-B',str(HERE.parents[1]/'verification/build_candidate_release.py'),
                            '--output',str(build),'--version',version], stdout=log, stderr=subprocess.STDOUT, check=True)
    data = read(build/'BUILD.json')
    wheel, = [v for v in data['artifacts'] if v['file'].endswith('.whl')]
    archive = build/wheel['file']
    check(data['distribution_version'] == version and sha(archive) == wheel['sha256'] and
          verify_wheel(archive.read_bytes()) == data['wheel'], 'wheel member paths and RECORD hashes')
    site.mkdir()
    with ZipFile(archive) as package:
        package.extractall(site)
    manifest = data['runtime_identity']['source_files']
    old_files = {v['path']:v['sha256'] for v in old['source_files']}
    check(old_files.keys() == {r['path'] for r in manifest} and len(manifest) == 147
          and [r['path'] for r in manifest if old_files[r['path']] != r['sha256']] ==
          ['human_eye_plugin/surface_proximity.py'] and all(sha(site/r['path']) == r['sha256']
          == sha(HERE.parents[1]/r['path']) for r in manifest),
          'one changed runtime source in wheel and installation')
    source = data['runtime_identity']['source_sha256']
    # Bind the existing controlled launcher template to this sibling private installation.
    launcher = entry.read_bytes().replace(old['identity']['source_sha256'].encode(), source.encode()).replace(
        old['identity']['distribution_version'].encode(), version.encode())
    (admin/entry.name).write_bytes(launcher)
    shutil.copyfile(entry.with_name('installed_release.py'), admin/'installed_release.py')
    identity = dict(old['identity'], source_sha256=source, build_id='sha256:'+source, distribution_version=version)
    binding = dict(old, target_release=str(release), site_packages=str(site), identity=identity,
                   launcher_sha256=sha(admin/entry.name), source_files=manifest)
    write(admin/'RUNTIME_BINDING.json', binding)
    raw = subprocess.check_output([python,'-I','-B',str(admin/entry.name),'identity'])
    proof = json.loads(raw)
    check(proof['runtime_identity']['source_sha256'] == source and proof['runtime_identity']['source_kind']
          == 'installed_distribution', 'controlled installed identity')
    (dest/'identity.json').write_bytes(raw)
    return dict(release=str(release), source=source, entry=sha(admin/entry.name))


def parity(root, arm_name):
    from adaptive_pool import bind, digest
    from adaptive_study import Archive
    from scan_partition import panel_fixture
    from scan_profile import continuation, load_fixture, replay
    old = read(HERE/'056_RESULTS.json')
    previous = read(HERE/'057_RESULTS.json')['plan']
    arm = read(root/'PLAN.json')['arms'][arm_name]
    identity = bind(arm['release'], arm)
    archive = Archive(previous)
    fixtures = {f'{case}/{i}': load_fixture(archive.root,archive.hashes,old,case,i)
                for case in ('G60_first','Assembly_first') for i in (5,6,7,8)}
    fixtures['Contact_control/4'] = load_fixture(archive.root,archive.hashes,old,'Contact_control',4)
    fixtures['Panels'] = panel_fixture(root, previous['installed'])
    results = {}
    for name, fixture in fixtures.items():
        signatures = replay(fixture, identity, 'parity')['pair_signatures']
        progression = continuation(fixture, identity) if len(signatures) > 18 else []
        results[name] = dict(pairs=len(signatures), results_and_checkpoints=digest(signatures),
                             budgets_and_prefixes=digest(progression))
    write(root/(arm_name+'-scan.json'), results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('step', choices=('holdout','install','parity'))
    parser.add_argument('--arm', choices=('base','candidate'), default='candidate')
    parser.add_argument('--version', default='9.7.2+bvh060')
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    old = read(HERE/'056_RESULTS.json')['plan']
    base = old['arms']['candidate']
    baseline = Path(base['release'])
    if args.step == 'holdout':
        holdout(root, old, baseline)
        return
    if args.step == 'parity':
        parity(root, args.arm)
        return
    arm = candidate(root, args.version, baseline)
    scenes = dict(old['scenes'], Panels=dict(read(root/'holdout/scene.json'), cold_scan=True))
    cases = [dict(name=name+'_first', scene=name, mode='fresh', rounds=8) for name in ('G60','Panels','Assembly')]
    cases += [dict(name='Contact_control', scene='ContactGrid', mode='fresh', rounds=8),
              dict(name='G60_edit', scene='G60', mode='scan_edit', rounds=8),
              dict(name='Panels_cold', scene='Panels', mode='cold', rounds=8)]
    plan = dict(stage='060 serial geometry', arms=dict(base=base, candidate=arm), scenes=scenes, cases=cases,
                primary='Panels independent complete first scan, >=5% paired median and >=6 of 8 faster',
                controls='059 short/first+repeat max(2ms,5%); cold receipt and close max(10ms,2%)',
                **{k:old[k] for k in ('blender','blender_sha256','helper','helper_sha256')})
    write(root/'PLAN.json', plan)


if __name__ == '__main__':
    main()
