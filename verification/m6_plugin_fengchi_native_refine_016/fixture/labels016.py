"""Render-invariant display names and offline ordinary-handler evidence for V22."""

from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import bpy


def packed_identity(image):
    if image is None:
        return None
    return [sha256(item.packed_file.data).hexdigest() for item in image.packed_files]


def value(socket):
    item=getattr(socket,"default_value",None)
    if isinstance(item,(str,float,int,bool,type(None))):
        return item
    if isinstance(item,bpy.types.ID):
        return [item.bl_rna.identifier,item.name]
    return list(item)


def graph(tree):
    """Capture actual links and source selectors using identities independent of ID display names."""
    if tree is None:
        return None
    nodes=[]
    for node in tree.nodes:
        settings={}
        for name in ("uv_map","attribute_name","attribute_type","interpolation","projection",
                     "projection_blend","extension","blend_type","operation","is_active_output","target"):
            if hasattr(node,name):
                settings[name]=getattr(node,name)
        nodes.append(dict(name=node.name,label=node.label,type=node.bl_idname,mute=node.mute,settings=settings,
             inputs=[dict(socket=i.identifier,default=value(i)) for i in node.inputs],
             image=packed_identity(getattr(node,"image",None)),group=graph(node.node_tree) if node.type=="GROUP" else None))
    return dict(name=tree.name,nodes=nodes,links=sorted(
        (l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier,bool(l.is_muted))
        for l in tree.links),active_node=tree.nodes.active.name if tree.nodes.active else None)


def functional_state(target):
    mesh=target.data
    return dict(uv_layers=[l.name for l in mesh.uv_layers],uv_active=mesh.uv_layers.active_index,
         material_slots=[dict(name=m.name,graph=graph(m.node_tree),diffuse=list(m.diffuse_color))
                         for m in mesh.materials if m],
         object_labels=[(obj.name,obj.type,obj.data.name if obj.data else None) for obj in bpy.context.scene.objects],
         shape_keys=[k.name for k in mesh.shape_keys.key_blocks] if mesh.shape_keys else [],
         vertex_groups=[x.name for x in target.vertex_groups],
         texture_datablocks=[dict(name=i.name,pack=packed_identity(i),path=i.filepath)
                             for i in bpy.data.images if i.source=="FILE"])


def neutralize(target,job,file_pin):
    before=functional_state(target)
    if target.data.shape_keys or target.vertex_groups or bpy.data.libraries or bpy.data.texts:
        raise ValueError("unexpected source identifiers require an explicit binding review")
    mappings=[]

    def rename(kind,block,name):
        old=block.name
        block.name=name
        if block.name!=name:
            raise ValueError("neutral_name_collision")
        mappings.append(dict(kind=kind,before=old,after=block.name))

    rename("mesh",target.data,"Character mesh")
    for i,material in enumerate(target.data.materials,1):
        if material:
            rename("material",material,f"Material {i:02}")
    for i,image in enumerate(sorted((x for x in bpy.data.images if x.source=="FILE"),
                                   key=lambda x:x.filepath),1):
        if not image.packed_files:
            raise ValueError("unexpected unpacked source texture")
        rename("image",image,f"Texture {i:02}")
    after=functional_state(target)
    assert without_display_names(before)==without_display_names(after)
    dest=Path(job["destination"]).resolve()
    allowed=Path(job["output_directory"]).resolve()
    if dest.parent!=allowed or dest.name!="current.blend" or dest.exists():
        raise ValueError("new_generation_output_path_required")
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True,relative_remap=False)
    return dict(prepared=file_pin(dest),display_only_mapping=mappings,before=before,after=after)


def without_display_names(state):
    return dict(uv_layers=state["uv_layers"],uv_active=state["uv_active"],
         material_slots=[{k:v for k,v in item.items() if k!="name"} for item in state["material_slots"]],
         objects=[(a,b) for a,b,_ in state["object_labels"]],shape_keys=state["shape_keys"],
         vertex_groups=state["vertex_groups"],texture_datablocks=sorted(
             ((i["path"],i["pack"]) for i in state["texture_datablocks"])))


def ordinary(job,target,file_pin):
    expected=job["addon"]
    addon_path=Path(expected["path"])
    assert file_pin(addon_path)==expected
    spec=spec_from_file_location("m6_016_original_blender_addon_offline",addon_path)
    addon=module_from_spec(spec)
    spec.loader.exec_module(addon)
    handler=addon.BlenderMCPServer()
    assert handler.socket is None and not handler.running
    scene=handler.get_scene_info()
    world=handler.get_world_state_snapshot()
    object_reply=handler.get_object_info(target.name)
    python_reply=handler.execute_code(job["known_readonly_code"])
    assert python_reply["executed"] and handler.socket is None and not handler.running
    return dict(native_scene=scene,native_world_state=world,native_object=object_reply,native_python=python_reply,
           addon=expected,controller_stayed_offline=True)
