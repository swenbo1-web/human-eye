"""Independently score the two actual endpoints of every frozen holdout probe."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import sys

import numpy as np

from freeze_holdout089 import ROOT, REIDENTIFICATION_MM, ScreenMesh, assert_that, checked, pin, read, save

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"m6_plugin_refine_cheekward_center_direction_084/scoring"))
from ordinary084 import raw_engineering_calls


class MaterialOracle:
    def __init__(self):
        self.private = ROOT/"scoring/holdout_private/h01"
        public = ROOT/"holdout_public/h01"
        sealed = read(self.private/"FROZEN_PRIVATE.json")
        truth = checked(sealed["private_ground_truth"])
        self.truth = read(truth)["material_station_rows"]
        self.freeze = pin(self.private/"FROZEN_PRIVATE.json")
        published = read(checked(sealed["public_assets"]))
        pair = read(public/"HOLDOUT_PAIR.json")
        self.attach_gallery(checked(pair["gallery"]))
        private_meta = read(checked(sealed["private_construction"]))
        with np.load(checked(private_meta["geometry"]),allow_pickle=False) as topology:
            self.parent = topology["old_parent"]
        for role in ("current","historical"):
            source = self.gallery[role]
            assert_that(source["source"]==published["actual_blender_inputs"][role] and source["skin_material_slots"]==[0],
                        "Ordinary holdout gallery lost its independently frozen authored material/source")

    def attach_gallery(self,gallery_path):
        self.gallery_path = gallery_path
        self.gallery = read(self.gallery_path)["cases"]["artec"]["sources"]
        self.world, self.faces, self.polygons, self.material, self.screen = {}, {}, {}, {}, {}
        for role in ("current","historical"):
            source = self.gallery[role]
            with np.load(checked(source["native"]),allow_pickle=False) as n:
                self.world[role] = n["world"]
                self.faces[role] = n["triangles"]
                self.polygons[role] = n["polygons"]
                self.material[role] = n["material_slots"]
            self.screen[role]={side:ScreenMesh(self.world[role],self.faces[role],record) for side,record in source["views"].items()}
        self.axis = np.asarray(self.gallery["current"]["views"]["front"]["world_camera"])[:3,2]

    def endpoint(self, side, claimed, truth):
        source = self.gallery[side]
        view = claimed.get("view_role")
        metadata = source["views"].get(view)
        i = claimed.get("triangle")
        assert_that(metadata is not None and claimed["source"]==side and claimed["status"]=="observed" and
                    claimed["image_ref"]==metadata["image_ref"] and claimed["source_sha256"]==source["source"]["sha256"] and
                    claimed["pose_frame"]==source["frame"] and claimed["units_m"]==source["units_m"] and
                    type(i) is int and 0<=i<len(self.faces[side]) and claimed["polygon"]==self.polygons[side][i] and
                    claimed["skin_material_slot"]==self.material[side][i]==0,
                    "Endpoint is not identified in its actual original registered scene/view/pose")
        px = np.asarray(claimed["pixel"],dtype=float)
        bary = np.asarray(claimed["barycentric"],dtype=float)
        point = np.asarray(claimed["world"],dtype=float)
        assert_that([arr.shape for arr in (px,bary,point)]==[(2,),(3,),(3,)] and
                    all(np.isfinite(arr).all() for arr in (px,bary,point)) and abs(bary.sum()-1)<1e-7 and bary.min()>=-1e-7,
                    "Endpoint is not a valid finite barycentric witness")
        exact = bary @ self.world[side][self.faces[side][i]]
        point_error = float(np.linalg.norm(point-exact)*1000.)
        witness = truth["current_and_historical"][side][view]
        canonical_point = np.asarray(truth["private_canonical_historical_world"] if side=="historical" else witness["world"])
        reprojection_error = float(np.linalg.norm(exact-canonical_point)*1000.)
        ray, impossible = self.screen[side][view].front_face(px)
        actual_parent = int(self.parent[i]) if side=="historical" else i
        hit_distance = None if impossible else float(np.linalg.norm(ray[2]-exact)*1000.)
        assert_that(actual_parent==truth["original_parent"], "Endpoint belongs to a different authored material parent")
        # Our frozen eligible probes each have an unambiguous native face in both registered views.
        # A failed tie or hidden source must be returned unknown instead of reusing a neighboring face.
        assert_that(ray is not None and ray[0]==i and i==witness["triangle"],
                    "Claimed face is not the actual first hit for that material position in the named view")
        assert_that(max(point_error,reprojection_error,hit_distance)<=REIDENTIFICATION_MM,
                    "Current or historical endpoint exceeds the existing .008 mm material tolerance")
        return exact, {"triangle":i,"independent_expected_triangle":witness["triangle"],"source":side,"native_view":view,
                       "actual_material_parent":actual_parent,"native_world_reconstruction_error_mm":point_error,
                       "native_registered_material_point_error_mm":reprojection_error,"source_view_first_hit_error_mm":hit_distance}

    def judge(self, proof, truth):
        if not proof or proof.get("status")!="matched":
            return {"status":"unknown","reason":(proof or {}).get("reason","no_cross_index_material_witness")}
        if truth["status"]!="eligible":
            return {"status":"incorrect_determinate","reason":"not_eligible_in_the_independent_two_endpoint_two_view_check"}
        native_errors={}
        try:
            current,historical=[],[]
            for side, destination in (("current",current),("historical",historical)):
                point,errors=self.endpoint(side,proof[side],truth)
                destination.append(point)
                native_errors[side]=errors
        except (ValueError,TypeError,KeyError,IndexError) as exc:
            return {"status":"incorrect_determinate","reason":str(exc),"successfully_reconstructed_endpoints":native_errors}
        vec=(current[0]-historical[0])*1000.
        signed=float(vec@self.axis)
        tangent=float(np.linalg.norm(vec-signed*self.axis))
        length=float(np.linalg.norm(vec))
        claims=("signed_outward_mm","tangential_mm","distance_mm")
        measured=np.asarray([signed,tangent,length])
        reported=np.asarray([proof[key] for key in claims],dtype=float)
        desired=np.asarray([truth[key] for key in ("signed_current_minus_historical_mm","tangential_mm","total_mm")])
        case_error=abs(reported-desired)
        assert_that(np.isfinite(reported).all(),"Invalid signed geometry fields")
        if max(abs(measured-reported))>REIDENTIFICATION_MM or np.linalg.norm(np.asarray(proof["current_minus_historical_world_mm"])-vec)>REIDENTIFICATION_MM:
            return {"status":"incorrect_determinate","reason":"reported_vector_disagrees_with_its_own_native_endpoints","own_endpoints":native_errors}
        parent_face_count=int(np.count_nonzero(self.parent==truth["original_parent"]))
        if proof["material_parent_native_triangles"]!=parent_face_count:
            return {"status":"incorrect_determinate","reason":"incorrect_native_donor_coverage","expected_native_triangles":parent_face_count}
        return {"status":"correct_determinate","own_endpoints":native_errors,"native_signed_tangent_distance_mm":measured.tolist(),
                "absolute_reported_minus_true_signed_tangent_distance_mm":case_error.tolist(),
                "material_parent_native_triangles":parent_face_count,
                "same_raster_pixel_baseline_material_error_mm":truth["same_front_raster_pixel_error_mm"]}


def candidate_card(leaf, expected):
    result=read(leaf/"RESULT.json")
    meta=read(checked(result["product"]))["product"]
    assert_that(meta["commit"]==expected,"Refusing to disclose holdout scores for an unpinned product")
    return {"terminal_status":result["status"],"candidate":result["product"],"product_commit":expected,
            "scope_terminal":pin(leaf/"RESULT.json")}


def run(oracle,leaf,commit):
    meta=candidate_card(leaf,commit)
    points={}
    for call in raw_engineering_calls(leaf):
        target=call["request"].get("target") or {}
        if call["op"]!="compare_reference" or not isinstance(target.get("pixel"),list):
            continue
        xy=tuple(target["pixel"])
        assert_that(xy not in points,"Holdout contains more than one actual ordinary request for a frozen point")
        assert_that(target["image_ref"]==oracle.gallery["current"]["views"]["front"]["image_ref"],"Holdout must use its actual frozen current front")
        points[xy]=call
    per_region={}
    eligible_groups={"significantly_changed":Counter(),"normal":Counter(),"within_repeatability_inside_changed_box":Counter()}
    for name,data in oracle.truth.items():
        rows=[]
        for truth in data:
            xy=tuple(truth["original_grid_middle_pixel"])
            item=points.pop(xy,None)
            if not item:
                grade={"status":"not_run","reason":"no_owned_ordinary_call"}
            elif item["error"]:
                grade={"status":"ordinary_error","reason":item["body"].get("error") or item["body"].get("reason")}
            else:
                grade=oracle.judge(item["body"].get("material_correspondence"),truth)
            if truth["status"]=="eligible":
                category="normal" if name=="normal" else "significantly_changed" if truth["above_existing_repeatability"] else "within_repeatability_inside_changed_box"
                eligible_groups[category][grade["status"]]+=1
            rows.append({"pixel":list(xy),"independent_eligibility":truth["status"],"eligible_relative_change":truth.get("above_existing_repeatability"),
                         "ordinary_receipt":item["detailed_receipt"] if item else None,"wire":item["wire"] if item else None,
                         "ordinary_roundtrip_ns":item["packet_received_ns"] if item else None,**grade})
        per_region[name]=rows
    assert_that(not points, "Non-preregistered actual points entered a formal holdout grid receipt set")
    failures=sum(row["status"]=="incorrect_determinate" for data in per_region.values() for row in data)
    rates={name:{"eligible":count.total(),"by_result":dict(count),"correct_fraction":count["correct_determinate"]/count.total() if count.total() else None}
           for name,count in eligible_groups.items()}
    return {**meta,"private_before_results_freeze":oracle.freeze,"ordinary_gallery":pin(oracle.gallery_path),
            "material_coverage_gate":failures==0 and all((rates[name]["correct_fraction"] or 0)>=.8 for name in ("normal","significantly_changed")),
            "incorrect_determinate_total":failures,"attempts_by_fixed_region":per_region,"material_groups":rates}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,required=True)
    cli.add_argument("--fixed-product-commit",required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    assert_that(args.slot.resolve().is_relative_to(ROOT.resolve()) and args.out.resolve().is_relative_to((ROOT/"scoring").resolve()),
                "Consume isolated raw holdout evidence and keep scores separate from its public configuration")
    save(args.out,run(MaterialOracle(),args.slot,args.fixed_product_commit))
