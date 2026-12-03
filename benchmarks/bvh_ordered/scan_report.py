"""Verify 060 receipts and compute the prespecified decisions from window-level pairs."""
import argparse
import json
from pathlib import Path
from statistics import mean, median
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_pool import check, digest
from field import identities, load, same
from qualify import check_arm, paired, stable_work
from run_bvh_live_051 import sha
from scan_contracts import CASES, comparable, validate


def statistics(pairs, absolute_ms=2, ratio=.05):
    result = paired(pairs)
    result['excess_ms'] = median((b-a-max(absolute_ms*1e6,ratio*a))/1e6 for a,b in pairs)
    result['pairs_ns'] = pairs
    return result


def releases(v, extract):
    names = (['base','base2'], ['candidate','candidate2']) if 'base2' in v else (['base'], ['candidate'])
    return [mean(extract(v[n]) for n in group) for group in names]


def paired_slots(pairs, size):
    check(len(pairs) % size == 0, 'whole paired windows')
    return [[mean(v) for v in zip(*pairs[i:i+size], strict=True)] for i in range(0,len(pairs),size)]


def field_series(directory):
    raw = load(directory/'FIELD_RESULTS.json')
    evidence = raw['raw']
    check(sha(directory/evidence['index']) == evidence['field_index_sha256'] and
          sha(directory/'PLAN.json') == evidence['plan_sha256'], 'field inventory')
    # Qualify re-read each accepted wire and audit. Also bind its input files to this report.
    index = load(directory/evidence['index'])
    check(len(index) == evidence['files'] and all(sha(directory/n) == h for n,h in index.items()), 'field raw bytes')
    summary, failures = {}, []
    for case in raw['plan']['cases']:
        name = case['name']
        info = raw['cases'][name]
        rows = info['rows']
        labels = list(rows[0]['times_ns']['base'])
        if 'scan_repeat' in labels or 'after_repeat' in labels:
            labels.append('first_plus_repeat')
        series = {}
        for label in labels:
            def elapsed(arm):
                if label == 'first_plus_repeat':
                    return (arm['scan_first']+arm['scan_repeat'] if 'scan_repeat' in arm else
                            arm['after_first']+arm['after_repeat'])
                return arm[label]
            pairs = paired_slots([releases(row['times_ns'], elapsed) for row in rows],
                                 raw['plan'].get('pairs_per_window',1))
            cold = label in ('launch_to_receipt','launch_to_close')
            series[label] = statistics(pairs, 10 if cold else 2, .02 if cold else .05)
            guard = (cold or label in ('nearest_first','nearest_repeat','scan_repeat','after_first','after_repeat',
                                      'first_plus_repeat') or (name == 'Contact_control' and label == 'scan_first'))
            if guard and series[label]['excess_ms'] > 0:
                failures.append(name+'/'+label)
        spans = {}
        for label in ('scan_first','scan_repeat'):
            if label not in rows[0]['spans_ns']['base']:
                continue
            for stage in ('host.capture','observation.surface_scan','service.observe'):
                if not all(stage in d[label] for row in rows for d in row['spans_ns'].values()):
                    continue
                pairs = paired_slots([releases(row['spans_ns'], lambda arm: arm[label][stage]) for row in rows],
                                     raw['plan'].get('pairs_per_window',1))
                spans[label+'/'+stage] = paired(pairs)
        if 'orders' in case:
            check(all(row['order'] == case['orders'][i%len(case['orders'])] for i,row in enumerate(rows)),
                  'replication order')
        summary[name] = dict(timings=series, spans=spans, unused_attempts=info['unused_attempts'])
    return dict(cases=summary, raw=evidence, installs=raw['installs'], receipts=raw['receipts'],
                failed_guards=failures)


