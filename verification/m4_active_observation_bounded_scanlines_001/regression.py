"""Recheck the admitted aperture history on the new focus-task product through actual stdio."""
import argparse
from collections import Counter
from hashlib import file_digest,sha256
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
BASE_SOURCE='aee0f1904aeec3264cb1e4c412ea127b79c033ce54c3ec55e9b2202ddf0e8c67'
ARCHIVE='b45e0116d1d5fad86aa80dbda6204d42a4269632b37d67c42f3a615d209bb31e'
INDEX='0bb177d1c5937ddd17a6ab328547f490f2ef9c910d476a1f6f19cfa990153cfa'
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
        manifest='preflight/rotation/history'
        original=json.loads(member(f'{manifest}/RESULT.json'))
        assert original['passed'] and original['source']['C']==BASE_SOURCE and original['new_processes']==194
        for suite,rows in original['suites'].items():
            cases[suite]={}
            for label,record in rows.items():
                old=record['C']
                path=f'{manifest}/{suite}/{label}/C'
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
    assert a['source_sha256']==BASE_SOURCE and a['candidate_commit']=='15e83026826f64f792833b09c878066ab75068dd'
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
    proof=read(root/'preflight/BASE_CUSTODY.json')
    assert proof['passed'] and proof['original_history_actual_packets_reused']==194
    prior=root.parent/PREVIOUS/'preflight/rotation/history'
    base=read(prior/'RESULT.json')
    current=read(root/'preflight/INSTALL_CUSTODY.json')
    dest=root/'preflight/history'
    dest.mkdir(parents=True)
    worker.inspect_probe_rows=chart_reader(worker.inspect_probe_rows)
    outcomes={}
    summary={}
    for group,items in cases.items():
        rows={}
        for label,case in items.items():
            archived=prior/group/label/'C'
            b=worker.run_case(archived,case,previous,archived=True)
            assert tools.matches(b),(group,label,b)
            previous_run=base['suites'][group][label]['C']
            assert all(b[k]==previous_run[k] for k in ('status','pixels','error','frames','actual_rasters'))
            c=worker.run_case(dest/group/label/'D',case,current)
            record={'C':b,'D':c}
            tools.write(dest/group/label/'PAIR.json',record)
            rows[label]=record
        outcomes[group]=rows
        totals={arm:dict(Counter(item[arm]['status'] for item in rows.values())) for arm in 'CD'}
        lost=sorted(k for k,v in rows.items() if v['C']['status']=='complete'
                   and (v['D']['status']!='complete' or not v['D']['exact_historical_pose_png_arrays']))
        invalid=sorted(k for k,v in rows.items() if
            (not v['C']['visible_truth'] and v['D']['status']=='complete')
            or ((v['C']['status']=='error')!=(v['D']['status']=='error'))
            or (v['C']['status']=='error' and (v['C']['error'],v['C']['actual_rasters'])!=(v['D']['error'],v['D']['actual_rasters'])))
        summary[group]={'statuses':totals,'lost_or_changed_successes':lost,'invalid':invalid,
                        'improved':sorted(k for k,v in rows.items() if v['C']['status']=='unknown' and v['D']['status']=='complete'),
                        'actual_rasters':{arm:sum(v[arm]['actual_rasters'] for v in rows.values()) for arm in 'CD'}}
    count=sum(v[0] for v in SUITES.values())
    assert [k for k,v in outcomes['historical_107'].items() if v['C']['status']=='error']==['t10']
    passed=all(not (v['lost_or_changed_successes'] or v['invalid']) for v in summary.values())
    record={'passed':passed,'new_processes':count,'prior_actual_processes_reused':count,'Blender':0,'models':0,
            'source':{'C':BASE_SOURCE,'D':current['source_sha256']},'denominators':summary,'suites':outcomes}
    tools.write(dest/'RESULT.json',record)
    print(json.dumps({k:v for k,v in record.items() if k!='suites'},ensure_ascii=False),flush=True)
    assert passed


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    args=cli.parse_args()
    assert args.root.name==BATCH
    run(args.root)
