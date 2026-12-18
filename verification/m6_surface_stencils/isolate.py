"""Test-side, in-memory worker. The estimator gets the 56 exterior heights
first. Only after its numerical answer is frozen does the planner see the draft.
"""
import sys, json, time, hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import surface as sf
import readout as rd
import plan
from patch import must


def send(obj):
    print(json.dumps(obj,separators=(',',':'),sort_keys=True),flush=True)


def get():
    return json.loads(sys.stdin.buffer.readline())


def no_more_files(name,args):
    if name in ('open','socket.connect','os.system','subprocess.Popen'):
        raise RuntimeError('closed worker')


def inputs(policy):
    for row in sys.stdin.buffer:
        ring=json.loads(row)
        must(len(ring)==56)
        known=dict(zip(sf.RING,ring))
        tar=time.perf_counter_ns()
        def probe(k):
            send({'measure':k})
            row=get()
            must(type(row)is int)
            return row
        ranges,tag,out=sf.estimate(known,probe,policy)
        q=dict(reason=out.reason,bands=list(out.considered),traces=out.extra,
               height=[[v.numerator,v.denominator,w.numerator,w.denominator]
                       for v,w in out.ranges.values()],
               coverage=tag,elapsed=time.perf_counter_ns()-tar)
        # Explicit coordinates serialized in the common order.
        must(not out.ranges or list(out.ranges)==sf.IN)
        q['limits']=None if not ranges else [ranges[p]for p in sf.K]
        send(q)
        if policy!='adaptive':
            continue
        msg=get()
        must(len(msg)==len(sf.K)and all(len(p)==3 for p in msg))
        points={p:tuple(v)for p,v in zip(sf.K,msg)}
        must(all(known[p]==points[p][2]for p in sf.RING))
        ta=time.perf_counter_ns()
        result=plan.plan(points,ranges)
        send(dict(plan=result,elapsed=time.perf_counter_ns()-ta))


if __name__=='__main__':
    must(sys.flags.isolated and sys.dont_write_bytecode and sys.flags.optimize==0)
    (policy,)=sys.argv[1:]
    must(policy in rd.METHODS)
    if policy in ('fixed4','fixed8'):
        rd.rules('bounds')
    if policy=='adaptive':
        rd.rules('schedule')
    # Lazy import inside NumPy is resolved before closing the input surface.
    sf.projector(tuple(sf.RING))
    __import__('numpy').nextafter(1.,2.)
    sys.addaudithook(no_more_files)
    send('ready')
    inputs(policy)
