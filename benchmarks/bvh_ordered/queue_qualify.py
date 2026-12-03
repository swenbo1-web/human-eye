"""Independently verify each 058 queue forecast, field receipt, owner and timing comparison."""
import argparse
from collections import Counter, deque
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from adaptive_pool import check, digest
from adaptive_report import native_answers, read, sha
from queue_field import phase_order, query_for


def wire(folder, plan, doc):
    answers = native_answers(folder, plan['installed']['source'])
    messages = [json.loads(line) for line in (folder/'wire.jsonl').read_bytes().splitlines()]
    queries = [m['params']['arguments']['query'] for m in messages if m.get('method')=='tools/call']
    check(queries == [query_for(doc)] * len(answers), 'actual query and cardinality')
    audit = [e for line in (folder/'audit.jsonl').read_bytes().splitlines()
             if (e := json.loads(line))['event']=='observe']
    check(len({e['pid'] for e in audit})==1 and len(audit)==len(answers), 'one live process per client')
    return answers, audit


def verify_window(root, plan, name, n):
    case = plan['cases'][name]
    group = root/name/str(n+1)
    accept = read(group/'accepted.json')
    slot = group/accept['slot']
    check(sha(slot/'window.json')==accept['sha256'], 'window digest')
    win = read(slot/'window.json')
    check(win['plan_sha256']==digest(plan) and win['wave']==n+1 and win['case']==name, 'frozen window plan')
    occupancy = read(slot/'occupancy.json')
    check(occupancy['samples'] and not occupancy['errors'] and not any(s['external'] for s in occupancy['samples']),
          'independent live timing slot')
    check(win['process_masks'] and all(value==win['mask'] for value in win['process_masks'].values()), 'CPU allocation')
    limited = case.get('limited', name=='restricted')
    check((win['mask'].bit_count()==2) == limited, 'pressure fixture scope')
    peers, ports = set(), set()
    ref_counts = 0
    references = {p['name']: {} for p in case['phases']}
    for key in case['documents']:
        doc = plan['documents'][key]
        host = read(slot/f'doc_{key}'/'SESSION.json')
        closed = read(next((slot/f'doc_{key}').glob('CLOSE_*.json')))
        check(host['asset_sha256']==doc['asset_sha256'] and host['helper_sha256']==plan['pins']['helper_sha256']
              and host['blender_sha256']==plan['pins']['blender_sha256'] and closed['process_reaped']
              and closed['exit_code']==0 and closed['source_file_unchanged'] and closed['protected_files_unchanged']
              and closed['error'] is None, 'protected native document and clean exit')
        ports.add(host['port'])
        checks, events = wire(slot/f'ref_{key}', plan, doc)
        peers.add(events[0]['pid'])
        ref_counts += len(checks)
        index = 0
        for phase in case['phases']:
            if phase.get('edit')==key:
                index += 1
                check(checks[index]['binding']['scene_revision']!=checks[index-1]['binding']['scene_revision'],
                      'reference sees real edit')
            references[phase['name']][key] = checks[index]
        check(len(checks)==index+1, 'reference calls')
    check(len(ports)==len(case['documents']), 'separate native owners')
    queued = 0
    direct = 0
    for arm in plan['arms']:
        cursor, packets, audits, histories, last = {}, {}, {}, {}, {}
        previously_seen = {}
        streak, last_ns = {}, {}
        for key in case['documents']:
            folder = slot/f'{arm}_{key}'
            doc = plan['documents'][key]
            packets[key], audits[key] = wire(folder, plan, doc)
            conf = read(folder/'connector.json')
            session = read(slot/f'doc_{key}'/'SESSION.json')
            check(conf['blender']['port']==session['port'] and Path(conf['state_file']).resolve()==(folder/'state.json').resolve(),
                  'independent state and bound host')
            peers.add(audits[key][0]['pid'])
            histories[key] = {'first':deque(maxlen=5), 'repeat':deque(maxlen=5)}
            cursor[key] = 0
            last[key] = None
            previously_seen[key] = None
            streak[key] = 0
            last_ns[key] = 0
        previous_seq = 0
        for j, phase in enumerate(case['phases']):
            ph = phase['name']
            group = win['phases'][ph]
            check(group['order']==phase_order(plan['arms'], n+j) and
                  bool(group['load_pids'])==bool(phase.get('load')), 'balanced positions and load')
            if group['load_pids']:
                check(len(set(group['load_pids']))==2, 'two isolated load processes')
            cell = group['cells'][arm]
            if arm=='default':
                check(cell['queue_mode']=='foreground', 'normal private constructor default')
            if phase.get('notify'):
                last[phase['edit']] = None
                streak[phase['edit']] = 0
            # Same bound document has only one query in this suite. Replay its
            # estimates using only receipts completed before the next dispatch.
            finishes = dict.fromkeys(case['documents'], 0)
            intervals = []
            for job, event in zip(cell['jobs'], phase['events'], strict=True):
                due, key, priority = event
                check(job['doc']==key and job['due_ns']==due*1_000_000 and job['interactive']==bool(priority)
                      and job['seq']==previous_seq+1, 'actual submitted stream')
                previous_seq = job['seq']
                check(0<=job['due_ns']<=job['submitted_ns']<=job['start_ns']<=job['end_ns']<=job['published_ns']
                      and job['end_ns']-job['start_ns']>=job['rpc_ns']>0
                      and job['published_ns']-job['submitted_ns']<plan['request_budget_s']*1e9,
                      'arrival through publication and original deadline')
                check(finishes[key]<=job['start_ns'], 'document FIFO and exclusive ownership')
                finishes[key] = job['end_ns']
                intervals.extend([(job['start_ns'], 1), (job['end_ns'], -1)])
                if ph=='solo' and cell['direct_first']:
                    check(packets[key][cursor[key]]==references[ph][key] and
                          audits[key][cursor[key]]['task_work']['result_cache_hit'], 'paired direct hot receipt')
                    direct += 1
                    cursor[key] += 1
                answer = packets[key][cursor[key]]
                work = audits[key][cursor[key]]['task_work']
                cursor[key] += 1
                check(answer==references[ph][key] and digest(answer)==job['answer_sha256']==win['references'][ph][key],
                      'every public receipt field in its original document')
                rev = answer['binding']['scene_revision']
                predicted_phase = 'repeat' if last[key] is not None else 'first'
                past = histories[key][predicted_phase]
                predicted_ms = median(past) if past else plan['model']['prior_ms'][plan['documents'][key]['kind']][predicted_phase]
                check(job['forecast_phase']==predicted_phase and job['forecast_source']==('document' if past else 'query_kind')
                      and job['forecast_ms']==predicted_ms, 'online forecast independently reconstructed')
                if arm=='confirmed':
                    age_ns = cell['origin_ns']+job['start_ns']-last_ns[key]
                    eligible = (predicted_phase=='repeat' and streak[key]>=plan['model']['min_repeats']
                                and age_ns<=plan['model']['max_age_s']*1e9)
                    check(job['confirmed']==eligible, 'fresh, consecutive past receipts in the same client')
                observed_phase = 'repeat' if last[key]==rev else 'first'
                histories[key][observed_phase].append((job['end_ns']-job['start_ns'])/1e6)
                streak[key] = streak[key]+1 if observed_phase=='repeat' else 0
                last_ns[key] = cell.get('origin_ns',0)+job['end_ns']
                last[key] = rev
                expect_hit = previously_seen[key]==rev
                check(work['result_cache_hit']==expect_hit and (work['kernel_calls']==0)==expect_hit,
                      'actual cold, repeated and edited geometry calls')
                previously_seen[key] = rev
                job.update(kernel_calls=work['kernel_calls'], result_hit=work['result_cache_hit'])
                queued += 1
                if ph=='solo' and not cell['direct_first']:
                    check(packets[key][cursor[key]]==answer and audits[key][cursor[key]]['task_work']['result_cache_hit'],
                          'paired direct hot receipt')
                    direct += 1
                    cursor[key] += 1
            running = peak = overlaps = 0
            for _, change in sorted(intervals):
                if change==1 and running:
                    overlaps += 1
                running += change
                peak = max(peak, running)
            check(running==0 and peak<=(1 if arm in ('fifo','shadow') else 2), 'global dispatch width')
            check(cell['ns']==max(x['published_ns'] for x in cell['jobs']) and cell['joined_ns']>=cell['ns'],
                  'batch through last publication')
            cell['overlaps'] = overlaps
            paired_reads = set()
            for job in cell['jobs']:
                detail = job['decisions'].get('confirmed_hot_overlap')
                if detail:
                    other = [p for p in cell['jobs'] if p['start_ns']<=job['start_ns']<p['end_ns'] and p is not job]
                    check(arm=='confirmed' and detail['allow'] and detail['busy']>=plan['model']['busy_fraction']
                          and len(other)==1 and job['confirmed'] and other[0]['confirmed'], 'saturated confirmed peer')
                    ids = {job['seq'],other[0]['seq']}
                    check(not paired_reads.intersection(ids), 'one saturated companion per request')
                    paired_reads.update(ids)
            for job in cell['jobs']:
                job['saturated_pair'] = job['seq'] in paired_reads
            grants = {}
            for job in sorted(cell['jobs'], key=lambda r:r['start_ns']):
                decision = job['decisions'].get('overdue_foreground')
                if decision is None:
                    continue
                peers_at_start = [p for p in cell['jobs'] if p is not job and p['start_ns']<=job['start_ns']<p['end_ns']]
                check(arm in ('default','foreground') and job['interactive'] and len(peers_at_start)==1, 'one independent foreground')
                background = peers_at_start[0]
                age = plan['model']['aging_ms']
                at = decision['at_ns']
                check(not background['interactive'] and background['doc']!=job['doc'] and decision['allow']
                      and decision['busy']>=plan['model']['busy_fraction'] and decision['slots']>=2
                      and at-job['submitted_ns']>=age*1e6
                      and (at-background['start_ns'])/1e6-background['forecast_ms']>=max(age,job['forecast_ms']),
                      'eligibility from actual history, overrun and time already waited')
                if background['seq'] in grants:
                    check(at-grants[background['seq']]>=age*1e6, 'foreground grant spacing')
                grants[background['seq']] = job['start_ns']
        check(all(cursor[k]==len(packets[k]) for k in cursor), 'no dropped, duplicated or extra measurement calls')
    check(len(peers)==len(case['documents'])*(len(plan['arms'])+1), 'distinct stdio processes')
    return win, (queued, direct, ref_counts)


