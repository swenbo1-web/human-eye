"""Additional private source controls, preserving full topology and two real cameras."""
import json
from pathlib import Path
import sys
import time
import numpy as np
import bpy
from mathutils import Vector

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scene102

lee = scene102.lee
sys.modules['control102']=sys.modules[__name__]


def hit(scene,p,view):
    m=np.asarray(view.matrix_world)
    out=m[:3,2]
    ok,xyz,_,face,obj,_=scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(),Vector(p+out*.1),Vector(-out),distance=.2)
    assert ok
    return dict(first=obj.original.name,point=list(xyz),face=int(face),gap_m=float(np.linalg.norm(np.array(xyz)-p)))


def add(scene,skin,material,uv,world,faces,case,leaf):
    corners=[(-1,-1),(1,-1),(1,1),(-1,1)]
    front,side=[scene.objects[k] for k in ('front','oblique')]
    if case=='shared':
        p=np.array([-.033,-.023,.029])
        quad=[p+[i*.006,j*.006,0.] for i,j in corners]
        coords=[((2305.5+i*13)/4096,(2709.5+j*13)/4096) for i,j in corners]
        obj=lee.textural_plate(scene,"Independent UV user",quad,material,coords)
        bpy.context.view_layer.update()
        assert material==obj.data.materials[0]==skin.data.materials[0]
        checks=[hit(scene,p,cam) for cam in (front,side)]
        assert all(h['first']==obj.name for h in checks)
        lee.save(leaf/'OWNER_CHECK.json',dict(same_material_pointer=True,quad=np.array(quad).tolist(),
                                                uv=coords,center_visibility=checks))
        return
    assert case=='foreground'
    raw=uv.astype(float)*4096
    raw[:,:,1]=4096-raw[:,:,1]
    point=np.array([2305.5,1386.5])
    boxes=np.flatnonzero(((raw.min(1)<point) & (raw.max(1)>point)).all(1))
    rows=[]
    for face in boxes:
        weights=np.linalg.inv(np.column_stack([raw[face],np.ones(3)]))
        if min(np.r_[point,1]@weights)>0: rows.append((face,weights))
    assert len(rows)==1
    f,weights=rows[0]
    at=lambda x,y: np.array([2305+x,1386+y,1])@weights@world[faces[f]]
    center=at(.5,.5)
    patch=np.array([at(.28+.1*i,.28+.1*j) for i,j in corners])
    sample=at(.23,.26)
    foreground=patch+[0,0,.003]
    # A small off-centre obstruction inside one texel. The central sample stays unobstructed.
    matte=bpy.data.materials.new('Matte foreground')
    matte.diffuse_color=(.09,.1,.11,1)
    obj=lee.textural_plate(scene,'Foreground card',foreground,matte)
    bpy.context.view_layer.update()
    before=hit(scene,center,front)
    first=hit(scene,sample,front)
    side_hit=hit(scene,sample,side)
    assert before["first"]==skin.name and before["face"]==f
    assert first["first"]==obj.name and side_hit["first"]==skin.name
    lee.save(leaf/'OWNER_CHECK.json',dict(f=int(f),texel=[2305,1386],
            quad=foreground.tolist(),patch_world=patch.tolist(),sample_world=sample.tolist(),
            front_center=before,front_sample=first,oblique_sample=side_hit))


def build(target,base,chosen):
    start=time.perf_counter_ns()
    cfg=json.loads((base.parent/'origin/REGISTRATION.json').read_bytes())
    cases={}
    for case in chosen:
        c=dict(cfg)
        if case=='wrong_uv':
            # The set of granted faces is unchanged. Select a real central triangle for the wrong UV test.
            assert 73260 in c['permission']
            c['permission']=[73260]+[i for i in c['permission'] if i!=73260]
        entry=scene102.stage(target,c,case,base)
        cases[case]=entry
        assert set(entry['writable_faces'])==set(cfg['permission'])
    lee.save(target/'BASE.json',dict(cases=cases,elapsed_ns=time.perf_counter_ns()-start,image_dimensions=[1440,1440]))
    lee.process_render(target,list(cases))
    publish(target,base)


def publish(target,base):
    health=json.loads((base/'PUBLIC.json').read_bytes())['cases']['healthy']
    state=json.loads((target/'BASE.json').read_bytes())
    for case,entry in state['cases'].items():
        leaf=target/case
        entry["views"]=json.loads((leaf/'VIEWS.json').read_bytes())
        source=lee.gallery_source(entry,entry["views"],"Live registered scan")
        old=lee.gallery_source(health,health["views"],"Older same-source archived scan and registered original colour")
        entry["colour_source"]["reference"].update(native=health["native"],blend=health["blend"],studio=health["studio"],
                                                   native_signatures=health["native_signatures"],views=health["views"])
        entry["source_gallery"]=lee.save(leaf/'GALLERY.json',dict(cases={"artec":{"sources":{"current":source,"historical":old}}}))
        if case=='wrong_uv':
            assert entry['native_signatures']['uv']!=health['native_signatures']['uv']
            assert entry['native_signatures'] | {'uv':health['native_signatures']['uv']} == health['native_signatures']
        else:
            assert entry['native_signatures']==health['native_signatures']
    lee.save(target/'PUBLIC.json',state)


if __name__=='__main__':
    target,base,*chosen=sys.argv[sys.argv.index('--')+1:]
    build(Path(target),Path(base),chosen)