def contracts(directory):
    plan = load(directory/'PLAN.json')
    cases, unused, light = {}, {}, []
    for name in CASES:
        trials = []
        case = directory/'contracts'/name
        for window in sorted(case.glob('[0-9]*'), key=lambda p:int(p.name)):
            accepted = load(window/'accepted.json')
            slot = window/accepted['slot']
            info = load(slot/'result.json')
            check(sha(slot/'result.json') == accepted['sha256'], 'public read result')
            close = load(next((slot/'native').glob('CLOSE_*.json')))
            check(close['process_reaped'] and close['exit_code'] == 0 and close['error'] is None and
                  close['source_file_unchanged'] and close['protected_files_unchanged'], 'public private close')
            occupancy = load(slot/'occupancy.json')
            check(occupancy['samples'] and not occupancy['errors'] and not any(r['external'] for r in occupancy['samples']),
                  'public occupancy')
            audits = {}
            for arm in plan['arms']:
                lines = [json.loads(v) for v in (slot/arm/'wire.jsonl').read_bytes().splitlines()]
                responses = {v['id']:v['result'] for v in lines if 'result' in v}
                meta = responses[1]['_meta']['human_eye']
                check(meta['production_mode'] and meta['source_sha256'] == plan['arms'][arm]['source']
                      and meta['source_file_count'] == 147 and load(slot/arm/'close.json')['returncode'] == 0,
                      'public installed identity and exit')
                receipts, queries = [], []
                for row in lines:
                    if row.get('method') != 'tools/call':
                        continue
                    args = row['params']['arguments']
                    answer = responses[row['id']]
                    check(args['include_image'] is False and not answer['isError']
                          and [v['type'] for v in answer['content']] == ['text'], 'no-image whole receipt')
                    value = json.loads(answer['content'][0]['text'])
                    validate(args['query'], value, meta)
                    receipts.append(comparable(value))
                    queries.append(args['query'])
                check(digest(receipts) == info['answers'] and len(receipts) == info['receipts_per_arm'] and
                      queries == [query for query in info['queries'] for _ in range(2)],
                      'public response replay')
                audit = [json.loads(line) for line in (slot/arm/'audit.jsonl').read_bytes().splitlines()]
                audits[arm] = stable_work([v['task_work'] for v in audit if v['event'] == 'observe'])
                if name != 'region':
                    check(len(audits[arm]) == len(receipts), 'ordinary public read audit')
            check(all(work == audits['base2' if arm.endswith('2') else 'base'] for arm,work in audits.items()),
                  'matched public work')
            if name == 'light':
                light.append(info['times_ns'])
            trials.append(dict(window=int(window.name), sha256=accepted['sha256'], whole_answers=info['answers'],
                               receipts=info['receipts_per_arm']*len(plan['arms'])))
            for other in window.glob('try_*'):
                if other != slot:
                    unused[other.relative_to(directory).as_posix()] = 'unaccepted'
        check(len(trials) == plan.get('contract_rounds',{}).get(name,8 if name == 'light' else 1), 'public slot count')
        cases[name] = trials
    timings = {k:statistics(paired_slots([releases(t, fn) for t in light], plan.get('pairs_per_window',1))) for k,fn in
               [('first',lambda v:v[0]), ('repeat',lambda v:v[1]), ('first_plus_repeat',sum)]}
    index = {p.relative_to(directory).as_posix():sha(p) for p in sorted((directory/'contracts').rglob('*')) if p.is_file()}
    return dict(cases=cases, light=timings, unused_attempts=unused, index=digest(index), files=len(index),
                receipts=sum(row['receipts'] for trials in cases.values() for row in trials),
                failed_guards=['light/'+k for k,v in timings.items() if v['excess_ms'] > 0])


def same_host_diagnostic(directory):
    plan = load(directory/'PLAN.json')
    arms = identities(plan)
    output = {}
    receipts = 0
    for case in plan['cases']:
        slots, mismatch = [], 0
        for idx in range(case['rounds']):
            window = directory/'field'/case['name']/str(idx+1)
            accepted = load(window/'accepted.json')
            slot = window/accepted['attempt']
            check(sha(slot/'result.json') == accepted['result_sha256'], 'diagnostic row')
            result = load(slot/'result.json')
            rows = {k:check_arm(slot/k,v) for k,v in arms.items()}
            for k,(answers, work) in rows.items():
                receipts += len(answers)
                for label, answer in rows['base'][0].items():
                    same(answer, answers[label], arms['base']['host'],arms[k]['host'])
                ref = rows['base2' if k.endswith('2') else 'base'][1]
                check(stable_work(ref) == stable_work(work), 'same-occurrence full audit')
                def reducer(audit):
                    return stable_work([{key:v for key,v in row.items() if key!='acquisition_work'} for row in audit])
                check(reducer(work) == reducer(rows['base'][1]), 'same-host charged reducer')
            mismatch += stable_work(rows['base'][1]) != stable_work(rows['base2'][1])
            slots.append(dict(order=result['order'], times_ns=result['times_ns'], sha256=accepted['result_sha256']))
        output[case['name']] = dict(different_acquisition_slots=mismatch, slots=slots)
    raw = {p.relative_to(directory).as_posix():sha(p) for p in sorted((directory/'field').rglob('*')) if p.is_file()}
    return dict(receipts=receipts, cases=output, files=len(raw), index=digest(raw),
                status='excluded from promotion: second service with same source can reuse Blender acquisition')


