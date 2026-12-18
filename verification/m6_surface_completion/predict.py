"""Isolated consumer of current observations and scalar uncertainty budgets."""
from pathlib import Path
import sys,time,os,collections
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import plate as p
import batch_solve

MODELS = dict(mean=('raw','mean'),constant=('raw','joint'),box=('relative','box'),
              relative=('relative','joint'),cautious=('cautious','joint'),triple=('triple','joint'))


def single(val,model,ch):
    tag,method=MODELS[model]
    g = p.Problem(val['z'],val['pitch'],val['radii'][tag])
    r = ch.construct(g,method)
    stamp = dict(model=method,result=r['result'],sites=r['sites'],forced_faces=r['forced_faces'],
                 upper=r['upper'],seconds=r['seconds'])
    if r.get('move'):
        stamp.update(move=r['move'],certificate=r['certificate'],shrink=r['shrink'])
    if r['proposals']:
        row = r['proposals'][0]
        stamp['solver'] = [row['status'],row['scale'],row['attempted'],list(row['first']['failed'])]
    return stamp


def solve(file,sha,out):
    import choose as ch
    p.require(sys.flags.isolated and sys.dont_write_bytecode)
    out.mkdir()
    reads = batch_solve.guarded(file)
    codes = {k:p.digest((HERE/(k+'.py')).read_bytes()) for k in
             ['predict','plate','certificate','gain','choose','batch_solve']}
    lock = p.save(out/'LOCK.json',dict(tasks=sha,studies=MODELS,codes=codes))
    items = p.read(file,sha)
    results,counts = {},collections.Counter()
    start = time.perf_counter()
    for k in sorted(items):
        val = items[k]
        p.require(set(val)=={'z','pitch','radii'})
        scores = {}
        for m in MODELS:
            score = single(val,m,ch)
            counts[(m,score['result'])]+=1
            scores[m]=score
        results[k]=scores
        if len(results)%800==0:
            print(len(results),'of',len(items),flush=True)
    elapsed = time.perf_counter()-start
    p.require(p.digest(file.read_bytes())==sha and reads=={file.name})
    for k,stamp in codes.items():
        p.require(stamp==p.digest((HERE/(k+'.py')).read_bytes()))
    release = dict(before=lock,versions=[sys.version.split()[0],p.np.__version__,ch.cl.__version__],
                   tasks=len(results),read=sorted(reads),duration=elapsed,
                   decisions=p.save(out/'DECISIONS.json',results))
    print(release,flush=True)
    print(p.save(out/'CLOSED.json',release))


if __name__=='__main__':
    solver,file,sha,folder=sys.argv[1:]
    sys.path.insert(1,solver)
    solve(Path(file).resolve(strict=True),sha,Path(folder))
