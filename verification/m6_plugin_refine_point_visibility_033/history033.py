"""Prepare pinned read-only 033 archives from the real 032 render snapshots."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_last_stroke_review_031"))
from fixtures033 import CASES, FOREGROUND, OUT, ROOT, checked, decode, pin, plan, read, require, setup_code, witness_code, witness_status, write
from reopened_views031 import BLENDER, launch


def capture(script):
    output = StringIO()
    with redirect_stdout(output):
        exec(compile(script, "<033 independent Blender witness>", "exec"), {})
    return output.getvalue()


def native_mesh(obj):
    import bpy

    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    positions = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    loops = np.empty_like(faces)
    polygons = np.empty(len(faces), dtype=np.int32)
    mesh.vertices.foreach_get("co", positions.ravel())
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    mesh.loop_triangles.foreach_get("loops", loops.ravel())
    mesh.loop_triangles.foreach_get("polygon_index", polygons)
    matrix = np.array(evaluated.matrix_world, dtype=float)
    return {"local": positions, "world": positions@matrix[:3,:3].T+matrix[:3,3],
            "matrix": matrix, "triangles": faces, "loops": loops, "polygons": polygons}


def verify_native(obj, pinned):
    from hashlib import sha256

    observed = native_mesh(obj)
    with np.load(checked(pinned), allow_pickle=False) as expected:
        matches = {key: (value.dtype == expected[key].dtype and value.shape == expected[key].shape
                         and value.tobytes() == expected[key].tobytes()) for key, value in observed.items()}
    require(all(matches.values()), "Historical file does not preserve the approved full native coordinates and topology")
    return {"fields": matches, "eval_f32_sha256": sha256(observed["local"].tobytes()).hexdigest()}


def digest_base_and_keys(obj):
    from hashlib import sha256

    def digest(rows):
        xyz = np.empty((len(rows),3), dtype=np.float32)
        rows.foreach_get("co",xyz.ravel())
        return sha256(xyz.tobytes()).hexdigest()

    return {"base_coords_sha256": digest(obj.data.vertices),
            "keys":[{"name":k.name, "weight": float(k.value), "f32_sha256":digest(k.data)}
                    for k in obj.data.shape_keys.key_blocks]}


def worker(request):
    import bpy

    started = perf_counter_ns()
    job = read(request)
    state = job["state"]
    original = checked(job["delivery"])
    fixture = job["fixture"]
    subject = bpy.context.scene.objects[fixture["object"]]
    require(bpy.app.background and Path(bpy.data.filepath).resolve(strict=True) == original,
            "Historical helper input is not the pinned saved snapshot")
    initial = verify_native(subject, job["expected_native"])
    scene = bpy.context.scene
    roster = sorted(obj.name for obj in scene.objects if obj.name != FOREGROUND)
    key_identity = digest_base_and_keys(subject)
    writing = state.startswith("write_")
    installation = None
    if writing:
        installation = decode(capture(setup_code(fixture)), "FIXTURE_033=")
        require(installation["foreground"] == FOREGROUND, "Historical fixture must have its fixed foreground")
    report = capture(witness_code(fixture))
    observed = decode(report)
    center = witness_status(observed["center"], subject.name)
    vertex_near = [sample for sample in observed["nearby_facing_incidence"]
                   if witness_status(sample["ray"], subject.name) == "visible_native_position"]
    supported = {sample["vertex"] for sample in vertex_near}
    require(center == "unknown_foreign_foreground" and observed["center"]["owner"] == FOREGROUND
            and set(fixture["registered_center"]["native_vertices"]) <= supported,
            "The actual historical native witness does not isolate the exact center")
    retained = verify_native(subject, job["expected_native"])
    require(initial == retained and key_identity == digest_base_and_keys(subject)
            and roster == sorted(obj.name for obj in scene.objects if obj.name != FOREGROUND)
            and perf_counter_ns() < job["deadline_ns"],
            "QA preparation changed the frozen subject, layer, or scene object roster")
    destination = Path(job["copy_path"]).resolve()
    if writing:
        require(not destination.exists() and destination.is_relative_to(request.parent.parent.resolve())
                and bpy.ops.wm.save_as_mainfile(filepath=str(destination),copy=True,relative_remap=True,
                                                 compress=True,check_existing=False) == {"FINISHED"}
                and Path(bpy.data.filepath).resolve(strict=True) == original,
                "Could not save an exclusive historical control copy")
    else:
        require(destination == original and key_identity == job["writer_key_identity"],
                "Independent historical disk reopen changed the frozen keys")
    require(checked(job["delivery"]) == original, "The input asset bytes were overwritten")
    result = {"state": state, "pid": os.getpid(), "status": "prepared" if writing else "verified_disk_copy",
              "loaded_file": job["delivery"],"copy_file":pin(destination),"unmodified_subject_native":retained,
              "key_identity":key_identity,"installation":installation,"raw_rays":observed,
              "center_visibility":center,"proven_visible_neighbor_rays":len(vertex_near),
              "wall_ns":perf_counter_ns()-started}
    write(request.parent/"REOPEN.json",result)


def prepare(case, out, blender, timeout):
    started = perf_counter_ns()
    charts = read(OUT/"HISTORICAL_INPUTS.json")["cases"][case]
    provenance = read(OUT/"FROZEN.json")["families"][case]["source"]
    fixture = plan()[case]["center_only"]
    out = out.resolve()
    require(out.is_relative_to(ROOT.resolve()), "Historical copies must be owned by this private 033 run")
    out.mkdir(parents=True, exist_ok=False)
    owned = {}
    clocks = {}
    try:
        for name, alias in (("accepted","accepted"),("trial","preview")):
            copyfile = out/(name+".blend")
            job={"delivery":charts[name],"worker":pin(__file__),"expected_native":provenance["all_states"][alias],
                 "copy_path":str(copyfile),"fixture":fixture}
            made, clocks["write_"+name] = launch(job, "write_"+name, out/("write_"+name), blender, timeout)
            owned[name] = made["copy_file"]
            cold, clocks["reopen_"+name] = launch({**job,"delivery":owned[name],"writer_key_identity":made["key_identity"]},
                  "reopen_"+name, out/("reopen_"+name), blender, timeout)
            require(made["pid"] != cold["pid"] and cold["status"]=="verified_disk_copy",
                    "The controlling archive must be proven by an independent Blender process")
        result = {"status": "historical_center_occlusion_verified", "case": case, "accepted": owned["accepted"],
            "trial": owned["trial"],"source":pin(OUT/"HISTORICAL_INPUTS.json"),
            "fixture":pin(OUT/"FROZEN.json"),"history":charts["historical_transition"],
            "approved_center_permission":charts["approved_center_permission"],"actual_reopen":{
             name:pin(out/("reopen_"+name)/"REOPEN.json") for name in owned},"processes":clocks,
            "risk": "Read-only historical snapshot evidence only. Never reopen an editor's active draft."}
    except Exception:
        result = {"status":"failed", "case":case,"owned_artifacts":owned,"successful_processes":clocks,
                  "process_error":traceback.format_exc()}
    write(out/"RESULT.json",{**result,"total_ns":perf_counter_ns()-started})
    return result["status"]


def ordinary_row(prepared, template, session):
    """Construct the existing run024/run032 read-only route from the verified 033 copies."""
    require(prepared["status"]=="historical_center_occlusion_verified", "Historical file preparation failed")
    checked(prepared["trial"])
    checked(prepared["accepted"])
    require(template["center_permission"]==prepared["approved_center_permission"],
            "Historical geometry permission differs from the approved same-layer source")
    row = {key:value for key,value in template.items() if key not in {"limits","goal"}}
    return {**row,"id":template["case"]+"_historical_center_033","asset":prepared["trial"],"before":prepared["accepted"],
            "history":prepared["history"],"visual":template["regional_visual"],"session":session,
            "require_regional_visual_review":False}


def ordinary(prepared_file, out, arm, candidate="candidate_final"):
    """Use the actual ordinary read-only plugin in a dedicated GUI owner, after clearance."""
    import run033 as run

    started = perf_counter_ns()
    prepared = read(prepared_file)
    case = prepared["case"]
    source = run.select(arm, candidate).product()
    if arm == "B" and candidate == "candidate_final":
        require(source["commit"].startswith("d0264ece5"), "Historical B needs the frozen final native candidate")
    session = "local-review-033"
    row = ordinary_row(prepared, run.previous.row(case), session)
    reg = read(checked(row["registration"]))
    gui = run.BASE.load_owner()
    gui.ASSET_SHAS = {row["asset"]["sha256"]: case+"_historical_033"}
    support = gui.prepare()
    out = out.resolve()
    require(out.is_relative_to(ROOT.resolve()) and not out.exists(), "Ordinary history gate requires an exclusive leaf")
    owner = None
    result = {"status":"failed","arm":arm,"case":case,"original_qualification":pin(prepared_file)}
    try:
        owner=run.STD.boot(out,row,source,support,gui)
        run.REPAIR.prepare_owner(owner,out,reg["object_name"])
        cfg=read(run.previous.OLD.config(out,owner,row,source,support))
        settings=cfg["local_refine"]
        settings.pop("reopen",None)
        settings.update(center_permission=row["center_permission"],historical_transition=row["history"])
        path=out/"LIVE_HISTORY_033.json"
        write(path,cfg)
        native=run.BASE.probe(owner,out,"HISTORICAL_BEFORE",reg["object_name"])
        with run.REPAIR.r1.client(out/"ordinary",path,source["identity"]) as client:
            write(out/"TOOLS.json",client.rpc("tools/list",{}))
            tool=run.previous.SERVICE.TOOL

            def call(op, name, **args):
                wire=client.rpc("tools/call",{"name":tool,"arguments":{"op":op,"session_id":session,**args}})
                body=run.previous.OLD.body(wire)
                write(out/(name+".json"),{"isError":wire["isError"],"body":body})
                return body,wire

            view, reply=call("view_preview","ACTUAL_READ_ONLY_IMAGE_BODY",preview_ref="current",view_set="complete")
            require(not reply["isError"] and view["status"]=="preview_view" and view["saved_state"]["review_only"]
                    and view["saved_state"]["before_sha256"]==row["before"]["sha256"]
                    and view["saved_state"]["preview_sha256"]==row["asset"]["sha256"],
                    "The normal archive view did not render the private immutable pair")
            images=run.STD.previous.publication(reply,out/"COMPLETE","current")
            write(out/"COMPLETE.json",images)
            reviewed, response=call("review","ACTUAL_HISTORICAL_REVIEW",preview_ref="current",detection_detail="points")
            require(not response["isError"] and reviewed["status"]=="reviewed" and reviewed["read_only"],
                    "Ordinary read-only history transport failed")
            detector=reviewed["transition_detection"]
            binding=detector["binding"]
            require(binding["historical_trial"]=={**row["history"],"is_current_live_draft":False}
                    and binding["file_sha256"]==row["asset"]["sha256"]
                    and binding["evaluated_geometry_sha256"]==row["history"]["evaluated_geometry_sha256"]
                    and detector["writes"]==0,
                    "Actual detector did not use the owned read-only snapshot scope")
            denied, denial=call("commit","READ_ONLY_WRITE_REFUSAL",preview_ref="current",review_ref="historical",
                                operation_id="never-write-history-033",delivery="save_copy_and_reopen")
            require(denial["isError"],"Ordinary read-only history admitted a commit")
        require(run.BASE.probe(owner,out,"HISTORICAL_AFTER",reg["object_name"])==native
                and not list((out/"delivery").glob("*.blend"))
                and checked(row["before"]).is_file() and checked(row["asset"]).is_file(),
                "Ordinary history changed a scene, source, or delivery")
        result.update(status="historical_ordinary_readback",center=detector["center"],
                      detection=pin(out/"ACTUAL_HISTORICAL_REVIEW.json"),photos=pin(out/"COMPLETE.json"),
                      baseline_immutable=True,writes=0)
    except Exception:
        result["error"]=traceback.format_exc()
    finally:
        if owner is not None:
            try:
                result["owned_close"]=run.REPAIR.r1.closed_owner(owner)
                if result["owned_close"]["status"]!="pass":
                    result["status"]="unclean_shutdown"
            except Exception:
                result.update(status="unclean_shutdown",shutdown_error=traceback.format_exc())
    out.mkdir(parents=True,exist_ok=True)
    write(out/"RESULT.json",{**result,"total_ns":perf_counter_ns()-started})
    return result["status"]


if __name__ == "__main__":
    if "--" in sys.argv:
        request, = sys.argv[sys.argv.index("--")+1:]
        worker(Path(request).resolve(strict=True))
    else:
        cli=argparse.ArgumentParser(description=__doc__)
        cli.add_argument("case", choices=CASES)
        cli.add_argument("--output",type=Path,required=True)
        cli.add_argument("--blender",type=Path,default=BLENDER)
        cli.add_argument("--timeout-s",type=float,default=45.)
        cli.add_argument("--ordinary",choices=("A","B"))
        cli.add_argument("--candidate",choices=("candidate","candidate_final"),default="candidate_final")
        cli.add_argument("--prepared",type=Path,help="Pinned private preparation RESULT.json")
        args=cli.parse_args()
        if args.ordinary:
            require(args.prepared is not None and read(args.prepared)["case"]==args.case,
                    "Ordinary route needs the verified current-case archives")
            raise SystemExit(0 if ordinary(args.prepared,args.output,args.ordinary,args.candidate)=="historical_ordinary_readback" else 1)
        require(5 <= args.timeout_s <= 300,"Bound each independent owned Blender worker")
        raise SystemExit(0 if prepare(args.case,args.output,args.blender.resolve(strict=True),args.timeout_s)
                         == "historical_center_occlusion_verified" else 1)
