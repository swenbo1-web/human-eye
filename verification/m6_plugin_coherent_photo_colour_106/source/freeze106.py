"""Private one-shot generation. No estimation code or previous estimates are consumed."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base106 import *

def create():
    from PIL import Image
    path=VAULT/'RULE.json'
    rule=read(path)
    batch=read(check(rule['basis']))
    group=rule['key']
    item=batch[group]['texture']
    old=read(check(rule['arch']))[group]['healthy']
    original=old['colour_source']['current']['image']
    img=np.array(Image.open(check(original)),np.int16)
    p=np.array(rule['polygon'],float)
    X,Y=np.meshgrid(*[np.arange(int(u.min()),int(u.max()))+.5 for u in p.T])
    mask=np.zeros(X.shape,bool)
    for (x0,y0),(x1,y1) in zip(p,np.roll(p,-1,axis=0)):
        if y1!=y0:
            mask^=((Y>=min(y0,y1))&(Y<max(y0,y1))&(X<x0+(x1-x0)*(Y-y0)/(y1-y0)))
    x,y=np.array(X[mask],int),np.array(Y[mask],int)
    t=(x+.5-p[:,0].min())/np.ptp(p[:,0])
    shift=np.rint((1-t[:,None])*rule['low']+t[:,None]*rule['high']).astype(int)
    image=img.copy()
    image[y,x]=np.clip(img[y,x]+shift,0,255)
    changed=(image!=img).any(2)
    assert int(changed.sum())==len(x)>=rule['minimum_area']['texels']
    prior=np.array(Image.open(check(item['colour_source']['current']['image'])))
    assert not (changed&(prior!=img).any(2)).any()
    ring=np.zeros_like(changed)
    for dx in range(-1,2):
        for dy in range(-1,2):
            ring[y+dy,x+dx]=True
    ring &= ~changed
    assert ring.any() and (image[ring]==img[ring]).all()
    packed=save_png(image.astype('uint8'),VAULT/'INPUT.png')
    with (VAULT/'new.npz').open("xb") as stream:
        np.savez_compressed(stream,yx=np.argwhere(changed).astype('int32'))
    score=put(VAULT/'NEW_SCORE.json',dict(current=packed,clean=original,indices=pin(VAULT/'new.npz')))
    uv,tri=geometry(item,img.shape[0])
    hi=uv.max(1)
    lo=uv.min(1)
    checks=[]
    for i,j in zip(y,x):
        (f,w),=locate([j+.5,i+.5],uv,lo,hi)
        assert f in item['writable_faces'] and f not in item['protected_faces']
        det=abs(np.linalg.det((uv[f][1:]-uv[f][0])))
        vectors=tri[f][1:]-tri[f][0]
        surface=np.linalg.norm(np.cross(*vectors))*1e6/det
        projects={}
        for k,view in item['views'].items():
            m=np.array(view['world_camera'])
            projects[k]=abs(np.linalg.det(vectors@m[:3,:2]))*(1440/view["scale"])**2/det
        checks.append(dict(face=f,weights=w.tolist(),yx=[int(i),int(j)],xyz=(w@tri[f]).tolist(),
                          surface_center_jacobian_mm2=surface,projected_center_jacobian_px2=projects))
    return put(VAULT/'SEALED.json',dict(recipe=pin(path),key=group,score=score,rows=checks,unaffected_ring=int(ring.sum()),
        source_check=dict(public_native=item['native'],native_match=old["native_signatures"]==item['native_signatures']),
        unix_ns=time.time_ns()))

def measure(d):
    import bpy
    from mathutils import Vector
    data=read(VAULT/'SEALED.json')
    assert data['source_check']['native_match']
    spec=read(check(data['recipe']))
    batch=read(check(spec['basis']))
    item=batch[data['key']]['texture']
    box=batch['box' if data['key']=='cases' else 'lee_box']
    scene,owner,node=openfile(item)
    results=[]
    for row in data['rows']:
        p=np.array(row['xyz'])
        pixels={}
        for role in VIEWS:
            camera=scene.objects[role]
            m=np.array(camera.matrix_world)
            v=m[:3,2]
            assert camera.data.type=='ORTHO'
            xy=720+((p-m[:3,3])@m[:3,:2])*[1,-1]*1440/camera.data.ortho_scale
            assert np.all((xy>=2)&(xy<1438))
            if role=='front':
                assert box['x1']+2<=xy[0]<box['x2']-2 and box['y1']+2<=xy[1]<box['y2']-2
            start=p+v*np.dot(m[:3,3]-p,v)
            ok,hit,_,index,obj,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(start),-Vector(v))
            gap=float(np.linalg.norm(np.array(hit)-p)*1000)
            assert ok and obj.original==owner and index==row['face'] and gap<1e-3
            pixels[role]=dict(xy=xy.tolist(),first=index,owner=obj.original.name,hit=list(hit),gap_mm=gap)
        results.append(dict(yx=row['yx'],views=pixels))
    area={k:sum(r['projected_center_jacobian_px2'][k] for r in data['rows']) for k in VIEWS}
    actual={k:len({tuple(np.floor(row['views'][k]['xy'])) for row in results}) for k in VIEWS}
    assert area['front']>=spec['minimum_area']['front_projected_pixels'] and len(results)>=spec['minimum_area']['texels']
    put(d/'RAYS.json',dict(centers=results,first_layer_unique_pixels=actual,center_jacobian_estimate_px2=area,
            center_jacobian_estimate_mm2=sum(r['surface_center_jacobian_mm2'] for r in data['rows'])))

def issue(label):
    sealed=VAULT/'SEALED.json'
    if not sealed.exists(): create()
    folder=VAULT/label
    if not (folder/'RAYS.json').exists(): folder=launch(label,Path(__file__).resolve(),'qualify')
    assert read(folder/'EXIT.json')['exit']==0
    print(put(VAULT/'FREEZE.json',dict(rule=pin(VAULT/'RULE.json'),input=pin(sealed),
         qualified=pin(folder/'RAYS.json'),score=pin(VAULT/'NEW_SCORE.json'),indices=pin(VAULT/'new.npz'),
         prepared=pin(VAULT/'INPUT.png'),base='c9d1d1180259e2dec707d7f3e152b7b220f9f26b',
         task='94e6947899d1aef0f6c42950aa5c96709b672e9c',
         files=[pin(q) for q in (HERE/'base106.py',HERE/'freeze106.py',PRIOR/'common105.py',PRIOR/'release105.py',PRIOR/'scenarios105.py')],
         unix_ns=time.time_ns())))

if __name__=='__main__':
    if '--' in sys.argv: measure(Path(sys.argv[-2]))
    else: issue(sys.argv[1])
