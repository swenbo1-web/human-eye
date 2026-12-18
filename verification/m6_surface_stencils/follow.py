"""Post-reveal incremental development. Sees frozen adaptive requests
and estimates only. No concealed geometry or answer labels in the subprocess.
"""
from pathlib import Path
import json,sys,gzip,hashlib,time,subprocess as sp
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))


def worker(how):
    import isolate, signed_fold as signed, plan
    actions={'original':plan.plan,'fold':signed.certify}
    if how in ('cone','blend','contour'):
        import cone_path
        actions['cone']=cone_path.certify
    if how in ('blend','contour'):
        import contour
        actions['blend']=contour.blend
        actions['contour']=contour.certify
    fn=actions[how]
    sys.addaudithook(isolate.no_more_files)
    isolate.send('ready')
    for line in sys.stdin.buffer:
        rows,box=json.loads(line)
        current={t:tuple(u)for t,u in zip(plan.K,rows)}
        limits=dict(zip(plan.K,box))
        t=time.perf_counter_ns()
        suggestion=fn(current,limits)
        isolate.send({'plan':suggestion,'ns':time.perf_counter_ns()-t})


def run(root,where,how):
    import judge as j
    where.mkdir()
    codes=['crosscheck.py','judge.py','follow.py','signed_fold.py','check_signed.py']
    if how in ('cone','blend','contour'):
        codes+=['cone_path.py']
    if how in ('blend','contour'):
        codes+=['contour.py']
    dig=lambda data: hashlib.sha256(data).hexdigest()
    def pins():
        return {name:dig((HERE/name).read_bytes())for name in codes}
    version=pins()
    start=j.save(where/'START.json',dict(method=how,extra=version,lock=j.LOCK))
    groups={}
    cfg=j.load(root/'TRANSFER_LOCK.json',j.LOCK)
    wire=[]
    results={}
    t0=time.perf_counter()
    with sp.Popen([sys.executable,'-IB',str(HERE/'follow.py'),'--worker',how],cwd=where,
                  stdin=sp.PIPE,stdout=sp.PIPE,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))as p:
        def read():
            line=p.stdout.readline()
            wire.append(b'<'+line)
            return json.loads(line)
        j.demand(read()=='ready')
        for group,(_,_,c,d)in j.PINS.items():
            sr=root/(group+'_read_001')
            seal=j.load(sr/'SEALED.json',d)['adaptive']
            rows=j.decode(sr,'adaptive',seal,c,cfg['versions'])[0]
            for k,r in rows.items():
                line=json.dumps([[r['points'][v]for v in j.ALL],r['survey']['limits']],
                                separators=(',',':')).encode()+b'\n'
                wire.append(b'>'+line)
                p.stdin.write(line)
                p.stdin.flush()
                j.demand(k not in results)
                answer=read()
                results[k]=answer
                if how=='original':
                    j.demand(answer['plan']==r['decision']['plan'])
            groups[group]=list(rows)
        p.stdin.close()
        j.demand(p.wait(timeout=60)==0 and pins()==version)
    secs=time.perf_counter()-t0
    def store(name,b):
        x=gzip.compress(b,mtime=0)
        with (where/name).open('xb')as f:
            f.write(x)
        return dig(x)
    v=dict(start=start,group=groups,pid=p.pid,exit=p.returncode,seconds=secs,
           wire=store('WIRE.gz',b''.join(wire)),
           results=store('OUTPUT.gz',json.dumps(results,sort_keys=True,separators=(',',':')).encode()))
    print(how,secs,len(results))
    print(j.save(where/'CLOSED.json',v))


if __name__=='__main__':
    if sys.argv[1]=='--worker':
        worker(sys.argv[2])
    else:
        run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
