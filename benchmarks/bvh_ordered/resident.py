"""Keep individually bound stdio clients alive across repeated reads or a same-frame edit."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import statistics
import subprocess
import time

from run_bvh_live_051 import check, equivalent, installed, save


@contextmanager
def client(release, native, folder, *, observe_gc=False, validate_answer=None, region_measurement=False,
           timing_observer=None):
    folder.mkdir()
    entry, binding = installed(release)
    identity = binding['identity']
    config = folder / 'connector.json'
    save(config, dict(schema_version='1.0', enabled=True, observe_on_prompt=False,
                      project_root=binding['site_packages'], request_budget_s=30.,
                      state_file=str(folder / 'state.json'), audit_file=str(folder / 'audit.jsonl'),
                      expected_identity=dict(build_id=identity['build_id'], mode='live', source_kind='installed_distribution'),
                      blender=dict(host=native.host, port=native.port, timeout_s=30.)))
    with (folder / 'stderr.txt').open('wb') as err, (folder / 'wire.jsonl').open('wb') as log:
        cmd = [binding['dependency_python'], '-I', '-B']
        if observe_gc:
            cmd.extend([str(Path(__file__).with_name('gc_observer.py')), str(folder/'gc.json')])
        if timing_observer is not None:
            cmd.extend([str(timing_observer), str(folder/'timed_functions.json')])
        cmd.extend([str(entry), 'serve', '--config', str(config)])
        if region_measurement:
            cmd.append('--source-region-measurement')
        proc = subprocess.Popen(cmd,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        seq = 0
        with ThreadPoolExecutor(max_workers=1) as reader:
            def call(method, params):
                nonlocal seq
                seq += 1
                line = json.dumps(dict(jsonrpc='2.0', id=seq, method=method, params=params),
                                  separators=(',', ':')).encode() + b'\n'
                start = time.perf_counter_ns()
                proc.stdin.write(line)
                proc.stdin.flush()
                reply = reader.submit(proc.stdout.readline).result(timeout=65)
                elapsed = time.perf_counter_ns() - start
                log.write(line + reply)
                log.flush()
                value = json.loads(reply)
                check(value.get('id') == seq and 'result' in value, 'stdio response')
                return value['result'], elapsed

            def observe(query):
                args = dict(session_id='bvh-ordered', include_image=False, response_detail='full',
                            query=query)
                result, ns = call('tools/call', dict(name='human_eye_scene_observe', arguments=args))
                check(not result.get('isError') and [item['type'] for item in result['content']] == ['text'], 'no-image response')
                answer = json.loads(result['content'][0]['text'])
                if validate_answer is None:
                    check(answer['binding']['runtime_source_sha256'] == identity['source_sha256']
                          and answer['result_kind'] == query['mode'] and answer['status'] == 'complete'
                          and answer['execution_authority'] is False, 'observation binding')
                else:
                    validate_answer(query, answer, identity)
                return answer, ns

            try:
                init, _ = call('initialize', dict(protocolVersion='2025-03-26', capabilities={},
                                                  clientInfo=dict(name='bvh-ordered', version='1')))
                meta = init['_meta']['human_eye']
                check(all(meta.get(k) == v for k, v in identity.items()) and meta['source_file_count'] == len(binding['source_files'])
                      and meta['production_mode'], 'installed identity')
                notice = b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
                proc.stdin.write(notice)
                proc.stdin.flush()
                log.write(notice)
                catalog, _ = call('tools/list', {})
                check(any(t['name'] == 'human_eye_scene_observe' for t in catalog['tools']), 'catalog')
                yield observe
                call('ping', {})
            finally:
                proc.stdin.close()
                try:
                    code = proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                finally:
                    proc.stdout.close()
                save(folder / 'close.json', dict(returncode=code, pid=proc.pid))
                check(code == 0, 'stdio close')


def display_bits(native_path):
    flags = []
    for path in sorted(native_path.glob('call_*/stdout.txt'), key=lambda p: int(p.parent.name[5:])):
        line = path.read_bytes().strip()
        if line.startswith(b'HUMAN_EYE_BLENDER_MCP:'):
            packet = json.loads(line.split(b':', 1)[1])['result']['capture']
            row = next(r for r in packet['capture']['display_snapshot']['objects'] if r['host_id'] == packet['focal_id'])
            flags.append(row['hide_render'])
    return flags


def gc_window(native, slot, scene, order, arms):
    """Separate diagnostic series. Observe collections in each service through its normal launcher."""
    queries = {'nearest':dict(mode='surface_nearest',objects=[dict(name=scene['focal'])]),
               'scan':dict(mode='surface_scan',threshold_m=.005)}
    labels = ('nearest_first','nearest_repeat','scan_first','scan_repeat','scan_later')
    times, all_answers, gc_spans = {}, {}, {}
    for arm in order:
        folder = slot/arm
        answers, durations, intervals = {}, {}, {}
        with client(arms[arm]['release'],native,folder,observe_gc=True) as observe:
            for label in labels:
                start = time.perf_counter_ns()
                answers[label],durations[label] = observe(queries[label.split('_')[0]])
                intervals[label] = (start,time.perf_counter_ns())
        events = json.loads((folder/'gc.json').read_bytes())
        gc_spans[arm] = {}
        for label,(start,end) in intervals.items():
            overlap=[(gen,max(0,min(end,hi)-max(start,lo))) for gen,lo,hi in events if lo<end and hi>start]
            gc_spans[arm][label] = {str(i):sum(ns for gen,ns in overlap if gen==i) for i in range(3)}
        save(folder/'answers.json',answers)
        save(folder/'request_intervals.json',intervals)
        times[arm], all_answers[arm] = durations, answers
    for label in labels:
        a,b = all_answers['base'][label],all_answers['candidate'][label]
        equivalent(a,b,nearest=label.startswith('nearest'),host_sources=[arms['base']['host'],arms['candidate']['host']])
        check(a['coverage']==b['coverage'],'exact coverage')
    return dict(times_ns=times,gc_ns=gc_spans,coverage={k:v['coverage'] for k,v in all_answers['base'].items()})


def run_window(native, slot, scene, case, order, arms, wave):
    mode = case['mode']
    editing = mode in ('edit','scan_edit')
    nearest = mode not in ('scan_edit','scan_steady')
    steady = mode in ('steady','scan_steady')
    query = (dict(mode='surface_nearest', objects=[dict(name=scene['focal'])]) if nearest
             else dict(mode='surface_scan', threshold_m=.005))
    clients, times, groups = {}, {k: {} for k in order}, {}
    cycles = case.get('cycles', 8)
    with ExitStack() as stack:
        for k in order:
            clients[k] = stack.enter_context(client(arms[k]['release'], native, slot / k))

        def group(label, sequence):
            answers = {}
            for k in sequence:
                answers[k], times[k][label] = clients[k](query)
            for k in order:
                equivalent(answers['base'], answers[k], nearest=nearest, host_sources=[arms['base']['host'], arms[k]['host']])
                check(answers['base']['coverage'] == answers[k]['coverage'], 'exact coverage')
            groups[label] = answers

        group('before', order)
        if steady:
            design = case['arms']
            # Williams order balances position and first-order carryover in four-arm windows.
            pattern = [0, 1, 3, 2] if len(design) == 4 else list(range(len(design)))
            sequence_log = []
            for i in range(cycles):
                sequence = [design[(offset + i + wave) % len(design)] for offset in pattern]
                sequence_log.append(sequence)
                group('read_' + str(i + 1), sequence)
                for k in order:
                    check(dict(groups['before'][k], trace_id=None) == dict(groups['read_' + str(i+1)][k], trace_id=None),
                          'steady answer')
            for k in order:
                times[k]['steady'] = statistics.median(times[k]['read_' + str(i+1)] for i in range(cycles))
        else:
            if editing:
                native.qa_advance()
            else:
                native.advance(1)
            group('after_first', list(reversed(order)))
            group('after_repeat', order)
            for k in order:
                first = groups['after_first'][k]
                check(dict(first, trace_id=None) == dict(groups['after_repeat'][k], trace_id=None), 'repeat answer after change')
                if editing:
                    check(first['binding']['scene_revision'] != groups['before'][k]['binding']['scene_revision'], 'edit revision')
            sequence_log = [order, list(reversed(order)), order]
    audit = {}
    for k in order:
        save(slot / k / 'answers.json', {label: values[k] for label, values in groups.items()})
        events = [json.loads(line) for line in (slot / k / 'audit.jsonl').read_bytes().splitlines()]
        work = [event['task_work'] for event in events if event['event'] == 'observe']
        hits = [row['result_cache_hit'] for row in work]
        check(len(hits) == len(groups) and not hits[0] and hits[-1], 'first and repeat cache')
        if editing:
            check(not hits[1], 'invalidated after edit')
        if steady:
            check(all(hits[1:]) and all(row['kernel_calls'] == 0 for row in work[1:]), 'steady cache')
        audit[k] = dict(cache_hits=hits, kernel_calls=[w['kernel_calls'] for w in work])
    flags = display_bits(native.workspace) if mode == 'display' else []
    if mode == 'display':
        check(flags == [False] * len(order) + [True] * (2 * len(order)), 'display change in native replies')
    return dict(times_ns=times, sequences=sequence_log, audits=audit, display_hide_render=flags,
                coverage={key: vals['base']['coverage'] for key, vals in groups.items()})
