"""Prove two hidden material histories share the same actual public plane pair."""
from argparse import ArgumentParser
import math
from pathlib import Path
import sys

import numpy as np

from freeze_holdout089 import ROOT, assert_that, checked, pin, read, save

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"m6_plugin_refine_cheekward_center_direction_084/scoring"))
from ordinary084 import raw_engineering_calls


def two_surfaces(index):
    pair = read(index)["pairs"]["plane"]
    manifest = checked(pair["gallery"])
    gallery = read(manifest)["cases"][pair["case"]]["sources"]
    assert_that(not pair.get("continuity_from_builder"), "The actual public plane was assigned an unauthorized material history")
    assets, vertices, mesh_faces = {}, {}, {}
    for side, source in gallery.items():
        pins = {"source":source["source"],"native":source["native"],"frame":source["frame"],"units_m":source["units_m"],
                "no_bound_material_through_time":True,"originals":{role:data["file"] for role,data in source["views"].items()}}
        assert_that(all(checked(row) for row in (pins["source"],pins["native"],*pins["originals"].values())),"Actual pinned rendered source changed")
        assets[side] = pins
        with np.load(checked(source["native"]),allow_pickle=False) as payload:
            vertices[side] = payload["world"] * source["units_m"] * 1000.
            mesh_faces[side] = payload["triangles"]
        assert_that(vertices[side].shape==(4,3) and mesh_faces[side].shape==(2,3), "The authored control no longer uses a flat square")
    poses = [info["frame"] for info in gallery.values()]
    actual, old = vertices["current"],vertices["historical"]
    assert_that(poses==[[1,0.],[1,0.]] and np.array_equal(actual,old) and np.all(actual[:,2]==0) and
                len(set(tuple(sorted(tri)) for tri in np.vstack(list(mesh_faces.values()))))==4,
                "The actual public assets do not represent the same open planar square with different diagonals")
    width = np.ptp(actual,axis=0)
    assert_that(np.allclose(width[:2],4.,atol=1e-6,rtol=0), "Unexpected published plane units or extent")
    center = actual.mean(axis=0)
    slide_center = center + [.08*width[0],0.,0.]
    bound = 1-.08*math.pi
    assert_that(bound>0 and np.linalg.norm(slide_center-center) > 2*.008,"Ambiguity control has no resolvable separation")
    shared={"actual_gallery":pin(manifest),"actual_authorized_input_pairs_index":pin(index),"published_roles":assets}
    return {"actual_public_input_and_metadata_for_both_hypotheses":shared,
            "same_exact_published_pair_for_both":True,"public_source_pose_and_edges_equal":True,
            "public_diagonals_different":True,"actual_patch_width_and_height_mm":width[:2].tolist(),
            "twice_used_public_key":pin(manifest)["sha256"],"private_hypotheses":[
                {"private_material_process":"identity_on_unit_square","same_public_gallery_sha256":pin(manifest)["sha256"],
                 "center_material_xy_mm_in_current_role": center[:2].tolist()},
                {"private_material_process":"(u,v) maps to (u+0.08*sin(pi*u)*sin(pi*v),v) preserving actual square and boundary",
                 "same_public_gallery_sha256":pin(manifest)["sha256"],"center_material_xy_mm_in_current_role":slide_center[:2].tolist(),
                 "positive_jacobian_lower_bound":bound}],"boundary_motion_both_hypotheses_mm":0,
            "hypothesis_center_material_separation_mm":float(np.linalg.norm(slide_center-center))}


def actual_refusal(leaf):
    terminal = read(leaf/"RESULT.json")
    calls = raw_engineering_calls(leaf)
    config = read(leaf/"ARMED_EFFECTIVE.json")
    block = config["local_refine"].get("expression_repair",{}).get("same_side_history") or {}
    assert_that(not block.get("material_continuity"), "The real ordinary control had a synthetic correspondence credential")
    sections = []
    for call in calls:
        if call["op"]!="compare_reference" or call["body"].get("status")!="regional_reference_compared":
            continue
        body=call["body"]
        if "shape_evidence" in body:
            history=body["shape_evidence"]["cross_draft_same_material"]
            assert_that(history["status"]=="unknown" and history["repair_direction"] is None and
                        all(not item["paired_same_material_location"] for item in history["coverage"].values()),
                        "The actual ordinary product assigned same-material continuity to an ambiguous surface")
        match=body.get("material_correspondence") or {}
        assert_that(match.get("status")!="matched" and not body.get("geometry_edit_authorized") and not body.get("writes"),
                    "The visible plane unexpectedly gave an arbitrary material point or write permission")
        sections.append({"ordinary_receipt":call["detailed_receipt"],"wire":call["wire"],"independent_shape_observed":bool(body.get("shape_evidence") or body.get("target")),
                         "no_material_matching_or_edit":True,"reported_reason":match.get("reason")})
    assert_that(bool(sections),"The plane control needs an actual successful local shape read")
    return {"pin_scope_terminal":pin(leaf/"RESULT.json"),"terminal_status":terminal["status"],"actual_ordinary_surface_readings":sections}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--index",type=Path,default=ROOT/"gallery/dev_002/PAIR_INDEX.json")
    p.add_argument("--slot",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    evidence=two_surfaces(args.index)
    if args.slot:
        evidence["ordinary_proof"]=actual_refusal(args.slot)
    save(args.out,evidence)
