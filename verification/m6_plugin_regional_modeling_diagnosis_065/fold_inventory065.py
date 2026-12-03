"""Inventory only the frozen v7 native rig, visible objects and declared action poses."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

import bpy


def fingerprint(path):
    with path.open("rb") as source:
        return file_digest(source,"sha256").hexdigest()


def matrix(value):
    return [list(row) for row in value]


def inventory(output,expected):
    path=Path(bpy.data.filepath).resolve(strict=True)
    initial=fingerprint(path)
    if initial!=expected or path.name!="SmoothShoulderPreview.blend":
        raise ValueError("Not the pinned v7 source")
    objects=[]
    scene=bpy.context.scene
    for obj in scene.objects:
        row={"name":obj.name,"type":obj.type,"matrix":matrix(obj.matrix_world),"hidden":obj.hide_get(),
             "hide_render":obj.hide_render,"collections":[collection.name for collection in obj.users_collection]}
        if obj.type=="MESH":
            row.update(data=obj.data.name,vertices=len(obj.data.vertices),polygons=len(obj.data.polygons),
                       materials=[item.name if item else None for item in obj.data.materials],
                       modifiers=[{"name":m.name,"type":m.type,"object":m.object.name if m.type=="ARMATURE" and m.object else None,
                                   "viewport":m.show_viewport,"render":m.show_render} for m in obj.modifiers],
                       keys=[] if obj.data.shape_keys is None else [{"name":k.name,"value":k.value,"mute":k.mute} for k in obj.data.shape_keys.key_blocks])
        if obj.type=="ARMATURE":
            anim=obj.animation_data
            row.update(data=obj.data.name,action=anim.action.name if anim and anim.action else None,
                       action_slot=anim.action_slot.identifier if anim and anim.action_slot else None,
                       nla_enabled=bool(anim and anim.use_nla and len(anim.nla_tracks)),pose_position=obj.data.pose_position,
                       bones={bone.name:{"head":list(bone.head_local),"tail":list(bone.tail_local),"rest":matrix(bone.matrix_local),
                                         "parent":bone.parent.name if bone.parent else None,"deform":bone.use_deform}
                              for bone in obj.data.bones if any(word in bone.name.casefold() for word in ("pelvis","thigh","calf","knee","foot"))})
        if obj.type=="CAMERA":
            row.update(lens=obj.data.lens,camera_type=obj.data.type,ortho_scale=obj.data.ortho_scale)
        objects.append(row)
    with output.open("x",encoding="utf8") as stream:
        json.dump({"source":str(path),"sha256":initial,"sha256_after":fingerprint(path),"pid":os.getpid(),
                   "blender":bpy.app.version_string,"scene":scene.name,"layer":bpy.context.view_layer.name,
                   "frame":scene.frame_current,"subframe":scene.frame_subframe,"coordinates_to_m":scene.unit_settings.scale_length,
                   "length_unit":scene.unit_settings.length_unit,"camera":scene.camera.name if scene.camera else None,
                   "actions":[{"name":a.name,"frame_range":list(a.frame_range),"slots":[s.identifier for s in a.slots]} for a in bpy.data.actions],
                   "scene_objects":objects},stream,ensure_ascii=False,indent=2)


if __name__=="__main__":
    opts=argparse.ArgumentParser(description=__doc__)
    opts.add_argument("output",type=Path)
    opts.add_argument("sha256")
    args=opts.parse_args(sys.argv[sys.argv.index("--")+1:])
    inventory(args.output,args.sha256)
