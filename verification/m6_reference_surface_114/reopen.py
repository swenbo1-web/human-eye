"""Post-cleanup verification in a fresh factory Blender on owned test copies only."""
from hashlib import sha256
from pathlib import Path
import json
import os
import sys
import bpy


def verify(ok):
    if not ok:
        raise ValueError("invalid copy, path or scene")


def run(root,plan,lock,report):
    verify(bpy.app.background and root.resolve(strict=True)==root and report.parent.is_relative_to(root))
    verify(not report.exists() and sha256(plan.read_bytes()).hexdigest()==lock)
    listed=json.loads(plan.read_bytes())
    result=[]
    for entry in listed["copies"]:
        path=root/entry["name"]
        verify(path.resolve(strict=True)==path and path.is_relative_to(root) and path.suffix==".blend")
        original=entry["sha256"]
        verify(sha256(path.read_bytes()).hexdigest()==original)
        verify(bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False,use_scripts=False)=={"FINISHED"})
        scene=bpy.context.scene
        mesh=[o for o in scene.objects if o.type=="MESH"]
        verify(Path(bpy.data.filepath).resolve()==path and mesh and scene.camera is not None
               and not bpy.data.is_dirty and sha256(path.read_bytes()).hexdigest()==original)
        result.append(dict(name=entry["name"],sha256=original,mesh_objects=len(mesh),
                           vertices=sum(len(o.data.vertices) for o in mesh),
                           faces=sum(len(o.data.polygons) for o in mesh)))
    with report.open("x",encoding="ascii") as file:
        json.dump(dict(pid=os.getpid(),version=bpy.app.version_string,plan=lock,files=result),
                  file,allow_nan=False,indent=2)


if __name__=="__main__":
    root,plan,key,output=sys.argv[sys.argv.index("--")+1:]
    run(Path(root),Path(plan),key,Path(output))
