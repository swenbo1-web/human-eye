"""Input-limited diagnostic, not a security sandbox.

Log local reads for reproducibility. Only registered snapshots, the specified
nominal chart, and this process' instrument payload may serve as scene data.
"""
import sys,os,time
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,pin,verify,loaded,save,ensure_isolated,need


def worker(root,dep,file,digest):
    files=set()
    def inspect(event,args):
        if event!='open' or not isinstance(args[0],(bytes,str)):
            return
        p=Path(os.fsdecode(args[0])).absolute()
        if p.is_relative_to(root)or p.is_relative_to(HERE):
            files.add(p.as_posix())
    sys.addaudithook(inspect)
    import relief_exchange as ex
    import lamp_refine
    import cones
    import lighting_sources as ls
    start=time.perf_counter()
    job=pin(file)
    need(job['sha256']==digest)
    entry=loaded(job)
    raw=loaded(entry['batch'])
    a=ls.io.unbox(HERE/ls.X[0],ls.X[1])
    k=entry['case']
    j=ls.pc.job(a,k)
    need(set(raw)=={k}and raw[k]['call']==entry['identity'])
    s,=raw[k]['answers']
    ids=raw[k]['ids']
    answers=dict(zip(ids,s['values'],strict=True))
    need(len(ids)==len(answers)==entry['count'] and all(type(x)is int for x in ids))
    need(s['source']==entry['source_digest']and s['side']==0)
    cones.runtime(dep)
    ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ex.post.live(root,k)
    result=lamp_refine.solve(j,answers,view)
    elapsed=time.perf_counter()-start
    checks=[]
    paths=sorted(files)
    for f in paths:
        p=Path(f)
        if p==file or p==Path(entry['batch']['path']) or p==HERE/ls.X[0]:
            continue
        if p.parent==HERE/'__pycache__'and p.suffix=='.pyc'and not p.exists():
            continue
        if p.is_relative_to(HERE)and p.suffix=='.py':
            continue
        if p.is_relative_to(root/'runtime')or p.is_relative_to(root/'x/prospect/intake_001'):
            continue
        if p.is_relative_to(root/'x/prospect/validation'):
            continue
        checks.append(f)
    save(file.parent/'OUTPUT.json',dict(signature=job,source=ls.X[1],case=k,ledger=paths,
               unusual=checks,elapsed_s=elapsed,ids=ids,outcome=result))
    print(result['status'],len(paths),len(checks))


if __name__=='__main__':
    ensure_isolated()
    worker(*(Path(p).resolve(strict=True)for p in sys.argv[1:4]),sys.argv[4])
