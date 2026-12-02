"""Bounded, private process lanes for experiments on already-frozen independent BVH work."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time


def check(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def bind(release, pin):
    entry=Path(release)/'admin/target_runtime_entry.py'
    check(hashlib.sha256(entry.read_bytes()).hexdigest()==pin['entry'],'launcher digest')
    launcher=runpy.run_path(str(entry))
    proof=launcher['validate_binding'](expected_python=sys.executable)
    sys.path.insert(0,proof['module_root'])
    identity,_=launcher['verify_imported_runtime'](proof)
    check(identity['source_sha256']==pin['source'] and len(identity['source_files'])==147,'installed identity')
    return identity


def working_set():
    if os.name!='nt':
        return None
    class Counters(ctypes.Structure):
        _fields_=[('cb',ctypes.c_ulong),('faults',ctypes.c_ulong)]+[
            (n,ctypes.c_size_t) for n in ('peak','current','pp','p','pnp','np','page','peakpage')]
    c=Counters()
    c.cb=ctypes.sizeof(c)
    ok=ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(c),c.cb)
    check(ok,'current working set')
    return c.current


def solve(meshes, tickets, deadline):
    from human_eye_plugin.surface_proximity import measure_surface_proximity, _ScanTreeCache
    start=time.perf_counter_ns()
    cpu=time.process_time_ns()
    def checkpoint(stage):
        if time.perf_counter_ns()>=deadline:
            raise TimeoutError(stage)
    cache={'__sealed_query_meshes__':True, _ScanTreeCache:_ScanTreeCache()}
    rows=[]
    for index,left,right in tickets:
        checkpoint('before_ticket')
        ts=time.perf_counter_ns()
        result=measure_surface_proximity(meshes[left],meshes[right],checkpoint,retain_exact_rank=True,_mesh_cache=cache)
        rows.append([index,left,right,result,time.perf_counter_ns()-ts])
    return rows,dict(pid=os.getpid(),start_ns=start,end_ns=time.perf_counter_ns(),cpu_ns=time.process_time_ns()-cpu)


def worker(plan_path):
    plan=json.loads(Path(plan_path).read_bytes())
    identity=bind(plan['release'],plan['installed'])
    from human_eye_foveated_renderer import MeshEntity3D
    # Load the same kernels before the readiness receipt for both pool widths.
    from human_eye_plugin import surface_proximity
    out=sys.stdout.buffer
    def send(value):
        out.write(encode(value)+b'\n')
        out.flush()
    send(dict(pid=os.getpid(),parent=os.getppid(),source=identity['source_sha256'],working_set=working_set()))
    for line in sys.stdin.buffer:
        job=json.loads(line)
        try:
            start=time.perf_counter_ns()
            check(job['source']==identity['source_sha256'],'job source')
            meshes={x['object_id']:MeshEntity3D.from_dict(x) for x in job['meshes']}
            rows,metrics=solve(meshes,job['tickets'],job['deadline'])
            send(dict(job=job['id'],rows=rows,metrics=dict(metrics,decode_mesh_ns=metrics['start_ns']-start,
                                                          working_set=working_set())))
        except Exception as exc:
            send(dict(job=job['id'],error=type(exc).__name__,detail=str(exc)[:200]))


def merge(tickets, messages):
    expected={i:(a,b) for i,a,b in tickets}
    check(len(expected)==len(tickets),'duplicate ticket')
    found={}
    for message in messages:
        for i,a,b,result,ns in message['rows']:
            check(i not in found and expected.get(i)==(a,b),'unknown, reordered endpoint or duplicate')
            found[i]=(result,ns)
    check(expected.keys()==found.keys(),'missing result')
    return [found[i] for i,_,_ in tickets]


class Pool:
    def __init__(self, plan_path, size, deadline):
        self.procs=[]
        self.handles=[]
        self.plan=json.loads(Path(plan_path).read_bytes())
        self.io=ThreadPoolExecutor(max_workers=size)
        self.seq=0
        self.closed=False
        start=time.perf_counter_ns()
        try:
            for _ in range(size):
                self.procs.append(subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),
                    '--worker',str(plan_path)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
            readers=[self.io.submit(p.stdout.readline) for p in self.procs]
            self.ready=[json.loads(f.result(timeout=max(.001,(deadline-time.perf_counter_ns())/1e9))) for f in readers]
            # On Windows a venv redirector may own the actual interpreter.
            import _winapi
            for reply,p in zip(self.ready,self.procs,strict=True):
                check((reply['pid']==p.pid or reply['parent']==p.pid) and p.poll() is None and
                      reply['source']==self.plan['installed']['source'],'worker handshake')
                self.handles.append(_winapi.OpenProcess(0x00100001,False,reply['pid']))
            self.start_ns=time.perf_counter_ns()-start
        except BaseException:
            self.close(abort=True)
            raise

    def query(self, lanes, geometry, deadline):
        self.seq+=1
        job_id=self.seq
        def exchange(p,pid,tickets):
            ids=dict.fromkeys(oid for _,a,b in tickets for oid in (a,b))
            doc=dict(id=job_id,source=self.plan['installed']['source'],deadline=deadline,tickets=tickets,
                     meshes=[geometry[oid].to_dict() for oid in ids])
            data=encode(doc)+b'\n'
            p.stdin.write(data)
            p.stdin.flush()
            raw=p.stdout.readline()
            reply=json.loads(raw)
            check(reply.get('job')==job_id and 'error' not in reply,'worker failure '+str(reply.get('error')))
            check(reply['metrics']['pid']==pid,'worker identity')
            reply['metrics'].update(tx_bytes=len(data),rx_bytes=len(raw))
            return reply
        check(len(self.procs)>=len(lanes),'pool width')
        futures=[self.io.submit(exchange,p,v['pid'],t) for p,v,t in zip(self.procs,self.ready,lanes) if t]
        try:
            return [f.result(timeout=max(.001,(deadline-time.perf_counter_ns())/1e9)) for f in futures]
        except BaseException:
            self.close(abort=True)
            raise

    def close(self,abort=False):
        if self.closed:
            return
        self.closed=True
        start=time.perf_counter_ns()
        import _winapi
        errors = []

        def stop_workers():
            for h in self.handles:
                try:
                    if _winapi.WaitForSingleObject(h,0)!=0:
                        _winapi.TerminateProcess(h,1)
                except OSError as err:
                    if _winapi.WaitForSingleObject(h,0)!=0:
                        errors.append(err)

        if abort:
            stop_workers()
        for p in self.procs:
            try:
                p.stdin.close()
            except BrokenPipeError:
                pass
            except OSError as err:
                errors.append(err)
        codes=[]
        for p in self.procs:
            try:
                codes.append(p.wait(timeout=10))
            except subprocess.TimeoutExpired as err:
                errors.append(err)
                stop_workers()
                if p.poll() is None:
                    p.kill()
                codes.append(p.wait(timeout=10))
            finally:
                p.stdout.close()
        self.io.shutdown(wait=True,cancel_futures=True)
        for h in self.handles:
            try:
                if _winapi.WaitForSingleObject(h,1000)!=0:
                    errors.append(TimeoutError('worker exit'))
            finally:
                _winapi.CloseHandle(h)
        self.close_ns=time.perf_counter_ns()-start
        self.returncodes=codes
        if errors:
            raise RuntimeError('worker cleanup') from errors[0]
        check(abort or not any(codes),'normal worker exit')


if __name__=='__main__' and sys.argv[1:2]==['--worker']:
    worker(sys.argv[2])
