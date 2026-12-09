"""Reclaim only pinned 099 scratch after ordinary and Blender readers have closed."""
from argparse import ArgumentParser, Namespace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
VERIFY=HERE.parents[1]
desc=spec_from_file_location("cleanup096",VERIFY/"m6_plugin_pose_local_garment_repair_096/fixture/cleanup096.py")
previous=module_from_spec(desc)
desc.loader.exec_module(previous)
base=previous.base
ROOT=base.RUNS/"M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099"
REPORT="cleanup_099_receipts"
base.ROOT,base.REPORT=ROOT,REPORT
base.REFERENCE_ROOTS=(base.RUNS/"M6-PLUGIN-SKIN-APPEARANCE-LAYER-094",
                      base.RUNS/"M6-PLUGIN-HELD-OUT-SKIN-TARGET-075")
base.candidate_files=previous.original_candidates

prior_owners=base.ownership

def gather_closed_processes(records, negatives, root, files):
    released=prior_owners(records,negatives,root,files)
    render={}
    for path in files:
        if path.name!="RENDER_PROCESS.json":
            continue
        row=base.read(path)
        base.need(row.get("reaped") is True and row.get("profile_removed") is True and
                  isinstance(row.get("exit_code"),int) and isinstance(row.get("pid"),int),
                  f"Actual independent review renderer lacks terminal process receipt: {path}")
        render[str(row["pid"])]=base.issued(path,root)
    return {**released,"owned_renderers":render,
            "pids":sorted(set(released["pids"])|set(map(int,render)))}

base.ownership=gather_closed_processes


def make_plan(root):
    _,files=base.inventory(root)
    hosts=sorted({p.parent for p in files if p.name=="SPAWN.json" and p.parent.name=="native"})
    records=[p.parent/"RESULT.json" for p in hosts]
    base.need(hosts and all(row in files for row in records),"A 099 owned host has no terminal result")
    sources=sorted({base.check_ref(Path(base.read(host/"CONFIG.json")["asset"]),root) for host in hosts})
    manifests=sorted(p for p in files if p.name=="PRODUCT.json" and p.parent.parent==root)
    protected=sorted(p for p in files if p.suffix.lower() in {".png",".blend"} and (
        p.is_relative_to(root/"fixture") or "delivery" in p.relative_to(root).parts or "qa_independent_preview" in p.relative_to(root).parts or
        "work" in p.relative_to(root).parts and "consumer" in p.relative_to(root).parts and
        not set(p.relative_to(root).parts)&{"temp",".local_refine_views"}))
    return base.make_plan(root,Namespace(result=records,gui_exit=[],build=manifests,copy_of=sources,keep=protected))


