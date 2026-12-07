"""Verify all points in the original development grids against their authored material charts."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import numpy as np

from freeze_holdout089 import GALLERY, ROOT, assert_that, checked, eligible_mate, frozen, pin, project_many, read, save
from score_holdout089 import MaterialOracle, candidate_card, raw_engineering_calls


class DevelopmentOracle(MaterialOracle):
    def __init__(self, index, variant):
        pair=read(index)["pairs"][variant]
        self.attach_gallery(checked(pair["gallery"]))
        legacy=read(GALLERY)["cases"]["artec"]["sources"]["historical"]
        with np.load(checked(legacy["native"]),allow_pickle=False) as old:
            self.canonical_world=old["world"]
            self.canonical_faces=old["triangles"]
        assert_that(np.array_equal(self.canonical_faces,self.faces["current"]) and
                    np.linalg.norm(self.canonical_world-self.world["current"],axis=1).max()>0,
                    "Original current material triangles not from development provenance")
        self.front=legacy["views"]["front"]
        self.parent=self.original_triangle_indices(variant)

    def original_triangle_indices(self, variant):
        points=np.asarray(self.canonical_world,dtype=np.float32)
        faces=self.canonical_faces
        n=len(points)
        parents=np.arange(len(faces))
        if variant=="same_index":
            assert_that(np.array_equal(faces,self.faces["historical"]) and np.array_equal(points,self.world["historical"]),
                        "Same-order positive no longer has the exact historical geometry")
            return parents
        if variant=="retessellated":
            pixels,depth=project_many(self.canonical_world[faces].mean(axis=1),self.front)
            x,y=pixels.T
            split=(960<=x)&(x<=1045)&(515<=y)&(y<=610)&(abs(depth-depth[73260])<.010)
            ids=np.flatnonzero(split)
            assert_that(len(ids)==264,"Development subdivision definition changed after the fixed input")
            parent=faces[ids]
            vertices=np.arange(n,n+len(ids))
            points=np.vstack((points,points[parent].astype(float).mean(axis=1).astype(np.float32)))
            kids=[np.stack((parent[:,i],parent[:,(i+1)%3],vertices),axis=1) for i in range(3)]
            faces=np.concatenate((faces[~split],*kids))
            parents=np.concatenate((parents[~split],ids,ids,ids))
        random=np.random.default_rng(589013 if variant=="retessellated" else 589012)
        coordinates=random.permutation(len(points))
        face_order=random.permutation(len(faces))
        inverse=np.argsort(coordinates)
        reindexed=inverse[faces[face_order]]
        corners=(np.arange(3) + random.integers(0,3,(len(reindexed),1)))%3
        reindexed=np.take_along_axis(reindexed,corners,axis=1)
        assert_that(np.array_equal(self.world["historical"],points[coordinates]) and np.array_equal(self.faces["historical"],reindexed),
                    "Actual archived development coordinates/order differ from independently reconstructed authored inputs")
        return parents[face_order]

    def lookup(self, side, pixel):
        screen=self.screen[side]["front"]
        hit,why=screen.front_face(np.asarray(pixel))
        if why:
            return {"status":"not_eligible","reason":f"{side}/front/{why}"}
        face,bary,world=hit
        if side=="current":
            parent=face
            base=bary@self.canonical_world[self.canonical_faces[parent]]
            target={"current":world,"historical":base}
        else:
            parent=int(self.parent[face])
            canonical=self.canonical_world[self.canonical_faces[parent]]
            a,b,c=canonical
            t1,t2=np.linalg.lstsq(np.column_stack((b-a,c-a)),world-a,rcond=None)[0]
            weights=np.asarray([1.-t1-t2,t1,t2])
            base=weights@canonical
            target={"current":weights@self.world["current"][self.faces["current"][parent]],"historical":world}
        both={}
        for role,position in target.items():
            both[role]={}
            parents=self.parent if role=="historical" else np.arange(len(self.faces[role]))
            for view, optics in self.screen[role].items():
                if view not in ("front","oblique"):
                    continue
                actual,reason=eligible_mate(view,optics,position,parents,parent,pixel if (role,view)==(side,"front") else None)
                if reason:
                    return {"status":"not_eligible","reason":f"{role}/{view}/{reason}"}
                both[role][view]=actual
        delta=(target["current"]-base)*1000.
        signed=float(delta@self.axis)
        material_error=float(np.linalg.norm((screen.world[screen.faces[face]].T@bary)-world)*1000.)
        assert_that(material_error<1e-6,"Native source-ray barycentrics no longer reconstruct the sampled material")
        other="historical" if side=="current" else "current"
        direct,_=self.screen[other]["front"].front_face(np.asarray(pixel))
        return {"status":"eligible","original_parent":parent,"current_and_historical":both,"private_canonical_historical_world":base.tolist(),
                "signed_current_minus_historical_mm":signed,"tangential_mm":float(np.linalg.norm(delta-signed*self.axis)),
                "total_mm":float(np.linalg.norm(delta)),"above_existing_repeatability":float(np.linalg.norm(delta))>.021,
                "same_front_raster_pixel_error_mm":float(np.linalg.norm(direct[2]-target[other])*1000.) if direct else None}


def ordered_pixels(box):
    return [[float(x),float(y)] for y in np.linspace(box["y1"],box["y2"],9) for x in np.linspace(box["x1"],box["x2"],9)]


def receipts(leaf, expected_commit, index):
    meta=candidate_card(leaf,expected_commit)
    variant=read(leaf/"RESULT.json")["lane"]
    oracle=DevelopmentOracle(index,variant)
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    raw_config=read(leaf/"ARMED_EFFECTIVE.json")["local_refine"]
    actual_source=raw_config["expression_repair"]["same_side_history"]["historical_blend_sha256"]
    assert_that(actual_source==oracle.gallery["historical"]["source"]["sha256"],"Actual ordinary archived source was not the prepared legitimate donor file")
    ranges=frozen()["planning_source_probe"]["public_front_boxes"]
    full={}
    groups={"changed":Counter(),"normal":Counter(),"remaining_right_unchanged":Counter()}
    wrong=0
    for change,box in ranges.items():
        call=calls["ORDINARY_"+change.upper()]
        for role,side in (("target","current"),("reference","historical")):
            geometry=call["body"][role]
            pixels=ordered_pixels(box)
            by_id={row["grid_index"]:row for row in geometry.get("material_points",[])}
            inherit={row[0]:row[1:] for row in geometry.get("paired_points",[])}
            sampled=[]
            for i,px in enumerate(pixels):
                truth=oracle.lookup(side,px)
                proof=by_id.get(i)
                if proof:
                    assert_that(proof["pixel"]==px,"Ordinary grid changed the registered station coordinate")
                    outcome=oracle.judge(proof,truth)
                elif variant=="same_index" and i in inherit:
                    signed,dist=inherit[i]
                    valid=truth["status"]=="eligible" and max(abs(signed-truth["signed_current_minus_historical_mm"]),abs(dist-truth["total_mm"]))<=.008
                    outcome={"status":"same_index_legacy_correct" if valid else "incorrect_determinate","signed_legacy_mm":signed,"distance_legacy_mm":dist}
                else:
                    outcome={"status":"unknown","reason":geometry["same_location_history"].get("correspondence_missing_reason") or "no_native_witness_for_this_grid_point"}
                if truth["status"]=="eligible":
                    key="normal" if change=="normal" else "changed" if truth["above_existing_repeatability"] else "remaining_right_unchanged"
                    groups[key][outcome["status"]]+=1
                wrong+=outcome["status"]=="incorrect_determinate"
                sampled.append({"pixel":px,"grid_index":i,"eligible":truth["status"],"significant_change":truth.get("above_existing_repeatability"),
                                "same_pixel_baseline_error_mm":truth.get("same_front_raster_pixel_error_mm"),**outcome})
            full[change+"/"+role]={"ordinary_captured":call["detailed_receipt"],"actual_wire":call["wire"],"readout":sampled}
        full[change+"/cost"]={"wire_wall_ns":call["packet_received_ns"],"reported_native_work":call["body"].get("regional_work")}
    totals={group:{"eligible":value.total(),"counts":dict(value),
                  "correct_fraction":(value["same_index_legacy_correct"]+value["correct_determinate"])/value.total() if value else None}
            for group,value in groups.items()}
    return {**meta,"lane":variant,"incorrect_determinate":wrong,"measurements_per_own_source_and_region":full,
            "eligible_groups":totals,"geometry_gate":wrong==0 and all((totals[g]["correct_fraction"] or 0)>=.8 for g in ("changed","normal"))}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--scope",type=Path,nargs="+",required=True)
    parser.add_argument("--fixed-commit",required=True)
    parser.add_argument("--index",type=Path,default=ROOT/"gallery/dev_002/PAIR_INDEX.json")
    parser.add_argument("--out",type=Path,required=True)
    flags=parser.parse_args()
    save(flags.out,{"development_ordinary_lanes":[receipts(path,flags.fixed_commit,flags.index) for path in flags.scope]})