def paired(base, arm):
    pairs = list(zip(base, arm, strict=True))
    return dict(baseline_ms=median(base), arm_ms=median(arm), saved_ms=median(a-b for a,b in pairs),
                saved_pct=median(100*(1-b/a) for a,b in pairs), faster=sum(b<a for a,b in pairs),
                n=len(pairs), worst_extra_ms=max(b-a for a,b in pairs))


def cell_values(cell):
    jobs = cell['jobs']
    foreground = [j for j in jobs if j['interactive']]
    spans = sorted((j['start_ns'],j['end_ns']) for j in jobs)
    frontier = covered = 0
    for start,end in spans:
        covered += max(0, end-max(frontier,start))
        frontier = max(frontier,end)
    service = sum(end-start for start,end in spans)
    background = [j for j in jobs if not j['interactive']]
    return dict(batch=cell['ns']/1e6, service_sum=service/1e6, overlap=(service-covered)/1e6,
                background_rpc_max=max((j['rpc_ns'] for j in background), default=0)/1e6,
                uncovered=(cell['ns']-covered)/1e6,
                interactive_max=max(j['published_ns']-j['submitted_ns'] for j in foreground)/1e6,
                interactive_from_due=max(j['published_ns']-j['due_ns'] for j in foreground)/1e6,
                interactive_wait_max=max(j['start_ns']-j['submitted_ns'] for j in foreground)/1e6,
                mean_flow=sum(j['published_ns']-j['submitted_ns'] for j in jobs)/len(jobs)/1e6,
                max_arrival_slip=max(j['submitted_ns']-j['due_ns'] for j in jobs)/1e6)


