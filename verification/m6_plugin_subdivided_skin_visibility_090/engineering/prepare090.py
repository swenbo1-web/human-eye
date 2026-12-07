"""Pin 089 real ordinary observations and freeze the 090 material selections."""
from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile
import subprocess
import sys

import numpy as np

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/"m6_plugin_local_surface_correspondence_089/engineering"))
from fixture089 import projected, ensure, exact, pin, put, read

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-SUBDIVIDED-SKIN-VERTEX-VISIBILITY-090")
OLD=ROOT.with_name("M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089")
PLANNING="d570fb59dd21dae03f702e411065c672804d5de4"
BOOK=ROOT/"engineering_inputs/CASEBOOK.json"
PROGRAM=ROOT/"engineering_inputs/POSITION_73260.json"
REUSE=ROOT/"engineering_inputs/A_089_REUSE.json"
PAIRS=ROOT/"engineering_inputs/PAIRS.json"
A_PRODUCT=ROOT/"product_089/PRODUCT.json"
A_COMMIT="4f43289e6c5f8857ce336810498f405643462ff3"
HOLDOUT_PUBLIC_SHA="43dbaa2e5fca3dbaedbd3ee8c7532e4d013b8bbe1793d7daa083a565f66a2ca1"
ENGINEERING_089_SHA="6ffa5e24e47a55793f92c5de7ce599dbf90467f20a9e3b629c37c1400e114e6e"


def fixed(path,value):
    if not path.exists():
        put(path,value)
    ensure(read(path)==value,f"Frozen receipt differs: {path}")
    return pin(path)


def export(product=A_PRODUCT, commit=A_COMMIT):
    sys.path.insert(0,str(VERIFY/"m6_plugin_eye_surface_reconstruction_066"))
    from run066 import export_product

    if not product.exists():
        export_product(commit, product.parent)
    cfg=read(product)
    ensure(cfg["product"]["commit"]==commit,"Wrong exact product export")
    return product


def copy_exact(ref,destination):
    source=exact(ref)
    destination.parent.mkdir(parents=True,exist_ok=True)
    if not destination.exists():
        copyfile(source,destination)
    record=pin(destination)
    ensure(record["bytes"]==ref["bytes"] and record["sha256"]==ref["sha256"],f"Unpinned copy: {destination}")
    return record


def stage_pairs(engine):
    original=read(exact(engine["true_dev_gallery_index"]))["pairs"]
    records={}
    holdout=exact(engine["untuned_private_holdout_ordinary"]["public_fixture"])
    ensure(pin(holdout)["sha256"]==HOLDOUT_PUBLIC_SHA,"Independent holdout seal changed")
    for name,entry in {"dev":original["retessellated"],"plane":original["plane"],"wind":original["wind"],
                       "holdout":read(holdout)}.items():
        copied={**entry}
        root=ROOT/"fixture"/name
        gallery=entry["gallery"]
        if name=="wind" and not Path(gallery["path"]).is_file():
            custody=read(OLD/"fixture/COPY_PROOF.json")["byte_identical"]
            archived=next(item for item in custody if item["local_copy"]==gallery)["original"]
            ensure(archived["sha256"]==gallery["sha256"],"Original Wind gallery identity changed")
            gallery=archived
        copied["gallery"]=copy_exact(gallery,root/"GALLERY.json")
        if entry.get("history_solver"):
            copied["history_solver"]=copy_exact(entry["history_solver"],root/"HISTORY_WORLD.npz")
        source=read(exact(copied["gallery"]))["cases"][entry["case"]]["sources"]
        for role in source.values():
            exact(role["source"])
            exact(role["native"])
            for original_png in role["views"].values():
                exact(original_png["file"])
        records[name]=copied
    fixed(PAIRS,{"pairs":records,"original_089_gallery_index":engine["true_dev_gallery_index"],
                 "independent_public_holdout":pin(holdout)})
    return records