def pools(root):
    plan = load(root/'POOL_PLAN.json')
    rows = [load(root/f'pool_{i+1:02d}.json') for i in range(plan['windows'])]
    index = {}
    exits = []
    for row in rows:
        slot = root/row['occupancy']
        samples = load(slot/'occupancy.json')
        check(samples['samples'] and not samples['errors'] and not any(s['external'] for s in samples['samples'])
              and load(slot/'result.json') == row and row['oracles'] == rows[0]['oracles'], 'pool samples or oracle')
        index[slot.relative_to(root).as_posix()] = sha(slot/'occupancy.json')
        exits.extend(code for group in row['ready_closes'] for code in group)
        exits.extend(code for t in row['trials'].values() for code in t['returncodes'])
    check(all(code == 0 for code in exits), 'all pool exits')
    summary = {}
    for name in sorted(rows[0]['trials']):
        ts = [r['trials'][name] for r in rows]
        pct = name.rsplit('/',1)[0]+'/round_robin'
        pairs = [(r['trials'][pct]['receipt_ns'], t['receipt_ns']) for r,t in zip(rows,ts,strict=True)]
        summary[name] = dict(relative_to_round_robin=statistics(pairs), ranks=ts[0]['ranks'],
                 cpu_ms=median(t['cpu_ns'] for t in ts)/1e6, slowest_lane_ms=median(t['slowest_ns'] for t in ts)/1e6,
                 tx_bytes=median(t['tx_bytes'] for t in ts), rx_bytes=median(t['rx_bytes'] for t in ts),
                 sum_worker_peaks_bytes=median(sum(t['worker_peaks_bytes']) for t in ts),
                 cold_through_close_ms=median(t['close_ns'] for t in ts)/1e6 if ts[0]['close_ns'] else None)
    decision = all(v['saved_pct'] >= 5 and v['faster'] >= 6 for v in
                   (summary['ready/4/'+case+'/two_pairs']['relative_to_round_robin'] for case in ('G60','Assembly')))
    return dict(plan=plan, timings=summary, builds=load(root/'BUILDS.json'), oracles=rows[0]['oracles'],
                windows=len(rows), batches=sum(len(r['trials']) for r in rows), clean_exits=len(exits),
                pair_receipts=sum(t['ranks'] for r in rows for t in r['trials'].values()),
                occupancy=index, use_two_pairs=decision)


def verify_screen(root):
    screen = load(root/'EDGE_RESULTS.json')
    plan = load(root/'EDGE_PLAN.json')
    index = {}
    for i in range(len(plan['windows'])):
        folder = root/'edge'/str(i+1)
        accepted = load(folder/'accepted.json')
        slot = folder/accepted['attempt']
        samples = load(slot/'samples.json')
        occupancy = load(slot/'occupancy.json')
        check(digest(samples) == accepted['samples'] and occupancy['samples'] and not occupancy['errors']
              and not any(s['external'] for s in occupancy['samples']), 'edge screen provenance')
        for name in plan['cases']:
            a,b = samples['slice'][name],samples['edge'][name]
            check(a['charges'] == b['charges'] and a['pairs'] == b['pairs'] and
                  len(a['ns']) == len(b['ns']) == plan['repeats'] and
                  [median(a['ns']),median(b['ns'])] == screen['stats'][name]['pairs_ns'][i], 'screen work and pairing')
        index[slot.relative_to(root).as_posix()] = dict(samples=sha(slot/'samples.json'),occupancy=sha(slot/'occupancy.json'))
    for name, row in screen['stats'].items():
        check(statistics(row['pairs_ns']) == row, 'recorded edge decision inputs')
    return dict(**screen, plan=plan, raw=index)


def kernel_pins(plans):
    sources = {}
    for name, data in plans.items():
        release = Path(data['release'])
        binding = load(release/'admin/RUNTIME_BINDING.json')
        files = {row['path']:row['sha256'] for row in binding['source_files']}
        check(len(files) == 147 and all(sha(Path(binding['site_packages'])/f) == v for f,v in files.items()) and
              sha(release/'admin/target_runtime_entry.py') == data['entry'] and
              binding['identity']['source_sha256'] == data['source'], 'sealed runtime')
        build = release.parents[2]/'build'
        wheel, = [f for f in load(build/'BUILD.json')['artifacts'] if f['file'].endswith('.whl')]
        check(sha(build/wheel['file']) == wheel['sha256'], 'installed wheel archive')
        sources[name] = dict(**data, kernel=files['human_eye_plugin/surface_proximity.py'],
                             frozen_032=files['human_eye_plugin/_surface_proximity_032.py'],wheel=wheel['sha256'])
    check(len({v['frozen_032'] for v in sources.values()}) == 1, 'frozen 032')
    return sources


