"""Offline independent replay of the registered 9x9 research cases."""
import argparse, hashlib, json, sys, time
from pathlib import Path
from zipfile import ZipFile
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import score, sharp
from oracle import must, data

FILES = {'dev':'b54500561d94ea5b34e2489be0d698ac067cf08ae357e94e3e6f6db23a059edd',
         'head':'4c017f29195f80c7969097e47aefdd9c0349596b518d934ad99ddf7709b3d953'}


def checked(path,sha):
    content=path.read_bytes()
    must(hashlib.sha256(content).hexdigest()==sha,str(path))
    return content


def read_cases(archive,study):
    def read(name,sha):
        content=archive.read(study+'/'+name+'.json')
        must(hashlib.sha256(content).hexdigest()==sha,name)
        return json.loads(content)
    check=read('CHECKED',FILES[study])
    inputs=read('INPUTS',check['radii'])
    final=read('CLOSED',check['predictions'])
    lock=read('LOCK',final['before'])
    must(final['read']==['TASKS.json'] and lock['tasks']==inputs['jobs'])
    for key,sha in lock['codes'].items():
        checked(HERE/(key+'.py'),sha)
    for key,sha in check['source'].items():
        checked(HERE/key,sha)
    must(len(read('STATUS',inputs['status']))==inputs['planned'])
    samples=read('SAMPLES',inputs['samples'])
    labels=read('KEYS',inputs['key'])
    tests=read('TASKS',inputs['jobs'])
    res=read('DECISIONS',final['decisions'])
    actual=read('ACTUAL',check['actual'])
    must(len(tests)==inputs['cases']==final['tasks']==check['cases'])
    return check,samples,tests,labels,res,actual


def solved(tests,res):
    import predict,choose
    calls=0
    for key,item in sorted(tests.items()):
        for mode in predict.MODELS:
            z=predict.single(item,mode,choose)
            base=res[key][mode]
            for n in ('result','model','sites','forced_faces','move'):
                must(z.get(n)==base.get(n),str((key,mode,n)))
            calls+=1
    return calls


def main():
    par=argparse.ArgumentParser()
    par.add_argument('--study',choices=['head','dev','all'],default='all')
    par.add_argument('--quick',action='store_true')
    par.add_argument('--solve',action='store_true',help='also rerun the numerical search')
    par.add_argument('--lib',type=Path,help='optional trusted directory with scipy and clarabel')
    args=par.parse_args()
    if args.lib:
        sys.path.insert(1,str(args.lib.resolve(strict=True)))
    t=time.perf_counter()
    print('sharp',sharp.verify(data(HERE/'threshold.json',
          'f089b624b3e686cc75bffed7d64f93812755ff7f71ff8f77577bb941c585f8f4')),flush=True)
    buf=HERE/'trials.zip'
    checked(buf,'84916d043e3b8aaa6c766e534082faeb90f280deb72922f0abbd0b21fd4d546e')
    with ZipFile(buf)as bag:
        lock=bag.read('HEADS_LOCK.json')
        must(hashlib.sha256(lock).hexdigest()=='5a48af503416a8dde24a22fc067405f0cd23c4231dcceeb448d0465ab68efcd9')
        for name,sha in json.loads(lock)['files'].items():
            checked(HERE/name,sha)
        for fam in FILES:
            if args.study not in (fam,'all'):
                continue
            check,samples,tasks,labels,res,actual=read_cases(bag,fam)
            if args.solve:
                print('deterministic core results',fam,solved(tasks,res),flush=True)
            if not args.quick:
                out=score.audit(samples,tasks,labels,res)
                must(check['counts']==out['counts'] and actual==out['items'],fam+' full replay')
            cnt=check['counts']
            for mode in score.KEY:
                a=cnt['changed/'+mode]
                print(fam,mode,a.get('construct',0),a.get('qualified',0),
                      a.get('with_cover',0),cnt['control/'+mode].get('construct',0))
            print('with inner-box impossibility',check['yes_proven_box_no'],flush=True)
    print('verified',('digests' if args.quick else 'all requested cases'),time.perf_counter()-t)


if __name__=='__main__':
    main()
