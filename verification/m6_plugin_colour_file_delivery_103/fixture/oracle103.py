"""Read the same ordinary contracts as 102. Compare actual rollback/save, material and per-pixel changes."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.dont_write_bytecode=True
from origin103 import (ARCHIVE,ROOT,FIX,PUBLIC,HERE,OLDER,app,cold,pin,read,save,exact,rgb,previous,decode)
from spawn103 import run as spawn
import oracle102


def attach(character):
    key={"artec":"cases","lee":"lee"}[character]
    assert pin(PUBLIC)["sha256"]=="182c77d8b9238e50a80a9e300279cb90ae05fcd0d44d7c8d33d4b84569e785e5"
    registration=read(PUBLIC)[key]
    origin=read(FIX/"ORIGIN_001.json")["items"][character]
    assert registration["texture"]["blend"]["sha256"]==origin["source"]["sha256"]
    def local(path):
        return {"cases":registration} if path==FIX/"release_001/PUBLIC.json" else read(path)
    cold.ROOT=app.ROOT=ROOT
    cold.read=app.read=local
    return registration


def record(slot):
    if slot.is_relative_to(ROOT/"engineering"):
        return cold.ordinary(slot)
    assert slot.is_relative_to(ROOT/"consumer")
    return app.capture(slot)


def compare(folder,character):
    started=perf_counter()
    check=read(folder/"COLD_CHECK.json")
    item=read(exact(check["cold_geometry_and_pixel_proof"]))
    job=read(exact(item["readback_job"]))
    result=exact(check["actual_ordinary_result"])
    prior,old_job,base=previous(character)
    _,_,_,width,_=ARCHIVE[character]
    prior_proof=read(FIX/"ORIGIN_001.json")["items"][character]
    old=prior_proof["atlas"]
    material=item["physical_restoration"]
    new=decode(job["scope"],material,width)
    decoded=read(folder/"OUTPUT/STAGES.json")["cold_full_atlas"]
    assert decoded["unchanged"]["rgb_top_left_sha256"]==old["input_rgb"]==new["input_rgb"]
    assert decoded["activated"]["rgb_top_left_sha256"]==new["verified_edited_rgb"]
    assert old["reference_rgb"]==new["reference_rgb"]
    assert old_job["scope"]["colour_source"]["current"]["packed_sha256"]==decoded["unchanged"]["packed_sha256"]
    same_coverage=new["full_colour_actions"]==old["full_colour_actions"]
    assert item["source_native"]==base["source_native"]
    assert set(job["scope"]["protected_faces"])==set(old_job["scope"]["protected_faces"])
    assert set(job["scope"]["writable_faces"])==set(old_job["scope"]["writable_faces"])
    assert all(material["all_native_except_permitted_material_assignments"].values())
    assert material["non_target_objects_and_other_channels_exact"] and material["old_shape_keys_exact"]
    assert not material["proven_boundary_violation_count"]
    assert material["verified_opaque_alpha_channels"]=={"pre":width*width,"post":width*width}
    new_mask={(x,y) for x,y in new["actual_kept"]}
    old_mask={(x,y) for x,y in old["actual_kept"]}
    evidence={"character":character,"source_file":pin(result),"old_delivery":prior_proof["real_file"],
        "current_editable_or_live_QA_copy":check["active_or_saved_file"],
        "cold_proof":pin(folder/"COLD_CHECK.json"),"old_cold_proof":pin(prior/"COLD_CHECK.json"),
        "stage_receipt":pin(folder/"OUTPUT/STAGES.json"),"same_input_and_shading":True,
        "full_atlas":new,"unchanged_prior_unknowns":sorted(new_mask&old_mask),
        "newly_preserved":sorted(new_mask-old_mask),"previously_unknown_now_written":sorted(old_mask-new_mask),
        "same_every_cell_action":same_coverage,"same_assigned_faces":new["assigned_faces"]==old["assigned_faces"],
        "same_fixed_licence":True,"same_final_native":item["actual_native"]==base["actual_native"],
        "same_final_packed_bytes":new["packed_edit_sha"]==old["packed_edit_sha"],
        "same_final_RGB":new["verified_edited_rgb"]==old["verified_edited_rgb"],
        "selected_box":job["box"],"previous_box":old_job["box"],"views":{}}
    assert not (old_mask-new_mask)
    for view in ("front","oblique"):
        photos={}
        for phase in ("registered_reference","on","off","on_again","zero_bounces_on","base_only_on"):
            if view not in base["original_photographs"][phase]:
                continue
            a=base["original_photographs"][phase][view]["file"]
            b=item["original_photographs"][phase][view]["file"]
            lhs=rgb(exact(a))
            rhs=rgb(exact(b))
            changed=int(np.count_nonzero(np.any(lhs!=rhs,axis=-1)))
            photos[phase]={"previous":a,"current":b,"new_vs_previous_rgb_changed_pixels":changed,
                           "same_png_bytes":a["sha256"]==b["sha256"]}
            if same_coverage or phase in ("registered_reference","off"):
                assert changed==0
        report=check["camera_readback"][view]["cold_recomputed_deviations"]
        summary=report["whole"]["readback"]
        assert not summary["max_error_increase_dn"] and not summary["previously_equal_now_different"]
        evidence["views"][view]={"verified":photos,"cold_comparison":report}
    if same_coverage:
        assert all(evidence[k] for k in ("same_final_RGB","same_final_native","same_assigned_faces"))
    evidence["elapsed_s"]=perf_counter()-started
    save(folder/"EVIDENCE.json",evidence)
    print("Previous vs delivery",character,same_coverage,new["physical_changes"],sorted(new_mask),flush=True)
    if result.is_relative_to(ROOT/"engineering"):
        assert job["box"]==old_job["box"] and same_coverage


def execute(character,leaf,label,score_only=False,compare_only=False):
    slot=(ROOT/leaf).resolve(strict=True)
    folder=(FIX/label).resolve()
    assert folder.parent==FIX
    attach(character)
    if not compare_only:
        prepared=record(slot)
        width=ARCHIVE[character][3]
        if not score_only:
            job=cold.job_at(slot,prepared)
            folder.mkdir()
            save(folder/"JOB.json",job)
            save(folder/"SOURCES.json",{"ordinary":prepared["ordinary_result"],"registration":pin(PUBLIC),
                 "wire":prepared.get("raw_records"),"atlas_width":width,"source_id":character,
                 "archive":pin(FIX/"ORIGIN_001.json"),
                 "QA_code":[pin(path) for path in (HERE/"cold103.py",HERE/"origin103.py",HERE/"oracle103.py",
                     HERE/"spawn103.py",OLDER/"oracle102.py",OLDER/"cold102.py",Path(cold.__file__),Path(app.__file__))]})
            spawn(folder,folder/"JOB.json",width)
        oracle102.score(slot,folder,prepared,width)
    compare(folder,character)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("character",choices=list(ARCHIVE))
    parser.add_argument("leaf")
    parser.add_argument("label")
    parser.add_argument("--score-only",action="store_true")
    parser.add_argument("--compare-only",action="store_true")
    execute(**vars(parser.parse_args()))