def statistics(windows, plan):
    result = {}
    for phase in windows[0]['phases']:
        arms = {}
        for key in plan['arms']:
            cells = [w['phases'][phase]['cells'][key] for w in windows]
            arms[key] = [cell_values(c) for c in cells]
        metrics = {}
        for arm in arms:
            comparisons = {}
            for base in ('fifo','two','adaptive'):
                comparisons[base] = {k:paired([r[k] for r in arms[base]], [r[k] for r in arms[arm]])
                                     for k in ('batch','interactive_max','interactive_from_due','interactive_wait_max','mean_flow')}
                if all(r['background_rpc_max']>0 for r in arms[base]):
                    comparisons[base]['background_rpc_max'] = paired([r['background_rpc_max'] for r in arms[base]],
                                                                      [r['background_rpc_max'] for r in arms[arm]])
            cells = [w['phases'][phase]['cells'][arm] for w in windows]
            jobs = [j for c in cells for j in c['jobs']]
            reasons = Counter(reason for job in jobs for reason in job['decisions'])
            metrics[arm] = dict(compared_to=comparisons, overlaps=sum(c['overlaps'] for c in cells),
                                decision_counts=dict(reasons), arrivals=len(jobs),
                                confirmed_with_miss=sum(j.get('confirmed',False) and not j['result_hit'] for j in jobs),
                                saturated_pair_misses=sum(j['saturated_pair'] and not j['result_hit'] for j in jobs),
                                span_ms={k:median(r[k] for r in arms[arm]) for k in ('service_sum','overlap','uncovered')},
                                max_arrival_slip_ms=max(r['max_arrival_slip'] for r in arms[arm]),
                                sampled_busy_median=median(j['busy'] for j in jobs if j['busy'] is not None))
            if phase=='solo':
                metrics[arm]['paired_direct'] = paired([c['direct_ns']/1e6 for c in cells], [r['batch'] for r in arms[arm]])
        candidate = next((m for m in ('default','foreground','confirmed') if m in metrics), 'adaptive')
        a = metrics[candidate]['compared_to']['fifo' if candidate in ('default','adaptive') else 'adaptive']
        result[phase] = dict(arms=metrics,
            batch_gate=a['batch']['saved_pct']>=10 and a['batch']['faster']>=6,
            interactive_gate=-a['interactive_max']['saved_ms']<=max(5, .1*a['interactive_max']['baseline_ms']))
        if candidate=='foreground':
            result[phase]['foreground_gate'] = a['interactive_max']['saved_pct']>=25 and a['interactive_max']['faster']>=6
            result[phase]['batch_cost_gate'] = -a['batch']['saved_ms']<=max(100, .1*a['batch']['baseline_ms'])
        if candidate=='default':
            prior = metrics['default']['compared_to']['adaptive']
            result[phase]['prior_noninferior'] = {k:-prior[k]['saved_ms']<=max(5,.1*prior[k]['baseline_ms'])
                                                  for k in ('batch','interactive_max')}
    return result


