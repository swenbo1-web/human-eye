"""Prepare ordinary inputs from immutable 104 archives in a separate root."""
from pathlib import Path
from hashlib import sha256
import sys, os, json, subprocess, time
import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
OUT=ROOT/"source"
VAULT=ROOT/"vault"
OLD=ROOT.with_name("M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")/"source"
BLENDER=Path('D:/Tools/blender5.2/blender.exe')
sys.path[:0]=[str(HERE),str(HERE.parents[1]/"m6_plugin_skin_appearance_layer_094/fixture")]
VIEWS=("front","oblique")

def read(p):
    return json.loads(Path(p).read_bytes())

def sha(data):
    return sha256(data).hexdigest()

def pin(path):
    p=Path(path)
    return dict(path=str(p.resolve()),sha256=sha(p.read_bytes()),bytes=p.stat().st_size)

def put(p,body):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(body,stream,ensure_ascii=False,indent=2,allow_nan=False)
    return pin(p)

def check(row):
    p=Path(row["path"])
    assert all(pin(p)[k]==v for k,v in row.items())
    return p

def copy(row,dest):
    p=check(row)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(p.read_bytes())
    assert not dest.samefile(p) and pin(dest)["sha256"]==row['sha256']
    return pin(dest)

def launch(label,script,role,args=()):
    d=VAULT/label
    assert d.parent==VAULT
    d.mkdir(parents=True)
    cmd=[str(BLENDER),'-b','--factory-startup','--disable-autoexec','-t','8','--python-exit-code','13',
         '-P',str(script),'--',str(d),role]+list(args)
    put(d/'SPAWN.json',dict(args=cmd,script=pin(script),helper=pin(HERE/'common105.py'),source=pin(OLD/'PUBLIC.json')))
    start=time.perf_counter_ns()
    with (d/'CONSOLE.log').open("xb") as log:
        p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=d,creationflags=subprocess.CREATE_NO_WINDOW,
            env=dict(os.environ,BLENDER_USER_CONFIG=str(d/'config'),TEMP=str(d),TMP=str(d)))
        try:
            p.wait(600)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    print(put(d/'EXIT.json',dict(pid=p.pid,exit=p.returncode,elapsed_ns=time.perf_counter_ns()-start)))
    if p.returncode:
        print((d/'CONSOLE.log').read_text(errors='replace')[-1600:])
        raise SystemExit(p.returncode)
    return d

def openfile(item):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(check(item['blend'])),load_ui=False,use_scripts=False)
    bpy.context.view_layer.update()
    scene=bpy.context.scene
    owner=scene.objects[item['object_name']]
    m=owner.material_slots[item['material_slot']].material
    output,=[n for n in m.node_tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output]
    shader=output.inputs['Surface'].links[0].from_node
    node=shader.inputs['Base Color'].links[0].from_node
    uv=node.inputs['Vector'].links[0].from_node
    assert shader.type=='BSDF_PRINCIPLED' and node.type=='TEX_IMAGE' and uv.type=='UVMAP'
    assert (node.interpolation,node.extension,node.projection,node.image.colorspace_settings.name)==("Linear","CLIP","FLAT","sRGB")
    assert owner.data.uv_layers.active.name==uv.uv_map==item['uv_map']
    assert sha(node.image.packed_file.data)==item['colour_source']['current']['packed_sha256']
    return scene,owner,node
