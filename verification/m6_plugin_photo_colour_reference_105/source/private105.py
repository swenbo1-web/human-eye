"""Private preparation only. Load precommitted rule, qualify both views, seal scoring files."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common105 import *

def qualify(base,inputs,item):
    from PIL import Image
    a=np.array(Image.open(check(item['colour_source']['current']['image']))).astype(int)
    b=np.array(Image.open(check(item['colour_source']['reference']['image']))).astype(int)
    h,w=b.shape[:2]
    poly=np.array(inputs['polygon_xy'],float)
    y,x=np.mgrid[:h,:w]
    inside=np.zeros((h,w),bool)
    for (x0,y0),(x1,y1) in zip(poly,np.roll(poly,-1,axis=0)):
        if y1!=y0:
            inside ^= ((y+.5>=min(y0,y1))&(y+.5<max(y0,y1))&
                       (x+.5<x0+(x1-x0)*(y+.5-y0)/(y1-y0)))
    inside &= (a==b).all(2)
    with np.load(check(item['native']),allow_pickle=False) as n:
        uv=n['uv'].astype(float).reshape(-1,3,2)*[w,-h]+[0,h]
        geom=n['points']@n['world'][:3,:3].T+n['world'][:3,3]
        faces=n['faces']
    sheet=[]
    for i,k in np.column_stack(inside.nonzero()):
        p=np.array([k+.5,i+.5])
        hits=[]
        for f in np.where((uv.min(1)<=p).all(1)&(uv.max(1)>=p).all(1))[0]:
            bary=np.r_[p,1.]@np.linalg.inv(np.c_[uv[f],np.ones(3)])
            if min(bary)>1e-7:
                hits.append((int(f),bary))
        assert len(hits)==1
        f,bary=hits[0]
        assert f in item['writable_faces'] and f not in item['protected_faces']
        sheet.append(dict(yx=[int(i),int(k)],face=f,bary=bary.tolist(),point=(bary@geom[faces[f]]).tolist()))
    assert len(sheet)>0
    new=b.copy()
    new[inside]=np.clip(new[inside]+inputs['dn'],*inputs['clamp'])
    assert np.array_equal((new!=b).any(2),inside)
    path=base/'INPUT.png'
    with path.open("xb") as handle:
        Image.fromarray(new.astype('uint8')).save(handle,format='PNG')
    return dict(current=pin(path),sites=sheet)

def measure(d):
    import bpy
    from mathutils import Vector
    data=read(OLD/"PUBLIC.json")
    item=data["lee"]["healthy"]
    checks=[]
    for group in ('cases','lee'):
        for k in ('texture','healthy'):
            scene,owner,node=openfile(data[group][k])
            checks.append(dict(group=group,case=k,images=[(n.name,n.filepath,n.source,n.users,bool(n.packed_file)) for n in bpy.data.images],files=list(bpy.utils.blend_paths(absolute=False,packed=True)),other=list(scene.keys()),props=list(owner.keys()),shape=bool(owner.data.shape_keys), nodes=[n.name for n in owner.data.materials[0].node_tree.nodes]))
    put(d/'OLD.json',checks)
    checks=[]
    for record in read(VAULT/"SEALED.json")['sites']:
        q=np.array(record['point'])
        results=[]
        for role in VIEWS:
            m=np.array(scene.objects[role].matrix_world)
            s=scene.objects[role].data.ortho_scale
            xy=720+((q-m[:3,3])@m[:3,:2])*[1,-1]*1440/s
            assert np.all(xy>=3) and np.all(xy<=1437)
            if role=='front':
                box=data["lee_box"]
                assert np.all(xy>=[box['x1']+3,box['y1']+3]) and np.all(xy<[box['x2']-3,box['y2']-3])
            n=m[:3,2]
            ok,hit,_,f,ob,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(q+n@ (m[:3,3]-q)*n),-Vector(n))
            assert ok and ob.original==owner and f==record['face'] and np.linalg.norm(np.array(hit)-q)<1e-6
            results.append(dict(view=role,face=f,first=ob.name,xy=xy.tolist(),hit=list(hit)))
        checks.append(dict(source=record,rays=results))
    put(d/"RAYS.json",checks)

def issue():
    from PIL import Image
    rule=read(VAULT/"RULE.json")
    public=read(check(rule['origin_source']))
    item=public['lee']['texture']
    if not (VAULT/'SEALED.json').exists():
        packet=qualify(VAULT,rule,item)
        put(VAULT/'SEALED.json',dict(**packet,recipe=pin(VAULT/"RULE.json"),score_before="No development output is available to preparation."))
    packet=read(VAULT/'SEALED.json')
    check(packet['recipe'])
    check(packet['current'])
    d=launch('probe_002',Path(__file__).resolve(),"qualify")
    scores={}
    for name,group in (('artec','cases'),('lee','lee'),('holdout','lee')):
        source=public[group]['texture']['colour_source']
        a=packet['current'] if name=='holdout' else source['current']['image']
        b=source['reference']['image']
        images=[np.array(Image.open(check(x)),int) for x in (a,b)]
        yx=np.argwhere((images[0]!=images[1]).any(2)).astype(np.int32)
        where=VAULT/(name+'.npz')
        with where.open("xb") as handle:
            np.savez_compressed(handle,yx=yx)
        scores[name]=dict(current=a,clean=b,indices=pin(where))
    put(VAULT/'DEVELOPMENT_SCORE.json',{k:v for k,v in scores.items() if k!='holdout'})
    put(VAULT/'SCORE.json',scores)
    print(put(VAULT/'FREEZE.json',dict(frozen=pin(VAULT/'SEALED.json'),rays=pin(d/'RAYS.json'),score=pin(VAULT/'SCORE.json'),unix_ns=time.time_ns())))

if __name__=='__main__':
    if '--' in sys.argv: measure(Path(sys.argv[-2]))
    else: issue()
