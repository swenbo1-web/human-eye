"""Run arrival-driven document reads against private installed stdio services and Blender."""
import argparse
from contextlib import ExitStack, nullcontext
import importlib.util
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_pool import check, digest
from adaptive_study import write
from bvh_ordered.field import monitored
from bvh_ordered.resident import client
from document_queue import DocumentQueue, Endpoint
from queue_load import Capacity, private_affinity, private_load, process_mask
from run_bvh_live_051 import installed, sha


def read(path):
    return json.loads(path.read_bytes())


def make_holdout(output):
    import bpy
    if output.exists():
        raise FileExistsError(output)
    meshes = sorted((o for o in bpy.context.scene.objects if o.type == 'MESH'), key=lambda o: o.name)
    keep = {o.name for o in meshes[::2]}
    if 'Obj_014' not in keep:
        keep.remove(sorted(keep)[-1])
        keep.add('Obj_014')
    if len(keep) != 12:
        raise ValueError('expected the 24-piece assembly')
    for obj in meshes:
        if obj.name not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)


def prepare(root):
    root.mkdir(parents=True, exist_ok=True)
    if (root/'PLAN.json').exists():
        return
    p56 = read(HERE/'056_RESULTS.json')
    p57 = read(HERE/'057_RESULTS.json')
    check(sha(HERE/'057_RESULTS.json') == 'e69d9503257decdfa16a6953d01e70a9b26697ca5e547fa931107a5c311d9e78',
          'published 057 evidence')
    old = p56['plan']
    corpus = old['scenes']
    blender = Path(old['blender'])
    assembly = Path(corpus['Assembly']['asset'])
    check(sha(blender) == old['blender_sha256'] and sha(assembly) == corpus['Assembly']['asset_sha256'],
          'hold-out input')
    output = root/'HalfAssembly.blend'
    if not output.exists():
        prep = root/'fixture'
        prep.mkdir(exist_ok=True)
        with monitored(root, prep), (prep/'build.log').open('wb') as log:
            subprocess.run([str(blender), '--factory-startup', '--disable-autoexec', '--background', str(assembly),
                            '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', '--make-fixture',
                            str(output)], check=True, stdout=log, stderr=subprocess.STDOUT, timeout=45)
    check(sha(assembly) == corpus['Assembly']['asset_sha256'], 'protected source assembly')
    docs = {'A': dict(corpus['G508'], kind='surface_nearest'), 'B': dict(
        asset=str(output), asset_sha256=sha(output), name='HalfAssembly', focal='Obj_014', kind='surface_scan'),
            'C': dict(corpus['D48'], kind='surface_nearest')}
    prior = {}
    for kind, key in [('surface_nearest', 'nearest'), ('surface_scan', 'scan')]:
        prior[kind] = {phase: median(p56['cases'][name]['statistics']['candidate'][key+'_'+phase]['arm_ms']
                                     for name in ('G60_first', 'Assembly_first')) for phase in ('first', 'repeat')}
    arrivals = [[0,'A',0],[12,'B',0],[24,'C',1],[29,'C',1],[40,'A',0],[52,'B',0]]
    hot = [[0,'B',0],[3,'A',0],[6,'C',1],[9,'B',1],[12,'A',0],[15,'C',1]]
    short = [[0,'C',1],[4,'A',0],[7,'B',0],[11,'C',1],[16,'B',0]]
    edited = [[0,'B',0],[8,'C',1],[15,'A',0],[22,'B',1],[30,'C',0]]
    silent = [[0,'C',0],[6,'B',1],[10,'A',0],[14,'C',1],[22,'B',0]]
    limited = [[0,'B',0],[6,'C',1],[12,'B',0],[18,'C',1]]
    cases = {
        'ordinary': dict(documents=['A','B','C'], phases=[
            dict(name='new', events=arrivals), dict(name='hot_burst', events=hot),
            dict(name='interactive_first', events=short),
            dict(name='notified_edit', edit='B', notify=True, events=edited),
            dict(name='silent_edit', edit='C', notify=False, events=silent),
            dict(name='solo', events=[[0,'C',1]])]),
        'restricted': dict(documents=['B','C'], phases=[
            dict(name='loaded_new', load=True, events=limited), dict(name='loaded_hot', load=True, events=limited),
            dict(name='clean_hot', events=limited)])}
    model = dict(prior_ms=prior, overlap=p57['overlap_model'], aging_ms=250, busy_fraction=0.85,
                 memory_bytes=p57['overlap_model']['first']['memory_allowance_bytes'])
    plan = dict(baseline='5262f89636d5c58a04b326e7f4c5d6707a2ccc8c', release=p57['plan']['release'],
                installed=p57['plan']['installed'], hardware=p57['plan']['hardware'], documents=docs,
                pins={key: old[key] for key in ('blender','blender_sha256','helper','helper_sha256')},
                source_assembly=corpus['Assembly'], model=model, cases=cases, rounds=8,
                arms=['fifo','shadow','two','adaptive'], request_budget_s=30,
                prediction='Only completed reads from the same bound client/query, and generic historical G60/Assembly '
                           '056 priors per query kind. No scene name, future arrival, field audit, target revision, '
                           'or true cache state at dispatch. First reads go out immediately.',
                measurements='Actual timed arrivals after private services and Blender are ready. Same native host '
                             'and geometry across all arms in a window. Report full batch, arrival-to-publication, '
                             'queue wait and per-request stdio RPC. Rotation by phase and wave. Solo pairs a direct '
                             'read on the same client. Intentional private edit happens exactly once per edited doc.',
                gate='For new-document adoption seek >=10% paired batch saving and >=6/8 faster vs FIFO. '
                     'For each interactive phase, median paired difference in slowest interactive response vs FIFO '
                     'must be <= max(5ms,10% of its FIFO median). Report all windows, forced two and one-priority '
                     'ablation, worst regression, and cached vs compute under actual two-CPU load. '
                     'No change to existing product defaults in this study.')
    write(root/'PLAN.json', plan)