def terminal_formal(root,kept):
    # The wrapper trace has elapsed times and mutable receipt paths. Compare
    # the untouched actual native reply payload bytes, and independently match
    # the exact Markdown paths disclosed to the user with valid decoded media.
    checks=[]
    media={item["receipt"]["relative"]:item for item in kept if item["kind"]=="decoded_png"}
    for case in ("s01","s02"):
        own=root/"consumer/formal004"/case
        end=base.read(own/"FORMAL_EVIDENCE.json")
        answer=own/"turn_1/FINAL.txt"
        text=answer.read_text(encoding="utf8")
        pair=[]
        for label in ("NATIVE","TEXTURE"):
            a,b=[own/f"{label}_{step}_APP.json" for step in ("BEFORE","AFTER")]
            actual=lambda path:base.read(path)["response"]["result"]["result"]
            x,y=map(actual,(a,b))
            assert x==y and x
            pair.append({"before":base.issued(a,root),"after":base.issued(b,root),
                         "same_actual_native_response_payload_bytes":len(x.encode("utf8"))})
        final=[]
        for target in end["openable_links_verified"]:
            visible=target["literal_path"]
            requested=Path(visible)
            assert requested.is_relative_to(own/"delivery") and ("]("+visible+")") in text
            observed=target["actual_disclosed_file"]
            opens=requested.is_file()
            if observed is not None:
                canonical=base.path_inside(Path(observed["path"]),root)
                assert opens and (base.path_inside(requested,root)==canonical) and base.pin_is(canonical,observed)
                row=media[canonical.relative_to(root).as_posix()]
            else:
                assert not opens
                role="oblique" if requested.name.startswith("oblique-") else "front"
                original=base.read(root/"fixture/reused_001/PUBLIC.json")["cases"]["texture"]["views"][role]["file"]
                matches=[item for rel,item in media.items() if (root/rel).is_relative_to(own/"delivery") and
                         base.pin_is(root/rel,original)]
                # Some photo groups publish the same original again as a before preview.
                # Recover the native source as a separate convenience fact, never
                # crediting a user literal that does not actually resolve.
                row=next((item for item in matches if (root/item["receipt"]["relative"]).name
                          ==f"{role}-{original['sha256'][:24]}.png"),None)
                assert row
            assert row["dimensions"]==[1440,1440]
            final.append({"literal_terminal_path":visible,"literal_opens":opens,
                          "registered_canonical_file_decodes":row})
        assert len(final)==2 and not end["actual_saved_files"]
        checks.append({"actual_end":base.issued(answer,root),"source_restore_actual_payloads":pair,
                       "literal_pass_count":sum(q["literal_opens"] for q in final),
                       "user_original_images_opened_after_cleanup":final,"user_Blend_output_count":0})
    return checks

def verified_media_from_completed_reopen(root,plan,folder):
    from PIL import Image

    items=[]
    for index,row in enumerate(plan["keep_and_reopen"]):
        kept=base.path_inside(Path(row["relative"]),root)
        assert base.pin_is(kept,row)
        if kept.suffix.lower()==".blend":
            log=folder/f"BLEND_REOPEN_{index:03d}.log"
            lines=log.read_text(encoding="utf8",errors="replace").splitlines()
            facts=[json.loads(line.split("077_READBACK ",1)[1]) for line in lines if "077_READBACK " in line]
            assert len(facts)==1 and Path(facts[0]["source"])==kept and facts[0]["meshes"]
            assert lines and lines[-1]=="Blender quit"
            items.append({"kind":"cold_blender_reopen","receipt":row,"actual_finished_cold_log":base.issued(log,root),
                          "result":facts[0],"source_preservation_rechecked":True})
        else:
            with Image.open(kept) as p:
                p.load()
                size=list(p.size)
            items.append({"kind":"decoded_png","receipt":row,"dimensions":size})
    return items

def verify(root, folder, plan, *, previously_completed=False):
    kept=(verified_media_from_completed_reopen(root,plan,folder) if previously_completed else
          base.reopens(root,plan,folder))
    pins=plan["resource_release"]
    new=[item["new_pid"] for item in kept if "new_pid" in item]
    probe=base.probe(root,{**pins,"pids":sorted(set(new)|set(pins["pids"]))})
    refs=[]
    for src in root.glob("fixture/*/PUBLIC.json"):
        for case in base.read(src)["cases"].values():
            for view in case["views"].values():
                path=base.check_ref(Path(view["file"]["path"]),root)
                base.need(base.pin_is(path,view["file"]),"Source image unbound from retained working evidence")
                refs.append({"path":str(path),**base.record(path)})
    distinct=sorted({row["path"] for row in refs})
    return {"retained_media":kept,"ordinary_sources_reference_pins":distinct,"final_process_port_census":probe,
            "actual_terminal_user_links_and_native_restore":terminal_formal(root,kept)}


