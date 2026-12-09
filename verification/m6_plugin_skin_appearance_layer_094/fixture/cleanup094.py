"""Clean only the exact, approved 094 scratch list after actual resource release."""
from argparse import ArgumentParser, Namespace
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup093_basis",VERIFY/"m6_plugin_same_side_transition_dose_093/scoring/cleanup093.py")
previous=module_from_spec(spec)
spec.loader.exec_module(previous)
base, native=previous.base, previous.prior.native
ROOT=previous.old.ROOT.with_name("M6-PLUGIN-SKIN-APPEARANCE-LAYER-094")
REPORT="cleanup_094_receipts"
base.ROOT,base.REPORT=ROOT,REPORT
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,ROOT.with_name("M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073"),
                      ROOT.with_name("M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072"))
prior_ownership, original_read=base.ownership,base.read


def read_with_owner(path):
    row=original_read(path)
    if path.name=="RESULT.json" and path.is_relative_to(ROOT/"engineering") and "owned_close" in row:
        # 094 names this actual GUI return owned_close; keep the original evidence untouched.
        return {**row,"closed":row["owned_close"]}
    return row


base.read=read_with_owner


def ownership(results,extras,root,files):
    before_app=[]
    for path in results:
        row=base.read(path)
        if path.is_relative_to(root/"consumer") and "opened" not in row:
            wire=path.parent/"service_wire"
            base.need(row.get("status")=="failed" and row.get("calls")==[] and row.get("count_actual_turns")==0
                      and "app_close" not in row and wire.is_dir() and not any(wire.iterdir())
                      and not (path.parent/"app_protocol").exists(), f"App launch evidence inconclusive: {path}")
            before_app.append(path)
    result=prior_ownership([p for p in results if p not in before_app],extras,root,files)
    pre=native.ownership(before_app,[],root,[])
    result={**result,"slots":[*result["slots"],*pre["slots"]],
            "ports":sorted(set(result["ports"]+pre["ports"])),
            "closed_process_generations":{**result["closed_process_generations"],**pre["closed_process_generations"]},
            "pre_app_directory_only_failures":[base.issued(p,root) for p in before_app]}
    generations=result["closed_process_generations"]
    for path in files:
        row=None
        label=None
        if path.name=="CLOSED.json" and path.parent.name=="production":
            row=base.read(base.path_inside(path,root))
            base.need(row["reader_closed"],f"Production reader not joined at {path}")
            label="production_stdio"
        elif path.name=="ACTUAL_DRAFT_ORIGINALS.json":
            row=base.read(base.path_inside(path,root)).get("value",{}).get("render_process")
            if row:
                base.need(row["reaped"] and row["profile_removed"],f"Render proof not fully reaped at {path}")
                label="ordinary_independent_render"
        if label:
            pid, proof=previous.old.cleanup.completion_group(row,path,root)
            if proof["closure_written_filetime"]>=generations.get(str(pid),{}).get("closure_written_filetime",0):
                generations[str(pid)]=proof
            result["companion_owners"].append({"kind":label,"closed":base.issued(path,root),"result":row})
    return {**result,"pids":sorted(map(int,generations))}


base.ownership=ownership


def candidates(root,files,closure,sources,builds,protected):
    ordered=base.directory_roots(root,closure["slots"])
    keepers=base.aliases([*sources,*sorted(protected)],root)
    actions=[]
    for path in files:
        if path in protected:
            continue
        parts=path.relative_to(root).parts
        if path.suffix==".pyc" and "__pycache__" in parts:
            actions.append((path,"python_bytecode",None))
        owned=next((scope for scope in ordered if path.is_relative_to(scope)),None)
        if owned and path.parent==owned/"temp" and base.AUTOSAVE.fullmatch(path.name):
            actions.append((path,"owned_blender_quit_or_autosave",base.relative(owned,root)))
        if (owned and path==owned/"input.blend") or path.suffix==".png" and ".local_refine_views" in parts:
            info=base.record(path)
            keeper=keepers.get((info["sha256"],info["bytes"]))
            if keeper and path!=Path(keeper["path"]):
                actions.append((path,"byte_identical_to_retained_source",keeper))
    for manifest in builds:
        actions.extend(base.approved_build(base.path_inside(manifest,root),root))
    return actions


base.candidate_files=candidates


