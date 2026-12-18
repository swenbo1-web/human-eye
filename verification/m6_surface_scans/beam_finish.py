"""Close the last two unresolved addresses after unblinding. Retain the two misses."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,read,loaded,need,save,sources_lock,verify_sources,ensure_isolated
import reprice_lamp as pre
import relief_exchange as ex
import pack

MID='d1da2c3641214ef540e3448123a670234334a0cbbe5672a31d215b55c3899cf1'


def finish(j,ans,key,i,reply,w,pool,view):
    v=pre.fit(j,ans,key,{i:reply},w,pool)
    gone=ex.fixed(v)
    v.probe[v.upper==0]=0
    v.probes(pre.stroke.encode(v.j,v.probe),v.probe)
    results,diag=ex.refine(v,steps=6)
    _,witness,y=results[-1]
    head=dict(id=i,answer=reply,details=diag,forced=gone)
    if diag[-1]['estimate']<.021:
        score=ex.exterior(j,v.answers,witness)
        need(score['upper_pm']<=pre.GY)
        return dict(head,witness=witness,status='excluded',bound=score)
    steps=[]
    op=ex.post.Issue(j,v.answers,key,view,3,'original')
    step=ex.try_nodes(v,y,op,steps,[991])
    need(step)
    return dict(head,attempts=steps,trial=step,status='constructed')


def run(root,dep,sub):
    need(sub.startswith('beam_edge_')and Path(sub).name==sub)
    out=root/sub
    out.mkdir()
    pre.rp.cones.runtime(dep)
    ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    rows=pre.ls.io.unbox(HERE/'repriced.json.gz',MID)['decisions']
    j,ans,key,t,rec,grid=pre.original()
    files=sources_lock([HERE/name for name in ('beam_finish.py','reprice_lamp.py','beam_queries.py',
       'radiance_price.py','relief_exchange.py','light_adjust.py','reilluminate.py')])
    view=ex.post.live(root,pre.CASE)
    plan=save(out/'PRIOR.json',dict(proofs=MID,files=files,revealed=True,scope='one_extra_actual_read_only'))
    states=pre.initial(j,ans,key,rec)
    final={}
    for i,answer,upper in pre.queries(t,grid):
        if upper>pre.GY and rows[str(i)]['checks'][-1]['upper_pm']>pre.GY:
            h=finish(j,ans,key,i,answer,rec,states,view)
            final[i]=save(out/(str(i)+'.json'),h)
            print(i,h['status'],h.get('bound',{}).get('upper_pm'),flush=True)
    verify_sources(files)
    seal=save(out/'DONE.json',dict(results=final,plan=plan))
    pack.export(out/'beam_edge.json.gz',dict(schema=1,units='metres',earlier=MID,source=seal['sha256'],
                  final={str(i):loaded(d)for i,d in final.items()}))
    return pin(out/'beam_edge.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
