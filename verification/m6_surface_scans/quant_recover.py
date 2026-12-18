"""The first host succeeded. Elapsed time belongs to the separate process receipt."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,read,loaded,HERE,verify_sources,ensure_isolated
import lab


def resume(folder):
    order=pin(folder/'PRIOR.json')
    prior=pin(folder/'init/IMAGES.json')
    clock=pin(folder/'init/quant.receipt.json')
    need(order['sha256']=='2992d3c977c5587c41ede415b69ee61865de7f5d24ca3f1351acdd2e6601f88d')
    need(prior['sha256']=='9647275198092a7c83611342e78d740a271683550a0c76efbe7b6d6f512934d3')
    need(clock['sha256']=='4692c40316aff30bf0cc3ad77f4a766c770625286399254784a4961ff69a3512')
    plan=loaded(order)
    verify_sources(plan['methods'])
    state=loaded(prior)
    host=loaded(clock)
    issued=loaded(state['original'])
    need(host['returncode']==0 and host['pid']==state['pid']and host['elapsed_s']>0)
    need(issued['plan']==order and issued['schedule']==plan['schedule'][0])
    note=save(folder/'RECOVERY.json',dict(method=pin(__file__),first=prior,clock=clock,plan=order,
         error="KeyError elapsed_s in owner log after verified init. Use the process receipt. Repeat had not started."))
    path=folder/'repeat'
    path.mkdir()
    nxt=dict(issued,phase='repeat',assets=state['assets'],schedule=plan['schedule'][1])
    receipt=save(path/'PLAN.json',nxt)
    binary=read(folder.parent/'runtime/DEPLOY.json')['blender']
    p=lab.batch(path,'quant',binary,HERE/'quant_host.py',receipt['path'],receipt['sha256'])
    elapsed=pin(path/'quant.receipt.json')
    proof=pin(path/'IMAGES.json')
    closing=loaded(proof)
    need(closing['original']==receipt and closing['pid']==p['pid'] and closing['arrays']==state['arrays'])
    need(loaded(elapsed)['pid']==p['pid']and loaded(elapsed)['returncode']==0)
    verify_sources(plan['methods'])
    return save(folder/'SUMMARY.json',dict(continuation=note,plan=order,
                cases=dict(init=dict(proof=prior,clock=clock),repeat=dict(proof=proof,clock=elapsed))))


if __name__=='__main__':
    ensure_isolated()
    print(resume(Path(sys.argv[1]).resolve()/'quant_photo_001'))
