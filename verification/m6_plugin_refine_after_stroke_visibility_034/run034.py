"""Exercise the frozen late-occlusion cases through the ordinary Blender plugin."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_refine_point_visibility_033"))
import run033 as stock
import fixtures033

import fixtures034
import native_trace034

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
SESSION = "local-refine-034"
SOURCE_COMMIT = "d0264ece53e8674c2b4f94e6be1d482bc2860cd5"
BASELINE = "ab1beadb462d5ace61578fd507cadc889f397bff"
CONTRACT = "426e9705a6ac992af41f29029fc47cd9cf4c7a27:docs/M6_PLUGIN_REFINE_AFTER_STROKE_VISIBILITY_034_TASK.md"
previous, live = stock.previous, stock.live
BASE, REPAIR, STD = stock.BASE, stock.REPAIR, stock.STD
read, put, now, pin, need, checked = stock.read, stock.put, stock.now, stock.pin, stock.need, stock.checked
FAMILIES = ("face", "richie")
CASES = ("fixed_on_trial_ray", "open", "fixed_beyond_both_rays")
CORE = tuple((family, case) for case in CASES for family in FAMILIES)
REGRESSION = (("face", "point_only"), ("richie", "point_only"), ("face", "external"), ("face", "wrong_layer"))
TOOL = live.TOOL


def select(directory="stock"):
    previous.ROOT, previous.SESSION, previous.CONTRACT = ROOT, SESSION, CONTRACT
    previous.SOURCE, previous.ORIGINAL = ROOT/directory/"src", ROOT/directory/"src"
    live.SESSION = live.last.SESSION = SESSION
    return previous.select("B")


def ask(client, leaf, mark, op, **params):
    return live.ask(client, leaf, mark, op, **params)


def record(owner, leaf, fixture, action, tag=None):
    return BASE.gui_qa(owner, ("QA_"+tag) if tag else ("MONITOR_"+action.upper()),
                       native_trace034.code(fixture, leaf, action, tag), leaf)


def envelope(pair):
    return {"body": pair[0], "isError": pair[1]["isError"]}


def qualified_medium(client, leaf, row, reg):
    active = live.medium(client, leaf, row, reg)
    return active


def edit_and_save(client, leaf, row, active, draft, review, case):
    operation = row["case"]+"-"+case+"-034"
    arguments = {"preview_ref":draft["preview_ref"],"review_ref":review["review_ref"],
                 "operation_id":operation, "delivery":"save_copy_and_reopen"}
    waiting = live.ok(ask(client,leaf,"COMMIT_WITHOUT_PHOTOS","commit",**arguments),"awaiting_visual_review")
    need(waiting["saved"] is False, "Review gate unexpectedly wrote an unwitnessed draft")
    live.last.proof_no_write(leaf)
    views = live.look(client,leaf,draft,row)
    reviewed = live.ok(ask(client,leaf,"SAME_DRAFT_AFTER_PHOTOS","review",preview_ref=draft["preview_ref"]),"reviewed")
    arguments["review_ref"] = reviewed["review_ref"]
    saved = live.ok(ask(client,leaf,"SELECTED_AND_SAVED","commit",**arguments),"saved")
    return {"status":"saved","source_medium":active["preview"],"preview":draft,"review":review,
            "views":views,"save":saved,"operation_id":operation}


def rejects(client, leaf, row, rejected_ref, review_ref):
    if not rejected_ref:
        return {}
    operation = row["case"]+"-rejected-034"
    requests = (("REJECTED_REVIEW", "review", {"preview_ref":rejected_ref,"detection_detail":"points"}),
                ("REJECTED_VIEW", "view_preview", {"preview_ref":rejected_ref,"view_set":"complete"}),
                ("REJECTED_COMMIT", "commit", {"preview_ref":rejected_ref,"review_ref":review_ref,
                 "operation_id":operation,"delivery":"save_copy_and_reopen"}),
                ("REJECTED_RESULT", "verify_delivery", {"operation_id":operation}))
    return {tag: envelope(ask(client, leaf, tag, op, **params)) for tag,op,params in requests}


def rejected_flow(client, leaf, owner, fixture, row, active, prior_review, measured, result, monitor):
    medium = active["preview"]
    scope_ref = active["scope"]["scope_ref"]
    record(owner,leaf,fixture,"capture","RETURNED_NATIVE")
    retained_measure = ask(client,leaf,"MEASURE_RETAINED_MEDIUM","measure",scope_ref=scope_ref,
                           preview_ref=medium["preview_ref"],measurement_detail="points")
    retained = ask(client,leaf,"READ_RETAINED_MEDIUM","review",preview_ref=medium["preview_ref"],
                   detection_detail="points")
    queried = rejects(client,leaf,row,result[0].get("rejected_trial_ref"), prior_review["review_ref"])
    followup = ask(client,leaf,"MEASURE_AFTER_ATTEMPT","measure_transition",
                   **live.parameters(active,row),completion="center_and_transition")
    live.last.proof_no_write(leaf)
    reverted = ask(client,leaf,"REVERT_RETAINED_MEDIUM","revert",preview_ref=medium["preview_ref"])
    record(owner,leaf,fixture,"capture","REVERTED_ORIGINAL")
    written = any(row.get("tag")=="TRANSIENT_TRIAL" for row in monitor["events"])
    return {"status":"postwrite_restored" if written else "prewrite_refused","source_medium":medium,
            "pre_review":prior_review,"measure":measured,"preview":result[0],"preview_error":result[1]["isError"],
            "monitor":monitor,"retained_review":envelope(retained),"retained_measure":envelope(retained_measure),
            "rejected_replays":queried,"measured_after_attempt":envelope(followup),"revert":envelope(reverted)}


def flow(client, leaf, owner, row, reg, fixture, case):
    record(owner,leaf,fixture,"capture","ORIGINAL_NATIVE")
    active = qualified_medium(client,leaf,row,reg)
    medium = active["preview"]
    record(owner,leaf,fixture,"capture","SELECTED_MEDIUM")
    prior_review = live.ok(ask(client,leaf,"REVIEW_MEDIUM_BEFORE_TRIAL","review",
                              preview_ref=medium["preview_ref"],detection_detail="points"),"reviewed")
    measured = live.ok(ask(client,leaf,"TRANSITION_READ","measure_transition",**live.parameters(active,row),
                           completion="center_and_transition"),"measured")
    record(owner,leaf,fixture,"install")
    try:
        result = ask(client,leaf,"ACTUAL_TRANSITION_PREVIEW","preview_transition",**live.parameters(active,row),
                     completion="center_and_transition")
    finally:
        record(owner,leaf,fixture,"finish")
    monitor = read(leaf/"NATIVE_WRITE_MONITOR.json")
    if result[1]["isError"] or result[0].get("status") != "previewed":
        return rejected_flow(client,leaf,owner,fixture,row,active,prior_review,measured,result,monitor)
    draft = result[0]
    record(owner,leaf,fixture,"capture","ACTUAL_TRIAL")
    review = live.ok(ask(client,leaf,"READ_DETECTION_POINTS","review",preview_ref=draft["preview_ref"],
                         detection_detail="points"),"reviewed")
    stage = {"status":"previewed","source_medium":medium,"pre_review":prior_review,"measure":measured,
             "preview":draft,"review":review,"monitor":monitor}
    if case == "open" and review["checks"]["status"]=="pass":
        return {**stage, **edit_and_save(client,leaf,row,active,draft,review,case)}
    reverted = ask(client,leaf,"RESTORE_SELECTED_MEDIUM","revert",preview_ref=draft["preview_ref"])
    record(owner,leaf,fixture,"capture","RETURNED_NATIVE")
    live.last.proof_no_write(leaf)
    return {**stage,"status":"unexpected_accepted" if case=="fixed_on_trial_ray" else "success_reverted",
            "revert":envelope(reverted)}


def case(root, family, variant, source, gui, support, regression):
    leaf = root/(family+"_"+variant)
    t0 = now()
    owner = None
    result = {"family":family,"case":variant,"status":"failed"}
    try:
        row = previous.row(family, variant if regression and variant in {"external","wrong_layer"} else "positive")
        reg = read(checked(row["registration"]))
        owner = STD.boot(leaf,row,source,support,gui)
        pid = owner.pid
        REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        if not regression:
            fixture = fixtures034.plan()[family][variant]
            reg = fixtures034.registration_for(fixture,reg)
            registration_path = leaf/"OBLIQUE_REGISTERED_SOURCE.json"
            put(registration_path,reg)
            row["registration"] = pin(registration_path)
            BASE.gui_qa(owner,"INSTALL_STATIONARY_FIXTURE",fixtures034.setup_code(fixture),leaf)
        cfg = previous.configure(leaf,owner,row,source,support)
        put(leaf/"SETTINGS_SOURCE.json",{"source":source,"configuration":pin(cfg),
                                        "registration":row["registration"],"input":row["asset"]})
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            stage = stock.flow(client,leaf,owner,row,reg,fixtures033.plan()[family]["point_only"],variant,"A") \
                if regression else flow(client,leaf,owner,row,reg,fixture,variant)
        if stage["status"]!="saved":
            live.last.proof_no_write(leaf)
        put(leaf/"STAGE.json",stage)
        result["gui_close"] = REPAIR.r1.closed_owner(owner)
        owner = None
        need(result["gui_close"]["status"]=="pass", "Owned GUI did not close cleanly")
        result.update(status=stage["status"],stage=pin(leaf/"STAGE.json"))
        if stage["status"]=="saved":
            with REPAIR.r1.client(leaf/"independent_product_reopen",cfg,source["identity"]) as client:
                reopened=live.last.verify(client,leaf,stage,pid,family,variant)
            result.update(status="saved_verified",reopen=reopened,delivery=pin(Path(stage["save"]["path"])))
    except Exception:
        result.update(status="failed",error=traceback.format_exc())
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"] = REPAIR.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        result["wall_ns"] = now()-t0
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"RESULT.json",result)
        print(family,variant,result["status"],round(result["wall_ns"]/1e9,3),flush=True)
    return result


def execute(generation,directory,requested,regression=False):
    source = select(directory).product()
    out = ROOT/"engineering"/generation
    out.mkdir(parents=True,exist_ok=False)
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {previous.row(name)["asset"]["sha256"]:name for name in FAMILIES}
    support = gui.prepare()
    rows = []
    for family, variant in requested:
        report = case(out,family,variant,source,gui,support,regression)
        rows.append(report)
        if report.get("gui_close",{}).get("status")!="pass":
            break
    put(out/"RESULT.json",{"product":source,"cases":rows,"models":0})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("export","core","regression"))
    parser.add_argument("--generation",default="stock_001")
    parser.add_argument("--directory",default="stock",choices=("stock","candidate"))
    parser.add_argument("--commit",default=SOURCE_COMMIT)
    parser.add_argument("--slot",action="append")
    opts=parser.parse_args()
    if opts.action=="export":
        select(opts.directory).stage_source(opts.commit)
    else:
        requested=REGRESSION if opts.action=="regression" else CORE
        if opts.slot:
            keys=set(opts.slot)
            need(keys <= {family+":"+case for family,case in requested},"Unfrozen slot")
            requested=[(family,case) for family,case in requested if family+":"+case in keys]
        execute(opts.generation,opts.directory,requested,regression=opts.action=="regression")
