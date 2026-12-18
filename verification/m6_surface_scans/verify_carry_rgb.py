"""Cross-check the two sparse streams from actual images and measure transfer drift."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated,hashed
import numpy as np
import verify_photos as vp
from verify_photos import unpack
import match_plates as mt
from verify_match import DATA

ARCHIVE='ddcbe9e379b16c887a17c6046431c813fd343901aa0b84a9eb0b1d13bb37a3b5'


def check(inputs,table):
    offset=unpack(inputs['offsets'],'<u4').astype('i8')
    a=unpack(inputs['all_values'],'<u2').reshape(-1,8).astype('i8')
    need(len(offset)==len(a) and max(offset)<640**2 and np.all(np.diff(offset)>0))
    need(np.all(np.any(a!=a[:,0,None],1))and a.max()<256)
    stages=[]
    young=inputs['entries']
    need(young['params']==table['params'])
    for i,r in enumerate((table,young)):
        idx,values=vp.recover(r)
        arr=a[:,i*4:i*4+4]
        need(r['roles']==['after','before','goal','repeat'])
        changed=np.flatnonzero(np.any(arr!=arr[:,0,None],1))
        need(np.array_equal(offset[changed],idx))
        stage=dict(zip(r['roles'],arr.T))
        for key,vec in stage.items():
            need(np.array_equal(vec[changed],values[key]))
        need(np.array_equal(stage['repeat'],stage['before']))
        stages.append(stage)
    old,new=stages
    diff={}
    for key in old:
        v=new[key]-old[key]
        diff[key]=dict(changed=int(np.count_nonzero(v)),squared=int(3*(v*v).sum()),
                       maximum=int(np.abs(v).max(initial=0)))
        need((diff[key]['changed']==0)==(table['frame'][key]==young['frame'][key]))
    need(diff['repeat']==diff['before'])
    scoring={}
    for name,t in (('original',old),('retained',new)):
        for met,s in (('goal',t),('previous',old)):
            scoring[name+'_'+met]=vp.effect(t['before'],t['after'],s['goal'])
    need(scoring['original_goal']==vp.sheet(table)['after_goal']and
         scoring['retained_goal']==vp.sheet(young)['after_goal'])
    return dict(frames=diff,measures=scoring)


def run(archive=ARCHIVE):
    inputs=vp.unbox(HERE/'carry_rgb.json.gz',archive)
    need(inputs['basis']==vp.ID)
    book=vp.unbox(HERE/'photos.json.gz',vp.ID)['groups']
    plans=vp.unbox(HERE/'reached.json.gz',DATA)['cases']
    cases={r[0]:r for r in mt.ms.cases()}
    out={}
    need(set(inputs['jobs'])=={'P180v-smooth','X382v-base'})
    for n,job in inputs['jobs'].items():
        orig=book['repeat_mix_001/128/'+n]
        need(job['inputs']==orig['ledger'])
        B,T,parent,g,hit=mt.product(cases[n],plans[n]['plan'])
        need({q+'_8'for q in job['series']}==set(orig['series']))
        for role,mat in [('after',B.R.y),('before',B.R.base),('goal',g),('repeat',B.R.base)]:
            s=job['states'][role]
            need(s['arrays']['world']==hashed(mat.astype('<f4').tobytes()))
            need(s['arrays']['faces']==hashed(T.astype('<i4').tobytes())and s['faces']==len(T))
            need(s['samples']==128 and s['seed']==42721 and s['scale']=='Raw')
            need(not s['shadow']and s['angle']==s['bounces']==s['smooth']==0)
        out[n]={t:check(q,orig['series'][t+'_8'])for t,q in job['series'].items()}
    n=sum(len(x)for x in out.values())
    need(n==18)
    signs={}
    for aim in ('goal','previous'):
        signs[aim]=sum((tag['measures']['original_goal']['gain']>0)==
                     (tag['measures']['retained_'+aim]['gain']>0)for v in out.values()for tag in v.values())
    return dict(views=out,rows=n,agreement=signs,archive=archive)


if __name__=='__main__':
    ensure_isolated()
    report=run()
    print(report['rows'],report['agreement'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),report))
