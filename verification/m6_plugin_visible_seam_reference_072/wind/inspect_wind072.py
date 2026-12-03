"""Inspect material and mesh capabilities of a private copy before factoring."""
import json
from pathlib import Path
import sys

import bpy


if __name__ == "__main__":
    approved, output = map(Path,sys.argv[sys.argv.index("--")+1:])
    reg = json.loads(approved.read_bytes())
    scene = bpy.context.scene
    obj = scene.objects[reg["object_name"]]
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(graph).data
    rows = {"attributes":[(attr.name,attr.domain,attr.data_type) for attr in mesh.attributes],
            "uv_layers":[(uv.name,uv.active,uv.active_render) for uv in mesh.uv_layers],
            "material":[{"slot":idx,"name":mat.name,"active_output":[(n.name,n.target) for n in mat.node_tree.nodes
                    if n.type=="OUTPUT_MATERIAL" and n.is_active_output],
                "links":[(wire.from_node.name,wire.from_node.type,wire.from_socket.name,
                          wire.to_node.name,wire.to_socket.name) for wire in mat.node_tree.links],
                "nodes":[{"name":n.name,"type":n.type,"image":n.image.name if n.type=="TEX_IMAGE" and n.image else None,
                          "inputs":[(s.name,s.identifier) for s in n.inputs if s.is_linked]} for n in mat.node_tree.nodes]}
                        for idx,mat in enumerate(mesh.materials)]}
    with output.open("x",encoding="utf8") as stream:
        json.dump(rows,stream,indent=2,ensure_ascii=False)
