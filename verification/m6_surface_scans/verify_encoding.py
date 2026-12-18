"""Recheck power-continuum results and test the precision reversal examples."""
from pathlib import Path
from fractions import Fraction as F
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import need,HERE,hashed,encoded,read,ensure_isolated,save
import sensor_projection as sp
import sensor_target as st
import code_budget as cb
import encoded_camera as ec
import verify_pixel as vp
from several import io

FILE='02c1935758c7c4b659836c4a46adaa41cf3a2cee95015bf0b58258c277a8d674'


def goal(z,h):
    u=z[5].copy()
    ids=h['nodes']
    need(sorted(set(ids))==ids and min(ids)>=0 and max(ids)<len(u))
    need(all(type(i)is int and abs(i)==1 for i in h['signs'])and len(ids)==len(h['signs']))
    u[ids,2]=np.asarray(u[ids,2]+.000007999*np.asarray(h['signs']),'<f4')
    need(np.array_equal(u.astype('<f4'),u))
    need(all(abs(F(v)-F(w))<=F(1,125000)for v,w in zip(u[:,2],z[5][:,2],strict=True)))
    return z[:-1]+(u,)


def examples():
    path=HERE/'QUANTIZED.json'
    need(hashed(path.read_bytes())==FILE)
    doc=read(path)
    need(doc['method']==vp.FILE and sorted(map(int,doc['cases']))==[8,9,10])
    return doc['cases']


def trial(B,bits,case,L):
    k=(1<<bits)-1
    p=F(case['power'])
    need(0<p<1)
    s=B.s
    reference=goal(s.row,case)
    sensor=sp.Sensor(reference,s.tables[2],s.view)
    ref=sensor.exposure(4,L)
    colors=[B.start,B.end,ref]
    val=ec.exact_codes(colors,L,p,k)
    if s.view=='front':
        need(val['gain']==case['gain'])
        need((val['gain']<0)==(bits in (8,9)))
    need(val['min_distance_to_half']>0)
    a,b,g,d=sp.energy(*colors)
    _,low=sp.stationary(g)
    need(low>d)
    # Continuous gain under the specified *physical* ratio uses
    # directed intervals for the two rational multiples of radicals.
    vals=ec.endpoints(colors,L,den=1<<53).astype(object)
    den=p.denominator*(1<<53)
    ampl=p.numerator*vals[:,0]+(p.denominator-p.numerator)*vals[:,1]
    gain_lo=sum(ec.gap(ampl[:,0],ampl[:,1]))
    need(gain_lo>0)
    val.update(bits=bits,power=case['power'],continuous_gain_lower_in_code_units=float(F(k*k*gain_lo,den*den)),
          target=hashed(reference[7].astype('<f4').tobytes()))
    return val


def verify():
    t0=time.perf_counter()
    row,y,L=sp.jobs()
    proofs=io.unbox(HERE/'pixel.json.gz',vp.FILE)['proof']
    estimates={}
    demos=examples()
    for v in sp.VIEW:
        sensor=sp.Sensor(row,y,v)
        B=st.Balance(sensor,2,L,4)
        proof=cb.budget(B,proofs[v])
        need(proof['first_proved']==15)
        disclosed=sensor.exposure(4,L)
        ctrl={k:ec.certify([B.start,B.end,disclosed],L,k)for k in range(8,17)}
        need(all(i['status']=='positive'for i in ctrl.values()))
        logs={k:trial(B,int(k),d,L)for k,d in demos.items()}
        print(v,proof['first_proved'],[r['gain']for r in logs.values()],flush=True)
        estimates[v]=dict(disclosed=ctrl,enclosure=proof,examples=logs)
    return dict(checks=estimates,seconds=time.perf_counter()-t0,inputs=[vp.FILE,FILE])


if __name__=='__main__':
    ensure_isolated()
    obj=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),obj))