def query_for(document):
    if document['kind'] == 'surface_scan':
        return dict(mode='surface_scan', threshold_m=0.005)
    return dict(mode='surface_nearest', objects=[dict(name=document['focal'])])


def prepare_followup(root):
    target = root/'FOLLOWUP.json'
    if target.exists():
        return
    original = read(root/'PLAN.json')
    # The follow-up is fixed after the first eight saturated hot queues were observed.
    accepted = [root/'restricted'/str(i+1)/'accepted.json' for i in range(original['rounds'])]
    check(all(path.is_file() for path in accepted), 'complete original pressure study')
    corpus = read(HERE/'056_RESULTS.json')['plan']['scenes']
    plan = dict(original)
    plan['parent_plan_sha256'] = digest(original)
    plan['trigger_windows'] = [read(path)['sha256'] for path in accepted]
    plan['arms'] = ['fifo','two','adaptive','confirmed']
    plan['model'] = dict(original['model'], min_repeats=2, max_age_s=30)
    plan['documents'] = {
        'G':dict(corpus['G60'], kind='surface_scan'), 'T':dict(corpus['ContactGrid'], kind='surface_scan'),
        'D':dict(corpus['D48'], kind='surface_nearest'), 'S':dict(corpus['Assembly'], kind='surface_scan')}
    plan['cases'] = {}
    for name, x, y in [('confirm_scans','G','T'), ('confirm_mixed','D','S')]:
        warm = [[0,x,0],[5,y,1],[8,x,0],[11,y,1],[14,x,0],[18,y,1]]
        foreground = [[0,y,1],[5,x,0],[10,x,0],[14,y,1],[20,x,0],[25,y,1]]
        edit = [[0,x,0],[7,y,1],[12,x,0],[16,y,1],[20,x,0],[25,y,1]]
        plan['cases'][name] = dict(limited=True, documents=[x,y], phases=[
            dict(name='prime', events=warm), dict(name='loaded_hot', load=True, events=warm),
            dict(name='loaded_foreground', load=True, events=foreground),
            dict(name='loaded_silent_edit', edit=x, notify=False, load=True, events=edit),
            dict(name='loaded_notified_edit', edit=y, notify=True, load=True, events=foreground)])
    plan['gate'] = ('For each new mix require >=10% paired saving and >=6/8 faster in loaded_hot vs first '
                    'adaptive policy. For each loaded phase, require median paired slowest interactive regression '
                    '<=max(5ms,10% of first adaptive median). Report misses, individual worst windows and all '
                    'four arms regardless of outcome. CPU threshold, affinity and original cost formula are frozen. '
                    'A saturated read may overlap one peer only if both have >=2 consecutive unchanged repeats '
                    'of that query in that bound client during the last 30s. Notify clears evidence. A silent edit '
                    'must get a fresh real receipt and clear evidence on revision change. No avoided host reads.')
    write(target, plan)


