"""Trace a real texel near a face boundary through two Cycles cameras and 103's actual sampler check."""
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
SHA = "44c9035ea0961526dd1de1f2012d684bcf97afce"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103")


def at_blender(folder):
    import bpy
    from mathutils import Vector
    # Load only the native Blender package modules. The host-side facade uses a separate Python.
    from types import ModuleType
    pkg = ModuleType("human_eye_plugin")
    pkg.__path__ = [str(folder / "frozen.zip" / "human_eye_plugin")]
    sys.modules[pkg.__name__] = pkg
    from human_eye_plugin import local_refine_appearance_surface as frozen
    sys.path.insert(0, str(HERE.parent / "m6_skin_appearance_layer_094_review"))
    from cold import geometry
    job = json.loads((folder/"job.json").read_bytes())
    bpy.ops.wm.open_mainfile(filepath=job["file"])
    sc = bpy.context.scene
    obj = sc.objects[job["object"]]
    material = obj.data.materials[job["slot"]]
    shader, node, _ = frozen.route(material, job["uv"])
    report = dict(packed=frozen.packed_sha(node.image), actual_closest=node.interpolation,
                  model=bpy.app.version_string, engine=sc.render.engine)
    node.interpolation = "Linear"
    try:
        frozen.route(material, job["uv"])
    except frozen.native.RefineRefused as exc:
        report["actual_linear_refusal"] = str(exc)
    assert report["actual_linear_refusal"]=="local_refine_colour_sampler_footprint_unverified"
    if job["probe"]:
        index = 73246
        snapshot, faces, coords = geometry(obj)
        assert snapshot == job["mesh"]
        w = np.array([.35,.64,.01])
        tri = np.array([obj.matrix_world @ obj.data.vertices[int(v)].co for v in faces[index]])
        pt = w @ tri
        uv = w @ coords[index]
        top = (uv * [1,-1] + [0,1]) * list(node.image.size)
        report.update(native_triangle=index, native_vertices=faces[index].tolist(),
                      world=pt.tolist(), top_left=top.tolist(), barycentric=w.tolist(), views={})
        # Isolate the visible base colour. Keep the original UV link, image and real mesh.
        tree = material.node_tree
        light = tree.nodes.new("ShaderNodeEmission")
        target, = [n for n in tree.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output]
        tree.links.new(node.outputs["Color"], light.inputs["Color"])
        tree.links.new(light.outputs[0], target.inputs["Surface"])
        sc.cycles.samples = 8
        sc.cycles.max_bounces = 0
        sc.cycles.use_denoising = False
        sc.render.resolution_percentage = 100
        sc.render.resolution_x = sc.render.resolution_y = 17
        sc.render.image_settings.file_format = "OPEN_EXR"
        sc.render.image_settings.color_depth = '32'
        for label in ("front","oblique"):
            camera = sc.objects[label]
            sc.camera = camera
            assert camera.data.type=="ORTHO"
            axis = camera.matrix_world.to_quaternion() @ Vector((0,0,-1))
            camera.location = Vector(pt) - axis * .2
            camera.data.ortho_scale = .000017
            bpy.context.view_layer.update()
            success, hit, _, face, owner, _ = sc.ray_cast(bpy.context.evaluated_depsgraph_get(),camera.location,axis)
            assert success and owner == obj and face == index
            error = float(np.linalg.norm(np.array(hit)-pt) * 1000)
            assert error < .001
            case = dict(first_face=face, hit_error_scene_mm=error, central_rgb={})
            for filt in ("Closest","Linear"):
                node.interpolation = filt
                viewfile = folder / (label+"-"+filt+".exr")
                sc.render.filepath = str(viewfile)
                bpy.ops.render.render(write_still=True)
                rendered = bpy.data.images.load(str(viewfile),check_existing=False)
                assert list(rendered.size)==[17,17]
                colors = np.array(rendered.pixels[:]).reshape(17,17,4)
                assert colors[8,8,3]>.9999
                case["central_rgb"][filt] = colors[8,8,:3].tolist()
                bpy.data.images.remove(rendered)
            report["views"][label] = case
        assert snapshot == geometry(obj)[0] and frozen.packed_sha(node.image)==report["packed"]
    (folder/"result.json").write_text(json.dumps(report))


