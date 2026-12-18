"""Reopen the actually stored corners for the two counting counterexamples."""
from pathlib import Path
from fractions import Fraction as F
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import density_native as dn
import native_probe as pr
import match_proof as mp
from match_proof import mt,mg,rc,da,need
from paths import save,loaded,HERE,pin,read,sources_lock,verify_sources,ensure_isolated


def plans(name,row):
    orig=mt.it.cr.rs.assemble(row)
    R=mt.rb.bounds(orig,row[3],'combined')
    b=mt.b.Board(R)
    p=mt.SPECIAL[name]
    face=b.faces[p]
    root=mp.witness(R,face,name)
    for mid in b.mid[p]:
        w,expected=mp.failures(R,p,root,mid)
        if not w:
            continue
        sel,T,parent,_,_=b.emit([mid],True)
        P=R.P[sel]
        order=np.nonzero(parent==p)[0]
        need(len(order)==2 and T.max()==R.j.n)
        pairs=[('adverse',root,w)]
        if name.startswith('P221'):
            other=dict(root)
            other[1318]=R.mean[1318]+R.radius[1318]
            pairs.append(('adjacent',other,[]))
        source=R.base[sel]
        motion=R.y[sel]
        key=source.astype('<f4')
        key[:,2]=R.key[sel]
        outputs={}
        for key_name,heights,fail in pairs:
            raw=row[7].copy()
            for index,z in heights.items():
                raw[index,2]=z/rc.S
                need(z==rc.component(raw[index,2]))
            for i,tick in row[3].items():
                need(round(F(float(raw[i,2]))*2**20)==tick)
            need(np.abs(raw[:,2]-row[2].target[:,2]).max()<=.000008)
            goal=mg.xyz(mg.interpolate(raw,P))
            need(np.array_equal(goal[:,:2],source[:,:2]))
            if key_name=='adverse':
                need(rc.component(goal[-1,2])==expected[mid])
            outputs[key_name]=goal,fail
        yield str(p)+'-'+str(mid),P,T,source,key,motion,outputs,R.j.protected[P].any(1),order


def extract(xyz,t):
    # All coordinates below are dyadic, so no subtraction or cross product
    # is evaluated at float precision.
    v=[[int(F(float(y))*2**149)for y in xyz[i]]for i in t]
    return mp.chord_vectors(v,(0,1,2))


def angle(a,b):
    d=sum(x*y for x,y in zip(a,b))
    x=mp.chord_vectors([(0,0,0),a,b],(0,1,2))
    return math.degrees(math.atan2(math.sqrt(float(F(sum(v*v for v in x),d*d))),1 if d>=0 else -1))


def signs(x,y,g,T,order):
    results=[]
    for i in order:
        t=T[i]
        a,b,c=[extract(z,t)for z in (x,y,g)]
        results.append(dict(face=int(i),vertices=t.tolist(),sign=da.cosine(a,b,c),
                            delta_degrees_display=angle(b,c)-angle(a,c)))
    return results


def check_native(w,native,base,end,t):
    data=loaded(native['cold'])
    with np.load(w/'payload.npz',allow_pickle=False)as f:
        before=f['source']
        after=f['expected']
        T=f['faces']
    need(np.array_equal(T,t)and np.array_equal(before,base) and np.array_equal(after,end))
    for state,xyz in [('0.0',before),('1.0',after)]:
        sig=pr.stamps(dict(world=xyz,faces=T))
        need(sig.items()<=data['readings'][state]['stamps'].items())
    return before,after,T


def run(root,sub):
    out=root/sub
    need(out.resolve().parent==root)
    out.mkdir()
    sources=sources_lock([HERE/s for s in ('cold_corner.py','match_proof.py','density_host.py',
                                 'native_probe.py','density_native.py','match_plates.py')])
    data={r[0]:r for r in mt.ms.cases()}
    blender=read(root/'runtime/DEPLOY.json')['blender']
    contract=save(out/'PLAN.json',dict(controls=mt.SPECIAL,methods=sources,
                        matched=pin(root/'MATCH_RECHECK.json')))
    book={}
    for name in mt.SPECIAL:
        for code,P,T,a,k,y,pairs,held,order in plans(name,data[name]):
            folder=out/code
            folder.mkdir()
            action=dn.submit(blender,folder/'fixed',name,'fixed',T,P,a,k,held,y,contract)
            before,after,stored=check_native(folder/'fixed',action,a,y,T)
            goals={}
            for identity,(g,failed) in pairs.items():
                truth=dn.submit(blender,folder/identity,name,identity,T,P,g,g.astype('<f4'),
                                np.ones(len(g),bool),g,contract)
                goal,_,_=check_native(folder/identity,truth,g,g,T)
                facts=signs(before,after,goal,stored,order)
                need([i for i,z in enumerate(facts)if z['sign']>0]==failed)
                goals[identity]=dict(file=truth,rows=facts)
                print(name,code,identity,[x['sign']for x in facts],flush=True)
            book[code]=dict(label=name,action=action,goals=goals)
    verify_sources(sources)
    print(save(out/'SUMMARY.json',dict(policy=contract,cases=book)))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
