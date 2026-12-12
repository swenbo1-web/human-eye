"""Plan odd-job cleanup under the single 100 run root. Mutating mode requires prior exact-hash approval."""
from argparse import ArgumentParser, Namespace
from collections import Counter
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from time import perf_counter
import json
import sys

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
previous_spec=spec_from_file_location("cleanup099",HERE.parents[1]/"m6_plugin_selected_colour_footprint_099/fixture/cleanup099.py")
prior=module_from_spec(previous_spec)
previous_spec.loader.exec_module(prior)
base=prior.base
ROOT=base.RUNS/"M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100"
base.ROOT=ROOT
base.REPORT="cleanup_100_receipts"
base.REFERENCE_ROOTS=(prior.ROOT,*base.REFERENCE_ROOTS)
owner_099=base.ownership
# Preserve all original bytes in the first failed 100 prediction, review and stale-policy cases.
FIRST_FAILURES={"b_f_001","b_f_002","b_u_004"}


def closure(records, negatives, root, files):
    captured=owner_099(records,negatives,root,files)
    evidence=[]
    background=set()
    for path in files:
        if not path.is_relative_to(root/"fixture"):
            continue
        if path.name=="PROCESS.json":
            row=base.read(path)
            assert row["background_profile_removed"] and isinstance(row["exit_code"],int)
            assert row.get("reaped",True)
            pid=row["owned_renderer_pid"]
        elif path.name in {"SIGNED_WORLD_WITNESSES_100.json","ACTUAL_NATIVE_CAUSAL_100.json"}:
            pid=base.read(path)["pid"]
        else:
            continue
        evidence.append({"original":base.issued(path,root),"pid":pid})
        background.add(pid)
    return {**captured,"independent_cold_workers":evidence,
            "pids":sorted(background|set(captured["pids"]))}


base.ownership=closure


def source_inputs(root,files):
    hosts=sorted(p.parent for p in files if p.name=="SPAWN.json" and p.parent.name=="native")
    records=[h.parent/"RESULT.json" for h in hosts]
    base.need(records and all(r in files for r in records),"An actual Blender slot is still open or missing its receipt")
    sources=sorted({base.check_ref(Path(base.read(h/"CONFIG.json")["asset"]),root) for h in hosts})
    builds=sorted(p for p in files if p.name=="PRODUCT.json" and p.parent.parent==root)
    protected=set()
    for p in files:
        parts=p.relative_to(root).parts
        if p.suffix.lower() not in {".png",".blend"} or "temp" in parts:
            continue
        if p.is_relative_to(root/"fixture") or "qa_independent_preview" in parts:
            protected.add(p)
        elif "delivery" in parts:
            # Keep unique renderer output and every addressed file. Only renderer-internal,
            # byte-identical duplicates with a retained copy may be removed.
            if ".local_refine_views" not in parts or p.name=="render_snapshot.blend" or FIRST_FAILURES&set(parts):
                protected.add(p)
        elif "consumer" in parts and "work" in parts:
            protected.add(p)
    must_hold={root/"intake/SNAPSHOT_1.json"}
    for scope in FIRST_FAILURES:
        group=root/"engineering"/scope/"texture"
        must_hold.update({group/"RESULT.json",group/"FORECAST.json"})
        must_hold.update(p for p in files if p.is_relative_to(group) and p.name in ("RENDER_REQUEST.json","RENDER.log"))
    assert must_hold<=set(files)
    protected.update(must_hold)
    # Ensure *all* surviving scope photos including non-identical full metadata variants
    # are actually reopened. The first estimate may only pick true renderer duplicates.
    staged=base.candidate_files(root,files,{"slots":[]},sources,[],protected)
    disposable={p for p,kind,_ in staged if kind=="byte_identical_to_retained_source"}
    for p in files:
        if p.suffix.lower()==".png" and ".local_refine_views" in p.parts and p not in disposable:
            protected.add(p)
    return Namespace(result=records,gui_exit=[],build=builds,copy_of=sources,keep=sorted(protected))


