"""Cold-check all native states of each actual ordinary 033 delivery, with no rerender."""
from __future__ import annotations

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixtures033 import CASES, OUT, ROOT, checked, pin, read, require, write
from history033 import BLENDER, launch, native_mesh
import reopened_views031 as photographic_receipt


WEIGHTS = {"0/0": (0,0), "1/0": (1,0), "1/1": (1,1)}
FROZEN_STATES = {"0/0": "source", "1/0": "accepted", "1/1": "preview"}


def sealed_delivery(leaf, case):
    result_path = leaf/"RESULT.json"
    result = read(result_path)
    require(result["status"] == "saved_verified" and result["family"] == case
         and result["case"] == "open" and result["arm"] == "B"
         and result["gui_close"]["process_reaped"] is True and result["gui_close"]["status"] == "pass"
         and not result["gui_close"]["released_port"]["any_listener"],
         "Actual ordinary candidate lane must be cleanly closed and product-verified")
    stage = read(checked(result["stage"]))
    verification = read(checked(result["reopen"]))
    receipt = verification["save_receipt"]
    medium, draft = stage["source_medium"], stage["preview"]
    links = {"0/0": receipt["base_geometry_sha256"], "1/0": receipt["selected_geometry_sha256"],
             "1/1": receipt["evaluated_geometry_sha256"]}
    before = verification["verification"]["readback"]
    holder = receipt["last_stroke"]
    path = checked(result["delivery"])
    require(verification["verified"] and verification["saved"] and not verification["save_reapplied"]
         and all(before["checks"].values()) and verification["saved_file_unchanged"]
         and receipt["path"] == str(path) and receipt["saved_sha256"] == result["delivery"]["sha256"]
         and receipt["bytes"] == result["delivery"]["bytes"]
         and receipt["preview_ref"] == draft["preview_ref"]
         and receipt["selected_preview_ref"] == medium["preview_ref"]
         and draft["selected_geometry_sha256"] == medium["evaluated_geometry_sha256"] == links["1/0"]
         and medium["base_geometry_sha256"] == draft["base_geometry_sha256"] == links["0/0"]
         and draft["evaluated_geometry_sha256"] == links["1/1"]
         and draft["shape_key_coordinate_sha256"] == receipt["shape_key_coordinate_sha256"]
         and holder["accepted_shape_key_coordinate_sha256"] == medium["shape_key_coordinate_sha256"]
         and holder["default_weights"] == [1,1]
         and before["last_stroke"]["geometry_by_weight"] == {**links,"restored_1/1":links["1/1"]},
         "Current ordinary draft, saved file, and first cold verification disagree")
    visual_views = ["complete"] + (["closeup"] if case=="richie" else [])
    visual = {tag: photographic_receipt.photo_bundle(leaf/(tag.upper()+".json"),tag,receipt) for tag in visual_views}
    photos = {tag: {"publication": bundle["pin"],"preview_ref": bundle["body"]["preview_ref"],
                    "before_geometry_sha256": bundle["body"]["base_geometry_sha256"],
                    "evaluated_geometry_sha256": bundle["body"]["evaluated_geometry_sha256"],
                    "original_pngs":{role:value["file"] for role,value in bundle["images"].items()}}
              for tag,bundle in visual.items()}
    previous = read(OUT/"FROZEN.json")["families"][case]["source"]["all_states"]
    for row in previous.values():
        checked(row)
    return {"case":case,"delivery":result["delivery"],"worker":pin(__file__),
            "ordinary_result":pin(result_path),"ordinary_stage":result["stage"],"ordinary_verification":result["reopen"],
            "prior_frozen_fixtures":pin(OUT/"FROZEN.json"),"whole_native_arrays_from_032":{
                state:previous[label] for state,label in FROZEN_STATES.items()},
            "actual_published_geometry_by_weight":links,
            "actual_published_positions_by_weight":before["last_stroke"]["evaluated_positions_sha256_by_weight"],
            "ordinary_photographic_links":photos,"source_object":receipt["object"],
            "accepted_layer":holder["accepted_layer"],"last_stroke_layer":holder["stroke_layer"],
            "expected_named_key_digests": {"accepted":holder["accepted_shape_key_coordinate_sha256"],
                                          "last_stroke": receipt["shape_key_coordinate_sha256"]},
            "ordinary_gui_pid":result["gui_close"]["pid"],"previous_open_pid":before["pid"]}


def exact_digest(*arrays):
    """Compute the published geometry ID from native arrays independently of the plugin."""
    result = sha256()
    for item in arrays:
        if item is None:
            result.update(b"<none>")
        else:
            result.update(repr((item.dtype.str,item.shape)).encode("ascii"))
            result.update(item.tobytes())
    return result.hexdigest()


def coordinates(items):
    array = np.empty((len(items),3),dtype=np.float32)
    items.foreach_get("co",array.ravel())
    return array


