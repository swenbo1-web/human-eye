"""Convert numerical suggestions into a portable integer certificate."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shadow_fit as sf,shadow_tangent as st,shadow_proof as cert
from paths import need,HERE,pin,save,sources_lock,ensure_isolated,verify_sources,encoded,hashed
import pack
import numpy as np


def read(f):
    with np.load(f,allow_pickle=False)as z:
        v={k:z[k]for k in z if not k.startswith('key')}
        v['support']={int(k[3:]):z[k]for k in z if k.startswith('key')}
    return v


def ticks(a):
    return np.rint(a*cert.K).astype(np.int64)


def blob(a):
    return pack.frame(a,'<i8')


def vertex(a):
    t=ticks(a)
    t[np.arange(len(t)),np.argmax(t,axis=1)]+=cert.K-t.sum(1)
    return pack.frame(t,'<u4')


def convert(d,m):
    sf.simplex=st.simplex
    err,costs=sf.deficit(d,m)
    need(err.min()>0)
    co=ticks(sf.unpack(m['coefficients']))
    for i in range(d['dst'].max()+1):
        ids=d['dst']==i
        a,b=np.argwhere(ids)[0]
        co[a,b]-=co[ids].sum(0)
    pair=d['share']@sf.unpack(m['shift'])@d['share'].T
    ld=[]
    for i,z in d['faces'].items():
        u=z['U']
        ld.append(z['base']+u@sf.unpack(m['support'][i])@u.T)
    def symmetric(x):
        return ticks((x+x.swapaxes(-1,-2))*.5)
    return dict(branch=m['branch'].tolist(),transfers=blob(co),pair=blob(symmetric(pair)),
        regular=blob(ticks(sf.unpack(m['regular']))),partial=blob(symmetric(np.array(ld))),
        vertices={str(k):vertex(v['p'])for k,v in costs.items()},gram=blob(symmetric(m['gram'])),
        signs=blob(np.maximum(0,ticks(m['active']))))


def layout(row,data):
    ratios=np.maximum(.001,abs(np.array([.1,.04,1.])@(
           sf.ms.trial(row,False).n-sf.ms.trial(row,False).w).T))
    for i,z in data['faces'].items():
        ratios[i]=z['ratio']
    faces,_=sf.mb.edges(row,sf.ANCHOR,False)
    return dict(ratios=np.rint(1.e12*ratios).astype(np.int64).tolist(),anchor=sf.ANCHOR,
                split=data['cuts'].tolist(),rays=hashed(encoded(sf.rs.horizon(faces,3))))


def run(q,d):
    need(d.parent==q and d.name.startswith('irradiance_'))
    d.mkdir()
    files=[q/f'envelope_{i:03}'/f'raw_{j}.npz'for i,j in [(2,10),(3,11),(4,9),(5,10)]]
    lock=sources_lock([HERE/x for x in ('shadow_pack.py','shadow_fit.py','shadow_tangent.py',
                                'shadow_search.py','shadow_try.py','shadow_proof.py')])
    base=save(d/'INPUTS.json',dict(inputs=list(map(pin,files)),sources=lock))
    t=time.perf_counter()
    row=next(r for r in sf.ms.cases()if r[0]=='P171v-smooth')
    data=sf.prep()
    tree=layout(row,data)
    tree['leaves']=[]
    for f in files:
        part=convert(data,read(f))
        tree['leaves'].append(part)
        save(d/(f.parent.name+'.json'),part)
        print(f.parent.name,'converted',round(time.perf_counter()-t,2),flush=True)
    ctx=cert.prepare(row,tree)
    print('terms',round(time.perf_counter()-t,2),flush=True)
    result=[]
    for claim in tree['leaves']:
        value=cert.branch(ctx,tree,claim)
        print(value,'elapsed',round(time.perf_counter()-t,2),flush=True)
        result.append(value)
    verify_sources(lock)
    end=save(d/'CHECKED.json',dict(plan=base,checks=result,seconds=time.perf_counter()-t))
    f=d/'shadow.json.gz'
    pack.export(f,dict(schema=1,units='metres',case=row[0],width=3,known=False,proof=tree,summary=end['sha256']))
    return pin(f)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    print(run(q,q/sys.argv[2]))