def prepare_replication(root):
    target = root/'REPLICATION.json'
    if target.exists():
        return
    original = read(root/'PLAN.json')
    followup = read(root/'FOLLOWUP.json')
    plan = dict(followup, documents=original['documents'])
    plan['followup_sha256'] = digest(followup)
    events = original['cases']['restricted']['phases'][0]['events']
    plan['cases'] = {'replication':dict(limited=True, documents=['B','C'], phases=[
        dict(name=name, load=True, events=events) for name in ('loaded_new','original_hot','mature_hot')])}
    plan['gate'] = ('Repeat the exact original four-arrival stream on previously unseen services, then repeat it '
                    'a second time after two further genuine receipts per document. Identical model, arms, '
                    'CPU load, geometry, arrival times and eight-window gates as in the follow-up. '
                    'Report original_hot and mature_hot separately, including failures.')
    write(target, plan)


def prepare_foreground(root):
    target = root/'FOREGROUND.json'
    if target.exists():
        return
    parent = read(root/'PLAN.json')
    trigger = read(root/'ordinary'/'2'/'accepted.json')['sha256']
    plan = dict(parent, parent_plan_sha256=digest(parent), trigger_window=trigger,
                arms=['fifo','two','adaptive','foreground'])
    arrivals = [[0,'A',0],[15,'C',1],[45,'C',1],[90,'A',0]]
    plan['cases'] = {'foreground_wait':dict(limited=True, documents=['A','C'], phases=[
        dict(name='overdue_first', load=True, events=arrivals),
        dict(name='short_control', load=True, events=arrivals),
        dict(name='overdue_edit', edit='A', notify=False, load=True,
             events=[[0,'A',0],[20,'C',1],[32,'C',1],[70,'A',0]]),
        dict(name='foreground_leads', load=True, events=[[0,'C',1],[5,'A',0],[20,'C',1],[30,'A',0]])])}
    plan['gate'] = ('After the original three-document outlier and both failed cache-only holdouts, test a '
                    'separate priority exception. Keep the conservative candidate as comparator. When saturated, '
                    'require one running background owner, one independent interactive head waiting >=250ms, '
                    'background overrun >=max(250ms, pending estimate), >=250ms since last such grant on that '
                    'background read, memory/CPU capacity and remaining deadline. Never add a background peer. '
                    'For both overdue phases seek >=25% paired reduction in slowest interactive arrival-to-receipt '
                    'and >=6/8 wins vs adaptive, with median batch regression <=max(100ms,10% of adaptive median). '
                    'Measure background request latency and forced two; count every exception and both short controls.')
    write(target, plan)


def prepare_default(root):
    target = root/'DEFAULT.json'
    if target.exists():
        return
    source = read(root/'FOREGROUND.json')
    original = read(root/'PLAN.json')
    receipts = [read(root/'foreground_wait'/str(i+1)/'accepted.json')['sha256'] for i in range(source['rounds'])]
    plan = dict(original, parent_plan_sha256=digest(source), foreground_windows=receipts,
                arms=['fifo','two','adaptive','default'], cases={'default_normal':original['cases']['ordinary']})
    plan['gate'] = ('Independent ordinary-window confirmation through the private queue constructor default. '
                    'Require new batch >=10% paired saving and >=6/8 faster vs FIFO, and median paired slowest '
                    'interactive cost <=max(5ms, 10% of FIFO median) for each multi-read phase. Require new-batch '
                    'and new slowest-interactive median paired costs vs the earlier adaptive candidate each '
                    '<=max(5ms, 10% of its median). Report the same old, forced and FIFO arms plus all tail losses.')
    write(target, plan)


def normalized(answer):
    return dict(answer, trace_id=None)


def phase_order(arms, index):
    return [arms[(index+i) % 4] for i in (0, 1, 3, 2)]


