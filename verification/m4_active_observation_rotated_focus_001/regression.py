"""Recheck the admitted aperture history on the new focus-task product through actual stdio."""
import argparse
from collections import Counter
from hashlib import file_digest,sha256
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
BASE_SOURCE='d3a42b6c895d49b9528171a8ecf693afb7813fff6af76e5d33aa952f57187e95'
ARCHIVE='21a00f3ae8e00d9322aee8aabca6d97fb84500b2503c2023994fed61bd4e97ca'
INDEX='ded67acbeb7dcb7fdb7ed725f2214846bb1ab665793be8759ecf93496dfbb82a'
SUITES={'historical_107':(107,83),'independent_63':(63,44),'density_5':(5,5),
        'prior_holdout_8':(8,6),'surface_4':(4,4),'revealed_4':(4,3),'native_source_3':(3,1)}
OPEN_GAPS={'historical_107':('s03','s15','t08'),'independent_63':('h05','h09','h13')}


def sha(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def sealed_cases(root):
    prior=root.parent/PREVIOUS
    aperture=root.parent/'M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
    legacy=aperture/'postflight/frozen_sources/verification/m4_active_observation_aperture_search_001/regression.py'
    assert sha(legacy.read_bytes())=='a452545c9593ab234ec4af17161a613b9c11a98ad9b027c57888a03f4ce18fe7'
    spec=importlib.util.spec_from_file_location('verified_prior_aperture',legacy)
    ref=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    _,worker_tools,worker=ref.preceding(aperture)
    archive=prior/'sealed/ORIGINAL_RUNTIME.zip'
    with archive.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==ARCHIVE
    index=(prior/'sealed/RAW_INDEX.json').read_bytes()
    assert sha(index)==INDEX
    files=json.loads(index)['members']
    cases={}
    with ZipFile(archive) as seal:
        def member(name):
            return worker_tools.fetch(prior,seal,files,name)
        manifest='preflight/history_paired'
        original=json.loads(member(f'{manifest}/RESULT.json'))
        assert original['passed'] is False and original['denominators']['historical_107']['invalid']==['t11']
        assert original['source']['B']==BASE_SOURCE and original['processes']==388
        for suite,rows in original['suites'].items():
            cases[suite]={}
            for label,record in rows.items():
                old=record['B']
                path=f'{manifest}/{suite}/{label}/B'
                cap=member(f'{path}/CAPTURE.json')
                assert old['capture_sha256']==sha(cap)
                tx=json.loads(member(f'{path}/TX.bin').splitlines()[1])
                rx=json.loads(member(f'{path}/RX.bin').splitlines()[1])
                contents=json.loads(member(f'{path}/WORK.json'))['producer']
                err=old['status']=='error'
                assert tx['id']==rx['id'] and rx['result']['isError'] is err and len(contents)==int(not err)
                producer=contents[0] if contents else None
                if producer:
                    worker_tools.original_frames(prior,member,producer)
                cases[suite][label]=(cap,tx,producer,old['status'],old['pixels'],old['visible_truth'],old['group'],
                                      old['error'],old['actual_rasters'])
    assert {g:len(rows) for g,rows in cases.items()}=={g:v[0] for g,v in SUITES.items()}
    a=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert a['source_sha256']==BASE_SOURCE and a['candidate_commit']=='324f24e9e8b4575cb173c9c4de189c670ce6e6f2'
    return a,worker_tools,worker,cases



def chart_reader(legacy):
    def inspect(prod):
        edge=prod.get('focus_occluder_edge',{})
        cross=edge.get('cross_plane',{})
        extra=cross.get('chart_extension')
        if extra is None:
            return legacy(prod)
        direct=cross.get('candidates',{})
        entries=extra.get('candidates',{})
        assert not (set(direct)&set(entries))
        assert extra['edge_local_samples']==sum(len(row['samples']) for row in entries.values())
        assert extra['initial_cell_checks']<=extra['cell_checks']<=cross['cell_check_limit']
        assert extra['initial_faces']+extra['faces_scanned']<=cross['face_limit']
        for row in entries.values():
            addresses={(q['row'],q['column']) for q in row['samples']}
            assert len(addresses)==len(row['samples'])
        # Cross-plane counters already aggregate the extension. Fold the raw
        # rows into its original count only for the unchanged legacy checks.
        merged=dict(cross,candidates={**direct,**entries})
        legacy(dict(prod,focus_occluder_edge=dict(edge,cross_plane=merged)))
    return inspect


def run(root):
    previous,tools,worker,cases=sealed_cases(root)
    proof=read(root/'preflight/RECOVERY_ADMISSION.json')
    assert proof['passed'] and proof['historical_labels']==194 and proof['historical_actual_packets_reused']==388
    prior=root.parent/PREVIOUS/'preflight/history_paired'
    base=read(prior/'RESULT.json')
    current=read(root/'preflight/INSTALL_CUSTODY.json')
    dest=root/'preflight/rotation/history'
    dest.mkdir(parents=True)
    worker.inspect_probe_rows=chart_reader(worker.inspect_probe_rows)
    outcomes={}
    summary={}
    for group,items in cases.items():
        rows={}
        for label,case in items.items():
            archived=prior/group/label/'B'
            b=worker.run_case(archived,case,previous,archived=True)
            assert tools.matches(b),(group,label,b)
            previous_run=base['suites'][group][label]['B']
            assert all(b[k]==previous_run[k] for k in ('status','pixels','error','frames','actual_rasters'))
            c=worker.run_case(dest/group/label/'C',case,current)
            record={'B':b,'C':c}
            tools.write(dest/group/label/'PAIR.json',record)
            rows[label]=record
        outcomes[group]=rows
        totals={arm:dict(Counter(item[arm]['status'] for item in rows.values())) for arm in 'BC'}
        lost=sorted(k for k,v in rows.items() if v['B']['status']=='complete'
                   and (v['C']['status']!='complete' or not v['C']['exact_historical_pose_png_arrays']))
        invalid=sorted(k for k,v in rows.items() if
            (not v['B']['visible_truth'] and v['C']['status']=='complete')
            or ((v['B']['status']=='error')!=(v['C']['status']=='error'))
            or (v['B']['status']=='error' and (v['B']['error'],v['B']['actual_rasters'])!=(v['C']['error'],v['C']['actual_rasters'])))
        summary[group]={'statuses':totals,'lost_or_changed_successes':lost,'invalid':invalid,
                        'improved':sorted(k for k,v in rows.items() if v['B']['status']=='unknown' and v['C']['status']=='complete'),
                        'actual_rasters':{arm:sum(v[arm]['actual_rasters'] for v in rows.values()) for arm in 'BC'}}
    count=sum(v[0] for v in SUITES.values())
    assert list(k for k,v in outcomes['historical_107'].items() if v['B']['status']=='error')==['t10']
    passed=all(not (v['lost_or_changed_successes'] or v['invalid']) for v in summary.values())
    record={'passed':passed,'new_processes':count,'prior_actual_processes_reused':count,'Blender':0,'models':0,
            'source':{'B':BASE_SOURCE,'C':current['source_sha256']},'denominators':summary,'suites':outcomes}
    tools.write(dest/'RESULT.json',record)
    print(json.dumps({k:v for k,v in record.items() if k!='suites'},ensure_ascii=False),flush=True)
    assert passed


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    args=cli.parse_args()
    assert args.root.name==BATCH
    run(args.root)
