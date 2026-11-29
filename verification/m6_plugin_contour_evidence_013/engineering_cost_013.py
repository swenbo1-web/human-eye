"""Account for actual 013 native previews, readback and exact scan work."""
from __future__ import annotations

from run_engineering_013 import RAW, checked, identity, read, save


def stage(phase,generation):
    root = RAW/"engineering"/phase
    archive = root/generation/"RESULT.json"
    source = read(archive)
    entries = []
    closures = []
    for ref in source["slots"]:
        case_path = checked(ref)
        case = read(case_path)
        live = case["live"]
        analysis = read(checked(live["analysis"]))
        worker_stages = []
        root_analysis = case_path.parent/"analyze"
        for name in ("contact_full","contact_selected"):
            leaf = root_analysis/name
            if not leaf.exists():
                continue
            proof,process = read(leaf/"STDOUT.json"),read(leaf/"PROCESS.json")
            if not process["reaped"] or process["exit_code"]!=0:
                raise RuntimeError("worker_cleanup_not_confirmed")
            counts = {k:{key:proof[k][key] for key in ("pair_domain","aabb_pruned","spatial_candidates","exact_tests",
                      "legal_simplex_pairs","unaccounted_domain_pairs","scan_complete")} for k in ("before","after")}
            worker_stages.append({"mode":name,"process":process,"scope_counts":counts,"scan_visible_seconds":proof["wall_s"],
                                  "new_contacts":len(proof["new_pairs"]),"reply":identity(leaf/"STDOUT.json")})
        reads = [{"tag":key,**case[key]["stage_ns"],"front":case[key]["front"],"native":case[key]["geometry"]}
                 for key in ("before","after") if key in case]
        for p in case_path.parent.glob("*/PROCESS.json"):
            status = read(p)
            assert status["reaped"] and status["exit_code"]==0 and status["unchanged_input"]
            closures.append(identity(p))
        entries.append({"slot":case["case"],"case":ref,"status":case["status"],"wall_ns":case["complete_ns"],
              "observed_work":analysis["metrics"],"observed_components_ns":analysis["timings_ns"],
              "native_analysis_ns":live["stage_ns"]["candidate_ns"],"save_and_inprocess_verify":live.get("edit"),
              "real_readbacks":reads,"contact_workers":worker_stages,"contact_decision":live["contact_summary"]})
    score = {mode:identity(root/(mode+"_score")/"RESULT.json") for mode in ("write","read")
             if (root/(mode+"_score")/"RESULT.json").is_file()}
    assert len(closures)==13 and sum(len(a["real_readbacks"]) for a in entries)==8
    return {"real_wall_ns":source["complete_ns"],"archive":identity(archive),"scores":score,"entries":entries,
            "owned_blender_exits":closures,"score_ns":{k:read(checked(v))["elapsed_ns"] for k,v in score.items()}}


def main():
    result = {"development":stage("development","receipt_recovery_001"),"holdout":stage("holdout","attempt_001"),
              "preflight":{name:identity(RAW/"runtime"/name/"RESULT.json") for name in ("preflight_001","preflight_002")},
              "scope":"native engineering only; formal model and transfer expense reported separately"}
    print(save(RAW/"engineering/COSTS.json",result))


if __name__=="__main__":
    main()
