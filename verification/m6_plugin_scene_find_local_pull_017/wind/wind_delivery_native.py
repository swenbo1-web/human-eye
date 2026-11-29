"""Factory Blender-only readback and anonymous viewing copy of a real formal result."""

import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy

sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare_wind import ROOT, fixture, labels, original_render

PREVIOUS = Path(__file__).resolve().parents[2] / "m6_plugin_fengchi_native_refine_016_r1"
sys.path.insert(0,str(PREVIOUS))
from native_review import hide_internal_paths, saved_deformation

ROLES=("portrait","front","target_angle","reference_angle")


def registration(objects,source,output):
    views={}
    with original_render.studio() as (scene,cam):
        for obj in objects:
            scene.collection.objects.link(obj)
        scene.frame_set(source.frame_current,subframe=source.frame_subframe)
        for role in ROLES:
            path=output/(role+".png")
            report=original_render.render_view(scene,cam,role,"material",path)
            views[role]=dict(**report,image=fixture.file_pin(path),
                  crops={side:original_render.crop_window(point) for side,point in report["eyes"].items()})
    return views


def save_view(job,output):
    owner=output/"view_copy"
    destination=owner/"presentation/review/current.blend"
    destination.parent.mkdir(parents=True,exist_ok=False)
    before=fixture.ROOT
    try:
        fixture.ROOT=owner
        changes=hide_internal_paths()
        result=fixture.anonymous_save({"destination":str(destination)})
    finally:
        fixture.ROOT=before
    return dict(relative_path_hygiene=changes,**result)


def main(job_path):
    start,cpu=perf_counter_ns(),process_time_ns()
    path=Path(job_path).resolve(strict=True)
    output=path.parent
    requested=json.loads(path.read_bytes())
    source=fixture.file_pin(bpy.data.filepath)
    path_root=ROOT.resolve()
    if (not output.is_relative_to(path_root/"presentation_private") or
            not Path(source["path"]).is_relative_to(path_root) or source!=requested["input"]):
        raise ValueError("Unowned prepared source or independent output")
    saved=dict(input=source,pid=os.getpid(),blender_version=bpy.app.version_string)
    if requested["operation"]=="normalize_opening":
        saved.update(save_view(requested,output))
    else:
        scene=bpy.context.scene
        context={"allow_changed_topology":True,"object":requested["registered_object"]}
        try:
            obj=fixture.selected_mesh(context)
        except ValueError:
            context.pop("object")
            try:
                obj=fixture.selected_mesh(context)
            except ValueError:
                obj=None
        if obj is not None:
            saved["survey"]=fixture.survey({"object":obj.name},output)
            saved["graph_and_uv"]=labels.functional_state(obj)
            if deformed:=saved_deformation(obj,output):
                saved["saved_deformation"]=deformed
        objects=[o for o in scene.objects if o.type=="MESH" and not o.hide_render]
        saved["resources"]=dict(scene=scene.name,external_libraries=[library.filepath for library in bpy.data.libraries],
                                linked_objects=[obj.name for obj in scene.objects if obj.library],
                                resolved_meshes=[obj.name for obj in objects],images=fixture.image_receipts(),
                                output_hint=scene.render.filepath)
        if requested.get("render"):
            saved["registered_frame"]=[scene.frame_current,scene.frame_subframe]
            saved["studio_frames"]=registration(objects,scene,output)
    if fixture.file_pin(source["path"])!=source:
        raise ValueError("Independent processing touched a model result")
    saved.update(native_wall_ns=perf_counter_ns()-start,cpu_ns=process_time_ns()-cpu)
    fixture.save(output/"RECEIPT.json",saved)


if __name__=="__main__":
    main(sys.argv[sys.argv.index("--")+1])
