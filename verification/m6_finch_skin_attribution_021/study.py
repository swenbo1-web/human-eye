"""Execute the frozen native archive study, preserving each completed stage."""
import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_io import CYCLE, PRIVATE, artifact, checked, fresh, read, run_blender
from design import prepare, make_smooth

CONDITIONS = ("original","historical","smooth")


def job_once(operation, directory, starting, archives, **kwargs):
    receipt = directory/"RECEIPT.json"
    if receipt.exists():
        old = read(receipt)
        if old["input_blend"]!=starting or old["operation"]!=operation:
            raise ValueError("completed_stage_has_different_source")
        return old, artifact(directory/"PROCESS.json")
    return run_blender(operation, directory, starting, archives, **kwargs)


def inspect():
    binding=read(PRIVATE/"BINDING.json")
    receipt,evidence=job_once("inspect",PRIVATE/"inspect",binding["source_copy"],binding["archives"])
    print(dict(status=receipt["status"],archive_identity=receipt["archive_mapping"],process=evidence))


def freeze():
    if not (PRIVATE/"inspect/RECEIPT.json").exists():
        raise ValueError("complete_archive_native_inspection_first")
    prepare(PRIVATE/"inspect")
    print("frozen_weights_regions_cameras_and_poses")


def produce():
    t=time.perf_counter()
    plan=read(PRIVATE/"PLAN.json")
    binding=read(PRIVATE/"BINDING.json")
    checked(plan["archive_binding"])
    checked(plan["anatomical_masks_source"])
    checked(plan["regions"])
    archives=binding["archives"]
    smooth_record=PRIVATE/"SMOOTH.json"
    if not smooth_record.exists():
        make_smooth()
    weights=plan["weight_conditions"]
    weights["smooth"]=read(smooth_record)["weights"]
    condition_records={}
    common=binding["source_copy"]
    for name in CONDITIONS:
        directory=PRIVATE/"conditions"/name
        output=directory/"write/model.blend"
        extras=dict(baseline_snapshot=plan["baseline_snapshot"],baseline_signature=plan["baseline_signature"])
        written,write_process=job_once("write_weights",directory/"write",common,archives,
            output_blend=str(output),weights=weights[name],**extras)
        native=written["output_blend"]
        if name=="original":
            common=native
        reopened,reopen_process=job_once("evaluate",directory/"evaluate",native,archives,
             expected_weights=weights[name],poses=plan["poses"],views=plan["views"],**extras)
        condition_records[name]=dict(saved=native,write=artifact(directory/"write/RECEIPT.json"),
            independent_evaluation=artifact(directory/"evaluate/RECEIPT.json"),
            write_process=write_process,independent_process=reopen_process,
            source_for_write=written["input_blend"])
        print(dict(condition=name,status=reopened["status"],frames=reopened["rendered_frames"]),flush=True)
    fresh(PRIVATE/"EXECUTED.json",dict(cycle_id=CYCLE,conditions=condition_records,planned_source=plan["archive_binding"],
        science_stages_complete=True,outer_wall_s=time.perf_counter()-t))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["inspect","freeze","produce"])
    {"inspect":inspect,"freeze":freeze,"produce":produce}[parser.parse_args().stage]()
