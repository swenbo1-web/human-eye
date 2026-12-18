"""Cold Blender and Cycles validation of the 16-scalar exchange.

The owner re-opens the previous file as a control. These are the same
registered cameras; no new blind case and no editing of the source.
"""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,need,read,loaded,verify_sources,sources_lock,ensure_isolated
import numpy as np
import verify_exposures as ex
import relit_native as relit
import lamp_run
import bench


def group(root,verified,name):
    need(name.startswith('beam_native_')and Path(name).name==name)
    proof=pin(root/'EXPOSURES_RECHECK.json')
    need(proof['sha256']==verified)
    log=loaded(proof)
    need(log['sources'][-1]==ex.W and log['grid']['total']==log['grid']['replayed'])
    folder=root/name
    folder.mkdir()
    sources=sources_lock([HERE/f for f in ('native_probe.py','beam_native.py','verify_exposures.py',
        'later_native.py','relit_native.py','lamp_run.py','direct_lamp.py','lamp_solo.py','lamp_refine.py')])
    orig=pin(root/'x/prospect/native_W_001/SUMMARY.json')
    need(orig['sha256']==lamp_run.COLD)
    modes=relit.LIGHTS
    stamp=save(folder/'TEST.json',dict(files=sources,analysis=proof,old=orig,lights=modes,started_ns=time.time_ns()))
    a=ex.io.unbox(HERE/ex.vr.ls.X[0],ex.vr.ls.X[1])
    d=ex.vr.actuals()['X']
    target=loaded(read(root/'x/prospect/response_prospect/SEALED.json')['issued'])['cases']
    row=ex.checked_inputs()[-1]['cases']['swap']
    k=ex.CASE
    action=relit.store(folder,root/'x',k,row['result']['trial'],log['swap']['geometry'],a,d,
                       row['ids'],target,stamp,'swapped')
    base=loaded(orig)['results'][k]
    inputs=lamp_run.raw_files(base)
    inputs['alternative']=loaded(action)['stored']
    controls=lamp_run.take(root,folder/'cycle',inputs,lighting=modes)
    ref=loaded(loaded(read(root/'relit_001/SUMMARY.json')['results'][k]['scores'])['images'])
    y=loaded(loaded(controls)['images'])
    count=0
    for who in ('before','after','repeat','goal'):
        need(ref['states'][who]['smooth']==0 and y['states'][who]['smooth']==0)
        for tag,item in ref['photos'][who].items():
            need(np.array_equal(bench.rgba(item['file']),bench.rgba(y['photos'][who][tag]['file'])))
            count+=1
    verify_sources(sources)
    return save(folder/'SUMMARY.json',dict(stamp=stamp,action=action,comparison=controls,repeated=count))


if __name__=='__main__':
    ensure_isolated()
    print(group(Path(sys.argv[1]).resolve(),*sys.argv[2:]))
