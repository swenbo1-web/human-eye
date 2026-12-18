"""Generate and recheck four topology comparison files on scratch copies."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import mesh_grid as mg
import several as ms
import phase_check as phases
import lab
from paths import HERE,need,save,read,loaded,verify,pin,sources_lock,verify_sources,ensure_isolated

SELECT=['P180v-smooth','X382v-base']


def submit(binary,w,case,v,T,P,base,key,held,expected,policy):
    w.mkdir()
    job=w/'payload.npz'
    with job.open('xb')as dst:
        np.savez_compressed(dst,source=base.astype('<f4'),faces=T.astype('<i4'),key=key,
                    held=held,expected=expected.astype('<f4'),ancestry=P)
    source=dict(arrays=pin(job),case=case,version=v,policy=policy)
    receipts=[]
    for k in ['build','cold']:
        req=save(w/(k+'_request.json'),source)
        proc=lab.batch(w,k,binary,HERE/'density_host.py',req['path'],req['sha256'],k)
        att=pin(w/(k+'.json'))
        obj=loaded(att)
        verify(obj['file'])
        need(obj['request']==req and obj['pid']==proc['pid'])
        receipts.append(att)
        source['opened']=att
    first,second=map(loaded,receipts)
    need(first['pid']!=second['pid']and first['file']==second['file']and len(second['readings'])==17)
    return dict(first=receipts[0],cold=receipts[1],file=first['file'],held=second['held'],
            loops=second['held_loops'],tested=len(second['readings']))


def run(root,sub):
    target=root/sub
    need(target.resolve().parent==root and not target.exists())
    target.mkdir()
    store=ms.io.unbox(HERE/'density.json.gz',phases.DENSITY)
    binary=read(root/'runtime/DEPLOY.json')['blender']
    seal=sources_lock([HERE/s for s in ['density_native.py','density_host.py','native_probe.py','mesh_grid.py']])
    order=save(target/'ORDER.json',dict(cases=SELECT,methods=seal,version=phases.DENSITY,blender=binary))
    data={row[0]:row for row in ms.cases()}
    receipts={}
    for name in SELECT:
        row=data[name]
        j=row[2]
        T,asc,P,exact,ni,proposed=mg.registered(row,'local2')
        a,n,w=ni
        for mode,z in [('N0',n[:,2].astype('f')),('N1',proposed)]:
            evidence=store['cases'][name]['local2'][mode]
            N=mg.state(a,z)
            need(mg.token(N)==evidence['world']and mg.token(z)==evidence['key'])
            held=j.protected[P].any(1)
            k=a.astype('f')
            k[:,2]=z
            code=name+'-'+mode
            info=submit(binary,target/code,name,code,T,P,a,k,held,N,order)
            print(code,info['held'],info['loops'],info['tested'],flush=True)
            receipts[code]=info
    verify_sources(seal)
    print(save(target/'SUMMARY.json',dict(order=order,cases=receipts)))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
