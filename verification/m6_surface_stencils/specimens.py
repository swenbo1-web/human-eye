"""Operator side only. Register targets in material coordinates, then create
blinded copies. The numerical reader does not import this file.
"""
from pathlib import Path
import numpy as np
import hashlib,json,sys,math,gzip,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from patch import Patch, must, data, write, digest
import readout as rd
import surface as sf
from stroke import TRI

KINDS=('clean','wide','offset','opposed','low','rim','alias','alias_wide')
SHAPES=('wide','offset','opposed')
HERE=Path(__file__).resolve().parent
C=HERE.parent/'m6_surface_completion'
REG=data(C/'heads.json')
IDS=REG['types']
PIXELS=60
MAX_PER=8


def square_area(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def front(points):
    # Every possible triangle of each convex quad in the affected local area.
    return min(square_area(*(points[v]for v in t))for t in TRI)>0


def ray_bounds(xyz,topo):
    # Quads are tested on the two halves of diagonal 02 for registration only.
    q=xyz[topo.faces][:,:,[0,2]]
    return q.min(axis=1),q.max(axis=1)


def frontmost(xyz,topo,loc,bbox):
    lo,hi=bbox
    ids,=np.nonzero((lo[:,0]<=loc[0])&(lo[:,1]<=loc[1])&(hi[:,0]>=loc[0])&(hi[:,1]>=loc[1]))
    if not len(ids):
        return []
    q=xyz[topo.faces[ids]].astype(np.float64)
    vals=q[:,:,[0,2]]-loc
    depths=-q[:,:,1]
    hits=[]
    for t in [(0,1,2),(0,2,3)]:
        v=vals[:,t]
        a,b=v[:,:,0],v[:,:,1]
        area=a*np.roll(b,-1,axis=1)-b*np.roll(a,-1,axis=1)
        den=area.sum(axis=1)
        passed=np.flatnonzero((den!=0)&((area*den[:,None]>=0).all(axis=1)))
        for j in passed:
            z=depths[j,list(t)]@np.roll(area[j],1)/den[j]
            hits.append((float(z),int(topo.labels[ids[j]])))
    if not hits:
        return []
    g=max(t for t,_ in hits)
    return sorted({i for t,i in hits if t>=g-1.e-11})


def material(indices,xyz):
    return {t:sf.projected(xyz[indices[t[1]+8,t[0]+8]]) for t in sf.LOCAL}


def candidates(topo,xyz,ref,camera):
    must(topo.m==16 and ref['base']==camera['coords'])
    ctr=np.array(camera['center'])[[0,2]]
    factors=np.array([1.,-1.])*512./camera['span']
    pixels=np.array(REG['locations'][ref['name']])
    bbox=ray_bounds(xyz,topo)
    regular=[j for j in range(len(topo.coarse))if topo.regular(j)]
    direct={}
    for label,px in zip(IDS,pixels):
        hit=frontmost(xyz,topo,ctr+(px-256)/factors,bbox)
        direct[label]=dict(hit=hit,single_regular=len(hit)==1 and hit[0]in regular)
    booked=[]
    bins={k:[]for k in IDS}
    for j in regular:
        # Coarse vertex positions are never used. Filter by the projected
        # bounding box of this entire parent before reconstructing its grid.
        children=topo.children(j)
        xy=xyz[topo.faces[children].ravel()][:,[0,2]]
        uv=256+(xy-ctr)*factors
        ll,hi=uv.min(axis=0),uv.max(axis=0)
        if not np.any(np.maximum(np.maximum(ll-pixels,pixels-hi),0).max(axis=1)<=PIXELS):
            continue
        grid=topo.grid(j)
        loc=xyz[grid[8,8],[0,2]].astype(float)
        px=256+(loc-ctr)*factors
        distances=np.linalg.norm(pixels-px,axis=1)
        i=int(distances.argmin())
        if distances[i]>PIXELS:
            continue
        rec=dict(parent=j,region=IDS[i],distance_px=float(distances[i]),pixel=px.tolist())
        if not front(material(grid,xyz)):
            rec['status']='projection'
        elif frontmost(xyz,topo,loc,bbox)!=[j]:
            rec['status']='not_first'
        else:
            rec['status']='pool'
            bins[IDS[i]].append((float(distances[i]),j,rec))
        booked.append(rec)
    picks=[]
    for region,group in bins.items():
        for _,j,rec in sorted(group)[:MAX_PER]:
            rec['status']='used'
            picks.append((region,j))
    manifest=dict(parents=len(topo.coarse),regular=len(regular),direct=direct,
                  nearby=booked,regions={k:len(v)for k,v in bins.items()})
    return picks,manifest


def defect(t,kind,rotation,sgn):
    u,v=rd.turn(t,-rotation)
    center=max(abs(u),abs(v))<=2
    if kind in ('wide','low','alias_wide')and center:
        amp=.027 if kind=='low'else .42
        return sgn*amp*((1-(u/3)**2)*(1-(v/3)**2))**2
    if kind=='offset' and center:
        x=(u-.72)*.83+(v+.25)*.55
        y=(v+.25)*.83-(u-.72)*.55
        return -sgn*.34*max(0.,1-(x/2.15)**2-(y/1.65)**2)**2
    if kind=='opposed'and center:
        def bump(d,e):
            return max(0,1-(d/1.78)**2-(e/2.6)**2)**2
        return sgn*.38*(bump(u+1,v-.25)-.84*bump(u-.9,v+.21))
    if kind=='rim'and -4<=v<=-3 and -2<=u<=2:
        return sgn*.45*(1-u*u/9)**2
    if kind in ('alias','alias_wide') and -4<=u<=-3 and -2<=v<=4:
        # Vanishes on the two right and lower rows. Without an extra reading
        # a left strip error and a top strip error are compatible with this rim.
        return sgn*.45*(u-3)*(u-4)*(v-3)*(v-4)/1680
    return 0.


def specimen(surface,kind,rotation,sgn):
    out={}
    for p,(u,v,h)in surface.items():
        step=defect(p,kind,rotation,sgn)
        out[p]=(u,v,h if not step else sf.encode(h+step*sf.U))
    return out


def full(k,region,j):
    return f'{k}_{region}_{j}'


def record(root,src,job):
    metadata=data(root/'registrations_001'/'HEADS.json',REG['observed_sha256'])
    job.mkdir()
    manifest,private,cells={},{},{}
    for ref in data(src/'SOURCE.json')['rows']:
        name=ref['name']
        must(name not in manifest and ref['kind']=='cc'and ref['level']==4)
        must(ref['type']=='CATMULL_CLARK' and ref['limit'] and ref['quality']==6)
        topo,xyz=Patch.load(src,ref)
        slots,summary=candidates(topo,xyz,ref,metadata[name])
        manifest[name]=summary
        print(name,len(slots),summary['regular'],summary['direct'],flush=True)
        for i,(region,j)in enumerate(slots):
            grid=topo.grid(j)
            xyz17=xyz[grid].astype('<f4')
            refid=full(name,region,j)
            # Stored privately, disclosed only after inference.
            cells[refid]=xyz17
            rotation=(i+int(name[1:]))%4
            sgn=1 if ((i//2+int(name[1:]))%2)else -1
            for kind in KINDS:
                seed=[refid,kind,rotation,sgn]
                key=digest(json.dumps(seed).encode())[:20]
                must(key not in private)
                private[key]=seed
    with (job/'CLEAN.npz').open('xb')as out:
        np.savez_compressed(out,**cells)
    return dict(registry=write(job/'REGISTRATION.json',manifest),
                key=write(job/'PRIVATE.json',private),cells=digest((job/'CLEAN.npz').read_bytes()),
                planned=len(manifest)*MAX_PER*3,eligible=len(cells),cases=len(private),
                source=digest((src/'SOURCE.json').read_bytes()))


def stream(folder):
    stamp=data(folder/'FROZEN.json')
    keys=data(folder/'PRIVATE.json',stamp['key'])
    saved=folder/'CLEAN.npz'
    must(digest(saved.read_bytes())==stamp['cells'])
    with np.load(saved,allow_pickle=False)as labels:
        maps={k:{t:sf.projected(p)for t,p in zip(sf.LOCAL,labels[k].reshape(-1,3))}
              for k in labels.files}
    for k,(rid,tag,rotation,sgn)in sorted(keys.items()):
        yield k,specimen(maps[rid],tag,rotation,sgn)


if __name__=='__main__':
    root,source,folder=map(Path,sys.argv[1:])
    m=record(root,source,folder)
    print(m)
    print(write(folder/'FROZEN.json',m))
