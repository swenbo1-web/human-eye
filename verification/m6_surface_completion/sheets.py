"""Development grids, registered manually on unedited open sculpture views."""
from pathlib import Path
import sys, hashlib
HERE = Path(__file__).resolve().parent
SCANS = HERE.parent/'m6_surface_scans'
sys.path[:0]=[str(HERE),str(SCANS)]
import numpy as np
import plate as p


def ray_block(xyz,tri,center,step):
    """Find frontmost z by intersecting every projected triangle with the grid."""
    side = 27
    width = side//2
    t3 = xyz[tri]
    xy = t3[:,:,:2]
    xx = np.array([(i,j) for j in range(-width,width+1) for i in range(-width,width+1)])
    grid = xx*step+center
    lo,hi = xy.min(1),xy.max(1)
    flt = np.flatnonzero(((hi>=grid.min(0)) & (lo<=grid.max(0))).all(axis=1))
    depth = np.full(len(grid),-np.inf)
    src = np.full(len(grid),-1)
    bary = np.zeros((len(grid),3))
    counts = np.zeros(len(grid),int)
    ties = 0
    tol = 1.e-10
    for f in flt:
        active = np.flatnonzero(((grid>=lo[f]-tol)&(grid<=hi[f]+tol)).all(axis=1))
        if not len(active):
            continue
        a,b,c = xy[f]
        mat = np.column_stack((b-a,c-a))
        if abs(np.linalg.det(mat))<1.e-14:
            continue
        aft = (grid[active]-a)@np.linalg.inv(mat).T
        cols = np.column_stack((1-aft.sum(axis=1),aft))
        ok = np.all(cols>=-tol,axis=1)
        active = active[ok]
        counts[active] += 1
        val = cols[ok]@t3[f,:,2]
        ties += int(np.sum(abs(val-depth[active])<tol))
        newer = val>depth[active]
        hit = active[newer]
        depth[hit] = val[newer]
        src[hit] = f
        bary[hit] = cols[ok][newer]
    info = dict(rays=len(grid),missing=int(sum(src<0)),triangles=int(len(set(src)-{-1})),
                ties=ties,max_layers=int(max(counts)))
    if min(src)<0:
        return info|dict(state='no_intersection'),None
    assert abs(np.einsum('ij,ijk->ik',bary,xyz[tri[src]])-np.column_stack((grid,depth))).max()<1.e-7
    # One shared, nearby, height origin. Every subproblem's halo remains fixed.
    origin = float(np.median(depth))
    ticks = np.rint((depth-origin)*p.TICK).astype(np.int64).reshape(side,side)
    jump = max(int(abs(np.diff(ticks,axis=ax)).max()) for ax in (0,1))
    info.update(origin=origin,jump=jump/p.TICK)
    if jump>step*2*p.TICK or abs(ticks).max()+2*p.TICK>=2**24:
        return info|dict(state='steep_or_out_of_range'),None
    info.update(state='grid')
    return info, dict(source_face=src.tolist(),weights=bary.tolist(),heights=ticks.tolist())


def separate(heights):
    a = np.array(heights).reshape(3,9,3,9).transpose(0,2,1,3)
    return a.reshape(9,81).tolist()


def shapes():
    x,y = p.XY[p.IN].T
    centered = ((1-(x/3)**2)*(1-(y/3)**2))**2
    shifted = (np.maximum(0.,1-((x-1)/2.)**2)*np.maximum(0.,1-((y+1)/2.5)**2))**2
    dct = dict(control=np.zeros(len(x),np.int64))
    for sn,amp,w in [('wide',1.08,centered),('shift',.54,shifted)]:
        v = np.rint(w*amp*p.TICK).astype(np.int64)
        dct[sn+'Up'],dct[sn+'Down'] = v,-v
    return dct


def generate(raw,output):
    """Deterministic masking. Public jobs contain only grid, scale and radius."""
    labels = {}
    cases = {}
    motions = shapes()
    for group,entry in raw.items():
        h = entry['pitch']
        blocks = separate(entry['heights'])
        for i,target in enumerate(blocks):
            r = p.max_radius(blocks[:i]+blocks[i+1:])
            for kind,v in motions.items():
                label = (group,i,kind)
                key = p.digest(p.encode(label))[:16]
                current = np.array(target)
                current[p.IN] += v
                p.require(key not in cases)
                cases[key] = dict(z=current.tolist(),pitch=h,radius=r)
                labels[key] = label
    return dict(input=p.save(output/'INPUT.json',cases),answer=p.save(output/'LABEL.json',labels),
                count=len(cases))


def prepare(root,sources,blender):
    import decode
    recipe = HERE/'study_sites.json'
    spec = p.read(recipe)
    p.read(SCANS/'sources.json',spec['source'])
    locations = p.read(root/'identify_001/REGISTRATION_MAP.json',spec['registration'])
    location = root/'development_001'
    location.mkdir()
    method = {s:p.digest((HERE/s).read_bytes())for s in
              ['sheets.py','plate.py','choose.py','certificate.py','gain.py','QUESTION.md',
               'study_sites.json','DEVELOPMENT.md','overview.py']}
    p.save(location/'DESIGN.json',dict(sources=method,sites=spec))
    lib = decode.bridge(blender)
    status,raw = {},{}
    for key in sorted(k for k in spec if k.startswith('D')):
        name,view,mm,*places = spec[key]
        x,t = decode.get_mesh(sources,name,lib)
        tile = locations[name]
        p.require(decode.summary(x,t)==tile['scan'])
        axes = np.array(tile['directions'][view])
        rot = np.eye(3)[abs(axes)-1]*np.sign(axes)[:,None]
        xyz = (x-tile['center'])@rot.T*(400.*mm/tile['span'])
        cx,cy = 200+400*(view%3),200+400*(view//3)
        for i,(u,v) in enumerate(places):
            center = [(u-cx)*mm,(cy-v)*mm]
            for h in spec['pitch_mm']:
                gid = key+'_'+spec['order'][i]+'_'+str(h)
                flag,ns = ray_block(xyz,t,center,h)
                status[gid] = flag
                if ns:
                    raw[gid] = dict(**ns,pitch=h,source=name,rotation=rot.tolist(),
                                    center=center,mm_per_pixel=mm)
                print(gid,flag['state'],flag['triangles'],round(flag.get('jump',0.),3))
    locks = dict(status=p.save(location/'STATUS.json',status),
                 raw=p.save(location/'SAMPLES.json',raw))
    locks.update(generate(raw,location))
    print(locks,p.save(location/'READY.json',locks))


if __name__=='__main__':
    root,src,bl = map(Path,sys.argv[1:])
    prepare(root,src,bl)
