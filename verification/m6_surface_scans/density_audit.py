"""Independent chart audit on the original finite graph.

Every new address has a material stencil that is checked for positive
orientation and for cancellation on the entire paired boundary. An
unordered list of coordinates or areas does not establish ancestry.
"""
from pathlib import Path
from fractions import Fraction as F
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import stroke,mesh_grid as mg,mesh_account as ma,trajectory as tr
import lattice as lat
from paths import need


def mapping(T,parent,P,coarse,n):
    h=P.shape[1]
    need(h in (1,2,4)and T.min()>=0 and T.max()<len(P)and n<=len(P))
    need(len(parent)==len(T)and parent.min()>=0 and parent.max()<len(coarse))
    need(np.array_equal(P[:n],np.repeat(np.arange(n)[:,None],h,1)))
    need(P.max()<n and P.min()>=0 and (np.diff(P,axis=1)>=0).all())
    need(len(np.unique(P.view((np.void,P.itemsize*h)).ravel()))==len(P))
    need(np.all(np.bincount(T.ravel(),minlength=len(P))>0))
    tri=coarse[parent]
    parts=P[T]
    a,b,c=((parts==tri[:,i,None,None]).sum(2)for i in range(3))
    need(np.all(a+b+c==h))
    # Integral orientation in barycentric coordinates. Accumulated
    # child area multiplier equals one on every original triangle.
    det=(b[:,1]-b[:,0])*(c[:,2]-c[:,0])-(c[:,1]-c[:,0])*(b[:,2]-b[:,0])
    need((det>0).all()and np.all(np.bincount(parent,det,minlength=len(coarse))==h*h))
    # Within each face cancel shared internal edges. All unmatched
    # child edges must go forward on the three original sides.
    q=len(P)
    edges=np.stack([T,np.roll(T,-1,axis=1)],axis=2)
    ids=np.repeat(parent.astype('i8'),3)
    start,end=edges.astype('i8').reshape(-1,2).T
    r=np.minimum(start,end)
    s=np.maximum(start,end)
    need(int(len(coarse))*q*q<(1<<62))
    stamp=(ids*q+r)*q+s
    order=np.argsort(stamp)
    sorted_stamps=stamp[order]
    pair=sorted_stamps[1:]==sorted_stamps[:-1]
    need(not np.any(pair[:-1]&pair[1:]))
    both=np.flatnonzero(pair)
    need(np.all(start[order[both]]==end[order[both+1]]))
    active=order[~(np.r_[False,pair]|np.r_[pair,False])]
    retained=coarse[ids[active]]
    i,j=start[active],end[active]
    interval=0
    for k in (0,1,2):
        a=retained[:,k,None]
        b=retained[:,(k+1)%3,None]
        p=P[i]
        q0=P[j]
        on=np.all((p==a)|(p==b),1)&np.all((q0==a)|(q0==b),1)
        interval+=on.astype(int)
        need(np.all(((q0[on]==b[on]).sum(1)-(p[on]==b[on]).sum(1))>0))
    need(np.all(interval==1))
    # Check that all neighbouring parent triangles induce the *same*
    # descendant mesh on their common edge, not just the same endpoints.
    edges=np.stack([coarse,np.roll(coarse,-1,1)],axis=2).astype('i8')
    keys=(np.min(edges,2)*n+np.max(edges,2)).ravel()
    keys,count=np.unique(keys,return_counts=True)
    inside=set(keys[count==2].tolist())
    share,ct=np.unique(np.minimum(i,j)*q+np.maximum(i,j),return_counts=True)
    # Non-manifold or open original edges are compared by their original
    # multiplicities. The measured support separately requires two sides.
    u=P[share//q]
    v=P[share%q]
    bases=np.minimum(u[:,0],v[:,0]).astype('i8')*n+np.maximum(u[:,-1],v[:,-1])
    pos=np.searchsorted(keys,bases)
    need(np.array_equal(keys[pos],bases)and np.array_equal(count[pos],ct))
    return int(len(both))


def near(x):
    return np.asarray(x,dtype='<f4').astype('d')


def material(root,P):
    # independent accumulation, all terms dyadic on our input
    out=np.zeros((len(P),3))
    for column in P.T:
        out+=root[column]/P.shape[1]
    return out


def projection(t,d,u):
    # Conditioned on a single signed motion. Use determinants
    # at triangle corners rather than the moving-edge construction.
    w=ma.units(u)
    c=ma.units(abs(d))
    area=0
    for i,j,k in t.tolist():
        a,b,_=w[i].tolist()
        x,y,_=w[j].tolist()
        p,q,_=w[k].tolist()
        A=a*(y-q)+x*(q-b)+p*(b-y)
        need(A>0)
        area+=A*(int(c[i])+int(c[j])+int(c[k]))
    return area


def cosine(x,y,t):
    # Sign of (angle(y,t) - angle(x,t)), using exact integer products.
    dx=sum(a*b for a,b in zip(x,t))
    dy=sum(a*b for a,b in zip(y,t))
    if dx>=0>dy:
        return 1
    if dy>=0>dx:
        return -1
    diff=dx*dx*sum(i*i for i in y)-dy*dy*sum(i*i for i in x)
    return ((diff>0)-(diff<0))*(1 if dx>=0 else -1)


def normals(points,ids):
    arr=ma.units(points).astype(object)
    a,b,c=arr[ids].transpose(1,0,2)
    x,y,z=(b-a).T
    u,v,w=(c-a).T
    return list(zip(y*w-z*v,z*u-x*w,x*v-y*u))


def shape_test(a,b,t,tri,record):
    moved=np.any(a!=b,1)
    count=np.flatnonzero(moved[tri].any(1))
    ns=[normals(plane,tri[count])for plane in (a,b,t)]
    bad=[int(i)for i,x,y,r in zip(count,*ns,strict=True)if cosine(x,y,r)>0]
    need(len(bad)==record['worse']and bad[:6]==record['first_worse'])
    need(len(count)==record['changed_faces'])
    return len(bad)


def measure(p,d,part,rec,num):
    w=ma.units(abs(d))
    volume=projection(t=part,u=p,d=d)
    need(volume==rec['volume_six']and int(w.sum())==rec['absolute']and int(w.max())==rec['peak'])
    need(rec['over']==(sum(map(int,w))*1000>16*mg.UNIT))
    need(rec['scaled_over']==(rec['absolute']*1000*num>16*mg.UNIT*len(w)))
    need(int(np.sum(w!=0))==rec['moved'])


def chart(row,mode,item):
    key,role,j,ans,on,c,r,real=row
    fine=mg.registered(row,mode)
    T,parent,P,exact,physical,current=fine
    need(item['registry']==mg.token(P,T,parent))
    count=mapping(T,parent,P,j.tri,j.n)
    for original,v,raw in zip([j.xyz,on,real],exact,physical,strict=True):
        m=material(original,P)
        need(np.array_equal(v,m)and np.array_equal(near(m),raw))
    need(np.all(exact[0][:,:2]==exact[2][:,:2]))
    part=T[np.isin(parent,j.support)]
    xx,yy,tt=exact
    span=yy[:,2]-xx[:,2]
    root=np.abs(span[:j.n])
    need(np.all(j.sign*span==np.mean(root[P],axis=1)))
    need(np.all(root[j.locked]==0))
    need(item['root_cost']==int(ma.units(root).sum())and root.max()<=.0006)
    need(item['root_cost']*1000<=16*mg.UNIT)
    measure(xx,span,part,item['exact'],j.n)
    base,raw,t=physical
    for role,k in [('N0',raw[:,2].astype('<f4')),('N1',current)]:
        rec=item[role]
        delta=near(k.astype('d')-base[:,2])
        new=base.copy()
        new[:,2]=near(base[:,2]+delta)
        need(mg.token(k)==rec['key']and mg.token(new)==rec['world'])
        need(np.array_equal(new[:j.n],on))
        dk=k.astype('d')-base[:,2]
        d=new[:,2]-base[:,2]
        measure(base,d,part,rec,j.n)
        gap=np.maximum(abs(dk),abs(d))-abs(span)
        need(int(np.count_nonzero(gap>0))==rec['excess'])
        need(rec['max_excess']==ma.units(gap).max())
        if role=='N1':
            need(np.all(gap<=0))
        need(np.all(j.sign*d>=0)and np.all(d[j.locked[P].all(1)]==0))
        need(np.all(d[j.protected[P].any(1)]==0))
        shape_test(base,new,t,T,rec)
    return fine,count


def verify_group(row,fine,item):
    _,_,j,ans,on,center,r,t=row
    T,parent,P,ex,native,cap=fine
    z=native[0][:,2]
    a=[lat.integer(t)for t in z]
    links={}
    for index,w in item['flat'].items():
        index=int(index)
        verts=T[index].tolist()
        original=j.tri[parent[index]].tolist()
        fields=[]
        for u in original:
            rr=F(1,125000 if r[u]==.008 else 2000000)
            nom=F(float(center[u,2]))
            vals=[]
            for q,sign in [(nom-rr,1),(nom+rr,-1)]:
                val=np.float32(float(q))
                if sign*(F(float(val))-q)<0:
                    val=np.nextafter(val,np.float32(sign*np.inf))
                need(abs(F(float(val))-nom)<=rr)
                vals.append(float(val))
            fields.append(vals)
        need(len(w)==2)
        for l,weights in enumerate(w):
            total=[0,0,0]
            for state,coef in weights:
                need(0<=state<8 and coef>0)
                values={v:fields[i][(state>>(2-i))&1]for i,v in enumerate(original)}
                for i,v in enumerate(verts):
                    u=sum((F(values[h])for h in P[v]),F())/4
                    if l:
                        u=F(float(np.float32(float(u))))
                    total[i]+=coef*(u-F(float(z[v])))
            need(total[0]==total[1]==total[2])
        for u in verts:
            links.setdefault(u,set()).update(verts)
    done=[]
    for cluster in item['groups']:
        b=cluster['vertices']
        need(not set(done).intersection(b))
        covered={b[0]}
        while True:
            whole=set.union(*(links[h]for h in covered))
            if covered==whole:
                break
            covered=whole
        need(sorted(covered)==b and cluster['roots']==[i for i in b if i<j.n])
        cap0=min(lat.integer(abs(ex[0][i,2]-ex[1][i,2]))for i in b)
        terms=[j.sign*a[i]for i in b]
        blocks=lat.shift_ranges(terms,cap0)
        maximum=lat.floor_at(blocks,cap0)
        need(maximum==cluster['largest']and cap0==cluster['prior'])
        up=z[b]+j.sign*maximum/lat.GRID
        need(np.array_equal(near(up),up))
        need(np.array_equal(stroke.evaluate(z[b],up),up)and cluster['direct_key'])
        done.extend(b)
    need(set(done)==set(links))
    return len(item['flat'])
