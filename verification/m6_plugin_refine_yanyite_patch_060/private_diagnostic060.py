"""Read only the frozen 060 original sources through independent private Blender processes."""
from __future__ import annotations

from math import fsum
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

import numpy as np

from adapter060 import changed_qualified_polygon, stage
from overlay060 import FourCornerSplit, require
from score060 import FixedDomain, repeat_precision
from open060 import ROOT as PUBLIC_RUN, PUBLIC as ARCHIVE, BLENDER
from score046 import pin, put, read, verified

PRIVATE=PUBLIC_RUN.with_name(PUBLIC_RUN.name+"-PRIVATE-SCORE")
FREEZE=PUBLIC_RUN/"annotation_001/frozen_public/PUBLIC_FREEZE.json"
FREEZE_SHA="9242dc49ce6c7d9526cd9005d6b5ed363b3fe9820f9bdcb5a23799b243236f05"
SOURCE_CURRENT="afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"
SOURCE_REFERENCE="3345bce2f270058293df9259b5743f4f25a702814b864185f631859a6315dd98"
RECORDER=Path(__file__).with_name("native060.py")


def reopen(folder, source, name, phase):
    folder.mkdir(exist_ok=False)
    owned=folder/"source.blend"
    original=verified(source)
    shutil.copyfile(original,owned)
    job=folder/"JOB.json"
    put(job,{"input":str(owned),"source_sha256":source["sha256"],"name":name,"phase":phase})
    command=[str(BLENDER),"-b","--factory-startup","--disable-autoexec",str(owned),
             "--python-exit-code","1","--python",str(RECORDER),"--",str(job)]
    env={**os.environ,"BLENDER_USER_RESOURCES":str(folder/"blender_private"),"OMP_NUM_THREADS":"1"}
    start=perf_counter_ns()
    forced=None
    with (folder/"STDOUT.txt").open("xb") as stdout,(folder/"STDERR.txt").open("xb") as stderr:
        with subprocess.Popen(command,env=env,cwd=folder,stdout=stdout,stderr=stderr,stdin=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as child:
            put(folder/"PROCESS.json",{"pid":child.pid,"command":command,"begin_ns":start})
            try:
                status=child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                forced="owned_background_blender_timeout"
                child.kill()
                status=child.wait(timeout=10)
    meta_path=folder/"NATIVE.json"
    native=pin(meta_path) if meta_path.is_file() else None
    arrays=pin(folder/"NATIVE.npz") if native else None
    unchanged=pin(original)==source and pin(owned)["sha256"]==source["sha256"]
    report={"exit":status,"reaped":True,"forced":forced,"pid":child.pid,"native":native,"arrays":arrays,
            "source_unchanged":unchanged,"wall_ns":perf_counter_ns()-start,
            "stdout":pin(folder/"STDOUT.txt"),"stderr":pin(folder/"STDERR.txt")}
    put(folder/"RESULT.json",report)
    require(status==0 and unchanged and native and read(meta_path)["pid"]==child.pid,
            f"Native Blender private reopen failed: {folder}")
    stage_own, proof = stage(native,arrays)
    return stage_own,proof,report


def original_current_repeat():
    leaf=PUBLIC_RUN/"intake/current_uv_001"
    prior=read(leaf/"RESULT.json")
    meta=verified(prior["native"])
    native=read(meta)
    require(prior["status"]=="pass" and prior["source_unchanged"] and prior["exit_code"]==0
            and native["source_sha256"]==SOURCE_CURRENT,"Published independent current UV witness changed")
    array=pin(verified(native["arrays"]))
    mesh,proof=stage(pin(meta),array)
    return mesh,proof,{"original_process":pin(leaf/"RESULT.json"),"pid":native["pid"],"native":pin(meta),
                       "arrays":array,"wall_ns":prior["wall_ns"],"ordinary_geometry":"same public current source"}


def run(target):
    begin=perf_counter_ns()
    seal=pin(FREEZE)
    require(seal["sha256"]==FREEZE_SHA,"Public freeze changed before the private task")
    public=read(FREEZE)
    require(public["saw_private_health_coordinates"] is False and len(public["public_inspection_rows"])==37,
            "Frozen public inspection domain not recovered")
    listing=ARCHIVE/"PUBLIC.json"
    matched=next(row for row in read(listing)["slots"] if row["id"]=="p043ea1f0bbf2")
    require(matched["current"]["sha256"]==SOURCE_CURRENT and matched["reference"]["sha256"]==SOURCE_REFERENCE
            and verified(matched["reference"])==(ARCHIVE/"reference/reference.blend").resolve(),
            "Archived current or physically authorized reference selected incorrectly")
    target.mkdir(parents=True,exist_ok=False)
    put(target/"SOURCES.json",{"public_freeze":seal,"018_manifest":pin(listing),"current":matched["current"],
                               "approved_reference":matched["reference"],"native_recorder":pin(RECORDER)})
    current_pre,pre_receipt,pre_process=original_current_repeat()
    current,cp,cm=reopen(target/"current_replay",matched["current"],matched["subject_name"],"060_private_current_repeat")
    reference,rp,rm=reopen(target/"reference_initial",matched["reference"],matched["subject_name"],"060_private_healthy")
    repeated,rr,rrm=reopen(target/"reference_replay",matched["reference"],matched["subject_name"],"060_private_healthy_repeat")
    groups=(pre_process,cm,rm,rrm)
    require(len({item["pid"] for item in groups})==4,"Independent native reads reused a Blender process")
    require(all(item["pose"]==cp["pose"] and item["receipts"]["uv_layer"]==cp["receipts"]["uv_layer"]
                for item in (pre_receipt,rp,rr)),"Recorded original pose or evaluated active UV identity differs")
    require(all(read(verified(item["native"]))["unit_scale_m"]==1. for item in groups),"Native Blender metric scale differs")
    precision=repeat_precision([[current_pre,current],[reference,repeated]],1000.)
    wits=changed_qualified_polygon(current,reference)
    require(wits is not None,"The declared differing original quadrilateral was not independently reproduced")
    split=FourCornerSplit(current,reference,wits,1000.)
    for first, latest in ((current_pre,current),(reference,repeated)):
        for tile in split.tiles:
            require(np.array_equal(split.nodes(first,tile),split.nodes(latest,tile)),
                    "Correspondence of repeated material positions was not exact")
    inspected=set(public["public_inspection_rows"])
    old_rows=set(split.originals["damaged"]["triangles"])
    current_unresolved=set(public["unresolved_current_rows"])
    require(current_unresolved<=inspected,"Unresolved area must stay in the public inspection footprint")
    domain=FixedDomain(current,reference,{"retained_rows":sorted(inspected)},1000.,wits,current_unresolved)
    unavailable=defaultdict_areas(domain)
    result={"status":"diagnostic_source_and_quad_verified","frozen_public":seal,
            "coordinate_readbacks":{"original_current":pre_process,"current_repeat":cm,
                                    "healthy_original":rm,"healthy_repeat":rrm},
            "actual_original_quad":split.receipt(),
            "inspection":{"original_public_rows":37,"quad_overlap_rows":sorted(inspected&old_rows),
                          "public_unresolved_rows":sorted(current_unresolved),
                          "resolved_covariate_rows":len(inspected-current_unresolved),
                          "inspection_healthy_area_mm2":domain.receipt()["independent_area_mm2"],
                          "unresolved_inspection_area_by_reason_mm2":unavailable,
                          "public_trial_qualification":public["write_qualification"],
                          "score_domain_frozen":False,"score_or_candidate_outputs_read":False},
            "same_state_native_repeat":precision, "coordinate_scope":"private diagnostic arrays only",
            "native_read_or_score_on_an_A_B_candidate":False,"new_writes_to_original_or_scene":0,
            "new_model_or_gui":0,"wall_ns":perf_counter_ns()-begin}
    put(target/"GEOMETRY_DIAGNOSTIC.json",result)


def defaultdict_areas(domain):
    keys={cell.uncertainty_reason for cell in domain.cells if cell.uncertainty_reason}
    return {key:fsum(cell.area_mm2 for cell in domain.cells if cell.uncertainty_reason==key)
            for key in sorted(keys)}


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation",default="diagnostic_001")
    arguments=parser.parse_args()
    require(arguments.generation.startswith("diagnostic_") and arguments.generation.removeprefix("diagnostic_").isdigit(),
            "Need an owned new private diagnostic generation")
    run(PRIVATE/arguments.generation)