def checked_plan(root):
    total,files=base.inventory(root)
    args=source_inputs(root,files)
    plan=base.make_plan(root,args)
    assert plan["before"]==total
    retained={root/item["relative"] for item in plan["keep_and_reopen"]}
    for action in plan["actions"]:
        path=root/action["file"]["relative"]
        if path.suffix.lower()==".png":
            assert ".local_refine_views" in path.parts and action["basis"]=="byte_identical_to_retained_source"
            assert Path(action["recovery"]["path"]) in retained
        elif path.suffix.lower()==".blend":
            assert path.name in ("input.blend","quit.blend") or base.AUTOSAVE.fullmatch(path.name)
            assert "native" in path.relative_to(root).parts
        elif action["basis"]!="python_bytecode":
            assert action["basis"] in ("git_reproducible_expansion","git_reproducible_archive")
            assert path.relative_to(root).parts[0].startswith("product_")
        assert not path.is_relative_to(root/"fixture")
    return plan


def report_summary(record,plan):
    return {"receipt":record,"before":plan["before"],"removed_if_approved":len(plan["actions"]),
            "bytes_if_approved":sum(action["file"]["bytes"] for action in plan["actions"]),
            "basis":dict(Counter(row["basis"] for row in plan["actions"])),
            "pinned_by_extension":dict(Counter(Path(item["relative"]).suffix for item in plan["keep_and_reopen"])),
            "terminal_host_receipts":len(plan["resource_release"]["slots"])}


def draft(root,report):
    # No user or App fixtures are enumerated while these slots may be in progress.
    files,skipped=base.tree(root,(root/"consumer",root/base.REPORT))
    args=source_inputs(root,files)
    closed=base.ownership(args.result,[],root,files)
    proposals=base.candidate_files(root,files,closed,args.copy_of,args.build,set(args.keep))
    actions=[{"file":base.issued(path,root),"basis":why,"recovery":proof} for path,why,proof in proposals]
    held=[base.issued(path,root) for path in args.keep]
    summary={"before":{"files":len(files),"untraversed_reparse_points":skipped,
                       "bytes":sum(p.stat().st_size for p in files)},
             "actions":actions,"keep_and_reopen":held,"resource_release":closed,
             "scope":"review only, excluding consumer; this is not an actionable plan"}
    base.save(report,summary)
    print(report_summary(base.issued(report,root),summary),flush=True)


def user_links(root,reopened):
    import re
    from urllib.parse import unquote

    assets={root/item["receipt"]["relative"]:item for item in reopened}
    checks=[]
    for path in sorted((root/"consumer").glob("*/*/turn_1/FINAL.txt")):
        actual=path.read_text(encoding="utf8")
        records=[]
        for literal in re.findall(r"\]\(([^\n)]+)\)",actual):
            clean=unquote(literal).replace("\\","/")
            if re.match("^/[dD]:/",clean):
                clean=clean[1:]
            target=Path(clean)
            linked=assets.get(target)
            good=bool(linked and base.pin_is(target,linked["receipt"]))
            records.append({"literal":literal,"opened_file":good,"under_retained_run":target.is_relative_to(root),
                            "retained":linked["receipt"] if linked else None,
                            "real_kind":linked["kind"] if linked else None})
        checks.append({"literal_answer":base.issued(path,root),"markdown_links":records})
    return checks


def verify(root,plan,report):
    begun=perf_counter()
    opened=base.reopens(root,plan,report)
    new_pids=[row["new_pid"] for row in opened if "new_pid" in row]
    tracker=plan["resource_release"]
    census=base.probe(root,{**tracker,"pids":sorted(set(new_pids)|set(tracker["pids"]))})
    photos=[]
    for role,entry in base.read(root/"fixture/release_001/PUBLIC.json")["cases"].items():
        for view,item in entry["views"].items():
            stamp=item["file"]
            path=base.check_ref(Path(stamp["path"]),root)
            base.need(base.pin_is(path,stamp),"Registered current photograph altered")
            photos.append({"case":role,"view":view,"actual_identity":stamp})
    return {"reopened":opened,"terminal_links":user_links(root,opened),
            "sources":photos,"final_process_port_probe":census,"reopen_total_s":perf_counter()-begun}


