"""Standalone numerical reproduction. Never invokes Blender, cloud APIs or a solver.

Run Python -IB replay.py --list for the available (case-sensitive) checks.
Each check runs in a clean interpreter with optimization disabled. Nothing
is written unless a new output file is explicitly requested.
"""
from __future__ import annotations
import argparse
import concurrent.futures as futures
import os
from pathlib import Path
import sys,time,json,hashlib,subprocess
import runpy

D=Path(__file__).resolve().parent
NUMBERS=['570a75a5b7b875bf603dceb69f3b7efdff0c76ca9d4201db55ad231642bcb53e','816697eb162e7506cc1db1273d8c9a0f43f6063e6b7d89acdbafbbf44af8b3f1','2a4e8c3483c487ae9b5c818a1f4f87f27c8682c685950f416ba2fb3c2335e01a',
         '6c04e3d03a391264da0cdaa1318f2ee32e9ffb48df71550d110f91c28d738e12','85861f1c0dc3b8e7632439931f3a4de065f67cec83b4766c6929a3d3f5f497bf']
GROUPS={
    'analytic':'test_windows math validation support uncertainty band ribs direction sparse rank',
    'questions':'design five reading area value responses adapt seven',
    'field':'museum limits posterior placement intent pivot early prospect gap',
    'lookahead':'screen possible rapid after reroute triad alternate_claim later_verify alternate_verify',
    'illumination':'lamp relit beam exposures swaps codes bit instrument twilight exchange partition last budget',
    'render':'sky rig pixel encoding ratio photos film',
    'mesh':'density refinement coverage interior coupled calibration match carry carry_rgb'
}
SHORT='test_windows triad rapid later_verify alternate_verify budget'
FLAGS={'math':['verified_core.json.gz','-'],'validation':['field.json.gz'],
       'uncertainty':['--full'],'band':['--all'],
       'later_verify':[v for n,h in zip(['later','later_fast','later_evidence'],NUMBERS[:3])
                       for v in (n+'.json.gz',h)],
       'alternate_verify':NUMBERS}
SPECIAL={'test_windows','alternate_claim','later_verify','alternate_verify'}


def require(p,note):
    if not p:
        raise ValueError(note)


def digest(source):
    return hashlib.sha256(source).hexdigest()


def all_keys():
    return ' '.join(GROUPS.values()).split()


def inputs():
    f=D/'MANIFEST.json'
    if f.is_file():
        doc=json.loads(f.read_bytes())
        for name,sha in doc['files'].items():
            fn=D/name
            require(fn.resolve().parent==D and not fn.is_symlink(),name)
            require(digest(fn.read_bytes())==sha,'changed bytes for '+name)
        return digest(f.read_bytes())
    return 'development'


def command(label):
    require(label in all_keys(),label)
    stem=label if label in SPECIAL else 'verify_'+label
    return [str(D/(stem+'.py')),*[str(D/f)if f.endswith('.gz')else f for f in FLAGS.get(label,[])]]


