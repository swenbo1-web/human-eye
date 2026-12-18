"""New geometry and perturbations after signed-angle development. Each
post-selection action receives exactly the same current vertices and
the bounds computed using its own allowed queries.
"""
import sys,math,json,gzip,hashlib,subprocess as sp,time
from pathlib import Path
from types import FunctionType,SimpleNamespace
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import external_mesh
import surface as sf
import readout as rd
from patch import must,data,write,digest

TYPES=('pristine','flank','axis_null','ridge','pair','cut','joint','tiny')
ORDER=('adjusted','previous','signed_only','no_guard')


def injection(surface,kind,r,sign):
    def hill(t):
        u,v=rd.turn(t,-r)
        if max(abs(u),abs(v))<=2:
            def compact(a,b):
                return max(0,1-a*a-b*b)**2
            if kind=='ridge' or kind=='joint':
                return .385*max(0.,1-((4*u-v+1)/14)**2)**2*max(0.,1-((u+3*v-1)/10)**2)**2
            if kind=='pair' or kind=='tiny':
                return (.48 if kind=='pair'else .018)*(
                    compact((u-.8)/1.94,(v+.31)/2.7)-.88*compact((u+1.4)/1.85,(v-.24)/2.02))
            if kind=='cut':
                return -.506*compact((3*u+2*v-2)/8.71,(3*v-2*u-1)/4.72)
        if -4<=u<=-3 and -2<=v<=2:
            if kind=='flank':
                return .33*(1-v*v/8)**2*(1 if u==-3 else -.71)
            if kind=='axis_null'or kind=='joint':
                return .45*(u-3)*(u-4)*(v-3)*(v-4)*u*v/13440
        return 0.
    out={}
    for p,(x,y,h)in surface.items():
        a=hill(p)
        out[p]=(x,y,h if not a else sf.encode(h+sign*a*sf.U))
    return out


def setup(root,folder):
    import specimens as spec
    from patch import Patch
    folder.mkdir()
    file=root/'external_001'/'HEAD.json.gz'
    ref,=data(root/'external_001'/'SOURCE.json')['rows']
    must(ref['level']==4 and ref['quality']==6 and ref['limit']and ref['type']=='CATMULL_CLARK')
    topo,xyz=Patch.load(root/'external_001',ref)
    eye=external_mesh.orient([external_mesh.raw(file)['eyes'][0]])[0].astype('f8')
    x,z=eye[0],eye[2]
    targets=np.array([[0.,z+.059],[x+.016,z-.032],[x,z-.011]])
    camera=dict(coords=ref['base'],center=[0.,0.,0.],span=.270)
    pixels=256+targets*[512/.270,-512/.270]
    cfg=dict(locations={'M1':pixels.tolist()})
    select=FunctionType(spec.candidates.__code__,dict(spec.candidates.__globals__,REG=cfg))
    groups,registry=select(topo,xyz,ref,camera)
    cells={}
    private={}
    for region,parent in groups:
        name='M1_'+region+'_'+str(parent)
        grid=topo.grid(parent)
        cells[name]=xyz[grid].astype('<f4')
        rot=hashlib.sha256(('turn-'+name).encode()).digest()
        for k in TYPES:
            terms=[name,k,rot[0]%4,1 if rot[1]%2 else -1]
            key=digest(json.dumps(terms).encode())[:20]
            must(key not in private)
            private[key]=terms
    with (folder/'CLEAN.npz').open('xb')as f:
        np.savez_compressed(f,**cells)
    meta=dict(planned=24,eligible=len(cells),cases=len(private),input_hash=ref['file'],
              source=digest((root/'external_001'/'SOURCE.json').read_bytes()),
              cells=digest((folder/'CLEAN.npz').read_bytes()),
              key=write(folder/'PRIVATE.json',private),
              registry=write(folder/'REGISTRATION.json',dict(groups=registry,camera=camera,points=cfg)))
    print(meta,registry['direct'],flush=True)
    return write(folder/'FROZEN.json',meta)