def write_summary(output, summary, groups):
    # Each line of the trace table is one phase in one window. Keep the scalar
    # columns named once so the per-request data can travel with the comparison.
    columns = ['seq','doc','interactive','due_ns','submitted_ns','start_ns','end_ns','published_ns','rpc_ns',
               'forecast_phase','forecast_ms','forecast_source','confirmed','result_hit','kernel_calls','busy',
               'slots','saturated_pair','decisions']
    summary['job_columns'] = columns
    summary['statistics'] = {name:data['statistics'] for name,data in groups.items()}
    phases = []
    for name,data in groups.items():
        for window in data['windows']:
            for ph,group in window['phases'].items():
                cells = {}
                for arm, cell in group['cells'].items():
                    cells[arm] = {k:v for k,v in cell.items() if k!='jobs'}
                    cells[arm]['jobs'] = [[j.get(k) for k in columns] for j in cell['jobs']]
                entry = dict(case=name, wave=window['wave'], phase=ph, mask=window['mask'],
                             order=group['order'], load_pids=group['load_pids'],
                             verified_answers=window['references'][ph], cells=cells)
                phases.append(json.dumps(entry, separators=(',',':'), allow_nan=False))
    header = json.dumps(summary, indent=2, allow_nan=False).removesuffix('\n}')
    output.write_bytes((header+',\n  "windows": [\n    '+',\n    '.join(phases)+'\n  ]\n}\n').encode())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    root = args.root.resolve()
    plan = read(root/'PLAN.json')
    old = read(HERE/'057_RESULTS.json')
    check(plan['installed']==old['plan']['installed'] and plan['model']['overlap']==old['overlap_model'], 'same fixed model and release')
    check(all(sha(Path(d['asset']))==d['asset_sha256'] for d in [*plan['documents'].values(),plan['source_assembly']]),
          'protected assets')
    wheel = next((Path(old['plan']['archive'])/'install'/'build').glob('*-'+plan['installed']['version']+'-*.whl'))
    check(sha(wheel)==plan['installed']['wheel'], 'release wheel')
    p56 = read(HERE/'056_RESULTS.json')
    for kind, prefix in [('surface_nearest','nearest_'),('surface_scan','scan_')]:
        for phase in ('first','repeat'):
            values = [p56['cases'][key]['statistics']['candidate'][prefix+phase]['arm_ms'] for key in ('G60_first','Assembly_first')]
            check(plan['model']['prior_ms'][kind][phase]==median(values), 'generic two-scene prior')
    followup = read(root/'FOLLOWUP.json')
    check(followup['parent_plan_sha256']==digest(plan) and followup['model']==dict(plan['model'],min_repeats=2,max_age_s=30)
          and followup['trigger_windows']==[read(root/'restricted'/str(i+1)/'accepted.json')['sha256']
                                            for i in range(plan['rounds'])], 'separate frozen follow-up')
    replication = read(root/'REPLICATION.json')
    original_events = plan['cases']['restricted']['phases'][0]['events']
    check(replication['followup_sha256']==digest(followup) and replication['model']==followup['model']
          and all(phase['events']==original_events for phase in replication['cases']['replication']['phases']),
          'exact original arrival trace and frozen second policy')
    foreground = read(root/'FOREGROUND.json')
    check(foreground['parent_plan_sha256']==digest(plan) and foreground['model']==plan['model'] and
          foreground['trigger_window']==read(root/'ordinary'/'2'/'accepted.json')['sha256'], 'foreground outlier and fixed priors')
    default = read(root/'DEFAULT.json')
    check(default['parent_plan_sha256']==digest(foreground) and default['model']==plan['model'] and
          default['cases']['default_normal']==plan['cases']['ordinary'] and
          default['foreground_windows']==[read(root/'foreground_wait'/str(i+1)/'accepted.json')['sha256']
                                          for i in range(foreground['rounds'])], 'final default confirmation')
    groups, totals = {}, [0,0,0]
    for design in (plan, followup, replication, foreground, default):
        check(all(sha(Path(d['asset']))==d['asset_sha256'] for d in design['documents'].values()), 'holdout files')
        for name in design['cases']:
            rows = []
            for i in range(design['rounds']):
                win, counts = verify_window(root, design, name, i)
                totals = [a+b for a,b in zip(totals, counts, strict=True)]
                rows.append(win)
            groups[name] = dict(statistics=statistics(rows,design), windows=rows)
    index = {p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob('*')) if p.is_file() and p.name!='INDEX.json'}
    (root/'INDEX.json').write_bytes((json.dumps(index,indent=2)+'\n').encode())
    wait = groups['foreground_wait']['statistics']
    normal = groups['default_normal']['statistics']
    fg_gate = all(wait[k]['foreground_gate'] and wait[k]['batch_cost_gate'] for k in ('overdue_first','overdue_edit'))
    default_gate = normal['new']['batch_gate'] and all(normal['new']['prior_noninferior'].values()) and all(
        v['interactive_gate'] for k,v in normal.items() if k!='solo')
    decision = dict(foreground_pressure_gate=fg_gate, default_ordinary_gate=default_gate,
                    private_default='foreground' if fg_gate and default_gate else 'adaptive',
                    cached_pressure_gates={g: groups[g]['statistics']['loaded_hot']['batch_gate']
                                           for g in ('confirm_scans','confirm_mixed')})
    final = dict(plan=plan, followup=followup, replication=replication, foreground=foreground, default_plan=default,
                 decision=decision,
                 receipts=dict(queued=totals[0], direct=totals[1], reference=totals[2]),
                 raw=dict(root=str(root), count=len(index), index_sha256=sha(root/'INDEX.json')))
    write_summary(args.output, final, groups)
    print(totals, len(index), 'raw files verified')


if __name__ == '__main__':
    main()