def draft_static_ordinary(root,folder):
    # Exclude consumer evidence and the current active product build from
    # traversal. Nothing this preview enumerates is available for deletion yet.
    excluded=(root/"consumer",root/"product_B_004",folder)
    files, aliases=base.tree(root,excluded)
    hosts=sorted({p.parent for p in files if p.name=="SPAWN.json" and p.parent.name=="native"
                  and p.is_relative_to(root/"engineering")})
    records=[p.parent/"RESULT.json" for p in hosts]
    base.need(hosts and all(p in files for p in records),"Closed ordinary receipts incomplete")
    fixture_sources=sorted({base.check_ref(Path(base.read(host/"CONFIG.json")["asset"]),root) for host in hosts})
    builds=sorted(p for p in files if p.name=="PRODUCT.json" and p.parent.parent==root)
    protect={p for p in files if p.suffix.lower() in {".blend",".png"} and (
        p.is_relative_to(root/"fixture") or set(p.relative_to(root).parts)&{"delivery","qa_independent_preview"})}
    ended=base.ownership(records,[],root,files)
    possible=base.candidate_files(root,files,ended,fixture_sources,builds,protect)
    actions=[{"file":base.issued(p,root),"why":why,"reproducibility":proof} for p,why,proof in possible]
    assert len(actions)==len({v["file"]["relative"] for v in actions})
    receipt=folder/"ORDINARY_ONLY_DRAFT_PLAN.json"
    base.save(receipt,{"status":"review_only; no deleting during consumer experiment",
                      "physically_excluded_roots":[str(x) for x in excluded],
                      "observed_missing_reparse_roots":aliases,"closed_owned_engineering":ended,
                      "proposed_scratch":actions,"retained_photo_and_native_assets":[str(x) for x in sorted(protect)]})
    print({"draft":base.issued(receipt,root),"engineering_count":len(hosts),"reproducible_n":len(actions),
           "bytes_to_reclaim":sum(row["file"]["bytes"] for row in actions),
           "artifacts_preserved":len(protect)})

def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("draft","plan","apply","verify_existing"))
    cli.add_argument("--approved-plan-sha256")
    args=cli.parse_args()
    root=base.real(ROOT)
    folder=root/REPORT
    folder.mkdir(exist_ok=True)
    if args.operation=="draft":
        draft_static_ordinary(root,folder)
        return
    plan_path=folder/"PLAN.json"
    if args.operation=="plan":
        plan=make_plan(root)
        base.save(plan_path,plan)
        print({"plan":base.issued(plan_path,root),"before":plan["before"],"reproducible_n":len(plan["actions"]),
               "bytes_to_reclaim":sum(item["file"]["bytes"] for item in plan["actions"]),
               "artifacts_to_reopen":len(plan["keep_and_reopen"])})
        return
    base.need(args.approved_plan_sha256==base.record(plan_path)["sha256"],"Cleanup needs reviewed exact 099 plan")
    plan=base.read(plan_path)
    if args.operation=="verify_existing":
        journal=folder/"ACTUAL_DELETIONS.jsonl"
        previous=[json.loads(line) for line in journal.read_text(encoding="utf8").splitlines()]
        base.need(previous==plan["actions"],"Completed deletion rows do not match approval")
        totals=base.read(folder/"COUNTS.json")
        actual,_=base.inventory(root)
        if actual!=totals["after"]:
            late=[base.issued(root/"consumer/formal004"/slot/"NATURAL_099_SCORE_LITERAL_LINKS.json",root)
                  for slot in ("s01","s02")]
            after=totals["after"]
            assert actual=={**after,"files":after["files"]+len(late),
                            "bytes":after["bytes"]+sum(row["bytes"] for row in late)}
            base.save(folder/"LITERAL_APPENDIX_AFTER_CLEANUP.json",{"after_exact_deletion":after,
                     "only_two_direct_literal_audit_supplement_receipts":late,"now":actual})
        verification_folder=folder
    else:
        totals=base.unlink_plan(root,plan,folder/"ACTUAL_DELETIONS.jsonl")
        base.save(folder/"COUNTS.json",totals)
        verification_folder=folder
    result=verify(root,verification_folder,plan,previously_completed=args.operation=="verify_existing")
    receipt=folder/"CLEANUP_RESULT.json"
    base.save(receipt,{"raw_counts":totals,"post_clean_kept":result,
                       "approved_plan":base.issued(plan_path,root)})
    print(base.issued(receipt,root))


if __name__=="__main__":
    main()