def worker(request):
    import bpy

    begun=perf_counter_ns()
    job=read(request)
    file=checked(job["delivery"])
    require(bpy.app.background and Path(bpy.data.filepath).resolve(strict=True)==file
         and os.getpid() not in (job["ordinary_gui_pid"],job["previous_open_pid"]),
         "The current read is not a second cold independent Blender open")
    obj=bpy.context.scene.objects[job["source_object"]]
    keys=obj.data.shape_keys
    require(keys is not None and keys.use_relative and keys.animation_data is None,
            "Saved draft lacks independently editable relative shape keys")
    accepted, extra = (keys.key_blocks[job[name]] for name in ("accepted_layer","last_stroke_layer"))
    initial=(accepted.value,extra.value)
    require(initial == (1,1) and accepted.relative_key == keys.reference_key and extra.relative_key == accepted
         and all(not item.mute and not item.vertex_group for item in (accepted,extra)),
         "Initial saved weights and relative layer relationship differ")
    key_digests={"accepted":exact_digest(coordinates(accepted.data)),
                 "last_stroke":exact_digest(coordinates(extra.data))}
    require(job["expected_named_key_digests"]==key_digests,"Independent named key bytes differ from published save")
    base=coordinates(obj.data.vertices)
    authored=obj.data.attributes.get("custom_normal")
    authored_values=np.asarray([tuple(row.value) for row in authored.data],dtype=np.int16) if authored else None

    def collect(label, reference):
        obj.data.update()
        bpy.context.view_layer.update()
        native=native_mesh(obj)
        with np.load(checked(job["whole_native_arrays_from_032"][reference]),allow_pickle=False) as archived:
            exact={field:(rows.shape==archived[field].shape and rows.dtype==archived[field].dtype
                          and rows.tobytes()==archived[field].tobytes()) for field,rows in native.items()}
        evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        normals=np.empty((len(evaluated.corner_normals),3),dtype=np.float32)
        evaluated.corner_normals.foreach_get("vector",normals.ravel())
        geometry=exact_digest(native["local"],base,native["triangles"],native["loops"],native["polygons"],
                              normals,authored_values,native["matrix"])
        positions=sha256(native["local"].tobytes()).hexdigest()
        expected_id=job["actual_published_geometry_by_weight"][reference]
        require(all(exact.values()) and geometry==expected_id
                and positions==job["actual_published_positions_by_weight"][reference],
                f"Whole native arrays or published endpoint identity changed at {label}")
        return {"weights":[accepted.value,extra.value],"compared_fields":exact,
                "native_vertices":len(base),"triangles":len(native["triangles"]),
                "evaluated_geometry_sha256":geometry,"evaluated_positions_sha256":positions,
                "old_whole_native_pin":job["whole_native_arrays_from_032"][reference]}

    states={"opened":collect("opened","1/1")}
    try:
        for state, values in WEIGHTS.items():
            accepted.value,extra.value=values
            states[state]=collect(state,state)
    finally:
        accepted.value,extra.value=initial
        obj.data.update()
        bpy.context.view_layer.update()
    states["restored"]=collect("restored","1/1")
    require(checked(job["delivery"])==file and Path(bpy.data.filepath).resolve(strict=True)==file
            and perf_counter_ns()<job["deadline_ns"],"Cold operation modified disk bytes or exceeded its bounded time")
    write(request.parent/"REOPEN.json",{"pid":os.getpid(),"state":job["state"],"status":"verified",
        "blender":bpy.app.version_string,"native_states":states,"named_key_coordinates":key_digests,
        "source_disk_bytes_unchanged":True,"new_saves":0,"wall_ns":perf_counter_ns()-begun})


def verify_all(matrix,out,blender,timeout):
    matrix,out=matrix.resolve(),out.resolve()
    require(matrix.is_relative_to(ROOT.resolve()) and out.is_relative_to(ROOT.resolve()),
            "Read and write only the explicitly isolated current cycle paths")
    out.mkdir(parents=True,exist_ok=False)
    start=perf_counter_ns()
    reports={}
    for case in CASES:
        began=perf_counter_ns()
        leaf=out/case
        report={"case":case,"status":"failed"}
        try:
            job=sealed_delivery(matrix/(case+"_open"),case)
            result,process=launch(job,"cold_"+case,leaf,blender,timeout)
            require(result["status"]=="verified" and checked(job["delivery"]).is_file()
                 and process["pid"] not in (job["ordinary_gui_pid"],job["previous_open_pid"]),
                 "Independent cold result lacks exact custody or process separation")
            report.update(status="verified",delivery=job["delivery"],native_states=pin(leaf/"REOPEN.json"),
                          published_photos=job["ordinary_photographic_links"],process=process)
        except Exception:
            report["error"]=traceback.format_exc()
            process_file=leaf/"PROCESS.json"
            if process_file.is_file():
                report["process_receipt"]=pin(process_file)
        reports[case]={**report,"whole_check_ns":perf_counter_ns()-began}
    write(out/"RESULT.json",{"status":"verified" if all(r["status"]=="verified" for r in reports.values()) else "failed",
                              "cases":reports,"matrix":pin(matrix/"RESULT.json"),
                              "models_started":0,"new_blend_saves":0,"total_ns":perf_counter_ns()-start})
    return all(r["status"]=="verified" for r in reports.values())


if __name__ == "__main__":
    if "--" in sys.argv:
        request, = sys.argv[sys.argv.index("--")+1:]
        worker(Path(request).resolve(strict=True))
    else:
        p=argparse.ArgumentParser(description=__doc__)
        p.add_argument("--matrix",type=Path,default=ROOT/"engineering/candidate_verified")
        p.add_argument("--output",type=Path,required=True)
        p.add_argument("--blender",type=Path,default=BLENDER)
        p.add_argument("--timeout-s",type=float,default=45.)
        args=p.parse_args()
        require(5<=args.timeout_s<=300,"Use a bounded private Blender process")
        raise SystemExit(0 if verify_all(args.matrix,args.output,args.blender.resolve(strict=True),args.timeout_s) else 1)
