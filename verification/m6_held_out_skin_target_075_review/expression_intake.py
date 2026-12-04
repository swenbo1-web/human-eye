"""Check that the public Face Cap reference actually has independently usable saved expression geometry."""
from pathlib import Path
import hashlib
import json
import bpy
import numpy as np

ASSET = Path("D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/expression_001/facecap.glb")
HERE = Path(__file__).resolve().parent
SHA = "6bfce6d0fcbb5839f5102b79733007859fef7c5df6d9eb49e2264542810b5f64"


def main():
    source = ASSET.read_bytes()
    assert hashlib.sha256(source).hexdigest() == SHA
    head_length = int.from_bytes(source[12:16],"little")
    gltf = json.loads(source[20:20+head_length])
    target, = [m for m in gltf["meshes"] if len(m["primitives"][0].get("targets",[]))==52]
    result={"source":"https://raw.githubusercontent.com/mrdoob/three.js/r169/examples/models/gltf/facecap.glb",
            "attribution":"Face Cap, credited in the Three.js example", "author":"https://www.bannaflak.com/face-cap/documentation.html",
            "local_file":str(ASSET),"source_sha256":SHA,"gltf_authoring_targets":target["extras"]["targetNames"],
            "blender":bpy.app.version_string,"whole_head_only":True}
    assert {"eyeSquint_L","cheekSquint_L"} <= set(target["extras"]["targetNames"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        status=bpy.ops.import_scene.gltf(filepath=str(ASSET))
    except RuntimeError as exc:
        status={"CANCELLED"}
        result["source_import_error"]=str(exc)
    meshes=[o for o in bpy.context.scene.objects if o.type=="MESH" and o.data.shape_keys]
    result["unmodified_native_import"] = status=={"FINISHED"} and len(meshes)==1
    if not result["unmodified_native_import"]:
        derived = ASSET.with_name("facecap_geometry.glb")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        assert bpy.ops.import_scene.gltf(filepath=str(derived))=={"FINISHED"}
        meshes=[o for o in bpy.context.scene.objects if o.type=="MESH" and o.data.shape_keys]
        result.update(geometry_copy=str(derived),geometry_copy_sha256=hashlib.sha256(derived.read_bytes()).hexdigest(),
                      geometric_import=len(meshes)==1,materials_evaluated=False)
    if len(meshes)==1:
        mesh=meshes[0].data
        keys=mesh.shape_keys.key_blocks
        rest=np.array([v.co[:] for v in keys[0].data])
        readouts={}
        for name in ("eyeSquint_L","cheekSquint_L","mouthSmile_L"):
            coords=np.array([v.co[:] for v in keys[name].data])
            reads=np.linalg.norm(coords-rest,axis=1)
            readouts[name]={"changed_vertices":int(np.count_nonzero(reads)),"peak_local_units":float(reads.max())}
        result.update(native_points=len(mesh.vertices),native_faces=len(mesh.polygons),native_targets=len(keys)-1,
                      real_key_differences=readouts,object=meshes[0].name)
    assert hashlib.sha256(ASSET.read_bytes()).hexdigest()==SHA
    (HERE/"EXPRESSION_SOURCE.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    main()
