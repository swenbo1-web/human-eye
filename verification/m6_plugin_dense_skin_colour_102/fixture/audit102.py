"""Join full independent scans, ordinary candidate witnesses and physically delivered files."""
import sys
from collections import defaultdict
from pathlib import Path
from time import perf_counter
from hashlib import sha256
import numpy as np
from operator import itemgetter

from oracle102 import ROOT, FIX, PUBLIC, LEE, app, cold, rgb, pin, exact, read, save


def compare_order(value,job):
    truth=read(FIX/"ORDER_001/TRUTH.json")
    pieces=truth["pieces"]
    evidence=value["footprint"]
    actual=evidence["dense_scan"]
    assert actual["atlas_dimensions"]==[4096,4096]
    assert actual["material_faces"]==truth["native_face_count"]
    assert actual["candidate_cell_face_tests"]==truth["counts"]["candidates"]
    assert actual["clipped_parts"]==truth["counts"]["clipped"]
    for digest in ("candidate_sha256","clipped_sha256"):
        assert actual[digest]==truth[digest]
    scope=job["scope"]
    case=job["case"]
    assert sorted(scope["writable_faces"])==sorted(read(PUBLIC)["cases"][case]["writable_faces"])
    allowed=set(scope["writable_faces"])-set(scope["protected_faces"])
    visible=evidence["visible_whole_footprints"]
    for view in ("front","oblique"):
        work=visible[view]["work"]
        results=truth["counts"]["views"][view]
        if case=="texture" and visible[view]["candidate_parts"]==len(pieces):
            assert work["box_rows"]==results["bounds"] and work["exact_pairs"]==results["pairs"]
        assert not results["issues"]
        assert work["box_rows"]<=work["box_rows_cap"]==30000000
        assert work["exact_pairs"]<=work["exact_pairs_cap"]==12000
        assert work["clip_units"]<=work["clip_units_cap"]==200000
    camera=scope["views"][job["selected_view"]]
    matrix=np.asarray(camera["world_camera"])
    dims=np.asarray(camera["full_resolution"])
    low,high=itemgetter("x1","y1")(job["box"]),itemgetter("x2","y2")(job["box"])
    owners=defaultdict(list)
    refused=set()
    inset=float(evidence["photo_border_guard_px"])
    assert inset==2
    for row in pieces:
        xy=tuple(row["texel_top"])
        owners[xy].append(row["face"])
        projected=(np.array(row["xyz"])-matrix[:3,3])@matrix[:3,:2]
        measured=(projected*[1,-1]/camera["scale"]+.5)*dims
        margin=float(min(np.min(measured-low),np.min(high-measured)))
        if row["face"] not in allowed or margin<inset:
            refused.add(xy)
    reasons={"outside_margin_or_permission":sorted(refused),
             "off_address":truth["rejected"],"foreground":[]}
    refused.update(map(tuple,truth["rejected"]))
    if case=="foreground":
        control=read(FIX/"OWNERS_001/foreground.json")
        assert control["blend"]==scope["blend"]
        reasons["foreground"]=control["blocked_top_left"]
        refused.update(map(tuple,reasons["foreground"]))
    if case=="shared":
        control=read(FIX/"OWNERS_001/shared.json")
        assert control["blend"]==scope["blend"] and set(map(tuple,control["shared_cells"]))==set(owners)
    proposed={tuple(o["texel_top_left"]):o["native_faces"] for o in evidence["proposed"]}
    assert len(proposed)==len(evidence["proposed"])
    expected={k:v for k,v in owners.items() if k not in refused}
    assert proposed==expected,(sorted(set(proposed)^set(expected)),len(expected),len(proposed))
    assert set(map(tuple,[o["texel_top_left"] for o in evidence["retained"]]))==refused
    for refusal in evidence["retained"]:
        if refusal["reason"]=="first_layer_texel_reidentification_unverified":
            assert refusal["hit_face"]==refusal["face"]
            assert any(r["target"]==refusal["texel_top_left"] and r["texel_top"]==refusal["hit_texel_top_left"]
                       and r["face"]==refusal["face"] and r["view"]==refusal["view"] for r in truth["bad_rays"])
    return {"independent_full_scan":pin(FIX/"ORDER_001/TRUTH.json"),"dense_comparison":actual,
            "all_proposed_cells_and_owner_faces_exact":True,"whole_footprint_work":visible,
            "expected_kept":len(expected),"actual_proposed":len(proposed),
            "reasons_can_overlap":reasons,"retained":evidence["retained"]}


