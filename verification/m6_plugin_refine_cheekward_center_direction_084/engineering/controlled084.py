"""Author and register native controls without changing the historical source."""
from copy import deepcopy
from pathlib import Path
import sys

import numpy as np

VERIFY = Path(__file__).resolve().parents[2]
for folder in ("m6_plugin_model_guided_reference_077", "m6_plugin_refine_local_profile_037"):
    sys.path.insert(0, str(VERIFY/folder))
from render077 import BLENDER, ORIGIN, _images, _modules, _require_file, _run_blender, load, receipt, write


def build_native(job_path, leaf):
    import bpy
    from mathutils import Vector

    job = load(job_path)
    native, visual, _ = _modules()
    old = job["historical"]
    source = bpy.context.scene
    obj = source.objects[old["object_name"]]
    if obj.mode == "SCULPT" and bpy.context.view_layer.objects.active == obj:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.view_layer.update()
    base = native.mesh_read(obj)
    with np.load(_require_file(old["native"])["path"], allow_pickle=False) as data:
        assert np.array_equal(base.world,data["world"]) and np.array_equal(base.faces,data["triangles"])
    assert [source.frame_current,source.frame_subframe] == old["frame"]
    assert source.unit_settings.scale_length == old["units_m"]
    study_mm = old["units_m"] * 1000
    outward = np.asarray(old["views"]["front"]["world_camera"],dtype=float)[:3,2]
    variant = job["variant"]
    forecast = base.world.copy()
    if variant == "far_only":
        authored = job["far_control"]
        offset = (base.world-np.asarray(authored["far_anchor_world_m"])) * study_mm
        weight = np.maximum(0.,1.-np.sum(offset**2,axis=1)/authored["bump_radius_mm"]**2)**2
        forecast -= (authored["bump_peak_inward_mm"]/study_mm) * weight[:,None] * outward[None,:]
        selected = np.flatnonzero(weight>0.)
        assert len(selected)==authored["changed_vertices_in_fixture"] and not np.isin(base.faces[73260],selected).any()
    elif variant == "common":
        forecast += .10/study_mm*outward
        selected = np.arange(len(base.world))
    elif variant == "higher":
        offset = (base.world-np.asarray(job["healthy_center_world"])) * study_mm
        weight = np.maximum(0.,1.-np.sum(offset**2,axis=1)/1.5**2)**2
        forecast += .25/study_mm * weight[:,None] * outward[None,:]
        selected = np.flatnonzero(weight>0.)
        assert len(selected)>0 and not np.isin(base.faces[219218],selected).any()
    else:
        assert variant == "normal"
        selected = np.array([],dtype=np.int32)
    if variant == "common":
        obj.location += Vector(.10/study_mm*outward)
    else:
        inverse = obj.matrix_world.inverted()
        for i in selected:
            obj.data.vertices[int(i)].co = inverse @ Vector(forecast[i])
        obj.data.update()
    bpy.context.view_layer.update()
    shape = native.mesh_read(obj)
    assert np.array_equal(base.faces,shape.faces) and np.array_equal(base.loops,shape.loops) and np.array_equal(base.polygons,shape.polygons)
    error = float(np.max(np.linalg.norm(shape.world-forecast,axis=1)*study_mm))
    assert error < .001,error
    changed = np.flatnonzero(np.any(base.world!=shape.world,axis=1))
    assert np.array_equal(changed,selected),(changed.tolist(),selected.tolist())
    output = leaf/"CONTROL.blend"
    assert not output.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=True)=={"FINISHED"}
    art = receipt(output)
    assert native.mesh_read(obj).geometry() == shape.geometry()
    # Tight registration is made only from actual stored copies and native render
    # bytes. No old camera/picture is falsely assigned to the authored file.
    assert bpy.ops.wm.open_mainfile(filepath=art["path"],load_ui=False,use_scripts=False)=={"FINISHED"}
    source = bpy.context.scene
    obj = source.objects[old["object_name"]]
    bpy.context.view_layer.update()
    actual = native.mesh_read(obj)
    assert np.array_equal(shape.world,actual.world) and actual.geometry()==shape.geometry()
    data=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    materials=native.coordinates(data.polygons,"material_index",1,np.int32)[actual.polygons]
    npz = leaf/"NATIVE.npz"
    with npz.open("xb") as stream:
        np.savez_compressed(stream,world=actual.world,triangles=actual.faces,polygons=actual.polygons,
                            triangle_loops=actual.loops,material_slots=materials)
    meshes, appearance, _ = visual.context(source,obj,actual.geometry())
    views = {r:old["views"][r] for r in ("front","oblique")}
    output_views = _images(leaf,source,meshes,views,art,actual.geometry(),visual)
    assert native.mesh_read(obj).geometry()==actual.geometry() and receipt(output)==art and receipt(old["source"]["path"])==old["source"]
    result = {"source":art,"object_name":obj.name,"frame":old["frame"],"units_m":old["units_m"],
              "origin":"Isolated Blender research control authored from matched original historical Artec scan",
              "geometry_sha256":actual.geometry(),"appearance_sha256":appearance,"native":receipt(npz),
              "independent_native":old["native"],"same_native_coordinates_and_faces":variant=="normal",
              "rendered_meshes":[item.name for item in meshes],"skin_material_slots":old["skin_material_slots"],
              "views":output_views,"render_native_digest_unchanged":True}
    write(leaf/"RENDERED.json",{"pid":__import__("os").getpid(),"current":result,
        "authored_variant":variant,"manufacture_error_mm":error,"moved_vertex_count":int(len(changed)),
        "moved_vertex_indices":changed.tolist() if variant!="common" else None,
        "unchanged_historical_source":True,"cold_stored_authoring_world_coordinates_exact":True})


