"""Blender only. Measure channel responses of the 107 material layers and the isolated private reference."""
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import bpy

tmp=Path(sys.argv[sys.argv.index("--")+1])
job=json.loads((tmp/"job.json").read_bytes())
bpy.ops.wm.open_mainfile(filepath=job["source"],load_ui=False,use_scripts=False)
scene=bpy.context.scene
skin=scene.objects["Registered surface"]
assert scene.render.engine=="CYCLES"
assert len(skin.data.materials)==1
material=skin.data.materials[0].copy()
skin.data.materials.append(material)
for i in job["faces"]:
    assert skin.data.polygons[i].material_index==0
    skin.data.polygons[i].material_index=1

t=material.node_tree
nodes,links=t.nodes,t.links
out,=[n for n in nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output]
shader=out.inputs["Surface"].links[0].from_node
socket=shader.inputs["Base Color"]
base=socket.links[0].from_node
assert base.type=="TEX_IMAGE" and base.interpolation=="Linear"
assert base.projection=="FLAT" and base.extension=="CLIP"
assert base.image.colorspace_settings.name=="sRGB" and base.image.packed_file
split=[]
for key in ("off","half","full","healthy"):
    if key=="off":
        texture=base
    else:
        tex=bpy.data.images.load(job[key],check_existing=False)
        assert tex.colorspace_settings.name=="sRGB" and not tex.is_dirty
        texture=nodes.new("ShaderNodeTexImage")
        texture.image=tex
        texture.interpolation=base.interpolation
        texture.extension=base.extension
        texture.projection=base.projection
        links.new(base.inputs[0].links[0].from_socket,texture.inputs[0])
    node=nodes.new("ShaderNodeSeparateColor")
    node.mode='RGB'
    links.new(texture.outputs['Color'],node.inputs['Color'])
    split.append(node)

combine=nodes.new("ShaderNodeCombineColor")
combine.mode='RGB'
links.new(combine.outputs['Color'],socket)
result=dict(pid=os.getpid(),engine=scene.render.engine,samples=scene.cycles.samples,
            camera_transform=scene.view_settings.view_transform,version=bpy.app.version_string,frames=[])
for mask in job["masks"]:
    for i,v in enumerate(mask):
        links.new(split[int(v)].outputs[i],combine.inputs[i])
    bpy.context.view_layer.update()
    for role in ("front","oblique"):
        scene.camera=scene.objects[role]
        path=tmp/(mask+"_"+role+".png")
        assert not path.exists()
        scene.render.filepath=str(path)
        start=perf_counter()
        status=bpy.ops.render.render(write_still=True)
        assert "FINISHED" in status and path.is_file()
        result["frames"].append(dict(role=role,mask=mask,seconds=perf_counter()-start))
(tmp/"result.json").write_text(json.dumps(result))
