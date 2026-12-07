"""Apply only the authorized exact 090 scratch plan and cold-check retained sources."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


VERIFY = Path(__file__).resolve().parents[2]
spec = spec_from_file_location("cleanup088_basis",VERIFY/"m6_plugin_refine_reference_shape_intent_088/cleanup/cleanup088.py")
basis = module_from_spec(spec)
spec.loader.exec_module(basis)
base, study, native = basis.base, basis.prior.previous_study, basis.prior.previous_native
EARLIER = base.RUNS/"M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089"
ROOT = base.RUNS/"M6-PLUGIN-SUBDIVIDED-SKIN-VERTEX-VISIBILITY-090"
REPORT = "cleanup_090_receipts"
base.REFERENCE_ROOTS = (*base.REFERENCE_ROOTS,basis.ROOT,EARLIER)
base.ROOT,base.REPORT = ROOT,REPORT
previous_owners = base.ownership
earlier_candidates = base.candidate_files
OLDER_DONOR = EARLIER/"holdout_public/h01/HISTORY.blend"
OLDER_SHA = "20db0dff65b7b2d5af880822dc5f0f3543f929d616d562fbec15563e3f1466b9"
REOPEN_SCRIPT = VERIFY/"m6_plugin_model_guided_reference_077/cleanup/reopen077.py"


def completion_group(record, path, root):
    pid = record["pid"] if "pid" in record else record["child_pid"]
    code = record["exit_code"] if "exit_code" in record else record["returncode"]
    base.need(type(pid) is int and pid>0 and type(code) is int,f"Process identity or final code is missing: {path}")
    return pid, {"receipt":path.relative_to(root).as_posix(),
                 "closure_written_filetime":path.stat().st_mtime_ns//100+native.UNIX_FILETIME_EPOCH,
                 "process_creation_filetime":None}


def ownership(results,extras,root,files):
    closure = previous_owners(results,extras,root,files)
    generations = closure["closed_process_generations"]
    background = []
    for path in files:
        relative=path.relative_to(root)
        if path.name=="CLOSED.json" and path.with_name("COMMAND.json").is_file() and relative.parts[0] in {"gallery","engineering_inputs","controls"}:
            record = base.read(path)
            label = "isolated_registered_blender_source"
        elif path.name=="PROCESS.json" and file_has_handle_proof(path,relative):
            record = base.read(path)
            label = "owned_independent_factory_process"
        else:
            continue
        pid,groups = completion_group(record,path,root)
        if groups["closure_written_filetime"]>=generations.get(str(pid),{}).get("closure_written_filetime",0):
            generations[str(pid)] = groups
        background.append({"kind":label,"scope":relative.parent.as_posix(),"closed":base.issued(path,root),"result":record})
    return {**closure,"pids":sorted(map(int,generations)),"companion_owners":[*closure["companion_owners"],*background]}


def file_has_handle_proof(path,relative):
    if relative.parts[0] not in {"controls","engineering_inputs","scoring"}:
        return False
    return base.read(path).get("owned_handle_waited") is True


base.ownership = ownership


def verified_rerender_duplicates(root,files,closure,sources,builds,protected):
    eligible=earlier_candidates(root,files,closure,sources,builds,protected)
    for path in files:
        relative=path.relative_to(root)
        if path.name!="RERENDER_AUDIT.json" or relative.parts[:2]!=("scoring","cold_render"):
            continue
        for group in base.read(path)["role_processes"].values():
            for photo in group["actual_pictures"].values():
                if not photo["byte_identical_to_original"]:
                    continue
                duplicate=base.path_inside(Path(photo["reopen_rerender_png"]["path"]),root)
                original=photo["ordinary_original"]
                keeper=base.path_inside(Path(original["path"]),root)
                base.need(duplicate.is_relative_to(path.parent) and duplicate.suffix==".png" and duplicate!=keeper and
                          keeper in protected and base.pin_is(duplicate,original) and base.pin_is(keeper,original),
                          "Independent duplicate candidate is not exactly linked to a retained genuine product original")
                if duplicate not in protected:
                    eligible.append((duplicate,"byte_identical_to_retained_source",original))
    return eligible


base.candidate_files=verified_rerender_duplicates


def cold_open_historical(root, kept, report):
    original = [row for row in kept if Path(row["path"])==OLDER_DONOR]
    base.need(len(original)==1 and original[0]["sha256"]==OLDER_SHA and base.pin_is(OLDER_DONOR,original[0]),
              "The exact prior sealed transfer donor is required for a no-write cold reopen")
    command = [str(base.BLENDER),"--background","--factory-startup","--disable-autoexec",str(OLDER_DONOR),
               "--python-exit-code","7","--python",str(REOPEN_SCRIPT)]
    log=report/"COLD_REOPEN_FROZEN_PRIOR_DONOR.log"
    with TemporaryDirectory(prefix="owned_090_factory_",dir=report) as temp:
        private=base.path_inside(Path(temp),report)
        environment={**os.environ,**dict.fromkeys(("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TMP","TEMP"),str(private))}
        with log.open("xb") as output:
            owner=subprocess.Popen(command,stdout=output,stderr=subprocess.STDOUT,env=environment,cwd=private,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                owner.wait(90)
            except subprocess.TimeoutExpired:
                owner.kill()
                owner.wait(10)
                raise
    native_mesh=[json.loads(line.split("077_READBACK ",1)[1])
                 for line in log.read_text(encoding="utf8",errors="replace").splitlines() if "077_READBACK " in line]
    base.need(owner.returncode==0 and len(native_mesh)==1 and native_mesh[0]["meshes"] and
              Path(native_mesh[0]["source"])==OLDER_DONOR and base.pin_is(OLDER_DONOR,original[0]),
              "The real independently reopened old donor changed or had no native mesh")
    return {"earlier_asset":original[0],"pid":owner.pid,"exit_code":owner.returncode,"owned_handle_waited":True,
            "native_readback":native_mesh[0],"owned_log":base.issued(log,root)}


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
            cli.error("Supply the frozen retained evidence index")
        delivery=base.real(args.deliveries.absolute())
        plan=study.prepare(root,delivery)
        donors=[x for x in plan["shared_read_only_links"] if Path(x["path"])==OLDER_DONOR and x["sha256"]==OLDER_SHA]
        base.need(len(donors)==1,"The authenticated historical donor was omitted from the sealed 090 retention list")
        report.mkdir()
        base.save(plan_path,{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions=plan["cleanup"]["actions"]
        owners=plan["cleanup"]["resource_release"]
        print({"plan":base.record(plan_path),"files":len(actions),"logical_bytes":sum(row["file"]["bytes"] for row in actions),
               "owners":len(owners["slots"]),"companions":len(owners["companion_owners"]),"ports":len(owners["ports"])})
        return
    plan_path=base.path_inside(plan_path,root)
    plan=base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"Frozen retained original index changed")
    if args.operation=="apply":
        base.need(base.record(plan_path)["sha256"]==args.approved_plan_sha256,"The exact dry plan requires approval")
        counts=base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        counts={"plan":base.issued(plan_path,root),**counts}
        base.save(report/"COUNTS.json",counts)
    else:
        counts=base.read(base.path_inside(report/"COUNTS.json",root))
        base.need(base.pin_is(plan_path,counts["plan"]),"The observed deletion receipt is from a different plan")
    output=report/"CLEANUP_RESULT.json"
    base.need(not output.exists(),"This scope has a verified cleanup receipt")
    attempt=report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    kept=base.reopens(root,plan["cleanup"],attempt)
    shared=native.external_reopen(root,plan["shared_read_only_links"])
    older=cold_open_historical(root,plan["shared_read_only_links"],attempt)
    owner=plan["cleanup"]["resource_release"]
    generations=dict(owner["closed_process_generations"])
    opened=[(row["new_pid"],row["log"]) for row in kept if row["kind"]=="cold_blender_reopen"]
    for pid,record in [*opened,(older["pid"],older["owned_log"])]:
        log=base.path_inside(Path(record["relative"]),root)
        generations[str(pid)]={"receipt":record["relative"],
            "closure_written_filetime":log.stat().st_mtime_ns//100+native.UNIX_FILETIME_EPOCH,"process_creation_filetime":None}
    base.need(all(base.pin_is(Path(row["path"]),row["receipt"]) for row in kept),"A cold reopen changed retained file bytes")
    final=native.probe(root,{**owner,"closed_process_generations":generations})
    base.save(output,{"counts":counts,"reopened":kept,"reopened_shared_read_only_links":shared,
                      "actual_previous_historical_cold_open":older,"final_process_check":final,
                      "scope":"090 owned scratch except generated closeout receipts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],"reopened":len(kept),"earlier":len(shared)})


if __name__=="__main__":
    main()