def manufacture(variant):
    from prepare084 import GALLERY,ROOT,prepare
    prepare()
    leaf=ROOT/"controlled"/variant
    leaf.mkdir(parents=True,exist_ok=False)
    registered=load(GALLERY)
    old=registered["cases"]["artec"]["sources"]["historical"]
    old_measurement=load(ROOT/"engineering/s01/stock_main/STOCK_FIXED_FAR_ORDINARY_COMPARE.json")["value"]["reference"]
    spec=load(ROOT/"engineering_inputs/PREFLIGHT.json")
    process=_run_blender(BLENDER,{"source":old["source"],"historical":old,"variant":variant,
      "far_control":spec["normal_center_only_far_damaged"],"healthy_center_world":old_measurement["world"]},
      leaf,110,worker=Path(__file__),required_result="RENDERED.json")
    exact=load(leaf/"RENDERED.json")
    gallery=deepcopy(registered)
    gallery["cases"]["artec"]["sources"]["current"]=exact["current"]
    write(leaf/"GALLERY.json",gallery)
    write(leaf/"FIXTURE.json",{"gallery":receipt(leaf/"GALLERY.json"),"authored":receipt(leaf/"RENDERED.json"),
        "process":process,"old_original_current_png":registered["cases"]["artec"]["sources"]["current"]["views"]["front"]["file"],
        "old_original_current_ref":registered["cases"]["artec"]["sources"]["current"]["views"]["front"]["image_ref"],
        "new_original_source_png":exact["current"]["views"]["front"]["file"]})


def enforce(rpc,leaf,session,sources,owner,subject,before,variant):
    from check084 import ROOT,ensure,host,invoke,load_originals,pick,pin,put,read
    from candidate081 import fail, prepare_args
    from candidate084 import controls

    exact=read(ROOT/"controlled"/variant/"FIXTURE.json")
    params=pick(session,sources,[1002.5,570.0],[1002.5,570.0],"cheekward_slope")
    if variant=="far_only":
        old={**params,"target":{**params["target"],"image_ref":exact["old_original_current_ref"]}}
        fail(rpc,leaf,"OLD_ARCHIVAL_FAULTED_CURRENT_REGISTRATION_NOT_REUSABLE",prepare_args({k:v for k,v in old.items() if k!="measurement_detail"}))
    load_originals(rpc,leaf,session,sources,("front",))
    plain=invoke(rpc,leaf,"VALID_REGISTERED_CONTROL",params)
    if variant=="far_only":
        expected=controls(plain,(0.,.1969317,-.1969317))
        reason="cheekward_center_within_repeatability"
        ensure(expected["center"]["triangle"]==73260 and expected["far"]["triangle"]==219218,plain)
    elif variant=="normal":
        expected=controls(plain,(0.,0.,0.))
        reason="cheekward_center_within_repeatability"
    elif variant=="common":
        expected=controls(plain,(-.10,-.10,0.))
        reason="cheekward_common_displacement_without_local_shape_difference"
    else:
        expected=plain["cheekward_center"]
        ensure(expected["status"]=="measured" and expected["center_to_history_mm"]<-.021 and abs(expected["far_to_history_mm"])<.021,plain)
        reason="cheekward_center_recovery_requires_inward_direction"
    ensure(plain["transfer"]!="supported" and expected["reason"]==reason,plain)
    rejected=fail(rpc,leaf,"VALID_REGISTERED_CONTROL_NO_PREPARATION",
                  prepare_args({k:v for k,v in params.items() if k!="measurement_detail"}),reason)
    ensure(host.base.probe(owner,leaf,"NATIVE_CONTROL_PRESERVED",subject)==before,"control created a draft")
    return {"authored_fixture":exact,"actual_valid":expected,"no_prepare":rejected}


if __name__ == "__main__":
    if "--" in sys.argv:
        build_native(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        for variant in sys.argv[1:]:
            manufacture(variant)
