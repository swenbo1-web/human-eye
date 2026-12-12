"""Full-atlas errors of signed rightward and downward RGB differences.
Unchanged and exact regions contribute zero but count in the denominator.
UV and material boundaries are separate readouts, not eligibility metrics.
"""
import numpy as np


def grid(old,target,new):
    assert old.shape==target.shape==new.shape and old.dtype==target.dtype==new.dtype==np.uint8
    h,w,d=old.shape
    assert d==3
    touched=np.any(new!=old,axis=2)
    any_error=touched|np.any(old!=target,axis=2)
    names=['stationary','boundary','interior']
    output={}
    for axis,(dy,dx) in [('horizontal',(0,1)),('vertical',(1,0))]:
        left=np.s_[:h-dy,:w-dx]
        right=np.s_[dy:,dx:]
        contact=np.add(touched[left],touched[right],dtype=np.uint8)
        counts=np.bincount(contact.ravel(),minlength=3).tolist()
        y,x=np.nonzero(any_error[left]|any_error[right])
        groups=contact[y,x]
        first=[m[y,x].astype(np.int32) for m in (old,new,target)]
        second=[m[y+dy,x+dx].astype(np.int32) for m in (old,new,target)]
        a,b,t=[q-p for p,q in zip(first,second)]
        before,after=abs(a-t),abs(b-t)
        gain=after-before
        net=gain.sum(axis=1)
        area={}
        for idx,key in enumerate(names):
            match=groups==idx
            area[key]=dict(all_edges=counts[idx],nonzero_support=int(match.sum()),
                before=int(before[match].sum()),after=int(after[match].sum()),
                before_rgb=before[match].sum(axis=0).tolist(),after_rgb=after[match].sum(axis=0).tolist(),
                increased=int((net[match]>0).sum()),decreased=int((net[match]<0).sum()),
                any_channel_increased=int((gain[match]>0).any(axis=1).sum()),
                max_l1_growth=int(net[match].max(initial=0)),max_channel_growth=int(gain[match].max(initial=0)))
        touched_edges=[]
        for i in range(len(x)):
            touched_edges.append(dict(from_xy=[int(x[i]),int(y[i])],to_xy=[int(x[i]+dx),int(y[i]+dy)],
                category=names[groups[i]],old=a[i].tolist(),now=b[i].tolist(),truth=t[i].tolist(),
                error_change=gain[i].tolist(),l1_growth=int(net[i])))
        output[axis]={"partition":area,"every_nonzero_support_edge":touched_edges,
            "omitted_both_exact_stationary":int(sum(counts)-len(x)),
            "edges_with_any_channel_increase":[z for z in touched_edges if max(z["error_change"])>0]}
    def merge(rows):
        return {k:(max(row[k] for row in rows) if k.startswith('max_')
                   else np.sum([row[k] for row in rows],axis=0).tolist()) for k in rows[0]}
    parts={key:merge([z['partition'][key] for z in output.values()]) for key in names}
    total=merge(list(parts.values()))
    assert total["all_edges"]==h*(w-1)+w*(h-1)
    assert parts["stationary"]["before"]==parts["stationary"]["after"]
    return {"unit":"sum of RGB8 absolute errors of signed neighbour differences",
            "orientation":"top left origin, each right/down edge once, no wrapping",
            "all":total,"partition":parts,"axes":output,"passes":total['after']<=total['before']}


def sample(image,position):
    """Bilinear interpolation of encoded RGB values for a descriptive seam diagnostic only."""
    h,w=image.shape[:2]
    p=position*np.array([w,h])-.5
    x,y=np.floor(p).astype(int)
    total=np.zeros(3)
    for i in (x,x+1):
        for j in (y,y+1):
            weight=max(0,1-abs(i-p[0]))*max(0,1-abs(j-p[1]))
            if weight>0:
                if not (0<=i<w and 0<=j<h):
                    return None
                total+=weight*image[h-1-j,i]
    return total


def seams(registry,old,truth,new,assigned):
    with np.load(registry,allow_pickle=False) as src:
        faces,uv,mat=src["faces"],src["uv"].reshape(-1,3,2),src["materials"].ravel()
    assert len(faces)==len(uv)==len(mat)
    assigned=set(assigned)
    needed={tuple(sorted((int(faces[i,k]),int(faces[i,(k+1)%3])))):[] for i in assigned for k in range(3)}
    if needed:
        local=np.fromiter({v for pair in needed for v in pair},int)
        for i in np.flatnonzero(np.isin(faces,local).sum(axis=1)>=2):
            for k in range(3):
                p,q=int(faces[i,k]),int(faces[i,(k+1)%3])
                key=min(p,q),max(p,q)
                if key in needed:
                    a,b=uv[i,k],uv[i,(k+1)%3]
                    needed[key].append((int(i),np.array([a,b] if p<q else [b,a],float)))
    rows=[]
    count=dict(internal=0,assignment_border=0,unpaired_or_nonmanifold=0,old_uv_seams=0,old_material_seams=0)
    for edge,uses in sorted(needed.items()):
        row={"native_edge":edge,"faces":[i for i,_ in uses]}
        if len(uses)!=2:
            count['unpaired_or_nonmanifold']+=1
            row["unknown"]="no unique opposite face"
            rows.append(row)
            continue
        (i,left),(j,right)=uses
        border=(i in assigned)!=(j in assigned)
        uv_seam=not np.array_equal(left,right)
        mat_seam=bool(mat[i]!=mat[j])
        count["assignment_border" if border else "internal"]+=1
        count["old_material_seams"]+=int(mat_seam)
        count["old_uv_seams"]+=int(uv_seam)
        if not (border or uv_seam or mat_seam):
            continue
        row.update(uv=[left.tolist(),right.tolist()],assignment_border=border,uv_seam=uv_seam,material_seam=mat_seam)
        if mat_seam:
            row["unknown"]="other original material"
        else:
            tests=[]
            for t in (0.,.25,.5,.75,1.):
                a,b=((1-t)*p+t*q for p,q in (left,right))
                values=[(sample(ai,a),sample(bi,b)) for ai,bi in (
                    (old,old),(new if i in assigned else old,new if j in assigned else old),(truth,truth))]
                if any(v is None for pair in values for v in pair):
                    tests.append({"t":t,"unknown":"outside texture"})
                else:
                    ga,gb,gt=[x-y for x,y in values]
                    tests.append(dict(t=t,prior=ga.tolist(),trial=gb.tolist(),target=gt.tolist(),
                        before_l1=float(abs(ga-gt).sum()),after_l1=float(abs(gb-gt).sum())))
            row["samples"]=tests
        rows.append(row)
    return {"counts":count,"edges":rows,"scope":"all edges touching a material-reassigned face, ordered by source vertex pair",
            "sample_limit":"five checks in interpolated encoded RGB8 units per edge, no conclusion for unsampled locations, normals or actual lighting"}


def selfcheck():
    rng=np.random.default_rng(527)
    for h,w in ((1,1),(3,4),(18,9)):
        old,target,trial=[rng.integers(0,256,(h,w,3),dtype=np.uint8) for _ in range(3)]
        target[::2]=old[::2]
        trial[:,::3]=old[:,::3]
        measured=grid(old,target,trial)
        for key,arr in [('before',old),('after',trial)]:
            q=arr.astype(int)-target.astype(int)
            expected=sum(int(abs(np.diff(q,axis=axis)).sum()) for axis in (0,1))
            assert measured['all'][key]==expected
    assert not grid(old,old,trial)['passes']
    assert grid(old,target,old)['passes']
    return "complete right/down integer difference tested against numpy.diff"
