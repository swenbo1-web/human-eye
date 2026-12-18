"""Cold measurement of the precommitted 15 and one reserved measurement.

Only this experiment's CPU Blender reads the reference. A private receipt
allows later independent scoring. No consumer reads that receipt.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import need,pin,save,loaded,read
from response_host import open_one,info,stamps


def measure(folder,request):
    ref=request['reference']
    plan=loaded(request['calibration'])
    i=request['position']
    need(type(i)is int and str(i)in plan['items'])
    obj,state,native=open_one(ref['file'],ref['original'])
    ok=stamps(state)==ref['stamps'] and plan['registration']==ref['original']
    need(np.max(abs(state['world'].astype('d')-native))*1000<=.008)
    ids=[b for b,c in plan['prior']]+[i]
    need(len(ids)==len(set(ids))==16)
    actual=state['world'][ids,2].astype('d')
    ticks=np.rint(actual*2**20).astype('int64').tolist()
    last=ticks[-1]
    spec=plan['items'][str(i)]
    reason=None
    if not ok:
        reason='source_changed'
    elif ticks[:-1]!=[c for b,c in plan['prior']]:
        reason='prior_changed'
    elif abs(F(float(native[i,2]))-F(last,2**20))>F(15,2_000_000):
        reason='out_of_contract'
    response=None
    if reason is None:
        threshold=spec['relation']
        response=False if threshold is None else (last-threshold[1])*threshold[0]>=0
    signal=save(folder/'SIGNAL.json',dict(request=request['request'],compatible=response))
    after=stamps(info(obj))
    need(after==stamps(state))
    save(folder/'PRIVATE.json',dict(why=reason,locations=ids,ticks=ticks,depths_m=actual.tolist(),
         current=ref['file']['sha256'],calibration=request['calibration']['sha256'],outcome=signal['sha256'],
         state=after))


if __name__=='__main__':
    import bpy
    r,digest=sys.argv[sys.argv.index('--')+1:]
    f=Path(r).resolve(strict=True)
    need(bpy.app.background and pin(f)['sha256']==digest and f.name=='READ.json')
    need(f.parent.name.startswith('slot_'))
    measure(f.parent,read(f))
