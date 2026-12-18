"""Re-project all registered sources, including incomplete surrounding windows.

Post-decision audit. This does not supply substitute inputs to the main study.
"""
from pathlib import Path
import sys,math,time
import numpy as np
HERE = Path(__file__).resolve().parent
SCANS = HERE.parent/'m6_surface_scans'
sys.path[:0] = [str(HERE),str(SCANS)]
import oracle as a


def depth(v,tri,offset,h):
    """Vectorized signed subareas against all possibly overlapping triangles."""
    q = v[tri]
    xy = q[:,:,:2]
    o = np.asarray(offset)
    lower,upper = xy.min(1),xy.max(1)
    ids = np.flatnonzero(((lower<=o+13*h+1.e-9)&(upper>=o-13*h-1.e-9)).all(axis=1))
    grid = np.mgrid[-13:14,-13:14][::-1].reshape(2,-1).T*h+o
    z = np.full(729,-np.inf)
    idx = np.full(729,-1)
    bary = np.zeros((729,3))
    for pos in range(0,len(ids),480):
        iv = ids[pos:pos+480]
        x,y = grid.T
        keep = ((lower[iv,0,None]<=x+1e-9)&(upper[iv,0,None]>=x-1e-9)&
                (lower[iv,1,None]<=y+1e-9)&(upper[iv,1,None]>=y-1e-9))
        ir,ip = np.where(keep)
        it = iv[ir]
        g = xy[it] - grid[ip,None,:]
        cross = g[:,:,0]*np.roll(g[:,:,1],-1,axis=1)-g[:,:,1]*np.roll(g[:,:,0],-1,axis=1)
        da = cross.sum(1)
        good = np.abs(da)>1e-14
        weights = np.roll(cross[good],-1,axis=1)/da[good,None]
        inside = np.min(weights,axis=1)>=-1e-10
        src,pixel,w = it[good][inside],ip[good][inside],weights[inside]
        zz = (w*q[src,:,2]).sum(1)
        for j,t,val,weight in zip(pixel,src,zz,w):
            if val>z[j]:
                idx[j],z[j],bary[j] = t,val,weight
    return z.reshape(27,27),idx,bary


def all_cases(root,archive,binary):
    import decode
    recipe = a.data(HERE/'study_sites.json')
    poses = a.data(root/'identify_001/REGISTRATION_MAP.json',recipe['registration'])
    lib = decode.bridge(binary)
    for k,r in sorted(recipe.items()):
        if not k.startswith('D'):
            continue
        name,direction,mm,*points = r
        x,t = decode.get_mesh(archive,name,lib)
        pose = poses[name]
        cols = pose['directions'][direction]
        v = np.column_stack([(x[:,abs(j)-1].astype(float)-pose['center'][abs(j)-1])
                             *np.sign(j)*mm*400/pose['span'] for j in cols])
        for pair,tag in zip(points,recipe['order']):
            u,w = pair
            ij = ((u-200-400*(direction%3))*mm,(200+400*(direction//3)-w)*mm)
            for h in (1,2):
                yield 'dev',k+'_'+tag+'_'+str(h),h,depth(v,t,ij,h)
    plan = a.data(HERE/'heads.json')
    heads = a.data(root/'registrations_001/HEADS.json',plan['observed_sha256'])
    cap = a.data(root/'capture_001/CAPTURE.json')
    for k,frame in cap['items'].items():
        if frame['state']!='obtained':
            continue
        hid = k.split('_')[0]
        pose = heads[hid]
        with np.load(root/'capture_001'/(k+'.npz'),allow_pickle=False) as obj:
            x = obj['positions'].astype(float)
            t = obj['triangles'].copy()
        ctr = pose['center']
        v = np.stack((x[:,0]-ctr[0],x[:,2]-ctr[2],ctr[1]-x[:,1]),axis=1)*1000
        for (i,j),tag in zip(plan['locations'][hid],plan['types']):
            ij = np.array([i-256,256-j])*pose['span']*(1000/512)
            for h in (1,2):
                yield 'heads',k+'_'+tag+'_'+str(h),h,depth(v,t,ij,h)


def verify(archive,flag,h,state):
    z,idx,b = state
    if (idx<0).any():
        condition = 'no_intersection'
    else:
        t = np.rint((z-np.median(z))*a.UNIT).astype(np.int64)
        bad = (abs(t).max()+2*a.UNIT>=2**24 or
               abs(np.diff(t,axis=0)).max()>2*h*a.UNIT or
               abs(np.diff(t,axis=1)).max()>2*h*a.UNIT)
        condition = 'steep_or_out_of_range' if bad else 'grid'
    a.must(condition==flag['state'],'inconsistent rejection')
    record = dict(status=condition,misses=int((idx<0).sum()))
    if archive is not None:
        a.must(condition=='grid' and t.tolist()==archive['heights'])
        delta = abs(b-np.array(archive['weights'])).max()
        a.must(np.array_equal(idx,archive['source_face']) and delta<1.e-7)
        record.update(max_bary=float(delta),samples=729)
    else:
        a.must(condition!='grid')
    windows = []
    for y in range(3):
        for x in range(3):
            window = z[9*y:9*y+9,9*x:9*x+9]
            if not np.all(np.isfinite(window)):
                windows.append('gap')
                continue
            local = np.rint((window-np.median(window))*a.UNIT).astype(np.int64)
            steep = any(abs(np.diff(local,axis=x)).max()>2*h*a.UNIT for x in (0,1))
            windows.append('steep' if steep else 'bounded')
    record['windows']=windows
    return record


def check(root,archive,bl):
    tables = {k:(a.data(root/n/'STATUS.json'),a.data(root/n/'SAMPLES.json'))
              for k,n in [('dev','development_001'),('heads','heads_001')]}
    report = {}
    for group,key,h,state in all_cases(root,archive,bl):
        status,raw = tables[group]
        report[key] = verify(raw.get(key),status[key],h,state)
    for tag,(status,raw) in tables.items():
        rows = [report[k]for k in status]
        extra = [r for r in rows if r['status']!='grid']
        yes = [v for v in extra if v['windows'][4]=='bounded']
        print(tag,len(rows),len(raw),len(extra),len(yes),
              sum(v['windows'].count('bounded')>=5 for v in yes),flush=True)
    return report


if __name__=='__main__':
    root,archive,bl=map(Path,sys.argv[1:4])
    print(a.write(root/sys.argv[4],check(root,archive,bl)))
