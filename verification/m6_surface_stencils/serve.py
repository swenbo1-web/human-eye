"""Local, test-only subprocess harness. No private filename passed to the worker."""
from pathlib import Path
import json,sys,subprocess as sp,os,time,gzip,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from patch import must,data,digest,write
from specimens import stream
import surface as sf
import readout as rd

SOURCE=['isolate.py','serve.py','specimens.py','patch.py','surface.py','readout.py','plan.py',
        'stroke.py','schedule.json.gz','bounds.json.gz','sample.py']


def codes():
    return {s:digest((HERE/s).read_bytes())for s in SOURCE}


def one(method,src,seal,folder):
    must(digest((src/'FROZEN.json').read_bytes())==seal)
    folder.mkdir()
    start=time.perf_counter()
    pre=write(folder/'START.json',dict(input=seal,source=codes(),method=method))
    wire=[]
    events=[]
    answers={}
    extra=0
    with (folder/'errors.log').open('xb')as log:
        with sp.Popen([sys.executable,'-IB',str(HERE/'isolate.py'),method],
                      cwd=folder,stdout=sp.PIPE,stdin=sp.PIPE,stderr=log,
                      creationflags=getattr(sp,'CREATE_NO_WINDOW',0))as child:
            def tx(message):
                line=json.dumps(message,separators=(',',':')).encode()+b'\n'
                wire.append(b'>'+line)
                child.stdin.write(line)
                child.stdin.flush()
            def rx():
                line=child.stdout.readline()
                wire.append(b'<'+line)
                must(line,'worker exited')
                return json.loads(line)
            try:
                must(rx()=='ready')
                # Each worker sees an anonymous permutation, no source keys or truth.
                for k,points in stream(src):
                    origin=len(wire)
                    tx([points[p][2]for p in sf.RING])
                    ask=[]
                    q=rx()
                    while 'measure'in q:
                        site=tuple(q['measure'])
                        must(site in rd.PROBES and len(ask)<rd.METHODS[method]and site not in ask)
                        ask.append(site)
                        tx(points[site][2])
                        q=rx()
                    must(list(map(list,ask))==q['traces'])
                    extra+=len(ask)
                    result={'survey':q}
                    first=len(wire)
                    if method=='adaptive':
                        tx([points[p]for p in sf.K])
                        result.update(rx())
                    events.append([k,origin,first,len(wire)])
                    answers[k]=result
                child.stdin.close()
                must(child.wait(timeout=60)==0)
            finally:
                with (folder/'WIRE.gz').open('xb')as f:
                    f.write(gzip.compress(b''.join(wire),mtime=0))
    must(len(answers)==data(src/'FROZEN.json',seal)['cases'])
    result=json.dumps(answers,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    content=gzip.compress(result,mtime=0)
    with (folder/'OUTPUT.gz').open('xb')as f:
        f.write(content)
    state=data(folder/'START.json',pre)
    must(state['source']==codes())
    summ=dict(pid=child.pid,exit=child.returncode,plan=method=='adaptive',cases=len(answers),
              probes=extra,request=pre,output=digest(content),wire=digest((folder/'WIRE.gz').read_bytes()),
              slots=write(folder/'SPANS.json',events),seconds=time.perf_counter()-start,
              stdout_lines=len(wire),method=method)
    print(summ,flush=True)
    return write(folder/'CLOSED.json',summ)


if __name__=='__main__':
    source,seal,dest=sys.argv[1:]
    area=Path(dest)
    area.mkdir()
    # Separate workers. No alternate strategy is run until the primary results are fixed.
    records={k:one(k,Path(source),seal,area/k)for k in rd.METHODS}
    print(write(area/'SEALED.json',records))
