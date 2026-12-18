"""Single-case consumer with a read audit, no Blender or source material."""
from pathlib import Path
import sys, time, os
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import plate as p


def guarded(file):
    reads = set()
    def audit(event,args):
        if event in ('socket.connect','subprocess.Popen','os.system'):
            raise RuntimeError('isolated solver')
        if event=='open' and isinstance(args[0],str):
            if args[0].endswith(('.json','.glb','.npz','.blend','.gz','.png','.csv')):
                f = Path(args[0]).resolve()
                if len(args)>1 and isinstance(args[1],str) and 'x' in args[1]:
                    return
                if f!=file:
                    raise RuntimeError('outside input')
                reads.add(f.name)
    sys.addaudithook(audit)
    return reads


def run(file,sha,outdir):
    from collections import Counter
    import choose as ch
    p.require(not outdir.exists() and sys.flags.isolated and sys.dont_write_bytecode)
    outdir.mkdir()
    reads = guarded(file)
    methods = {name:p.digest((HERE/(name+'.py')).read_bytes())
               for name in ('plate','choose','gain','certificate','batch_solve')}
    locks = dict(input=sha,methods=methods,models=['mean','box','joint'],
                 guarded=True,conservative=False)
    before = p.save(outdir/'BEFORE.json',locks)
    jobs = p.read(file,sha)
    result = {}
    counts = Counter()
    t0 = time.perf_counter()
    for key in sorted(jobs):
        b = p.Problem(**jobs[key])
        result[key] = {}
        for method in locks['models']:
            r = ch.construct(b,method)
            result[key][method] = r
            counts[method+'_'+r['result']] += 1
        if len(result)%300==0:
            print(len(result),counts,flush=True)
    elapsed = time.perf_counter()-t0
    p.require(p.digest(file.read_bytes())==sha and reads=={file.name})
    for name,stamp in methods.items():
        p.require(stamp==p.digest((HERE/(name+'.py')).read_bytes()))
    versions = dict(python=sys.version.split()[0],clarabel=ch.cl.__version__,numpy=p.np.__version__)
    summary = dict(versions=versions,seconds=elapsed,read=sorted(reads),before=before,
                   counts=dict(counts),entries=len(result),result=p.save(outdir/'OUTPUT.json',result))
    print(summary,flush=True)
    print(p.save(outdir/'CLOSED.json',summary))


if __name__=='__main__':
    lib,file,sha,out=sys.argv[1:]
    sys.path.insert(1,lib)
    run(Path(file).resolve(strict=True),sha,Path(out).resolve())
