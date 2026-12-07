"""Remove only the exact reviewed 091 scratch plan and reopen retained sources."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup090_base",VERIFY/"m6_plugin_subdivided_skin_visibility_090/scoring/cleanup090.py")
cleanup=module_from_spec(spec)
spec.loader.exec_module(cleanup)
base, study, native=cleanup.base,cleanup.study,cleanup.native
ROOT=cleanup.ROOT.with_name("M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091")
REPORT="cleanup_091_receipts"
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,cleanup.ROOT,
    cleanup.ROOT.with_name("M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074"),
    cleanup.ROOT.with_name("M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073"))
base.ROOT,base.REPORT=ROOT,REPORT


def collect_slots(root, files):
    results, extras, covered=[],[],set()
    for path in files:
        group=path.relative_to(root).parts[0]
        if group not in {"consumer","engineering","ordinary_geometry"} or path.name!="RESULT.json":
            continue
        row=base.read(path)
        if row.get("closed") or row.get("owner_exit") or path.with_name("OWNER_EXIT.json").is_file():
            results.append(path)
            covered.add(path.parent)
    for path in files:
        if path.name=="OWNER_EXIT.json" and path.parent not in covered:
            extras.append(path)
            covered.add(path.parent)
    origins=[p for p in files if p.name in {"SPAWN.json","READY.json"} and p.parent.name=="native"]
    base.need(all(p.parent.parent in covered for p in origins),"An isolated 091 GUI has no collected terminal receipt")
    return results,extras


ordinary_ownership=base.ownership


def ownership(results,extras,root,files):
    closure=ordinary_ownership(results,extras,root,files)
    known=closure["closed_process_generations"]
    for slot in closure["slots"]:
        terminal=root/slot["result"]["relative"]
        if terminal.relative_to(root).parts[0]!="ordinary_geometry":
            continue
        source=base.path_inside(terminal.parent/"production/CLOSED.json",root)
        receipt=base.read(source)
        base.need(receipt["reader_closed"] is True and type(receipt["exit_code"]) is int,
                  "The genuine 074-compatible production stdio process has no terminal record")
        pid, generation=cleanup.completion_group(receipt,source,root)
        if generation["closure_written_filetime"]>=known.get(str(pid),{}).get("closure_written_filetime",0):
            known[str(pid)]=generation
        closure["companion_owners"].append({"kind":"full_strength_production_stdio","closed":base.issued(source,root),
                                             "result":receipt})
    return {**closure,"pids":sorted(map(int,known))}


native.collect_slots=collect_slots
base.ownership=ownership


def external_cold_blend(root,row,parent,index):
    source=base.check_ref(Path(row["path"]),root)
    base.need(base.pin_is(source,row),"Read-only older Blend changed since pin")
    command=[str(base.BLENDER),"--background","--factory-startup","--disable-autoexec",str(source),
             "--python-exit-code","7","--python",str(cleanup.REOPEN_SCRIPT)]
    log=parent/f"SHARED_BLEND_{index:03d}.log"
    with TemporaryDirectory(prefix="readonly_profile_",dir=parent) as temp:
        private=base.path_inside(Path(temp),parent)
        env={**os.environ,**dict.fromkeys(("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TMP","TEMP"),str(private))}
        with log.open("xb") as stream:
            child=subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT,env=env,cwd=private,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                child.wait(90)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(10)
    found=[json.loads(line.split("077_READBACK ",1)[1]) for line in log.read_text(encoding="utf8",errors="replace").splitlines()
           if "077_READBACK " in line]
    base.need(child.returncode==0 and len(found)==1 and Path(found[0]["source"])==source and found[0]["meshes"] and base.pin_is(source,row),
              "Independent previous .blend reopen did not verify actual meshes or left source changed")
    return {"pid":child.pid,"exit_code":child.returncode,"owned_handle_waited":True,"native":found[0],
            "source":row,"log":base.issued(log,root),"scope":"actual factory-startup read-only older native file"}


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries",type=Path)
    cli.add_argument("--approved-plan-sha256")
    args=cli.parse_args()
    root=base.real(ROOT)
    report=root/REPORT
    plan_path=report/"PLAN.json"
    if args.operation=="plan":
        if not args.deliveries:
            cli.error("Use the physically verified 091 retained-file manifest")
        delivery=base.real(args.deliveries.absolute())
        base.need(delivery==root/"scoring/RETAINED_SOURCES.json","Wrong retained evidence generation")
        plan=study.prepare(root,delivery)
        report.mkdir()
        base.save(plan_path,{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions=plan["cleanup"]["actions"]
        owners=plan["cleanup"]["resource_release"]
        print({"plan":base.record(plan_path),"files":len(actions),"logical_bytes":sum(row["file"]["bytes"] for row in actions),
               "owners":len(owners["slots"]),"companions":len(owners["companion_owners"]),"ports":len(owners["ports"])})
        return
    plan_path=base.path_inside(plan_path,root)
    plan=base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"Frozen retained manifest changed")
    if args.operation=="apply":
        base.need(base.record(plan_path)["sha256"]==args.approved_plan_sha256,"Exact 091 dry plan must match")
        counts=base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        counts={"plan":base.issued(plan_path,root),**counts}
        base.save(report/"COUNTS.json",counts)
    else:
        counts=base.read(base.path_inside(report/"COUNTS.json",root))
        base.need(base.pin_is(plan_path,counts["plan"]),"Counts refer to another exact plan")
    output=report/"CLEANUP_RESULT.json"
    base.need(not output.exists(),"This isolated scope already has a verified cleanup receipt")
    attempt=report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    kept=base.reopens(root,plan["cleanup"],attempt)
    shared=native.external_reopen(root,plan["shared_read_only_links"])
    prior=[external_cold_blend(root,row,attempt,i) for i,row in enumerate(plan["shared_read_only_links"]) if
           Path(row["path"]).suffix.lower()==".blend"]
    owner=plan["cleanup"]["resource_release"]
    generations=dict(owner["closed_process_generations"])
    opened=[(row["new_pid"],row["log"]) for row in kept if row["kind"]=="cold_blender_reopen"]
    for pid,receipt in [*opened,*[(row["pid"],row["log"]) for row in prior]]:
        log=base.path_inside(Path(receipt["relative"]),root)
        generations[str(pid)]={"receipt":receipt["relative"],
            "closure_written_filetime":log.stat().st_mtime_ns//100+native.UNIX_FILETIME_EPOCH,"process_creation_filetime":None}
    base.need(all(base.pin_is(Path(row["path"]),row["receipt"]) for row in kept),"Retained bytes changed after actual reopen")
    final=native.probe(root,{**owner,"closed_process_generations":generations})
    base.save(output,{"counts":counts,"reopened":kept,"reopened_shared_read_only_links":shared,
                      "actual_previous_historical_cold_open":prior,"final_process_check":final,
                      "scope":"091 owned scratch; closeout receipts excluded from removal counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],
           "reopened":len(kept),"earlier":len(shared),"earlier_cold_blends":len(prior)})


if __name__=="__main__":
    main()
