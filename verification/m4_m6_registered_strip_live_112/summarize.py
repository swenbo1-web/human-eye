"""Closed-evidence rollup. No scenes, model requests, external writes or scoring inputs."""
from pathlib import Path
import json
import hashlib
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data(path):
    return json.loads(path.read_bytes())


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def same(path, item):
    check(path.stat().st_size == item["bytes"] and sha(path)==item["sha256"], "file_changed")
    return path


def check_group(root, labels):
    ledger=root/"postflight/ORIGINALS.json"
    archive=data(ledger)
    items=archive["files"]
    if isinstance(items,dict):
        all_paths={same(root/rel,item) for rel,item in items.items()}
    else:
        all_paths={same(Path(p["path"]),p) for p in items}
    check(all_paths=={p for p in root.rglob("*") if p.is_file() and p!=ledger}, "archived_inventory")
    check(sum(p.stat().st_size for p in all_paths)==archive["bytes"],"inventory_bytes")
    results=[]
    for label in labels:
        folder=root/label
        seal=data(folder/"SEAL.json")
        proof=data(folder/"INDEPENDENT.json")
        raw=data(same(folder/"OBSERVATION.json",seal["observation"]))
        check(raw["writes"]==0 and raw["geometry_edit_authorized"] is False and
            proof["seal_sha256"]==sha(folder/"SEAL.json") and raw["read_only"], "authority")
        rows=raw["segments"]
        check(len(rows)==15 and raw["request"]["origin_xy_px"]==[985,610],"different_input")
        check([r["start_mm"] for r in rows]==[i*.5 for i in range(15)],"wrong_domain")
        passed=sum(r["status"]=="observed" for r in rows)
        check(proof["observed"]==passed,"wrong_count")
        results.append(dict(observed=passed,segments=len(rows),pieces=proof["stats"]["pieces"],
                            corners=proof["stats"]["corners"],measurement_s=seal["observe_seconds"]))
    output=dict(inventory=dict(count=len(items),bytes=archive["bytes"],sha256=sha(ledger)),cases=results,
                passed=sum(c["observed"] for c in results),total=sum(c["segments"] for c in results))
    if (root/"extra/FINISHED.json").exists():
        close=data(root/"extra/capture/CLOSED.json")
        done=data(root/"extra/FINISHED.json")
        check(close["returncode"]==0 and list(done["cases"])==list(labels),"group_not_closed")
        output.update(method=done["method"]["sha256"],blender_elapsed_s=close["elapsed_ns"]/1.e9,
            unique_blends=len(data(root/"extra/capture/JOB.json")),batch_s=done["elapsed_s"],
            supplementary_rays=data(root/"postflight/SUMMARY.json")["rays"])
    return output


def summarize(legacy, s_group, t_group, live):
    check(data(legacy/"candidate/INSTALL.json")["commit"]=="022c90f62cd97fdd288e194773c6d7621897c409","base")
    package=data(live/"candidate/INSTALL.json")
    check(package["commit"]=="602c4062e4f5a6d3c82d7a508bec9c292d42ea2b","release")
    development=["QA","QB","QC","H1","H2"]
    groups={"development_and_H":check_group(legacy,development)}
    for label, root in [("S",s_group),("T",t_group)]:
        groups[label]=check_group(root,[label+str(i) for i in range(1,5)])
    source={data(d/k/"INPUT.json")["sources"]["current"]["source"]["sha256"]
            for d,keys in [(legacy,development),(s_group,["S1","S2","S3","S4"]),(t_group,["T1","T2","T3","T4"])]
            for k in keys}
    check(len(source)==13,"duplicated_current")
    methods=[data(x/"preflight/FROZEN.json") for x in (s_group,t_group)]
    check([k for k in methods[0] if methods[0][k]!=methods[1][k]]==["cases","isolated_root"],"method_drift")
    for p in methods[0]["product"]:
        item=Path(p["path"])
        check(p["sha256"]==sha(item)==sha(Path(package["installation"])/"human_eye_plugin"/item.name),
              "changed_geometry_module")
    audited=live/"postflight/proof/CHECKED.json"
    details=data(audited)
    observations={}
    for key,item in details["owners"].items():
        observations[key]={k:item[k] for k in ("observed","eligible_prefix","unavailable",
                                               "maximum_error_m","stats","elapsed_ns")}
    costs={}
    for slot in ("direct/nasal","direct/micro","stdio/original","stdio/live"):
        d=live/slot
        probes=[data(p) for p in d.glob("tcp/*/SENT.json")]
        check(len(probes)==data(d/"WIRE.json")["checked"],"cost_count")
        closed=data(d/"CLOSED.json")
        check(closed["returncode"]==0 and closed["forced"] is False,"process_exit")
        costs[slot]=dict(host_requests=len(probes),host_tx=sum(x["tx_bytes"] for x in probes),
            host_rx=sum(x["rx_bytes"] for x in probes),elapsed_s=closed["elapsed_s"],
            saved_source=True if data(d/"FINISH.json")["scene_writes"] else False)
    one_shot={}
    for cfg in ("nasal","micro"):
        for path in sorted((live/"direct"/cfg).glob("*_EXIT.json")):
            x=data(path)
            one_shot[cfg+"_"+path.name.split("_")[0]]=dict(returncode=x["returncode"],process_s=x["elapsed_s"])
    controls=data(live/"postflight/owner_controls/RESULT.json")["controls"]
    restart=data(live/"postflight/process_control/RESULT.json")
    test=live/"preflight/test-a"
    for name in ("source_all.txt","final_source_all.txt","installed_all.txt"):
        output=(test/name).read_text(encoding="utf8")
        check("Ran 439 tests" in output and output.count(" ... ok\n")==438 and
              "FAILED (errors=1)" in output and "FileNotFoundError" in output,"test_accounting")
    for name in ("exact_legacy.txt","installed_before.txt","installed_legacy.txt"):
        check("FAILED (failures=4)" in (test/name).read_text(encoding="utf8"), "historical_control")
    templates=data(test/"TEMPLATE_PAIRS.json")["controls"]
    check(len(templates)==20 and all(v["equal"] for v in templates),"host_commands_changed")
    return dict(schema="m4.registered_strip_live.report.v1",registered_groups=groups,
            total_distinct_current_sources=len(source),original_legacy="4371af2a8adae9ce7a691ee043354f3fb80d3e34",
            registered="022c90f62cd97fdd288e194773c6d7621897c409",live=package["commit"],
            live_build=dict(version=package["version"],sources=package["installed"],
                source_sha256=package["source_sha256"],wheel_sha256=package["wheel"]["sha256"],
                wheel_bytes=package["wheel"]["bytes"]),
            closed_verification_sha256=sha(audited),direct=observations,stdio=details["stdio"],
            transport=costs,one_shot=one_shot,offline_controls=dict(owner_rejections=len(controls),
                old_process_nonce_rejections=len(restart["nonce_scope"])-1,after_close=1,
                live_replay_only=True,issued_before=True),
            tests=dict(source_total=439,installed_total=439,passed_each=438,new_each=13,
                missing_legacy_fixture_each=1,original_fixture_mismatches_per_version=4,same_root_transports=20),
            private_only=True,models=0,authorizations=0,discovery_trials=0,new_renders_on_live_path=0)


if __name__=="__main__":
    print(json.dumps(summarize(*map(Path,sys.argv[1:])),ensure_ascii=True,indent=2,allow_nan=False))