def plan(root):
    _,files=base.inventory(root)
    ordinary=[]
    for path in files:
        if path.name in {"READY.json","SPAWN.json"} and path.parent.name=="native":
            possible=path.parent.parent/"RESULT.json"
            base.need(possible in files,f"An actual GUI started without a final slot record: {path}")
            ordinary.append(possible)
    ordinary=sorted(set(ordinary))
    base.need(ordinary,"No actual GUI closure found")
    assets=set()
    for result in ordinary:
        config=result.parent/"native/CONFIG.json"
        if config.is_file():
            asset=base.check_ref(Path(base.read(config)["asset"]),root)
            assets.add(asset)
    kept=set()
    for path in files:
        parts=path.relative_to(root).parts
        media=path.suffix.lower() in {".png",".blend"}
        delivery="delivery" in parts and not any(piece in {".local_refine_views","temp"} for piece in parts)
        fixture=parts[0]=="fixture" and parts[1] not in {"release_001","release_002","release_003"}
        if media and (delivery or fixture):
            kept.add(path)
    kept.update(path for path in assets if path.is_relative_to(root))
    shared=[{"path":str(p),**base.record(p)} for p in sorted(assets) if not p.is_relative_to(root)]
    product=[path for path in files if path.name=="PRODUCT.json" and path.parent.parent==root]
    inputs=Namespace(result=ordinary,gui_exit=[],build=product,copy_of=[Path(row["path"]) for row in shared],keep=sorted(kept))
    return {"cycle_id":root.name,"cleanup":base.make_plan(root,inputs),"shared_read_only_links":shared}


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--approved-plan-sha256")
    options=cli.parse_args()
    root=base.real(ROOT)
    folder=root/REPORT
    file=folder/"PLAN.json"
    if options.operation=="plan":
        folder.mkdir(exist_ok=True)
        prepared=plan(root)
        base.save(file,prepared)
        cut=prepared["cleanup"]
        print({"plan":base.record(file),"before":cut["before"],"files":len(cut["actions"]),
               "bytes":sum(item["file"]["bytes"] for item in cut["actions"]),
               "keep":len(cut["keep_and_reopen"]),"earlier":len(prepared["shared_read_only_links"])})
        return
    file=base.path_inside(file,root)
    prepared=base.read(file)
    summary=folder/"COUNTS.json"
    if options.operation=="apply":
        base.need(base.record(file)["sha256"]==options.approved_plan_sha256,"Exact independent approved plan hash is required")
        counts=base.unlink_plan(root,prepared["cleanup"],folder/"ACTUAL_DELETIONS.jsonl")
        base.save(summary,{"plan":base.issued(file,root),**counts})
    counts=base.read(summary)
    base.need(base.pin_is(file,counts["plan"]),"Actual journal is for a different plan")
    result=folder/"CLEANUP_RESULT.json"
    base.need(not result.exists(),"Closure already verified")
    visit=folder/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    visit.mkdir()
    kept=base.reopens(root,prepared["cleanup"],visit)
    earlier=native.external_reopen(root,prepared["shared_read_only_links"])
    reopen_older=[previous.old.external_cold_blend(root,row,visit,i) for i,row in enumerate(prepared["shared_read_only_links"])
                  if Path(row["path"]).suffix.lower()==".blend"]
    owner=prepared["cleanup"]["resource_release"]
    generations=dict(owner["closed_process_generations"])
    for pid,rec in [*((row["new_pid"],row["log"]) for row in kept if row["kind"]=="cold_blender_reopen"),
                    *((row["pid"],row["log"]) for row in reopen_older)]:
        path=base.path_inside(Path(rec["relative"]),root)
        generations[str(pid)]={"receipt":rec["relative"],"process_creation_filetime":None,
                               "closure_written_filetime":path.stat().st_mtime_ns//100+native.UNIX_FILETIME_EPOCH}
    final=native.probe(root,{**owner,"closed_process_generations":generations})
    base.save(result,{"cycle_id":root.name,"counts":counts,"reopened":kept,"shared_read_only":earlier,
                      "shared_cold":reopen_older,"final_process_check":final})
    print({"result":base.record(result),"files":counts["removed_files"],"bytes":counts["removed_bytes"],
           "reopened":len(kept),"shared":len(earlier),"shared_cold":len(reopen_older)})


if __name__=="__main__":
    main()