def protect_reused_pids(root, plan):
    """A different process born after the approved empty census is not a retired host."""
    from datetime import datetime
    import os
    import subprocess

    old=base.probe
    approved=plan["preflight_process_check"]
    assert approved["processes"]==approved["listeners"]==[]
    pids=plan["resource_release"]["pids"]
    env={**os.environ,"OWNED_100_TEMPORARY_PIDS":",".join(str(i) for i in pids),
         "OWNED_100_REVIEW_ROOT":str(root)}
    script=r"""
$released=@($env:OWNED_100_TEMPORARY_PIDS -split "," | ForEach-Object { [int]$_ })
$result=@(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
    $_.ProcessId -in $released -and $_.CommandLine -and
    $_.CommandLine.Replace('/','\').IndexOf($env:OWNED_100_REVIEW_ROOT,[StringComparison]::OrdinalIgnoreCase) -lt 0
} | Select-Object Name, ProcessId, CreationDate, ParentProcessId)
ConvertTo-Json -InputObject $result -Compress
"""
    def check(scope, closure):
        current=subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",script],env=env,
                               capture_output=True,check=True,timeout=30,text=True)
        reused=[row for row in json.loads(current.stdout) if
                datetime.fromisoformat(row["CreationDate"])>datetime.fromisoformat(approved["observed_utc"])]
        denied={row["ProcessId"] for row in reused}
        # Retain full root-command-line and listener probes. No process action is permitted.
        view=old(scope,{**closure,"pids":sorted(set(closure["pids"])-denied)})
        return {**view,"previously_absent_pids_reassigned_by_os_outside_run":reused,
                "previous_census_observed_utc":approved["observed_utc"]}
    base.probe=check


def main():
    args=ArgumentParser(description=__doc__)
    args.add_argument("mode",choices=("draft","plan","apply","verify"))
    args.add_argument("--approved-plan-sha256")
    args.add_argument("--receipt",default="PLAN.json")
    args=args.parse_args()
    root=base.real(ROOT)
    out=root/base.REPORT
    out.mkdir(exist_ok=True)
    base.path_inside(out,root)
    path=out/args.receipt
    assert path.parent==out and path.suffix==".json" and path.name==args.receipt
    if args.mode=="draft":
        assert args.receipt.startswith("DRAFT")
        return draft(root,path)
    assert args.receipt.startswith("PLAN")
    if args.mode=="plan":
        plan=checked_plan(root)
        base.save(path,plan)
        print(report_summary(base.issued(path,root),plan),flush=True)
        return
    base.need(args.approved_plan_sha256==base.record(base.path_inside(path,root))["sha256"],
              "Review and exact SHA-256 approval of final plan required before reclaim")
    plan=base.read(path)
    assert plan["root"]==str(root)
    protect_reused_pids(root,plan)
    journal=out/"ACTUAL_DELETIONS.jsonl"
    totals=out/"COUNTS.json"
    if args.mode=="apply":
        changes=base.unlink_plan(root,plan,journal)
        base.save(totals,changes)
    changes=base.read(totals)
    assert [json.loads(line) for line in journal.read_bytes().splitlines()]==plan["actions"]
    assert base.inventory(root)[0]==changes["after"]
    print({"exact_removals":changes["removed_files"],"freed_logical_bytes":changes["removed_bytes"]},flush=True)
    reader=out/"cold_reopen"
    if args.mode=="verify":
        reader=out/"cold_reopen_recovery"
    reader.mkdir()
    terminal=verify(root,plan,reader)
    assert base.inventory(root)[0]==changes["after"]
    result=out/"CLEANUP_RESULT.json"
    base.save(result,{"approval":base.issued(path,root),"actual":changes,"post_cleanup_proof":terminal,
                      "notes":"Exact 100-owned regular file bytes, excluding cleanup's own receipts. No directory removal."})
    print(base.issued(result,root),flush=True)


if __name__=="__main__":
    main()