def issue(queue, events, queries, reference, meter, budget):
    start = time.perf_counter_ns()
    jobs = []
    for offset, name, priority in events:
        due = start + int(offset * 1e6)
        remaining = (due - time.perf_counter_ns()) / 1e9
        if remaining > 0:
            time.sleep(remaining)
        cap, free, busy = meter.current()
        req = queue.submit(name, queries[name], interactive=bool(priority),
                           deadline_ns=time.perf_counter_ns() + int(budget * 1e9))
        jobs.append((req, due, busy, cap))
    receipts = [req.future.result(timeout=budget + 2) for req, *_ in jobs]
    end = time.perf_counter_ns()
    rows = []
    for (req, due, busy, cap), (answer, rpc_ns) in zip(jobs, receipts, strict=True):
        check(normalized(answer) == reference[req.endpoint], 'complete public receipt')
        rows.append(dict(seq=req.sequence, doc=req.endpoint, interactive=req.interactive,
                         due_ns=due-start, submitted_ns=req.submitted_ns-start, start_ns=req.start_ns-start,
                         end_ns=req.end_ns-start, published_ns=req.published_ns-start, rpc_ns=rpc_ns,
                         forecast_ms=req.prior_ms, forecast_phase=req.phase, forecast_source=req.source,
                         confirmed=req.confirmed,
                         decisions={key:dict(item, at_ns=item['at_ns']-start) for key,item in req.decisions.items()},
                         busy=busy, slots=cap, answer_sha256=digest(normalized(answer))))
    return dict(origin_ns=start, ns=max(r['published_ns'] for r in rows), joined_ns=end-start, jobs=rows)