def isolated(label):
    sys.argv=command(label)
    reads=set()
    def track(event,args):
        if event in ('socket.connect','subprocess.Popen','os.system'):
            raise RuntimeError('not permitted during replay')
        if event=='open'and isinstance(args[0],str)and args[0].endswith(('.json','.gz','.npz','.blend','.png')):
            path=Path(args[0]).resolve()
            # NumPy's testing package may query its installed version metadata.
            if (path.name=='direct_url.json'and path.parent.name.endswith('.dist-info')
                    and path.is_relative_to(Path(sys.base_prefix))):
                return
            if path.parent!=D or path.suffix not in ('.json','.gz'):
                raise RuntimeError('unexpected data dependency: '+str(path))
            reads.add(path.name)
    sys.addaudithook(track)
    if label=='bit':
        import importlib
        sys.path.insert(0,str(D))
        b=importlib.import_module('verify_bit')
        j,a,_,_,records=b.ui.br.inputs()
        # Positive certificate only. The independent negative proof is
        # re-evaluated in full once in 'codes'. A standalone verify_bit.py
        # run without arguments additionally performs that negative check.
        doc=b.io.unbox(D/'binary.json.gz',b.BINARY)
        pairs={(u['i'],u['x'])for u in doc['rows']}
        expected={(i,q)for i in records if i in b.bw.RULES
                  for q in b.ls.pc.ps.alphabet(j,i)if b.bw.relation(i,q)}
        require(pairs==expected and len(pairs)==len(doc['rows']),'different positive set')
        menu=b.bw.menu()
        for u in doc['rows']:
            i=u['i']
            h=a|{i:u['x']}
            t=b.ls.pc.ps.model(j,h).jobs[0]
            require(u['result']['key']==menu[i],'not one key')
            b.sw.supplement(j,t,h,u)
        print('one bit, verified fixed candidates',len(menu),len(expected))
    else:
        try:
            runpy.run_path(sys.argv[0],run_name='__main__')
        except SystemExit as e:
            if e.code:
                raise
    require('highspy'not in sys.modules and 'bpy'not in sys.modules,'solver or live host')
    print('AUDITED '+json.dumps(sorted(reads)))


def check(label):
    stamp=time.perf_counter()
    job=[sys.executable,'-IB',str(Path(__file__).resolve()),'--isolated',label]
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    result=subprocess.run(job,cwd=D,capture_output=True,env=env)
    stream=result.stdout.decode('utf8','replace').splitlines()
    tail=stream[-1]if stream else ''
    ok=result.returncode==0 and tail.startswith('AUDITED ')
    return dict(check=label,seconds=round(time.perf_counter()-stamp,4),ok=ok,
                reads=json.loads(tail[8:])if ok else [],stdout=digest(result.stdout),
                result=(' '.join(stream[:-1])[:1100]if ok else
                    (result.stdout+result.stderr).decode('utf8','replace')[-1800:]))


def main():
    require(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize,'launch using Python -IB')
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument('--list',action='store_true')
    mode.add_argument('--full',action='store_true')
    mode.add_argument('--checks',nargs='+',choices=all_keys())
    mode.add_argument('--group',choices=list(GROUPS))
    mode.add_argument('--isolated',choices=all_keys(),help=argparse.SUPPRESS)
    cli.add_argument('--jobs',type=int,choices=(1,2,3,4),default=1)
    cli.add_argument('--out',type=Path,help='optional new report file')
    opt=cli.parse_args()
    if opt.isolated:
        return isolated(opt.isolated)
    if opt.list:
        print(json.dumps(GROUPS,indent=2))
        return
    manifest=inputs()
    if opt.out:
        require(not opt.out.exists(),'report exists')
    todo=(all_keys()if opt.full else GROUPS[opt.group].split()if opt.group else opt.checks or SHORT.split())
    require(len(todo)==len(set(todo)),'duplicate jobs')
    begin=time.perf_counter()
    rows=[]
    with futures.ThreadPoolExecutor(opt.jobs)as pool:
        tasks=[pool.submit(check,s) for s in todo]
        for job in futures.as_completed(tasks):
            receipt=job.result()
            rows.append(receipt)
            print(receipt['check'],receipt['seconds'],'OK'if receipt['ok']else receipt['result'],flush=True)
    n=sum(1 for r in rows if r['ok'])
    require(manifest==inputs(),'inputs changed')
    report=dict(passed=n,total=len(rows),seconds=round(time.perf_counter()-begin,4),jobs=opt.jobs,
                version=sys.version,manifest=manifest,checks=sorted(rows,key=lambda q:q['check']))
    print(n,'/',len(rows),report['seconds'],'s')
    if opt.out:
        with opt.out.open('x',encoding='utf8',newline='\n')as f:
            json.dump(report,f,ensure_ascii=True,sort_keys=True,indent=1)
            f.write('\n')
    require(n==len(rows),'recheck failed')


if __name__=='__main__':
    main()
