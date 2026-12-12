"""Prepare Linear variants from the archived originals, without changing source data."""
from copy import deepcopy
from pathlib import Path
from hashlib import sha256
import sys, os, json, subprocess, time

import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
LEGACY=HERE.parents[1]/'m6_plugin_skin_appearance_layer_094/fixture'
RAW=Path('D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/source')
OLD=RAW.parents[1]/'M6-PLUGIN-COLOUR-FILE-DELIVERY-103/engineering/inputs/PUBLIC.json'
BLENDER=Path('D:/Tools/blender5.2/blender.exe')
sys.path[:0]=[str(HERE),str(LEGACY)]


def read(p):
    return json.loads(Path(p).read_bytes())


def sha(data):
    return sha256(data).hexdigest()


def pin(path):
    p=Path(path)
    return dict(path=str(p.resolve()),sha256=sha(p.read_bytes()),bytes=p.stat().st_size)


def dump(p,body):
    with p.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(body,stream,ensure_ascii=False,indent=2,allow_nan=False)
    return pin(p)


def check(row):
    p=Path(row["path"])
    assert pin(p)==row
    return p


def duplicate(row,out):
    p=check(row)
    with out.open("xb") as stream:
        stream.write(p.read_bytes())
    new=pin(out)
    assert new["sha256"]==row["sha256"] and not out.samefile(p)
    return new


def actual(entry, interpolation):
    import bpy
    scene=bpy.context.scene
    bpy.context.view_layer.update()
    skin=scene.objects[entry["object_name"]]
    mat=skin.material_slots[entry["material_slot"]].material
    output,=[n for n in mat.node_tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output]
    shader=output.inputs['Surface'].links[0].from_node
    node=shader.inputs['Base Color'].links[0].from_node
    uv=node.inputs['Vector'].links[0].from_node
    assert shader.type=='BSDF_PRINCIPLED' and node.type=='TEX_IMAGE' and uv.type=='UVMAP'
    assert (node.interpolation,node.extension,node.projection,node.image.colorspace_settings.name)==(interpolation,"CLIP","FLAT","sRGB")
    assert skin.data.uv_layers.active.name==uv.uv_map==entry['uv_map']
    assert sha(node.image.packed_file.data)==entry['colour_source']['current']['packed_sha256']
    assert [scene.frame_current,scene.frame_subframe]==entry["frame"] and scene.unit_settings.scale_length==entry["units_m"]
    assert [scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage]==[1440,1440,100]
    assert scene.render.engine=='CYCLES' and scene.cycles.max_bounces==2 and scene.cycles.samples==3
    for tag,view in entry['views'].items():
        cam=scene.objects[tag]
        assert cam.data.type=="ORTHO" and [list(row) for row in cam.matrix_world]==view["world_camera"]
        assert cam.data.ortho_scale==view['scale'] and not view['crop']
    return scene,skin,node


def build(folder,original,case,control=None):
    import bpy
    import prepare094 as base
    t0=time.perf_counter_ns()
    entry=deepcopy(original)
    folder.mkdir()
    bpy.ops.wm.open_mainfile(filepath=str(check(original['blend'])),load_ui=False,use_scripts=False)
    scene,skin,node=actual(entry,"Closest")
    node.interpolation="Linear"
    if control:
        control(scene,skin,folder,case)
    file=folder/'INPUT.blend'
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(file),relative_remap=False)=={'FINISHED'}
    entry["blend"]=pin(file)
    bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False,use_scripts=False)
    scene,skin,node=actual(entry,"Linear")
    entry["studio"]=duplicate(original['studio'],folder/"STUDIO.json")
    entry["texel_interpolation"]='Linear'
    entry['lineage']+=' Original sampler changed from Closest to Linear in a private 104 copy.'
    entry["colour_source"]["current"]["image"]=duplicate(original["colour_source"]["current"]["image"],folder/"TEXTURE.png")
    with np.load(check(original["native"]),allow_pickle=False) as src:
        rows={k:src[k] for k in src.files}
    # Match the actual new Blender-evaluated buffers to the old archive, including UV and lighting.
    with __import__("tempfile").TemporaryDirectory(dir=folder) as temp:
        observed,signature=base.native_arrays(skin,Path(temp)/'observed.npz')
        with np.load(check(observed),allow_pickle=False) as native:
            assert native.files==list(rows)
            for field,array in rows.items():
                assert np.array_equal(native[field],array),field
    assert signature==entry["native_signatures"]
    native_file=folder/"NATIVE.npz"
    with native_file.open("xb") as stream:
        np.savez_compressed(stream,**rows,texel_interpolation=np.array(node.interpolation))
    entry["native"]=pin(native_file)
    before=time.perf_counter_ns()
    for role,view in entry['views'].items():
        scene.camera=scene.objects[role]
        path=folder/(role+'.png')
        scene.render.filepath=str(path)
        t=time.perf_counter_ns()
        assert bpy.ops.render.render(write_still=True)=={'FINISHED'}
        view['elapsed_ns']=time.perf_counter_ns()-t
        assert pin(path)['sha256']!=view['file']['sha256']
        view.update(file=pin(path),image_ref=base.role_image_ref(case,role,path))
    timings={k:v["elapsed_ns"] for k,v in entry["views"].items()}
    dump(folder/'READBACK.json',dict(source=original['blend'],source_native=original['native'],
            blend=entry["blend"],native=entry["native"],observed_old_fields_equal=True,
            interpolation=node.interpolation,image_size=list(node.image.size),packed=sha(node.image.packed_file.data),
            frame=entry["frame"],units_m=entry["units_m"],render_engine=scene.render.engine,
            seed=scene.cycles.seed,bounces=scene.cycles.max_bounces,samples=scene.cycles.samples,
            prepare_ns=before-t0,render_ns=timings,total_ns=time.perf_counter_ns()-t0))
    check(original["blend"])
    return entry