def run_window(root, plan, name, index, helper, release):
    case = plan['cases'][name]
    group = root/name/str(index+1)
    group.mkdir(parents=True, exist_ok=True)
    accepted = group/'accepted.json'
    if accepted.exists():
        ref = read(accepted)
        check(sha(group/ref['slot']/'window.json') == ref['sha256'], 'resume window')
        return
    attempt = 0
    while True:
        attempt += 1
        slot = group/f'attempt_{attempt:02d}'
        if slot.exists():
            continue
        slot.mkdir()
        phases = {}
        refs = {}
        masks = {}
        docs = {key:plan['documents'][key] for key in case['documents']}
        queries = {key:query_for(doc) for key,doc in docs.items()}
        limited = case.get('limited', name=='restricted')
        with monitored(root, slot) as occupancy, private_affinity(limited) as mask, ExitStack() as stack:
            meter = stack.enter_context(Capacity(mask, plan['hardware']['physical_cores']))
            check(meter.current()[2] is not None, 'live CPU sample: '+str(meter.error))
            hosts = {}
            reference = {}
            reference_clients = {}
            def close_host(host):
                receipt = host.close()
                check(receipt['process_reaped'] and receipt['exit_code']==0 and receipt['protected_files_unchanged']
                      and receipt['source_file_unchanged'] and receipt['error'] is None, 'close native document')
            for key, doc in docs.items():
                options = {}
                if any(p.get('edit')==key for p in case['phases']):
                    patch = slot/f'edit_{key}.json'
                    write(patch, dict(target_name=doc['focal'], vertices=[dict(index=0, co=[0.03125,0.0625,0.125])]))
                    options['qa_vertex_patch'] = patch
                host = helper.NativeSession.start(blender=Path(plan['pins']['blender']), asset=Path(doc['asset']),
                    workspace=slot/f'doc_{key}', condition='P', expected_asset_sha256=doc['asset_sha256'],
                    max_calls=120, deadline_ns=time.perf_counter_ns()+540_000_000_000, **options)
                stack.callback(close_host, host)
                hosts[key] = host
                masks['doc_'+key] = process_mask(host.config['pid'])
                reference_clients[key] = stack.enter_context(client(release, host, slot/f'ref_{key}'))
                reply, _ = reference_clients[key](queries[key])
                reference[key] = normalized(reply)
            check(len({host.port for host in hosts.values()})==len(hosts), 'independent Blender owners')
            queues, clients = {}, {}
            for arm in phase_order(plan['arms'], index):
                endpoints = {}
                clients[arm] = {}
                for key, host in hosts.items():
                    folder = slot/f'{arm}_{key}'
                    observe = stack.enter_context(client(release, host, folder))
                    clients[arm][key] = observe
                    endpoints[key] = Endpoint(Path(host.config['asset_copy']), host.host, host.port,
                                              folder/'state.json', observe)
                options = {} if arm=='default' else {'mode':arm}
                queues[arm] = stack.enter_context(DocumentQueue(endpoints, plan['model'], meter.current, **options))
            for j, phase in enumerate(case['phases']):
                ph = phase['name']
                if 'edit' in phase:
                    key = phase['edit']
                    previous = reference[key]['binding']['scene_revision']
                    hosts[key].qa_advance()
                    reference[key] = normalized(reference_clients[key](queries[key])[0])
                    check(reference[key]['binding']['scene_revision'] != previous, 'true scene edit')
                    if phase['notify']:
                        for queue in queues.values():
                            queue.invalidate(key)
                refs[ph] = {k:digest(v) for k,v in reference.items()}
                mode_order = phase_order(plan['arms'], index+j)
                phases[ph] = dict(order=mode_order, cells={})
                if limited and not phase.get('load'):
                    time.sleep(0.4)
                with (private_load(mask) if phase.get('load') else nullcontext([])) as load_pids:
                    phases[ph]['load_pids'] = load_pids
                    for position, arm in enumerate(mode_order):
                        direct_first = (index+position) % 2 == 0
                        def direct():
                            started = time.perf_counter_ns()
                            answer, _ = clients[arm]['C'](queries['C'])
                            elapsed = time.perf_counter_ns()-started
                            check(normalized(answer) == reference['C'], 'direct solo receipt')
                            return elapsed
                        if ph=='solo' and direct_first:
                            direct_ns = direct()
                        cell = issue(queues[arm], phase['events'], queries, reference, meter, plan['request_budget_s'])
                        cell['queue_mode'] = queues[arm].mode
                        if ph=='solo':
                            cell['direct_ns'] = direct_ns if direct_first else direct()
                            cell['direct_first'] = direct_first
                        phases[ph]['cells'][arm] = cell
            for arm in plan['arms']:
                for key in docs:
                    audit = [json.loads(line) for line in (slot/f'{arm}_{key}'/'audit.jsonl').read_bytes().splitlines()]
                    pid = next(e['pid'] for e in audit if e['event']=='observe')
                    masks[arm+'_'+key] = process_mask(pid)
            check(all(value==mask for value in masks.values()), 'all private host and service affinity masks')
        window = dict(case=name, wave=index+1, plan_sha256=digest(plan), phases=phases, references=refs,
                      mask=mask, process_masks=masks)
        write(slot/'window.json', window)
        if not any(row['external'] for row in occupancy):
            write(accepted, dict(slot=slot.name, sha256=sha(slot/'window.json')))
            print(name, index+1, flush=True)
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('action', choices=['prepare','ordinary','restricted','prepare-followup','confirm_scans','confirm_mixed',
                                           'prepare-replication','replication','prepare-foreground','foreground_wait',
                                           'prepare-default','default_normal'])
    args = parser.parse_args()
    root = args.root.resolve()
    if args.action == 'prepare':
        prepare(root)
        return
    if args.action == 'prepare-followup':
        prepare_followup(root)
        return
    if args.action == 'prepare-replication':
        prepare_replication(root)
        return
    if args.action == 'prepare-foreground':
        prepare_foreground(root)
        return
    if args.action == 'prepare-default':
        prepare_default(root)
        return
    filename = 'FOLLOWUP.json' if args.action.startswith('confirm_') else 'PLAN.json'
    if args.action=='foreground_wait':
        filename = 'FOREGROUND.json'
    if args.action=='default_normal':
        filename = 'DEFAULT.json'
    plan = read(root/('REPLICATION.json' if args.action=='replication' else filename))
    release = Path(plan['release'])
    entry, binding = installed(release)
    pin = plan['installed']
    check(sha(entry)==pin['entry'] and binding['identity']['source_sha256']==pin['source']
          and len(binding['source_files'])==147 and all(sha(Path(binding['site_packages'])/f['path'])==f['sha256']
                                                       for f in binding['source_files']), 'installed source bytes')
    pins = plan['pins']
    check(all(sha(Path(pins[key]))==pins[key+'_sha256'] for key in ('helper','blender')), 'native runtime')
    spec = importlib.util.spec_from_file_location('private_058_native', pins['helper'])
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    for i in range(plan['rounds']):
        run_window(root, plan, args.action, i, helper, release)


if __name__ == '__main__':
    if '--make-fixture' in sys.argv:
        make_holdout(Path(sys.argv[-1]))
    else:
        main()
