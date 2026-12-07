"""Recompute real Wind material/UV provenance against the original registered skin scope."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from freeze_holdout089 import COMMIT, GALLERY, ROOT, ScreenMesh, assert_that, checked, frozen, pin, read, save
from score_holdout089 import raw_engineering_calls

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"m6_plugin_refine_decision_argument_recovery_087/scoring"))
from native087 import measured_gui_state


def actual_wind_formation():
    path=ROOT.parent/"M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind/construct_001/SOURCES.json"
    known=read(path)
    sculpt=read(checked(known["historical_origin"]))
    provenance_path="verification/m6_held_out_skin_target_075_review/WIND_PRETRANSPLANT.json"
    registered_lineage=json.loads(subprocess.check_output(["git","show",f"{COMMIT}:{provenance_path}"],cwd=Path(__file__).resolve().parent))
    details=Path(registered_lineage["v18_topology_map"])
    assert_that(pin(details)["sha256"]==registered_lineage["map_sha256"],"Source topology lineage changed")
    preserved=read(details)["kept_original_faces"]
    baseline=read(GALLERY)["cases"]["wind"]["sources"]
    manifest=frozen()["source_files"]["wind"]
    assert_that(all(baseline[state]["source"]==manifest[state] for state in baseline),"Frozen registered Wind resources changed")
    with (np.load(checked(known["native_current"]),allow_pickle=False) as current,
          np.load(checked(known["native_archive"]),allow_pickle=False) as historic):
        old_corners=historic["triangles"]
        current_triangle,current_polygon,current_slots=current["triangles"],current["polygons"],current["material_slots"]
        start, count = current["loop_start"],current["loop_total"]
        loops,uv=current["loop_vertices"],current["uv_0"]
        confirmed=[]
        for _, current_face in known["same_current_directed_face_index"].items():
            native=int(current_face)
            original=preserved[native]
            col=slice(start[native],start[native]+count[native])
            if list(loops[col])==sculpt["polygons"][original] and np.array_equal(
                    uv[col],np.asarray([sculpt["uv"][i] for i in sculpt["polyloops"][original]],dtype=np.float32)):
                confirmed.append(native)
    assert_that(len(confirmed)==28071 and len(set(confirmed))==28071 and not known["actual_native_archive_has_face_material_ids"],
                "The original directed vertex/UV inheritance or missing historical material map changed")
    own_registered=np.isin(current_slots,baseline["current"]["skin_material_slots"])
    inherited=np.isin(current_polygon,confirmed)
    overlap=int(np.count_nonzero(own_registered&inherited))
    counts={str(int(k)):int(np.count_nonzero(inherited & (current_slots==k))) for k in np.unique(current_slots)}
    assert_that(baseline["current"]["skin_material_slots"]==[4] and baseline["historical"]["skin_material_slots"] is None and
                (int(own_registered.sum()),overlap)==(935,0),"Registered current skin unexpectedly intersects unchanged original material sheets")
    actual_shape={}
    for alias, source in baseline.items():
        with np.load(checked(source["native"]),allow_pickle=False) as seen:
            coords, tri = seen["world"], seen["triangles"]
            native_ids, slots=seen["polygons"], seen["material_slots"]
        assert_that(np.array_equal(tri,current_triangle if alias=="current" else old_corners),"Gallery and raw original source mesh topology disagree")
        views={role:ScreenMesh(coords,tri,source["views"][role]) for role in ("front","oblique")}
        own_plan=frozen()["wind"]["regions"][alias]["box"]
        possible=[]
        xc,yc=(np.linspace(own_plan[k1],own_plan[k2],9) for k1,k2 in (("x1","x2"),("y1","y2")))
        valid_old_polygons={preserved[face] for face in confirmed}
        for y in yc:
            for x in xc:
                a,why=views["oblique"].front_face(np.array([x,y]))
                if why:
                    possible.append({"reason":"no_eligible_two_view_hit","optical_reason":why})
                    continue
                b,why=views["front"].front_face(views["front"].camera.project(a[2]))
                if why or native_ids[b[0]]!=native_ids[a[0]] or np.linalg.norm(a[2]-b[2])*1000.>.008:
                    possible.append({"reason":"no_eligible_two_view_hit","optical_reason":why or "secondary_hit_not_same"})
                    continue
                slot=int(slots[a[0]])
                if alias=="current" and slot not in source["skin_material_slots"]:
                    possible.append({"reason":"no_eligible_two_view_hit","optical_reason":"first_hit_not_registered_skin","slot":slot})
                    continue
                polygon=int(native_ids[a[0]])
                retained=polygon in (confirmed if alias=="current" else valid_old_polygons)
                possible.append({"reason":"retained_polygon" if retained else "not_in_inherited_face_list","slot":slot,
                                 "first_native_polygon":polygon,"triangle":a[0]})
        grouped=dict(Counter(row["reason"] for row in possible))
        expected=frozen()["wind"]["regions"][alias]["counts"]
        assert_that(grouped==expected, "Independent raw two-view raster did not reproduce the original selected surface/retained geometry denominator")
        actual_shape[alias]={"control_box":own_plan,"grouped":grouped,"own_native_rays":possible}
    return {"actual_source":pin(path),"historical_production_topology_lineage":pin(details),"globally_retained_directed_faces_with_original_uv":len(confirmed),
            "per_slot_native_triangles_from_retained_faces":counts,"active_current_registered_skin":935,"active_current_registered_skin_in_retained_faces":overlap,
            "historical_face_material_registered":False,"actual_two_view_selection":actual_shape}


def ordinary(leaf, corroboration):
    target, reference = [corroboration["actual_two_view_selection"][alias] for alias in ("current","historical")]
    records=[call for call in raw_engineering_calls(leaf) if call["op"]=="compare_reference" and call["tag"]=="ORDINARY_CHANGED"]
    witness,=records
    value=witness["body"]
    for role, own, count in (("target",target,37),("reference",reference,81)):
        coverage=value[role]["coverage"]
        assert_that(value[role]["selection"]["box"]==own["control_box"] and coverage["attempted"]==81 and coverage["selected_first_surface_in_two_views"]==count and
                    coverage["selected_registered_skin"]==(count if role=="target" else 0) and coverage["paired_same_material_location"]==0,
                    "Actual ordinary Wind result suggests checked material outside the original admissible skin")
    assert_that(not value.get("writes") and not value.get("geometry_edit_authorized") and value["repair_direction"]["status"]=="unknown" and
                not value["observation_to_trial"]["candidates"] and
                measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json"),
                "Ordinary Wind scope changed or suggested a write without matched tissue")
    return {"actual_ordinary_result":witness["detailed_receipt"],"terminal":pin(leaf/"RESULT.json"),"actual_wire":witness["wire"],
            "unchanged_native_and_no_write_or_edit_actions":True}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--slots",type=Path,nargs="+",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    proof=actual_wind_formation()
    save(args.out,{"actual_wind_lineage":proof,"ordinary_wind_cases":[ordinary(leaf,proof) for leaf in args.slots]})