def attach(entry,healthy):
    import prepare094 as base
    folder=Path(entry["blend"]["path"]).parent
    ref=entry['colour_source']['reference']
    ref.update(image=healthy['colour_source']['current']['image'],
               **{k:healthy[k] for k in ('blend','native','native_signatures','studio','views')})
    sources={}
    for tag,record in [('current',entry),('historical',healthy)]:
        item=base.gallery_source(record,record['views'],'Linear registered skin')
        item['appearance_sha256']=sha(json.dumps([item['appearance_sha256'],'Linear']).encode())
        sources[tag]=item
    entry['source_gallery']=dump(folder/'GALLERY.json',dict(cases={"artec":{"sources":sources}}))


def main(root):
    import bpy
    old=read(OLD)
    settings=dict(box=dict(x1=930,y1=500,x2=1080,y2=660),lee_box=dict(x1=965,y1=570,x2=1065,y2=645))
    for key,person in [('cases','artec'),('lee','lee')]:
        base=root/person
        base.mkdir()
        settings[key]={name:build(base/name,old[key][name],name) for name in ('texture','healthy')}
        for item in settings[key].values():
            attach(item,settings[key]['healthy'])
    dump(root/'PUBLIC.json',settings)


def run(label,script):
    RAW.mkdir(exist_ok=True,parents=True)
    root=RAW/label
    assert root.parent==RAW
    root.mkdir()
    cmd=[str(BLENDER),'-b','--factory-startup','--disable-autoexec','-t','8','--python-exit-code','13',
         '-P',str(script),'--',str(root)]
    dump(root/'SPAWN.json',dict(args=cmd,script=pin(script),source=pin(OLD),helper=pin(LEGACY/'prepare094.py')))
    start=time.perf_counter_ns()
    with (root/'CONSOLE.log').open("xb") as log:
        p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=root,creationflags=subprocess.CREATE_NO_WINDOW,
            env=dict(os.environ,BLENDER_USER_CONFIG=str(root/'config'),TEMP=str(root),TMP=str(root)))
        try:
            p.wait(600)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    print(dump(root/'EXIT.json',dict(pid=p.pid,exit=p.returncode,elapsed_ns=time.perf_counter_ns()-start)))
    if p.returncode:
        print((root/'CONSOLE.log').read_text(errors='replace')[-1200:])
        raise SystemExit(p.returncode)
    return root


def issue(root,key):
    from PIL import Image
    data=read(root/key)
    old=read(OLD)
    report={}
    for group in ('cases','lee'):
        states=[]
        for tag in ('texture','healthy'):
            entry=data[group][tag]
            for prop in ('writable_faces','protected_faces','native_signatures'):
                assert entry[prop]==old[group][tag][prop]
            with Image.open(check(entry["colour_source"]["current"]["image"])) as img:
                states.append(np.asarray(img.convert("RGB")))
            with np.load(check(entry["native"]),allow_pickle=False) as native:
                assert native["texel_interpolation"].item()=='Linear'
            for role,view in entry["views"].items():
                with Image.open(check(view['file'])) as new, Image.open(check(old[group][tag]["views"][role]['file'])) as orig:
                    assert new.size==orig.size==(1440,1440)
                    assert not np.array_equal(np.asarray(new),np.asarray(orig))
        count=int(np.any(states[0]!=states[1],axis=-1).sum())
        assert count==197
        report[group]=dict(rgb=[sha(x.tobytes()) for x in states],changed=count)
    dump(root/'ATLAS.json',report)
    print(duplicate(pin(root/key),RAW/key))


if __name__=='__main__':
    if '--' in sys.argv: main(Path(sys.argv[-1]))
    else: issue(run(sys.argv[1],Path(__file__).resolve()),'PUBLIC.json')
