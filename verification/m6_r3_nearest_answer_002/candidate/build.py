"""Make the one private nearest-answer serial candidate from pinned 049 bytes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
RAW = Path('D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002/candidate')
BASE = RAW.parents[1] / 'M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json'
HELPER = RAW.parents[1] / 'M6-R3-PAIR-PARALLEL-001/m3_fixed_source/human_eye_plugin/surface_batch_preproof.py'
BASE_PINS_SHA = 'd30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567'
BASE_SOURCE_SHA = '7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c'
HELPER_SHA = '74b13309e652f1aa77a50cb54da869bd46e8c13960cf7308716214668c1bfe66'
HELPER_COMMIT = '4e67b42ff5833451c846a15abd4bd8488e8df019'


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def pin(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=sha(data))


def save(path, value):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError('nearest source anchor must have one exact match: ' + old[:100])
    return text.replace(old, new)


def modify_task_query(source):
    anchor = 'def surface_nearest_result(packet, cache, checkpoint, *, diagnostics=None, _normalize=None, _identity=None):\n'
    before, fn = source.split(anchor)
    body, after = fn.split('\n\ndef task_result(', 1)
    body = replace(body,
        '    from .runtime_identity import runtime_identity\n',
        '    from .runtime_identity import runtime_identity\n'
        '    from .nearest_preproof import CurrentNearestProof\n'
        '    from time import perf_counter_ns\n')
    body = replace(body,
        "    mesh_cache = {'__sealed_query_meshes__': True}\n",
        "    mesh_cache = {'__sealed_query_meshes__': True}\n"
        "    proof = CurrentNearestProof(by_id[focal], checkpoint, fingerprint,\n"
        "                                binding['directory_sha256'], len(excluded))\n"
        "    metrics['preproof'] = proof.work\n")
    body = replace(body,
        "        checkpoint('before_surface_nearest_pair')\n        work = {}\n",
        "        checkpoint('before_surface_nearest_pair')\n"
        "        if proof.certify(by_id[oid]):\n"
        "            excluded.append({'object_id': oid, 'status': 'not_evaluated_pruned',\n"
        "                             'reason': 'strict_current_bound'})\n"
        "            checkpoint('after_surface_nearest_preproof_exclusion')\n"
        "            continue\n"
        "        work = {}\n"
        "        pair_start = perf_counter_ns()\n")
    body = replace(body,
        "        metrics['pair_calls'] += 1\n",
        "        work['pair_elapsed_ns'] = perf_counter_ns() - pair_start\n"
        "        metrics['pair_calls'] += 1\n")
    body = replace(body,
        "        checkpoint('after_surface_nearest_pair')\n    metrics['exact_rank_calls'] = 1\n"
        "    ranked = _rank_surface_results(measurements, checkpoint)\n",
        "        checkpoint('after_surface_nearest_pair')\n"
        "        proof.consider(oid, measurements[oid])\n"
        "    metrics['exact_rank_calls'] = 1\n"
        "    ranking_start = perf_counter_ns()\n"
        "    ranked = _rank_surface_results(measurements, checkpoint)\n"
        "    metrics['rank_elapsed_ns'] = perf_counter_ns() - ranking_start\n")
    result = before + anchor + body + '\n\ndef task_result(' + after
    compile(result, 'task_query.py', 'exec')
    return result


def main():
    base_pin, helper_pin = pin(BASE), pin(HELPER)
    base = json.loads(BASE.read_bytes())
    if (base_pin['sha256'] != BASE_PINS_SHA or base['source_sha256'] != BASE_SOURCE_SHA
            or base['source_count'] != 145 or helper_pin['sha256'] != HELPER_SHA):
        raise ValueError('frozen 049 base or M3/045 helper bytes changed')
    installed = Path(base['release']).resolve()
    old_binding_path = installed / 'admin/RUNTIME_BINDING.json'
    old_binding = json.loads(old_binding_path.read_bytes())
    if pin(old_binding_path) != base['binding']:
        raise ValueError('frozen 049 binding changed')
    for row in old_binding['source_files']:
        if pin(installed / 'site-packages' / row['path'])['sha256'] != row['sha256']:
            raise ValueError('frozen 049 source changed: ' + row['path'])

    release = RAW / '.human-eye/releases' / installed.name
    shutil.copytree(installed, release, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    site = release / 'site-packages'
    package = site / 'human_eye_plugin'
    task = package / 'task_query.py'
    # The stock wheel sources are LF and the old source identity remains untouched.
    task.write_text(modify_task_query(task.read_text(encoding='utf8')), encoding='utf8', newline='\n')
    for file in (HERE / 'nearest_preproof.py', HELPER):
        destination = package / file.name
        if destination.exists():
            raise ValueError('unexpected 049 module: ' + file.name)
        shutil.copyfile(file, destination)

    additions = ['human_eye_plugin/nearest_preproof.py', 'human_eye_plugin/surface_batch_preproof.py']
    manifest = []
    for name in sorted([item['path'] for item in old_binding['source_files']] + additions):
        manifest.append(dict(path=name, sha256=pin(site / name)['sha256']))
    identity = dict(old_binding['identity'])
    digest = sha(json.dumps(dict(base_version=identity['base_version'],
        implementation_revision=identity['implementation_revision'], files=manifest),
        sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('utf8'))
    identity.update(source_sha256=digest, build_id='sha256:' + digest)
    entry = release / 'admin/target_runtime_entry.py'
    launcher = entry.read_text(encoding='utf8')
    if launcher.count(BASE_SOURCE_SHA) != 3 or launcher.count('145') != 2:
        raise ValueError('unexpected stock launcher fixed manifest checks')
    entry.write_text(launcher.replace(BASE_SOURCE_SHA, digest).replace('145', str(len(manifest))),
                     encoding='utf8', newline='\n')
    binding_path = release / 'admin/RUNTIME_BINDING.json'
    binding = dict(old_binding, target_release=str(release), site_packages=str(site),
                   identity=identity, source_files=manifest, launcher_sha256=pin(entry)['sha256'])
    binding_path.write_text(json.dumps(binding, indent=2) + '\n', encoding='utf8', newline='\n')
    arm = dict(source_sha256=digest, version=base['version'], source_file_count=len(manifest),
               role='isolated verified nearest research runtime',
               site_packages=str(site),
               command_prefix=[base['dependency_python'], '-I', '-B', str(entry)], binding=pin(binding_path))
    run = subprocess.run([*arm['command_prefix'], 'identity'], capture_output=True, check=False)
    (RAW / 'IDENTITY.stdout').write_bytes(run.stdout)
    (RAW / 'IDENTITY.stderr').write_bytes(run.stderr)
    if run.returncode != 0:
        raise ValueError('candidate bootstrap identity failed; see IDENTITY.stderr')
    startup = json.loads(run.stdout)
    if (startup['runtime_identity']['source_sha256'] != digest
            or len(startup['runtime_identity']['source_files']) != len(manifest)):
        raise ValueError('candidate bootstrap did not load the candidate')
    pins = dict(schema='m6-r3-nearest-answer-release-v1', arm=arm, source_sha256=digest,
        source_count=len(manifest), version=base['version'], site=str(site), manifest=manifest,
        base_pins=base_pin, base_wheel=base['wheel'], original_source_sha256=BASE_SOURCE_SHA,
        m3_source={'commit': HELPER_COMMIT, 'input': helper_pin, 'installed': pin(package / HELPER.name)},
        builder=pin(__file__), source_adapter=pin(HERE / 'nearest_preproof.py'),
        modified_runtime_task_query={'original': pin(installed / 'site-packages/human_eye_plugin/task_query.py'),
                                     'candidate': pin(task)},
        identity_stdout=pin(RAW / 'IDENTITY.stdout'), identity_stderr=pin(RAW / 'IDENTITY.stderr'),
        candidate_is_local_clone=True,
        scope='ordinary existing 049 stdio and catalog; current nearest reducer only')
    save(RAW / 'PINS.json', pins)
    print(json.dumps(pin(RAW / 'PINS.json')))


if __name__ == '__main__':
    main()