def audit(folder):
    started=perf_counter()
    detail=read(folder/"COLD_CHECK.json")
    native=read(exact(detail["cold_geometry_and_pixel_proof"]))
    job=read(exact(native["readback_job"]))
    slot=exact(detail["actual_ordinary_result"]).parent
    lee=read(folder/"SOURCES.json")["atlas_width"]==1024
    specs=read(LEE if lee else PUBLIC)["cases"]
    app.read=lambda path: {"cases":specs} if path==FIX/"release_001/PUBLIC.json" else read(path)
    app.ROOT=ROOT
    actual=cold.ordinary(slot) if slot.is_relative_to(ROOT/"engineering") else app.capture(slot)
    assert actual["preview_ref"]==detail["preview_ref"]
    matched=None if lee else compare_order(actual["assessment"],job)
    restoration=native["physical_restoration"]
    assert restoration["protected_native_face_count"]==len(set(range(300000))-set(job["scope"]["writable_faces"])) or lee
    material=restoration["per_slot_actual_delivery"][0]
    applied={tuple((x,(1023 if lee else 4095)-y)) for x,y in material["actual_atlas_texels"]}
    assert applied==set(tuple(p["texel_top_left"]) for p in actual["assessment"]["footprint"]["proposed"])
    if not lee:
        assert not applied.intersection(map(tuple,matched["reasons_can_overlap"]["off_address"]))
        assert not applied.intersection(map(tuple,matched["reasons_can_overlap"]["foreground"]))
    image_results={}
    for role,photos in detail["camera_readback"].items():
        summary=photos["cold_recomputed_deviations"]["whole"]["readback"]
        assert summary["max_error_increase_dn"]==0 and summary["closer_only"]>0
        assert summary["previously_equal_now_different"]==0
        frames={}
        for wire,physical in (("before","off"),("preview","on")):
            first=photos["actual_trial"][wire]
            trial=rgb(exact(first))
            rerender=native["original_photographs"][physical][role]["file"]
            assert np.array_equal(trial,rgb(exact(rerender)))
            original=job["scope"]["views"][role]["file"] if wire=="before" else None
            frames[wire]={"ordinary":first,"rendered":rerender,"rgb_sha256":sha256(trial.tobytes()).hexdigest(),
                          "rgb_match":True,"original_input":original,
                          "ordinary_png_same_as_input":first["sha256"]==original["sha256"] if original else None,
                          "ordinary_png_same_as_rendered":first["sha256"]==rerender["sha256"]}
        originals=native["original_photographs"]
        diagnostics={}
        for kind in ("zero_bounces","base_only"):
            off,on=(rgb(exact(originals[kind+"_"+r][role]["file"])) for r in ("off","on"))
            mask=cold.masks(off.shape[:2],job["box"],job["selected_view"]==role)
            diagnostics[kind]={name:int(np.sum(np.any(off!=on,axis=2)&region)) for name,region in mask.items()}
        image_results[role]={"whole":summary,"studio":native["effects"]["studio"][role],
                             "four_picture_check":frames,"diagnostics_changed_pixels":diagnostics}
    row=dict(cold_result=pin(folder/"COLD_CHECK.json"),slot=str(slot),identity=detail["preview_ref"],actual_count=len(applied),
             assigned_faces=len(material["actual_native_assignments"]),readback_and_order=matched,
             render=image_results,wall_s=perf_counter()-started)
    save(folder/"EVIDENCE.json",row)
    print(folder.name,"actual",len(applied),"faces",row["assigned_faces"],
          [(view,q["whole"]["closer_only"]) for view,q in image_results.items()],flush=True)


if __name__=="__main__":
    for arg in sys.argv[1:]:
        target=(FIX/arg).resolve(strict=True)
        assert target.parent==FIX
        audit(target)