def worker(how):
    import plan,contour,cone_path,isolate
    fn=dict(previous=plan.plan,adjusted=contour.certify,
            signed_only=cone_path.certify,no_guard=contour.certify)[how]
    how='unassisted' if how=='no_guard' else 'adaptive'
    if how=='adaptive':
        rd.rules('schedule')
    sf.projector(tuple(sf.RING))
    go=FunctionType(isolate.inputs.__code__,dict(isolate.inputs.__globals__,
                    plan=SimpleNamespace(plan=fn)))
    sys.addaudithook(isolate.no_more_files)
    isolate.send('ready')
    # Isolate.inputs sends the current 81 only if method == adaptive. Send it
    # in the control too, with only the envelope from the no-guard run.
    if how=='adaptive':
        go(how)
    else:
        for line in sys.stdin.buffer:
            ring=dict(zip(sf.RING,json.loads(line)))
            t=time.perf_counter_ns()
            limits,reason,r=sf.estimate(ring,None,'unassisted')
            x=dict(reason=r.reason,bands=list(r.considered),traces=r.extra,
                   height=[[a.numerator,a.denominator,b.numerator,b.denominator]for a,b in r.ranges.values()],
                   coverage=reason,elapsed=time.perf_counter_ns()-t)
            x['limits']=None if not limits else [limits[v]for v in sf.K]
            isolate.send(x)
            now=dict(zip(sf.K,map(tuple,isolate.get())))
            t=time.perf_counter_ns()
            props=fn(now,limits)
            isolate.send({'plan':props,'elapsed':time.perf_counter_ns()-t})


def roll(src,pin,folder,name):
    meta=data(src/'FROZEN.json',pin)
    ids=data(src/'PRIVATE.json',meta['key'])
    must(digest((src/'CLEAN.npz').read_bytes())==meta['cells'])
    with np.load(src/'CLEAN.npz',allow_pickle=False)as fd:
        maps={u:{p:sf.projected(v)for p,v in zip(sf.LOCAL,arr.reshape(-1,3))}
              for u,arr in fd.items()}
    folder.mkdir()
    pre=write(folder/'START.json',dict(source=pin,method=name))
    t=time.perf_counter()
    rows=[]
    results={}
    with (folder/'errors.log').open('xb')as log:
        with sp.Popen([sys.executable,'-IB',str(HERE/'challenge.py'),'--worker',name],cwd=folder,
                      stdin=sp.PIPE,stdout=sp.PIPE,stderr=log,
                      creationflags=getattr(sp,'CREATE_NO_WINDOW',0))as proc:
            def send(q):
                b=json.dumps(q,separators=(',',':')).encode()+b'\n'
                rows.append(b'>'+b)
                proc.stdin.write(b)
                proc.stdin.flush()
            def read():
                line=proc.stdout.readline()
                rows.append(b'<'+line)
                must(line,'challenge worker closed')
                return json.loads(line)
            try:
                must(read()=='ready')
                for key,(uid,kind,r,sign)in sorted(ids.items()):
                    pts=injection(maps[uid],kind,r,sign)
                    send([pts[p][2]for p in sf.RING])
                    obj=read()
                    if 'measure'in obj:
                        probe=tuple(obj['measure'])
                        must(name!='no_guard'and probe in rd.PROBES)
                        send(pts[probe][2])
                        obj=read()
                    must('height'in obj)
                    send([pts[p]for p in sf.K])
                    results[key]=dict(survey=obj,**read())
                proc.stdin.close()
                must(proc.wait(timeout=30)==0)
            finally:
                with (folder/'WIRE.gz').open('xb')as f:
                    f.write(gzip.compress(b''.join(rows),mtime=0))
    with (folder/'OUTPUT.gz').open('xb')as f:
        f.write(gzip.compress(json.dumps(results,sort_keys=True,separators=(',',':')).encode(),mtime=0))
    close=dict(start=pre,exit=proc.returncode,pid=proc.pid,cases=len(results),seconds=time.perf_counter()-t,
               wire=digest((folder/'WIRE.gz').read_bytes()),out=digest((folder/'OUTPUT.gz').read_bytes()))
    print(name,close,flush=True)
    return write(folder/'CLOSED.json',close)


def run(root,lock,dest):
    def check():
        reg=data(root/'CHALLENGE_LOCK.json',lock)
        for name,pin in reg['program'].items():
            must(digest((HERE/name).read_bytes())==pin,name)
    check()
    dest.mkdir()
    src=dest/'inputs'
    pin=setup(root,src)
    record={}
    for name in ORDER:
        record[name]=roll(src,pin,dest/name,name)
        check()
    print(write(dest/'FINISHED.json',dict(method=lock,inputs=pin,runs=record)))


if __name__=='__main__':
    if sys.argv[1]=='--worker':
        worker(sys.argv[2])
    else:
        run(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