def exact_point_seed(held, legacy, dev):
    native=read(exact(held["gallery"]))["cases"]["artec"]["sources"]
    baseline=read(exact(dev["gallery"]))["cases"]["artec"]["sources"]
    ids=np.asarray(legacy["unchanged_native_corners"],dtype=int)
    weights=np.asarray(legacy["original_barycentric"])
    face=int(legacy["exact_frozen_geometry_material_triangle"])
    with np.load(exact(native["current"]["native"]),allow_pickle=False) as actual, \
         np.load(exact(baseline["current"]["native"]),allow_pickle=False) as known:
        ensure(legacy["legacy_original_front_pixel"]==[1002.5,571.875] and
               np.array_equal(actual["triangles"],known["triangles"]) and np.array_equal(actual["triangles"][face],ids),
               "The two current inputs must preserve the exact original point and its material corners")
        point=weights@actual["world"][ids]
        dev_point=weights@known["world"][ids]
    px,_=projected(point,native["current"]["views"]["front"])
    prev,_=projected(dev_point,baseline["current"]["views"]["front"])
    ensure(face==73260 and px[0]<1002.5<prev[0] and
           np.allclose(prev,legacy["current_lateral_projection_px"],rtol=0.,atol=1e-7),px.tolist())
    # Permission membership and signed damage derive from the true existing authored Artec scope.
    sys.path.insert(0,str(VERIFY/"m6_plugin_bound_reference_to_preview_078/scoring"))
    from score078 import artec_data
    sealed,settings,_,old,faces,licensed,_,hard,mask=artec_data()
    ensure(np.array_equal(faces[face],ids) and licensed[ids].all() and not any(group[ids].any() for group in hard.values())
           and int(mask.sum())==524,"Chosen inherited reference cannot widen write scope")
    delta_mm=point*1000.-weights@old[ids]
    direction=np.asarray(settings["direction"])
    signed=float(delta_mm@direction)
    ensure(signed<-sealed["metric"]["repeat_mm"], "No independent repair margin at this originally frozen position")
    return {"same_original_material_triangle":face,"ordered_vertex_ids":ids.tolist(),"barycentric":weights.tolist(),
        "private_operator_strength":"moderate","study_freeze":"Before 090 candidate execution",
        "licensed_at_all_corners":True,"hard_protected_at_any_corner":False,"fixed_original_scoring_faces":int(mask.sum()),
        "independent_damage_depth_outward_mm":signed,"allowed_pose":native["current"]["frame"],
        "dev":{"gallery_current_source":baseline["current"]["source"],"historical_source":baseline["historical"]["source"],
               "front_pixel":prev.tolist(),"current_world":dev_point.tolist()},
        "holdout":{"gallery_current_source":native["current"]["source"],"historical_source":native["historical"]["source"],
                   "front_pixel":px.tolist(),"current_world":point.tolist()},
        "old_reference_selected_only_if_returned_by_current_ordinary_match":True,
        "origin_actual_089_retessellated_legacy":pin(OLD/"engineering_inputs/LEGACY_FIXED_73260.json")}


def stage():
    BOOK.parent.mkdir(parents=True,exist_ok=True)
    lock=subprocess.check_output(["git","-C",str(VERIFY.parent),"show",
        f"{PLANNING}:verification/m6_subdivided_skin_visibility_090/CASEBOOK.json"])
    if not BOOK.exists():
        with BOOK.open("xb") as stream:
            stream.write(lock)
    ensure(BOOK.read_bytes()==lock,"Planning CASEBOOK differs")
    book=read(BOOK)
    for role in book["sources"].values():
        exact(role["blend"])
        exact(role["native"])
    old=OLD/"ENGINEERING_FINAL.json"
    ensure(pin(old)["sha256"]==ENGINEERING_089_SHA,old)
    val=read(old)
    ensure(book["ordinary_baseline_product"]==read(exact(val["products"]["candidate"]))["product"]["commit"]==A_COMMIT,
           "Stock identity is not the tested 089 product")
    first,legacy=(val[key] for key in ("first_preparation_genuine_refusal","sole_legacy_material_point_control"))
    bad=read(exact(first["real_failed_assessment"]))
    chosen=read(exact(first["selection_receipt"]))
    ensure(bad["value"]["reason"]=="native_continuous_fold_cap_unverified" and
           not bad["value"]["moved_vertex_count"] and chosen["value"]["target"]["triangle"]==73270,
           "Original assessment refusal mismatch")
    reverted=read(exact(legacy["actual_revert"]))["value"]
    ensure(reverted["status"]=="reverted" and reverted["current_state"]["trial_attempts_used"]==1 and
           reverted["base_evaluated_geometry_exact"],"Historical actual preview/control did not restore")
    photos=legacy["actual_readable_preview_originals"]
    saved={k:v for k,v in legacy.items() if k!="actual_readable_preview_originals"}
    for path in (*photos["four_trial_originals"].values(),*photos["other_distinct_actual_trial_angles"].values()):
        exact(path)
    fixed(REUSE,{"original_seal":pin(old),"true_distinct_73270_ordinary_request_and_refusal":first,
        "true_73260_ordinary_preview_and_precise_revert":{**saved,"ordinary_originals":photos},
        "same_native_089_generation":True,"previous_below_effectiveness_threshold":True,
        "locked_a_runtime_version":A_COMMIT})
    entries=stage_pairs(val)
    frozen_point=read(OLD/"engineering_inputs/LEGACY_FIXED_73260.json")
    fixed(PROGRAM,exact_point_seed(entries["holdout"],frozen_point,entries["dev"]))
    export()
    return PAIRS


if __name__=="__main__":
    print(stage())
