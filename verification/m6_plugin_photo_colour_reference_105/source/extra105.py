"""Optional post-lock occlusion control. Public nomination only, no fitting or score lookup."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scenarios105 import *


def plan():
    frozen=pin(ROOT/'B_LOCK.json')
    assert frozen['sha256']=='3c5a02a31cc1e89f3bc50f89b2c3cb8c9b553b2c7adbc9047523826e8119dbc0'
    out=read(check(frozen))['outputs']['artec']['final']
    source=pin(ROOT/out['forecast'])
    assert source['sha256']==out['sha256']
    public=pin(OUT/'PUBLIC_002.json')
    item=read(check(public))['cases']['texture']
    q=read(check(source))['value']
    assert q['footprint']['proposed_texels']==len(out['proposed'])==107
    assert q['photo_estimate']['consistent_centres']==147 and q['trial_unused']
    with np.load(check(item['native']),allow_pickle=False) as n:
        xyz=n['points']@n['world'][:3,:3].T+n['world'][:3,3]
        uv=n['uv'].astype(float).reshape(-1,3,2)*[4096,-4096]+[0,4096]
        faces=n['faces']
    lo,hi=uv.min(1),uv.max(1)
    def locate(p):
        hits=[]
        for i in np.where((lo<=p).all(1)&(p<=hi).all(1))[0]:
            w=np.r_[p,1.]@np.linalg.inv(np.c_[uv[i],np.ones(3)])
            if np.min(w)>1e-5:
                hits.append(dict(face=int(i),weights=w.tolist(),uv=p.tolist(),world=(w@xyz[faces[i]]).tolist()))
        assert len(hits)<=1
        return hits[0] if hits else None
    offset=np.array([[-1.,-1],[1,-1],[1,1],[-1,1]])
    # Fixed rule: first public x,y in lexicographic order with a distinct interior
    # +u witness and all four projected corners strictly on its native triangle.
    for index,(u,v) in enumerate(sorted(out['proposed'])):
        center=locate(np.array([u+.5,v+.5]))
        sample=locate(np.array([u+1.21,v+.5]))
        if not sample or not center: continue
        f=sample['face']
        if f not in item['writable_faces'] or f in item['protected_faces']: continue
        tri=xyz[faces[f]]
        quad=(sample['world']+np.c_[offset*.000003,np.full(4,.003)]).astype(np.float32).astype(float)
        w=np.c_[quad[:,:2],np.ones(4)]@np.linalg.inv(np.c_[tri[:,:2],np.ones(3)])
        top=w@uv[f]
        if w.min()<=1e-4: continue
        if not np.all((top>[u+1+4096/2**20,v+.05])&(top<[u+1.5-4096/2**20,v+.95])): continue
        return dict(rule="first sorted public (x,y), +0.71 from center in u; 0.006 mm square 3 mm in front on same triangle; full card strictly outside Closest cell and within Linear footprint",
                    public=public,frozen=frozen,ordinary=source,index=index,texel=[u,v],center=center,sample=sample,
                    linear_weight=float(np.prod(1.-np.abs(np.subtract(sample['uv'],center['uv'])))),
                    quad=quad.tolist(),projected_weights=w.tolist(),projected_uv=top.tolist())
    raise RuntimeError("No eligible foreground site under fixed rule")


def rays(scene,obj,chosen,blocked):
    import bpy
    from mathutils import Vector
    evidence={}
    for tag in ('sample','center'):
        r=chosen[tag]
        p=np.array(r['world'])
        for role in VIEWS:
            cam=scene.objects[role]
            mat=np.array(cam.matrix_world)
            axis=mat[:3,2]
            q=p+np.dot(mat[:3,3]-p,axis)*axis
            xy=720+((p-mat[:3,3])@mat[:3,:2])*[1,-1]*1440/cam.data.ortho_scale
            ok,where,_,face,first,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(q),-Vector(axis))
            gap=float(np.linalg.norm(np.array(where)-p)*1e3)
            assert ok
            if blocked and role=='front' and tag=='sample':
                assert first.original.name=='Foreground card' and abs(gap-3)<1e-3
            else:
                assert first.original==obj and face==r['face'] and gap<1e-3
            evidence[tag+'_'+role]=dict(pixel=xy.tolist(),owner=first.original.name,face=face,point=list(where),gap_mm=gap)
    return evidence


def build(d,nomination):
    import bpy
    import prepare094 as base
    selected=read(check(nomination))
    public=read(check(selected['public']))
    start=public['cases']['texture']
    scene,obj,node=openfile(start)
    before=rays(scene,obj,selected,False)
    m=bpy.data.materials.new("Matte foreground")
    m.diffuse_color=(.09,.1,.11,1)
    card=base.textural_plate(scene,"Foreground card",selected['quad'],m)
    bpy.context.view_layer.update()
    assert np.array_equal([list(p.co) for p in card.data.vertices],selected['quad'])
    after=rays(scene,obj,selected,True)
    body=deepcopy(start)
    body['lineage']='Same 105 current material in a new occlusion control'
    temp=d/'CONTROL.blend'
    assert not temp.exists()
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(temp),relative_remap=False,compress=False)=={'FINISHED'}
    body['blend']=pin(temp)
    clean=read(OLD/'PUBLIC.json')['cases']['healthy']
    def paired(kind,scene,obj,node,entry,ref,x):
        recheck=rays(scene,obj,selected,True)
        assert recheck==after
        a=render(d,'present',scene,entry['views'],VIEWS)
        replace(obj,node,check(ref['colour_source']['current']['image']))
        b=render(d,'earlier',scene,ref['views'],VIEWS)
        assert rays(scene,obj,selected,True)==recheck
        put(d/'RAYS.json',dict(before=before,blocked=after,actual_reopened=recheck,
                               source=nomination,both_views_rendered_with_card=True))
        return a,b
    issued=export(d,OUT/d.name/'session','foreground',body,clean,
                  body['colour_source']['current']['image'],paired)
    put(d/'CONTROL_EXTRA.json',dict(cases=dict(foreground=issued),box=public['box']))


def issue(label):
    from PIL import Image
    if not (VAULT/'EXTRA_PLAN.json').exists():
        put(VAULT/'EXTRA_PLAN.json',plan())
    d=launch(label,Path(__file__).resolve(),'occlusion')
    doc=read(d/'CONTROL_EXTRA.json')
    verify(d,doc)
    here=doc['cases']['foreground']
    orig=read(OUT/'PUBLIC_002.json')['cases']['texture']
    assert here['colour_source']['current']['packed_sha256']==orig['colour_source']['current']['packed_sha256']
    def rgb(q):
        return np.asarray(Image.open(check(q)).convert("RGB"))
    changed={}
    for role in VIEWS:
        for label,fn in [('present',lambda t:t['views'][role]['file']),
                        ('earlier',lambda t:t['colour_source']['reference']['photos'][role]['file'])]:
            u=rgb(fn(orig))
            v=rgb(fn(here))
            changed[role+'_'+label]=int((u!=v).any(2).sum())
    put(d/'COMPARE.json',dict(changed_pixels=changed,original=pin(OUT/'PUBLIC_002.json'),extra=pin(d/'CONTROL_EXTRA.json')))
    print(copy(pin(d/'CONTROL_EXTRA.json'),OUT/'CONTROL_EXTRA.json'))


if __name__=='__main__':
    if '--' in sys.argv:
        build(Path(sys.argv[-2]),pin(VAULT/'EXTRA_PLAN.json'))
    else:
        issue(sys.argv[1])
