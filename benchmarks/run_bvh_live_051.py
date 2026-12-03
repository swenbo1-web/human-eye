"""Paired private installed MCP sessions against an owned Blender asset copy.

Supply the two installed release directories, an archived NativeSession
helper, a Blender executable, and a JSON scene list with name, asset,
asset_sha256, focal and scan fields. Save each run to a new directory.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import subprocess
import time


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n', encoding='utf8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed(release):
    admin = release / 'admin'
    binding = json.loads((admin / 'RUNTIME_BINDING.json').read_bytes())
    entry = admin / 'target_runtime_entry.py'
    check(str(release.resolve()) == binding['target_release'] and sha(entry) == binding['launcher_sha256'],
          'installed entry')
    return entry, binding


def service_slot(release, native, folder, scene, one_shot):
    folder.mkdir()
    entry, binding = installed(release)
    expected = binding['identity']
    config = folder / 'connector.json'
    save(config, dict(schema_version='1.0', enabled=True, observe_on_prompt=False,
                      project_root=binding['site_packages'], request_budget_s=30.0,
                      state_file=str(folder/'state.json'), audit_file=str(folder/'audit.jsonl'),
                      expected_identity=dict(build_id=expected['build_id'], mode='live', source_kind='installed_distribution'),
                      blender=dict(host=native.host, port=native.port, timeout_s=30.0)))
    times = {}
    with (folder/'stderr.txt').open('wb') as err, (folder/'wire.jsonl').open('wb') as log:
        cmd = [binding['dependency_python'], '-I', '-B', str(entry), 'serve', '--config', str(config)]
        launch = time.perf_counter_ns()
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        with ThreadPoolExecutor(max_workers=1) as reader:
            seq = 0
            receipt = None
            def call(method, params):
                nonlocal seq, receipt
                seq += 1
                request = json.dumps(dict(jsonrpc='2.0', id=seq, method=method, params=params),
                                     separators=(',', ':')).encode() + b'\n'
                start = time.perf_counter_ns()
                proc.stdin.write(request)
                proc.stdin.flush()
                reply = reader.submit(proc.stdout.readline).result(timeout=65)
                receipt = time.perf_counter_ns()
                ns = receipt - start
                log.write(request + reply)
                log.flush()
                result = json.loads(reply)
                check(result.get('id') == seq and 'result' in result, 'RPC failure: ' + repr(result)[:300])
                return result['result'], ns
            try:
                response, times['initialize'] = call('initialize', dict(protocolVersion='2025-03-26',
                    capabilities={}, clientInfo=dict(name='bvh-051', version='1')))
                meta = response['_meta']['human_eye']
                check(all(meta.get(k) == v for k, v in expected.items()) and meta['production_mode']
                      and meta['source_file_count'] == len(binding['source_files']), 'identity mismatch')
                notice = b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
                proc.stdin.write(notice)
                proc.stdin.flush()
                log.write(notice)
                tools, _ = call('tools/list', {})
                check('human_eye_scene_observe' in {r['name'] for r in tools['tools']}, 'missing observation')
                queries = [('nearest', dict(mode='surface_nearest', objects=[dict(name=scene['focal'])]))]
                if scene['scan']:
                    scan = ('scan', dict(mode='surface_scan', threshold_m=.005))
                    if not one_shot:
                        queries.append(scan)
                    elif scene.get('cold_scan', False):
                        queries = [scan]
                answers = {}
                for task, query in queries:
                    for temperature in (('first',) if one_shot else ('first', 'repeat')):
                        label = task + '_' + temperature
                        result, times[label] = call('tools/call', dict(name='human_eye_scene_observe',
                            arguments=dict(session_id='bvh051', include_image=False, response_detail='full', query=query)))
                        if one_shot:
                            times['launch_to_receipt'] = receipt - launch
                        check(not result.get('isError') and all(x['type'] == 'text' for x in result['content']),
                              'tool failed: ' + repr(result)[:400])
                        value = json.loads(result['content'][0]['text'])
                        check(value['result_kind'] == query['mode'] and value['status'] == 'complete'
                              and value['execution_authority'] is False
                              and value['binding']['runtime_source_sha256'] == expected['source_sha256'], label)
                        answers[label] = value
                if not one_shot:
                    call('ping', {})
            finally:
                stop = time.perf_counter_ns()
                proc.stdin.close()
                try:
                    rc = proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                finally:
                    proc.stdout.close()
                closed_at = time.perf_counter_ns()
                times['close'] = closed_at - stop
                if one_shot:
                    times['launch_to_close'] = closed_at - launch
                save(folder/'lifecycle.json', dict(returncode=proc.returncode, pid=proc.pid, times_ns=times))
                check(rc == 0, 'MCP exit failed')
    save(folder/'answers.json', answers)
    return times, answers


def equivalent(a, b, *, nearest, host_sources=None):
    check(a.keys() == b.keys() and 'trace_id' in a and 'trace_id' in b, 'response schema')
    bindings = [dict(answer['binding'], runtime_source_sha256=None) for answer in (a, b)]
    if host_sources is not None:
        check([binding.pop('host_source_sha256') for binding in bindings] == host_sources, 'installed host sources')
    check(bindings[0] == bindings[1], 'capture/source binding difference')
    excluded = {'trace_id', 'binding'}
    if nearest:
        excluded.add('coverage')
        x, y = a['coverage'], b['coverage']
        removed = x['distance_valid'] - y['distance_valid']
        check(removed >= 0 and y == dict(x, strictly_excluded=x['strictly_excluded'] + removed,
                                        distance_valid=x['distance_valid'] - removed), 'nearest accounting')
    for field in a.keys() - excluded:
        check(a[field] == b[field], 'changed public response field: ' + field)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'candidate', 'native-helper', 'blender', 'scenes', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--rounds', type=int, default=6)
    parser.add_argument('--base-sha256', default='589f9fdc068fcf1607caba4dbf4acc7e9122be4ee44852548fc2a03b38828288')
    parser.add_argument('--candidate-sha256')
    parser.add_argument('--one-shot', action='store_true',
                        help='Time a fresh MCP process from launch through one nearest receipt and EOF.')
    args = parser.parse_args()
    scenes = json.loads(args.scenes.read_bytes())
    args.output.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location('bvh051_owned_native', args.native_helper)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    arms = {'base': args.base, 'candidate': args.candidate}
    host_sources = [next(r['sha256'] for r in installed(v)[1]['source_files']
                         if r['path'] == 'human_eye_plugin/blender_host.py') for v in arms.values()]
    result = dict(blender_sha256=sha(args.blender), helper_sha256=sha(args.native_helper),
                  sources={k: installed(v)[1]['identity'] for k, v in arms.items()},
                  host_source_sha256=dict(zip(arms, host_sources)), scenes={})
    check(result['sources']['base']['source_sha256'] == args.base_sha256, 'baseline identity')
    if args.candidate_sha256:
        check(result['sources']['candidate']['source_sha256'] == args.candidate_sha256, 'candidate identity')
    for scene in scenes:
        rows = []
        asset = Path(scene['asset'])
        check(sha(asset) == scene['asset_sha256'], 'asset pin')
        report = result['scenes'][scene['name']] = dict(asset_sha256=scene['asset_sha256'], rounds=rows)
        for i in range(args.rounds):
            path = args.output / scene['name'] / str(i+1)
            native = helper.NativeSession.start(blender=args.blender, asset=asset, workspace=path/'native',
                deadline_ns=time.perf_counter_ns()+240_000_000_000, condition='P', max_calls=16,
                expected_asset_sha256=scene['asset_sha256'])
            times, answers = {}, {}
            order = ['base', 'candidate'] if i % 2 == 0 else ['candidate', 'base']
            try:
                for arm in order:
                    times[arm], answers[arm] = service_slot(arms[arm], native, path/arm, scene, args.one_shot)
                for label, a in answers['base'].items():
                    equivalent(a, answers['candidate'][label], nearest=label.startswith('nearest'), host_sources=host_sources)
                for arm in order:
                    for label, repeat in answers[arm].items():
                        if label.endswith('_repeat'):
                            first = answers[arm][label.removesuffix('_repeat') + '_first']
                            check(dict(first, trace_id=None) == dict(repeat, trace_id=None), 'repeat response')
            finally:
                closed = native.close()
                check(closed['process_reaped'] and closed['exit_code'] == 0 and closed['source_file_unchanged']
                      and closed['response'] is not None and closed['error'] is None, 'Blender close')
            report['coverage'] = {k: {s: v['coverage'] for s, v in answers[k].items()} for k in arms}
            rows.append(dict(order=order, ns=times))
            save(args.output/'live.json', result)
            print(scene['name'], i+1, *(round(times[k]['nearest_first']/1e6, 2) for k in arms), flush=True)
        report['timing'] = {}
        for stage in rows[0]['ns']['base']:
            pairs = [(r['ns']['base'][stage], r['ns']['candidate'][stage]) for r in rows]
            report['timing'][stage] = dict(base_ms=statistics.median(a for a,b in pairs)/1e6,
                candidate_ms=statistics.median(b for a,b in pairs)/1e6,
                paired_reduction_pct=statistics.median(100*(1-b/a) for a,b in pairs),
                faster=sum(b<a for a,b in pairs), rounds=len(pairs))
        save(args.output/'live.json', result)


if __name__ == '__main__':
    main()