def repriced(root):
    folder = root/'reprice'
    raw = load(folder/'RESULTS.json')
    check(raw['plan'] == load(folder/'PLAN.json') and raw['plan']['rule_057'] == digest(load(HERE/'057_RESULTS.json')['model'])
          and raw['oracles'] == load(root/'pool_01.json')['oracles'], 'repriced costs and rule identity')
    hashes = []
    for i,row in enumerate(raw['windows'],1):
        path = folder/f'window_{i}.json'
        slot = folder/row['slot']
        occupancy = load(slot/'occupancy.json')
        check(row == load(path) == load(slot/'result.json') and occupancy['samples'] and not occupancy['errors']
              and not any(s['external'] for s in occupancy['samples']), 'repriced occupancy and values')
        hashes.append(dict(window=sha(path),occupancy=sha(slot/'occupancy.json')))
    return dict(plan=raw['plan'], decisions=raw['decisions'], costs=raw['costs'], clean_exits=raw['clean_exits'],
                capacity=raw['capacity'], windows=hashes)


def report(root):
    evidence = {}
    initial = field_series(root)
    confirmed = field_series(root/'clean')
    for directory, series in [(root,initial),(root/'clean',confirmed)]:
        series['public'] = contracts(directory)
        series['failed_guards'].extend(series['public']['failed_guards'])
    screen = verify_screen(root)
    check(screen['selected'] == load(root/'clean/PLAN.json')['selected'], 'frozen selected candidate')
    def held_out(series):
        return series['cases']['Panels_first']['timings']['scan_first']
    a, b = held_out(initial), held_out(confirmed)
    combined = statistics(a['pairs_ns'] + b['pairs_ns']) if screen['selected']=='slice' else None
    def gate(v, wins):
        return v['saved_pct'] >= 5 and v['faster'] >= wins
    promoted = gate(b,6) and (combined is None or gate(combined,12)) and not confirmed['failed_guards']
    a_scan, b_scan = (load(root/(name+'-scan.json')) for name in ('base','candidate'))
    check(a_scan == b_scan, 'precise per-pair parity')
    old, new = (load(root/(name+'-parity.json')) for name in ('base','candidate'))
    check(old.pop('source') == initial['installs']['base']['source'] and
          new.pop('source') == initial['installs']['candidate']['source'] and old == new, '032 parity')
    unit = (root/'unit.log').read_text(encoding='utf-8')
    check(unit.startswith(initial['installs']['candidate']['source']) and 'Ran 195 tests' in unit
          and unit.rstrip().endswith('OK'), 'installed unit result')
    phases = {}
    for case, windows in load(root/'PROFILE.json').items():
        for outcome, row in windows[0]['classes'].items():
            phases[case+'/'+outcome] = {key:median(w['classes'][outcome]['phases_ns'].get(key,0) for w in windows)/1e6
                                        for key in row['phases_ns']}
    assets = load(root/'HOLDOUT_INDEX.json')
    check(all(sha(root/'holdout'/name) == value for name,value in assets.items()), 'independent scene archive')
    installations = kernel_pins(dict(base=load(root/'PLAN.json')['arms']['base'], **screen['plan']['arms']))
    for f in ('PLAN.json','POOL_PLAN.json','HOLDOUT_INDEX.json','EDGE_PLAN.json','EDGE_RESULTS.json','FRONTIER.json',
              'PROFILE.json','BUILDS.json','FIELD_RESULTS.json','confirm/PLAN.json','heavy_cold/PLAN.json',
              'clean/PLAN.json','clean/FIELD_RESULTS.json','reprice/PLAN.json','reprice/RESULTS.json',
              'edge/install/build/BUILD.json','install/build/BUILD.json','unit.log','base-scan.json','candidate-scan.json',
              'base-parity.json','candidate-parity.json',*(f'pool_{i:02d}.json' for i in range(1,9))):
        evidence[f] = sha(root/f)
    return dict(stage='060',root=str(root), inputs=evidence, frontier=load(root/'FRONTIER.json'),
                baseline_profile_phase_ms=phases, independent_batches=pools(root), installations=installations, parity=dict(case_signatures=a_scan,
                    pair_count=sum(v['pairs'] for v in a_scan.values()), historical_budgets=list(old['historical']),
                    ordered_pairs=len(old['pairs']), cancellations=sum(map(len,old['cancelled'].values())), wide=old['wide'],
                    installed_tests=195), edge_screen=screen,
                original=initial, confirmation=confirmed, reprice=repriced(root),
                shared_host_diagnostic=dict(field=same_host_diagnostic(root/'confirm'),
                                            public=contracts(root/'confirm'), heavy_cold=same_host_diagnostic(root/'heavy_cold')),
                decision=dict(selected=screen['selected'], original_primary_pass=gate(a,6),
                              confirmation_primary_pass=gate(b,6), pooled_primary=combined,
                              pooled_primary_pass=gate(combined,12) if combined else None,
                              promote_serial_candidate=bool(promoted), live_scan_width=1,
                              inner_outer_queue_timing='not applicable; no admissible extra live lane'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    result = report(args.root.resolve())
    args.output.write_bytes((json.dumps(result, indent=2, allow_nan=False)+'\n').encode())
