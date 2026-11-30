"""Recheck the admitted aperture history on the new focus-task product through actual stdio."""
import argparse
from collections import Counter
from hashlib import file_digest,sha256
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
BASE_SOURCE='960856b6e659547ff9f8ae733afa4839f643e3595b94bb955e9ce4040585f7ba'
ARCHIVE='99cdd1f2a8c81eca2a9dec71458e1a00bd9ea25b2c791bb7ea46b5a4dc81d901'
INDEX='897a25f779a63dfaa640682a4644d04f8576ace347bc0818e65e51097aa3013f'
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
        assert original['passed'] and original['source']['B']==BASE_SOURCE and original['processes']==388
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
    assert a['source_sha256']==BASE_SOURCE and a['candidate_commit']=='bd6f9066877cbb8a40cece4343ae0be0e6fbffec'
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

def run(root,mode):
    anchor,tools,worker,cases=sealed_cases(root)
    before=root/'preflight'
    old=before/'history_baseline'
    paired=before/'history_paired'
    baseline=mode=='baseline'
    resume=mode=='resume'
    if not baseline:
        worker.inspect_probe_rows=chart_reader(worker.inspect_probe_rows)
    reused=0
    if baseline:
        old.mkdir()
    else:
        assert read(old/'RESULT.json')['passed']
        paired.mkdir(exist_ok=resume)
        current=read(before/'INSTALL_CUSTODY.json')
    outcomes={}
    for group,items in cases.items():
        rows={}
        for label,case in items.items():
            a=worker.run_case(old/group/label,case,anchor,archived=not baseline)
            assert tools.matches(a),(group,label,a)
            if baseline:
                rows[label]={'A':a}
                continue
            candidate_folder=paired/group/label/'B'
            pair_path=paired/group/label/'PAIR.json'
            archived=resume and candidate_folder.is_dir()
            b=worker.run_case(candidate_folder,case,current,archived=archived)
            reused+=archived
            record={'A':a,'B':b}
            if pair_path.is_file():
                previous=read(pair_path)
                # A recovery read is bookkeeping; all actual facts of the
                # already-published pair must remain byte-for-byte unchanged.
                assert resume and a==previous['A']
                assert b==dict(previous['B'],closed_original_reused=True)
                record=previous
            else:
                tools.write(pair_path,record)
            rows[label]=record
        outcomes[group]=rows
    count=sum(v[0] for v in SUITES.values())
    if baseline:
        tools.write(old/'RESULT.json',{'passed':True,'processes':count,'source_sha256':BASE_SOURCE,
                                       'Blender':0,'models':0,'suites':outcomes})
        print(f'Baseline {count} closed',flush=True)
        return
    summary={}
    for group,rows in outcomes.items():
        totals={arm:dict(Counter(item[arm]['status'] for item in rows.values())) for arm in 'AB'}
        assert totals['A'].get('complete',0)==SUITES[group][1]
        lost=sorted(k for k,v in rows.items() if v['A']['status']=='complete'
                    and (v['B']['status']!='complete' or not v['B']['exact_historical_pose_png_arrays']))
        invalid=sorted(k for k,v in rows.items() if
            (not v['A']['visible_truth'] and v['B']['status']=='complete')
            or ((v['A']['status']=='error')!=(v['B']['status']=='error'))
            or (v['A']['status']=='error' and (v['A']['error'],v['A']['actual_rasters'])!=(v['B']['error'],v['B']['actual_rasters'])))
        summary[group]={'statuses':totals,'lost_or_changed_successes':lost,'invalid':invalid,
                        'actual_rasters':{arm:sum(v[arm]['actual_rasters'] for v in rows.values()) for arm in 'AB'}}
    improvements={g:sorted(k for k,v in rows.items() if v['A']['status']=='unknown' and v['B']['status']=='complete')
                  for g,rows in outcomes.items()}
    gaps={g:[k for k in labels if outcomes[g][k]['B']['status']=='unknown'] for g,labels in OPEN_GAPS.items()}
    passed=all(not (v['lost_or_changed_successes'] or v['invalid']) for v in summary.values())
    record={'passed':passed,'processes':2*count,'source':{'A':BASE_SOURCE,'B':current['source_sha256']},
            'Blender':0,'models':0,'candidate_closed_original_reused':reused,'denominators':summary,'gap_labels':gaps,'improved_labels':improvements,'suites':outcomes}
    tools.write(paired/'RESULT.json',record)
    print(json.dumps({k:v for k,v in record.items() if k!='suites'},ensure_ascii=False),flush=True)
    assert passed


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('mode',choices=('baseline','paired','resume'))
    args=cli.parse_args()
    assert args.root.name==BATCH
    run(args.root,args.mode)

