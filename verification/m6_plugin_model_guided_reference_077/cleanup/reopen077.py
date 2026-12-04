"""Print the genuinely opened model and its editable local shape keys."""
import json
import bpy


print("077_READBACK " + json.dumps({
    "source": bpy.data.filepath,
    "frame": bpy.context.scene.frame_current,
    "meshes": [{
        "name": obj.name, "vertices": len(obj.data.vertices),
        "keys": {key.name: key.value for key in obj.data.shape_keys.key_blocks} if obj.data.shape_keys else {},
    } for obj in bpy.context.scene.objects if obj.type == "MESH"],
}, ensure_ascii=True), flush=True)
