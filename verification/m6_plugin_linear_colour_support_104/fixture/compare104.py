"""Compare independent geometry, ordinary proposals, native edits and the selected photos."""
from collections import defaultdict
from pathlib import Path
import sys
from time import perf_counter
import numpy as np
from context104 import ROOT, FIX, HERE, read, save, pin, exact, decode
from oracle104 import attach, record
from links104 import validate


def compare(folder):
    tick=perf_counter()
    report=read(folder/'COLD_CHECK.json')
    job=read(folder/'JOB.json')
    which=read(folder/'SOURCES.json')
    character=which["source_id"]
    mode=which["sampler"]
    size=which["atlas_width"]
    slot=exact(report["actual_ordinary_result"]).parent
    manifest,sampling=attach(character,slot)
    assert manifest==exact(which["registration"]) and mode==sampling
    linear=mode=="Linear"
    evidence=FIX/("ORDER_001" if linear else "PRE_001")/(character+"_"+mode+".json")
    truth=read(evidence)
    independent=[pin(evidence)]
    blocked=set(map(tuple,truth["rejected"]))
    if linear:
        rays=FIX/"CENTRES_001"/(character+".json")
        centre=read(rays)
        assert centre["geometry"]==pin(evidence)["sha256"]
        assert len(centre["observations"])==len(truth["parts"])
        independent.append(pin(rays))
        blocked.update(map(tuple,centre["rejected"]))
    if job["case"] in ("foreground","shared"):
        other=FIX/"OWNERS_002"/(job["case"]+".json")
        extra=read(other)
        independent.append(pin(other))
        assert extra["source"]==job["scope"]["blend"] and extra["stationary_source_geometry_confirmed"]
        blocked.update(map(tuple,extra["blocked_linear"]))
    writable=set(job["scope"]["writable_faces"])-set(job["scope"]["protected_faces"])
    original={tuple(z["top_left"]):sorted(z["faces"]) for z in truth["owners"]}
    assert len(original)==truth["changed"]
    box=job["box"]
    lower=np.asarray([box["x1"],box["y1"]])
    upper=np.asarray([box["x2"],box["y2"]])
    camera=job["scope"]["views"][job["selected_view"]]
    matrix=np.asarray(camera["world_camera"])
    margins=defaultdict(list)
    for piece in truth["parts"]:
        xy=tuple(piece["texel_top"])
        projected=(np.asarray(piece["xyz"])-matrix[:3,3])@matrix[:3,:2]
        screen=(projected*[1,-1]/camera["scale"]+.5)*np.asarray(camera["full_resolution"])
        left=float((screen-lower).min())
        right=float((upper-screen).min())
        margins[xy].append(min(left,right))
    actual=record(slot)["assessment"]["footprint"]
    assert actual["photo_border_guard_px"]==2 and actual["uv_guard_normalized"]==2**-20
    assert actual["candidate_cell_face_tests"]==truth["candidates"]
    if linear:
        real=actual["linear_sampling"]
        assert truth["clipped"]==real["owners"]
        assert len(set(f for z in original.values() for f in z))==real["native_faces"]
        if "dense_scan" in actual:
            for field in ("candidate_sha256","clipped_sha256"):
                assert truth[field]==actual["dense_scan"][field]
    expect={}
    rows=[]
    for xy,owners in sorted(original.items()):
        reasons=[]
        if xy in blocked:
            reasons.append("no_complete_two_view_evidence")
        if set(owners)-writable:
            reasons.append("unauthorized_owner")
        if not margins[xy] or min(margins[xy])<2:
            reasons.append("whole_polygon_outside_inset")
        if not reasons:
            expect[xy]=owners
        rows.append(dict(texel_top=xy,owners=owners,inset=min(margins[xy]),retain=reasons))
    proposed={tuple(z["texel_top_left"]):sorted(z["native_faces"]) for z in actual["proposed"]}
    logged={tuple(z["texel_top_left"]) for z in actual["retained"]}
    assert expect==proposed and logged==set(original)-set(expect)
    proof=read(exact(report["cold_geometry_and_pixel_proof"]))
    restored=proof["physical_restoration"]
    stages=read(folder/"OUTPUT/STAGES.json")["cold_full_atlas"]
    image=decode(job["scope"],restored,size)
    assert all(restored["all_native_except_permitted_material_assignments"].values())
    assert restored["non_target_objects_and_other_channels_exact"] and restored["old_shape_keys_exact"]
    assert restored["alpha_opaque"] and not restored["proven_boundary_violation_count"]
    assert mode==restored["interpolation"]
    assert stages["activated"]["rgb_top_left_sha256"]==image["verified_edited_rgb"]
    assert stages["unchanged"]["rgb_top_left_sha256"]==image["input_rgb"]
    assert image["physical_changes"]==len(expect) and set(map(tuple,image["actual_kept"]))==logged
    assert set(image["assigned_faces"])==set(f for z in expect.values() for f in z)
    assert proof["on_off_on_pixels_exact"] and proof["camera_and_studio_identity"] and proof["off_returns_actual_source"]
    photos={v:{k:z["readback"] for k,z in data["cold_recomputed_deviations"].items()} for v,data in report["camera_readback"].items()}
    clean=all(row["whole"]["closer_only"] and not row["whole"]["max_error_increase_dn"] and not row["whole"]["previously_equal_now_different"] for row in photos.values())
    direct=report["zero_bounce_and_base_only_outside"]
    if "saved_file" in report["ordinary_role"] and not (folder/"LINKS.json").exists():
        validate(folder)
    verified=pin(folder/"LINKS.json") if (folder/"LINKS.json").exists() else None
    out=dict(closed_file=report["active_or_saved_file"],cold_proof=pin(folder/"COLD_CHECK.json"),links=verified,
             evidence=independent,script=pin(Path(__file__)),source=pin(folder/"SOURCES.json"),
             sampler=mode,character=character,box=box,selected_view=job["selected_view"],
             complete_texel_proposal_and_native_match=True,source_ownership=rows,retained=actual["retained"],
             packed_atlas=image,photos=photos,no_channel_error_increase_and_both_improve=bool(clean),
             selected_outside_direct=direct,wall_s=perf_counter()-tick)
    save(folder/"EVIDENCE.json",out)
    print(folder.name,len(expect),logged,clean,direct,{v:[z["closer_only"],z["max_error_increase_dn"],z["remaining_off_reference"]] for v,p in photos.items() for z in [p["whole"]]},flush=True)


if __name__=="__main__":
    for name in sys.argv[1:]:
        folder=(FIX/name).resolve(strict=True)
        assert folder.parent==FIX
        compare(folder)