def main():
    import subprocess
    from tempfile import TemporaryDirectory
    sys.path.insert(0, str(HERE.parent / "m6_colour_surround_reference_100_review"))
    from receipts import app_transactions
    from native import read, checked, blender, rgb
    cfg = read(ROOT / "engineering/inputs/PUBLIC.json")
    result = dict(product=SHA, scope="Private in-memory route and emissive zoom only. No trial or write to a blend.",
                  cases={})
    cold = read(HERE.parent/"m6_colour_file_delivery_103_review/COLD.json")
    for slot, data, label in (("7a724b82","cases","texture"),("7a724b82","cases","healthy"),("d7238815","lee","texture")):
        spec = cfg[data][label]
        with TemporaryDirectory(prefix="m6-104-sample-") as scratch:
            folder = Path(scratch)
            subprocess.run(["git","archive","--format=zip","--output",str(folder/"frozen.zip"),SHA,
                            "human_eye_plugin"],check=True)
            job = dict(file=str(checked(spec["blend"])), object=spec["object_name"], slot=spec["material_slot"],
                       uv=spec["uv_map"],mesh=cold[slot]["mesh"],probe=data=="cases")
            blender(HERE/"check_native.py",job,folder)
            check = read(folder/"result.json")
            assert check["packed"]==spec["colour_source"]["current"]["packed_sha256"]
            checked(spec["blend"])
            result["cases"][data+"_"+label]=check
    x,y = texel = [2300,1392]
    inp, reference = [cfg["cases"]["texture"]["colour_source"][s]["image"] for s in ("current","reference")]
    target, healthy = [rgb(checked(p))[y:y+2,x-1:x+1,:].copy() for p in (inp, reference)]
    assert np.array_equal(np.argwhere((target!=healthy).any(axis=2)),[[0,1]])
    assert texel[::-1] not in cold["7a724b82"]["untouched_yx"] and 73246 not in cold["7a724b82"]["changed_faces"]
    a,b = [result["cases"]["cases_"+s] for s in ("texture","healthy")]
    assert a["top_left"]==b["top_left"]
    point = np.array(a["top_left"])
    assert np.array_equal(np.floor(point),[x,y+1])
    weight = float(np.prod(1-np.abs(point-np.array(texel)-.5)))
    assert 0 < weight < 1
    delta_rgb = target[0,1].astype(float)-healthy[0,1]
    def to_srgb(channel):
        return 255*np.where(channel<=.0031308,12.92*channel,1.055*channel**(1/2.4)-.055)
    result["test"] = dict(single_changed_tap=texel, input_rgb=target[0,1].tolist(),
                          reference_rgb=healthy[0,1].tolist(), tap_weight=weight, views={})
    for name in ("front","oblique"):
        def delta(mode):
            return np.subtract(*[r["views"][name]["central_rgb"][mode] for r in (a,b)])
        assert np.max(abs(delta("Closest"))) < 1e-6
        actual = delta("Linear")
        assert actual[0]>.01 and actual[1]<0 and abs(actual[2])<1e-5
        encoded = np.subtract(*[to_srgb(np.array(r["views"][name]["central_rgb"]["Linear"])) for r in (a,b)])
        assert np.max(abs(encoded-weight*delta_rgb)) < .1
        result["test"]["views"][name] = dict(closest_delta=delta("Closest").tolist(),
            linear_delta=actual.tolist(), srgb_equivalent_delta=encoded.tolist(),
            apparent_srgb_weight=(encoded[:2]/delta_rgb[:2]).tolist())
    (HERE/"SAMPLER.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(result["test"])


if __name__=="__main__":
    if "--" in sys.argv:
        at_blender(Path(sys.argv[sys.argv.index("--")+1]))
    else:
        main()
