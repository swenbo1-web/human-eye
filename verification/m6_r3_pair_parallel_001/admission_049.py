"""Re-observe the 038 original-order counterexamples on the accepted R3 source."""
from hashlib import file_digest
import importlib.util
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001")
RELEASE = ROOT.parent/"M6-049-R3-FINAL-REPLACEMENT/candidate/.human-eye/releases/9.7.2+k049final"
OLD = HERE.parent/"m6_nearest_windows_spawn_038/admission_controls.py"
OUT = ROOT/"admission_049"
DIGEST = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name,path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


def identify(path):
    path = Path(path)
    with path.open("rb") as f:
        sha = file_digest(f,"sha256").hexdigest()
    return {"path":str(path),"sha256":sha,"bytes":path.stat().st_size}


def main():
    OUT.mkdir()
    m = load("_original_038_helper",OLD)
    m.BASE = RELEASE
    boot = load("_fixed_049_bootstrap",RELEASE/"admin/target_runtime_entry.py")
    proof = boot.validate_binding(expected_python=sys.executable)
    sys.path.insert(0,proof["module_root"])
    identity,_ = boot.verify_imported_runtime(proof)
    assert identity["source_sha256"]==DIGEST and len(identity["source_files"])==145
    from human_eye_plugin import auto_router,live_service,scene_cache,surface_proximity,task_query
    product = {"task":task_query,"cache":scene_cache,"surface":surface_proximity,
               "router":auto_router,"service":live_service}
    base = m.packet(identity)
    receipt = {"schema":"m6-r3-001-stock-admission-v1","scope":"038 synthetic controls through original 049 nearest reducer",
               "identity":DIGEST,"new_workers":0,"stock_source_files": [identify(x.__file__) for x in (task_query,scene_cache,live_service)],
               "helper_038":identify(OLD),"controls":[]}
    m.save(OUT/"FROZEN_INPUT.json",{"capture":base,"source":identify(__file__),"identity":DIGEST,
           "reserved_controls":["distinct cold misses","LRU eviction before future pair",
                               "expiration after P or before Q","failure during P","equal distances"],
           "wall_scope":"no production timing inference"})
    _, meshes, _ = m.normalize(product,base)
    focal,p,q = (next(x for x in meshes if x.object_id==name) for name in ("F","P","Q"))

    def case(name, data):
        ref = m.save(OUT/(name+".json"),data)
        receipt["controls"].append({"name":name,"ref":ref,"status":"pass"})

    cache = scene_cache.SpatialSceneCache()
    p_key,q_key = (m.read_key(product,cache,focal,other) for other in (p,q))
    assert p_key!=q_key and not cache._measurements
    good = m.nearest(product,identity,base,cache)
    assert good["error"] is None and m.admitted(good)==["P","Q"] and good["work"]["kernel_calls"]==2
    assert good["result"]["nearest_ids"]==["P"] and good["result"]["distance_m"]==1.0
    case("different_missing_keys_then_both_consumed",{"key_p":p_key,"key_q":q_key,"actual":good})
    repeat = m.nearest(product,identity,base,cache)
    assert repeat["work"]["kernel_calls"]==0 and repeat["work"]["cache_hits"]==2
    case("ordinary_pair_hit_control",repeat)

    _, with_r, _ = m.normalize(product,m.packet(identity,[m.mesh("F"),m.mesh("P",1),m.mesh("Q",2),m.mesh("R",3)]))
    r = next(x for x in with_r if x.object_id=="R")
    cache = scene_cache.SpatialSceneCache(max_measurements=2)
    m.pair(product,focal,q,cache)
    m.pair(product,focal,r,cache)
    q_initial = m.read_key(product,cache,focal,q)
    frozen = m.snapshot(cache)
    assert q_initial in cache._measurements
    evicted = m.nearest(product,identity,base,cache)
    assert evicted["error"] is None and m.admitted(evicted)==["P","Q"]
    assert evicted["work"]["kernel_calls"]==2 and not evicted["work"]["pairs"]["Q"]["surface_pair_cache_hit"]
    case("initial_Q_hit_evicted_by_P",{"initial":frozen,"original_serial":evicted})

    config = OUT/"CONFIG.json"
    m.save(config,dict(schema_version="1.0",enabled=True,observe_on_prompt=False,
        project_root=str(RELEASE/"site-packages"),state_file=str(OUT/"STATE.json"),
        audit_file=str(OUT/"AUDIT.jsonl"),request_budget_s=.18))
    service=live_service.LiveSpatialService(config,host=SimpleNamespace())
    for name in ("after_P","before_Q"):
        cache=scene_cache.SpatialSceneCache()
        dispatch_checks=0
        stages=[]
        barriers=[]
        def checkpoint(where):
            nonlocal dispatch_checks
            stages.append(where)
            if where=="before_surface_nearest_pair":
                dispatch_checks+=1
            barrier=(name=="after_P" and where=="after_surface_nearest_pair") or (
                name=="before_Q" and where=="before_surface_nearest_pair" and dispatch_checks==2)
            if barrier:
                barriers.append(where)
                while service._remaining_request_budget()>0:
                    time.sleep(min(.012,service._remaining_request_budget()))
            service._check_request_budget(where)
        with service._request_budget() as budget:
            deadline=budget["deadline"]
            expired=m.nearest(product,identity,base,cache,checkpoint)
            assert deadline==budget["deadline"]
        assert len(barriers)==1 and expired["error"]["type"]=="RequestBudgetError"
        assert m.admitted(expired)==["P"] and not expired["result"] and len(cache._measurements)==1
        case("absolute_expiry_"+name,{"unmodified_clock":True,"same_deadline":deadline,
              "barrier":barriers,"reducer":expired})
    class ControlledFailure(RuntimeError):
        pass

    def failed_checkpoint(where):
        if where=="surface_proximity_publish":
            raise ControlledFailure("fixture fault during P, before Q's permission")
    denied = m.nearest(product,identity,base,scene_cache.SpatialSceneCache(),failed_checkpoint)
    assert denied["error"]["type"]=="ControlledFailure" and m.admitted(denied)==["P"]
    assert not denied["cache"]["keys"] and denied["result"] is None
    case("terminal_failure_during_P",{"scope":"fixture callback, no real client cancel", "reducer":denied})

    tie=m.nearest(product,identity,m.packet(identity,[m.mesh("Q",1),m.mesh("F"),m.mesh("P",1)]),scene_cache.SpatialSceneCache())
    assert tie["result"]["nearest_ids"]==["P","Q"] and tie["result"]["coverage"]["distance_valid"]==2
    case("all_equal_distances_remain_measured",tie)
    boot.verify_imported_runtime(proof)
    receipt.update(status="pass",normal_unconditional_concurrently_admitted_pairs=1,
        normal_S2_dispatch_allowed=False,offline_independent_batch_authentication="different explicit research authorization",
        target_file_changed=False,original_wall_clock_is_unchanged=True)
    print(m.save(OUT/"RESULTS.json",receipt))


if __name__=="__main__":
    main()

