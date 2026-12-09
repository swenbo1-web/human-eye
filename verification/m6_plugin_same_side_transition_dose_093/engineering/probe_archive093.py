"""Inspect actual immutable source datablocks and evaluated scene membership."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093")
INDEX = ROOT / "engineering_inputs/LEE_READY_093.json"


def read(path):
    return json.loads(path.read_bytes())


def save(path, body):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(body,f,ensure_ascii=False,indent=2)
        f.write("\n")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def native(output):
    import bpy

    sources = read(INDEX)["sources"]
    result = {}
    for role in ("a","b"):
        pin = sources[role]["source"]
        path = Path(pin["path"]).resolve(strict=True)
        assert digest(path) == pin["sha256"]
        geometric = ("curves","hair_curves","metaballs","volumes","pointclouds","grease_pencils")
        inspected = ("objects","cameras","lights","scenes","meshes","node_groups",*geometric)
        with bpy.data.libraries.load(str(path),link=False) as (contents,_):
            inventory = {key:list(getattr(contents,key,())) for key in inspected}
        assert bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False) == {"FINISHED"}
        graph = bpy.context.evaluated_depsgraph_get()
        scene = bpy.context.scene
        def details(row):
            return {"name":row.name,"type":row.type,"data":row.data.name if row.data else None,
                    "render":not row.hide_render,"instance_type":row.instance_type,
                    "instance_collection":row.instance_collection.name if row.instance_collection else None,
                    "modifiers":[item.type for item in row.modifiers],
                    "constraints":[item.type for item in row.constraints]}

        scene_objects = [{**details(row),"visible":row.visible_get()} for row in scene.objects]
        depsgraph = [{"name":row.object.original.name,"type":row.object.type,"instance":row.is_instance,
                      "show_self":row.show_self} for row in graph.object_instances]
        assert digest(path) == pin["sha256"]
        result[role] = {"position":"current" if role=="a" else "historical","file":pin,"disk_datablocks":inventory,
                        "active_scene":scene.name,"registered_object":sources[role]["object_name"],
                        "registered_rendered_meshes":sources[role].get("rendered_meshes"),
                        "registered_same_native_geometry":sources[role].get("same_native_coordinates_and_faces"),
                        "registered_render_digest_unchanged":sources[role].get("render_native_digest_unchanged"),
                        "scene_objects":scene_objects,"all_scenes":{
                            stage.name:[details(row) for row in stage.objects] for stage in bpy.data.scenes},
                        "dependency_graph":depsgraph,"source_unchanged":True}
    save(output/"NATIVE_ARCHIVE_INVENTORY.json",{"pid":os.getpid(),"roots":result})


def load(output):
    runner = read(ROOT/"engineering/a_native/same_side/ARMED_EFFECTIVE.json")["local_refine"]["reopen"]
    blender = Path(runner["blender_path"])
    assert digest(blender) == runner["blender_sha256"]
    output.mkdir(parents=True,exist_ok=False)
    argv = [str(blender),"--background","--factory-startup","--disable-autoexec",
            "--python-exit-code","9","--python",str(Path(__file__).resolve()),"--",str(output)]
    start = perf_counter_ns()
    with TemporaryDirectory(prefix="owned_blender-",dir=output) as folder:
        environment = {**os.environ,**dict.fromkeys(("TEMP","TMP","BLENDER_USER_CONFIG",
             "BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES"),folder)}
        with (output/"BLENDER.log").open("xb") as log:
            child = subprocess.Popen(argv,cwd=folder,env=environment,stdout=log,stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                child.wait(30)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(10)
    save(output/"PROCESS.json",{"kind":"independent_native_archive_library_inspection","pid":child.pid,
        "exit_code":child.returncode,"owned_handle_waited":True,"command":argv,"elapsed_ns":perf_counter_ns()-start})
    assert child.returncode == 0 and read(output/"NATIVE_ARCHIVE_INVENTORY.json")["pid"] == child.pid


if __name__ == "__main__":
    if "--" in sys.argv:
        native(Path(sys.argv[-1]))
    else:
        cli = ArgumentParser(description=__doc__)
        cli.add_argument("--output",type=Path,default=ROOT/"engineering/archive_probe_001")
        args = cli.parse_args()
        assert args.output.resolve().is_relative_to(ROOT.resolve())
        load(args.output)
