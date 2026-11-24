"""Raw-only 033 science_02 review and independent legacy witness tie audit.

No production worker, candidate kernel, threshold variant, or Blender is run.
The frozen 029 Fraction oracle independently enumerates only discrepant old
027 representative pairs, with exact strict AABB exclusions and full coverage.
"""
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
RUN=HERE/"private/runs/science_02"
OUT=HERE/"private/science_supplement"

def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m

def rank(key):
    n,d,e=key
    return Q(n,d)*(Q(2)**e)

def run():
    began,cpu=time.perf_counter(),time.process_time()
    helper=load("_supplement033_driver",HERE/"driver.py")
    native=helper.inputs;manifest=native.load()
    old=load("_supplement033_027",HERE.parent/"m6_bounded_surface_scan_027/inputs.py")
    oracle=load("_supplement033_fraction029",HERE.parent/"m6_bvh_witness_projection_029/oracle.py")
    previous=old.load()
    history_path=previous["frames"]["BASE"]["truth"]["path"]
    historical={tuple(sorted((r["object_a"],r["object_b"]))):r for r in json.loads(Path(history_path).read_bytes())["pairs"]}
    OUT.mkdir(parents=True,exist_ok=False)
    plan=native.save(OUT/"PLAN.json",dict(kind="raw_only_supplement_and_independent_Fraction_legacy_representative_audit",
        source=native.artifact(__file__),driver_source=native.artifact(helper.__file__),input_manifest=native.artifact(native.DEFAULT),
        original_failed_science=native.artifact(RUN/"RESULTS.json"),source_freeze=native.artifact(HERE/"private/SOURCE_FREEZE_02.json"),
        historical027_reference=native.artifact(history_path),independent_oracle=native.artifact(oracle.__file__),
        proof_rule="all original ordered triangle pairs visited; only independent exact AABB lower strictly above independently attained upper skipped; ties never pruned",
        production_reruns=0,Blender=0,threshold_or_candidate_changes=0))
    checks=[];mismatches={};refs=[];report=dict(status="fail",plan=plan,canonical_checks=checks,
        independent_pair_receipts=refs,production_reruns=0,Blender=0,threshold_or_candidate_changes=0)
    try:
        scenes={};source_refs=[]
        for scene in manifest["primary_scenes"]:
            scenes[scene]={}
            for detail in ("brief","full"):
                scenes[scene][detail]={}
                for arm in "ABCD":
                    path=RUN/scene/detail/arm/"SEQUENCE.json"
                    seq=json.loads(path.read_bytes());seq["receipt"]=native.artifact(path)
                    assert seq["status"]=="pass",(scene,detail,arm,seq.get("error"))
                    scenes[scene][detail][arm]=seq;source_refs.append(seq["receipt"])
        public,used=helper.validate_public(scenes,manifest)
        for scene,details in scenes.items():
            names=manifest["scenes"][scene]["names"]
            for detail,arms in details.items():
                maps={}
                for arm,seq in arms.items():
                    mapping={}
                    for entry in seq["replay"]["profile_inclusive"]["canonical_triangle_rows"]:
                        ids=tuple(entry["pair_ids"]);pair=tuple(entry["native_rows"]);distance=rank(entry["exact_sq"])
                        if ids in mapping:assert mapping[ids]==(pair,distance),(scene,arm,ids,"changed exact/canonical")
                        mapping[ids]=(pair,distance)
                    maps[arm]=mapping
                for arm,seq in arms.items():
                    overlap=set(maps["A"])&set(maps[arm]);assert overlap
                    assert all(maps["A"][ids]==maps[arm][ids]for ids in overlap),(scene,detail,arm,"overlap exact/canonical")
                    positives=set();published=0
                    for request in seq["rows"]:
                        for match in old.recover_matches(request["result"]):
                            ids=tuple(o["id"]for o in match["objects"]);published+=1;positives.add(ids)
                            assert ids in maps["A"]and ids in maps[arm],(scene,detail,arm,ids,"positive missing")
                            assert maps["A"][ids]==maps[arm][ids],(scene,detail,arm,ids,"positive differs")
                    mismatch_count=0
                    if scene=="base027":
                        for ids in sorted(positives):
                            labels=tuple(names[x]for x in ids);legacy=historical[tuple(sorted(labels))]
                            q=legacy["exact_squared_distance_m2"];expected_distance=Q(int(q["numerator"]),int(q["denominator"]))
                            assert maps[arm][ids][1]==expected_distance,(arm,labels,"historical exact rank")
                            w=legacy["witness"];pair=(w["triangle_a"],w["triangle_b"])
                            if labels!=(legacy["object_a"],legacy["object_b"]):pair=pair[::-1]
                            if maps[arm][ids][0]!=pair:
                                mismatch_count+=1
                                mismatches[ids]=dict(pair_ids=list(ids),pair=list(labels),observed_A_pair=list(maps["A"][ids][0]),
                                    historical_pair=list(pair),exact_squared=str(expected_distance),legacy=legacy)
                    checks.append(dict(scene=scene,detail=detail,arm=arm,published_match_rows=published,
                        unique_positive_native_pairs=len(positives),overlap_exact_canonical_pairs=len(overlap),
                        all_positive_and_shared_exact_canonical_equal_A=True,historical_representative_row_differences=mismatch_count))
        # Seal the complete discrepancy domain before independent enumeration.
        domain=native.save(OUT/"DISCREPANCIES.json",dict(scene="base027",pairs=[{k:v for k,v in row.items()if k!="legacy"}for _,row in sorted(mismatches.items())],
            domain_frozen_before_independent_enumeration=True))
        meshes_ref=manifest["scenes"]["base027"]["mesh_file"];native.verify(meshes_ref)
        meshes={m["object_id"]:m for m in json.loads(Path(meshes_ref["path"]).read_bytes())["objects"]}
        limitations=[]
        for index,(ids,record)in enumerate(sorted(mismatches.items())):
            left,right=[SimpleNamespace(vertices=meshes[oid]["vertices_world_m"],faces=meshes[oid]["triangles"])for oid in ids]
            exact=oracle.exhaustive(left,right,use_bounds=True)
            assert exact["distance_squared"]==Q(record["exact_squared"])
            legacy_pair=tuple(record["historical_pair"])
            assert legacy_pair in exact["minimizing_input_pairs"],(record["pair"],"old representative is not exact attaining")
            observed=tuple(record["observed_A_pair"])
            assert observed in exact["minimizing_input_pairs"],(record["pair"],"A native pair not attaining")
            canonical_equal=observed==exact["input_pair"]
            if not canonical_equal:limitations.append(dict(pair=record["pair"],A=list(observed),independent_canonical=list(exact["input_pair"])))
            row=dict(status="pass"if canonical_equal else"baseline_canonical_limitation",pair=record["pair"],pair_ids=list(ids),
                A_native_pair=list(observed),historical_attaining_representative=list(legacy_pair),
                historical_exact_squared_unchanged=True,A_pair_is_independently_canonical=canonical_equal,
                source_meshes=meshes_ref,independent=oracle.json_exact(exact))
            ref=native.save(OUT/("pair_%02d.json"%index),row);refs.append(ref)
            print("independent",record["pair"],row["status"],"pairs",exact["full_pair_count"],flush=True)
        for ref in source_refs:native.verify(ref)
        native.load()
        report.update(status="pass"if not limitations else"baseline_canonical_limitation",public_checks=public,
            discrepancy_domain=domain,unique_historical_representative_discrepancies=len(mismatches),
            historical_representatives_all_still_exact_attaining=True,baseline_canonical_limitations=limitations,
            used_certificates=native.artifact(RUN/"USED_CERTIFICATES.json"),used_certificate_rows=len(used),
            successful_sequence_count=24,ordinary_requested_business_replies=96,
            conclusion="frozen current A/B/C/D exact ranks/native canonical/points agree; old027 recorded a different exact attaining representative on listed ties; no D quality or budget adjustment",
            source_sequences=source_refs)
    except Exception:report["traceback"]=traceback.format_exc()
    report["wall_s"],report["CPU_s"]=time.perf_counter()-began,time.process_time()-cpu
    ref=native.save(OUT/"RESULTS.json",report);print(json.dumps(dict(status=report["status"],receipt=ref)))
    return int(report["status"]!="pass")

if __name__=="__main__":raise SystemExit(run())
