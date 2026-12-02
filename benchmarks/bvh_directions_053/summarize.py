"""Join the study outputs, verify their 052 inputs and reconcile actual scan spans and work."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import pstats
from statistics import median
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import Archive, paired, require, sha


def history(run):
    def git(*args):
        return subprocess.check_output(['git',*args],cwd=Path(__file__).resolve().parents[2])
    refs={}
    for line in (run/'REMOTE_HEADS.txt').read_text('utf8').splitlines():
        oid,ref=line.split()
        name=ref.removeprefix('refs/heads/')
        ancestor=git('merge-base',oid,'fb185ba5e').decode().strip()
        refs[name]=dict(commit=oid,merge_base_052=ancestor,is_ancestor_of_052=ancestor==oid)
    require(len([k for k in refs if k.startswith('codex/m3-bvh-')])==11,'original branch inventory')
    reports=[
        ('early','dbd38c8c6','verification/bvh_distance_bound_research/REPORT.md'),
        ('024','c4d5a4747','verification/m6_bvh_entry_qualification_024/REPORT.md'),
        ('029','fd6ef0ac6','verification/m6_bvh_witness_projection_029/REPORT.md'),
        ('030','0929b341e','verification/m6_bvh_projection_yield_030/REPORT.md'),
        ('031','4dd499ede','verification/m6_bvh_work_credit_031/REPORT.md'),
        ('032-product','6c93f2375','human_eye_plugin/surface_proximity.py'),
        ('032-qualification','8d254f4f6','verification/m3_bvh_work_credit_integration_032/REPORT.md'),
        ('037','63944a557','verification/m6_bvh_directional_bound_037/REPORT.md'),
        ('038','ba861a8ee','verification/m6_nearest_windows_spawn_038/REPORT.md'),
        ('040','1ade6a62e','verification/m3_bvh_deep_compare_040/REPORT.md'),
        ('M6-041','37de6d795','verification/m6_041_kernel_hook_comparison/REPORT.md'),
        ('041','119327bbb','benchmarks/KERNEL_041_R3_CLOSURE_REVIEW.md'),
        ('042','b5b0df58b','benchmarks/KERNEL_042_P2_REVIEW.md'),
        ('043','ad93bc9d6','benchmarks/KERNEL_043_LAZY_REVIEW.md'),
        ('044','f4d7b762f','benchmarks/KERNEL_044_R1_REVIEW.md'),
        ('045','4e67b42ff','benchmarks/KERNEL_045_REVIEW.md'),
        ('050','25fc63266','benchmarks/KERNEL_050_P0_REVIEW.md'),
        ('051','8128a2621','benchmarks/BVH_051_REVIEW.md'),
        ('052','fb185ba5e','benchmarks/BVH_052_REVIEW.md')]
    for path in git('ls-tree','-r','--name-only','5ac2d1815','docs').decode().splitlines():
        if (path.startswith(('docs/M6_R3_','docs/M6_FORMAL_ENTRY_')) and path.endswith('_REVIEW.md')
                and path[-13:-10] in ('042','043','044','045','046','047','048','049')):
            reports.append(('M6-'+path[-13:-10],'5ac2d1815',path))
    require(len(reports)==27,'historic provenance')
    index={}
    for label,c,p in reports:
        commit=git('rev-parse',c).decode().strip()
        index[label]=dict(commit=commit,path=p,sha256=sha(git('show',commit+':'+p)))
    return dict(reviewed_remote_heads=refs,sources=index)


def scan_costs(archive):
    out={}
    for n in ('G60','Assembly'):
        spans=defaultdict(list)
        work_rows=[]
        for wave in range(1,9):
            prefix=f'live/{n}/{wave}/candidate'
            events=[json.loads(line) for line in archive.read(prefix+'/audit.jsonl').splitlines() if line]
            answers=archive.json(prefix+'/answers.json')
            observations={x['trace_id']:x for x in events if x['event']=='observe'}
            traces={x['trace']['trace_id']:x['trace'] for x in events if x['event']=='request_trace'}
            for label in ('scan_first','scan_repeat'):
                answer=answers[label]
                trace_id=answer['trace_id']
                require(answer['binding']['runtime_source_sha256']==archive.summary['installed']['candidate']['source'],
                        'scan source')
                work=observations[trace_id]['task_work']
                for span in traces[trace_id]['spans']:
                    if span['name'] in ('host.capture','observation.surface_scan'):
                        spans[label+'.'+span['name']].append(span['duration_ns']/1e6)
                if label=='scan_repeat':
                    require(work['kernel_calls']==0 and work['result_cache_hit'],'repeat scan source')
                    continue
                dispositions={tuple(p['object_ids']):p for p in work['dispositions']}
                groups=defaultdict(Counter)
                paths=Counter()
                for key,data in work['pairs'].items():
                    pair=dispositions[tuple(json.loads(key))]
                    kind=pair['status']
                    if kind=='measured_match':
                        kind='zero_match' if pair['distance_m']==0.0 else 'positive_match'
                    counts=data['surface_work']
                    paths[counts['solver_path']]+=1
                    groups[kind]['pairs']+=1
                    for field in ('work_units','narrow_phase_pairs','tree_build_units','tree_builds'):
                        groups[kind][field]+=counts[field]
                require(sum(paths.values())==work['kernel_calls']==work['candidate_pairs'],'every scan pair')
                work_rows.append(dict(coverage=answer['coverage'],paths=dict(paths),groups={k:dict(v) for k,v in groups.items()}))
        require(all(r==work_rows[0] for r in work_rows) and all(len(v)==8 for v in spans.values()),'eight repeated work ledgers')
        out[n]=dict(**work_rows[0],spans_ms={k:median(v) for k,v in spans.items()},windows=8)
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('archive','runs','output'):
        parser.add_argument('--'+arg,type=Path,required=True)
    args=parser.parse_args()
    archive=Archive(args.archive)
    def read(name):
        return json.loads((args.runs/name).read_bytes())
    studies={}
    for name in ('bridge','kernel','contact','transfer'):
        d=read(name+'.json')
        require(d['source']==archive.summary['installed']['candidate']['source'] and d['evidence_index']==archive.index_sha,
                'study install or evidence')
        for path,h in d['inputs'].items():
            require(sha(archive.read(path))==h,'raw study input '+path)
        studies[name]=d
    for name in ('kernel','contact','transfer'):
        pop=([v for v in studies[name]['queries'].values() if v['timing']] if name=='kernel' else
             list(studies[name]['g508'].values()) if name=='contact' else
             list(studies[name]['queries'].values())+list(studies[name]['synthetic_contact_mix'].values()))
        for case in pop:
            if name=='kernel':
                for arm,v in case['timing'].items():
                    require(v==paired(case['rounds_ns'],arm),'recomputed kernel pairs')
            else:
                require(case['timing']==paired(case['raw_ns'],'one_dimension'),'recomputed contact pairs')
    for d in studies['bridge']['workloads'].values():
        rows=[r for w in d['windows'] for r in w['rounds_ns']]
        for arm,v in d['pooled'].items():
            require(v==paired(rows,arm) and all(w['pairs'][arm]==paired(w['rounds_ns'],arm) for w in d['windows']),
                    'recomputed bridge pairs')
    profile='ablation/both.prof'
    archive.read(profile)
    stats=pstats.Stats(str(archive.root/profile))
    profile_rows=[dict(file=Path(file).name,function=fn,calls=nc,self_s=tt,inclusive_s=ct)
                  for (file,line,fn),(pc,nc,tt,ct,_) in sorted(stats.stats.items(),key=lambda z:-z[1][2])
                  if Path(file).name=='_surface_proximity_032.py' and fn in
                  ('tick','consume','_bounded','_nearest_pair','_plane_slice','_intersection')]
    result=dict(study='M3 BVH direction study 053',baseline='fb185ba5efd4264ce376266cbc37493d224de95a',
                runtime=archive.summary['installed']['candidate']['source'],source_index=history(args.runs),
                plans=[read(n) for n in ('PLAN.json','CONTACT_PLAN.json','TRANSFER_PLAN.json')],
                studies=studies,scan_052=scan_costs(archive),g508_052_profile=profile_rows,
                evidence_052_sha256=archive.index_sha,raw_052_inputs=archive.used,
                kernel_first_attempt=read('PRELIMINARY.json'))
    with args.output.open('x',encoding='utf8',newline='\n') as stream:
        json.dump(result,stream,indent=2,allow_nan=False,ensure_ascii=False)
        stream.write('\n')


if __name__=='__main__':
    main()
